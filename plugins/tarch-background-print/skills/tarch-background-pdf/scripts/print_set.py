"""Print a reviewed sheet manifest using an owned, isolated native TArch instance."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime
from detect_environment import inventory, fingerprint, digest
from validation import approval, require_trial, scope, validate_runtime, approve_run

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
PY_BUNDLE = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies'
AUTOCAD = Path('C:/Program Files/Autodesk/AutoCAD 2020/acad.exe')
TARCH = Path('C:/Tangent/TArchT20V7/sys23x64')
PLOTTERS = Path(os.environ['APPDATA']) / 'Autodesk/AutoCAD 2020/R23.1/chs/Plotters'
POWERSHELL = Path(os.environ['WINDIR']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
POPPLER = PY_BUNDLE / 'native/poppler/Library/bin/pdftoppm.exe'
SUPPORTED = {'.dwg', '.doc', '.docx', '.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.shx', '.ctb', '.stb', '.dwt', '.lin', '.pat'}
ENVIRONMENT = None


def discover(scan_roots=()):
    report = inventory(scan_roots)
    for env in report['environments']:
        try:
            record = approval(env)
            env['batch_allowed'] = True
            env['compatibility'] = 'verified' if record else 'unverified'
        except (OSError, ValueError):
            env['batch_allowed'] = True
    return report


def select_environment(report, identity=None, trial=False):
    global AUTOCAD, TARCH, PLOTTERS, ENVIRONMENT
    candidates = report['environments']
    if identity:
        candidates = [env for env in candidates if env['id'] == identity]
    else:
        # Preserve the existing machine's familiar default; other combinations can
        # be selected explicitly. Do not silently select the newest installed TArch.
        stable = [env for env in candidates if env['release'] == '23.1' and
                  env['tarch_version'] == 7 and env['profile'] == 'TArch20V7']
        if len(stable) == 1:
            candidates = stable
    if len(candidates) != 1:
        raise ValueError('Select exactly one detected environment with --environment ID; '
                         'run --detect to list installed candidates.')
    env = dict(candidates[0])
    # Presentation status is not part of the immutable environment identity/scope.
    env['batch_allowed'] = True
    try:
        env['compatibility'] = 'verified' if approval(env) else 'unverified'
    except (OSError, ValueError):
        env['compatibility'] = 'unverified'
    if not env.get('com_server') or str(Path(env['cad'])).lower() not in env['com_server'].lower():
        raise ValueError('COM registration does not identify the selected CAD executable')
    if not env.get('plotters') or not env.get('styles'):
        raise ValueError('Missing printer/style directories in selected profile')
    ENVIRONMENT = env
    AUTOCAD, TARCH, PLOTTERS = Path(env['cad']), Path(env['kernel_dir']), Path(env['plotters'])
    return env


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ps_string(value):
    return "'" + str(value).replace("'", "''") + "'"


def check():
    checks = {
        'Selected AutoCAD': AUTOCAD,
        'TArch template': TARCH / 'acad.dwt',
        'TArch kernel': TARCH / 'tch_kernal.arx',
        'Plotters directory': PLOTTERS,
        'Private PC3': SKILL / 'assets/no-viewer.pc3',
        'PowerShell': POWERSHELL,
        'Poppler': POPPLER,
        'QPDF binding': SKILL / 'vendor/pikepdf',
    }
    if ENVIRONMENT:
        checks['Plot style directory'] = Path(ENVIRONMENT['styles'])
    for label, path in checks.items():
        print(f'{label}: {"OK" if path.exists() else "MISSING"} {path}')
    return all(path.exists() for path in checks.values())


def read_plan(path):
    plan = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    source = Path(plan['source_root']).resolve(strict=True)
    sheets = plan['sheets']
    if not sheets:
        raise ValueError('No sheets in plan')
    labels = set()
    for row in sheets:
        for key in ('file', 'sheet', 'layout', 'window', 'width', 'height', 'media', 'style'):
            if key not in row:
                raise ValueError(f'Missing {key} in {row}')
        file = Path(row['file'])
        file = file.resolve(strict=True) if file.is_absolute() else (source / file).resolve(strict=True)
        file.relative_to(source)
        if file.suffix.lower() != '.dwg':
            raise ValueError(f'Expected DWG: {file}')
        row['file'] = str(file)
        expected_hash = row.get('native_verified_sha256', '').lower()
        if expected_hash and sha(file) != expected_hash:
            raise ValueError(f'Source changed since plan verification; recheck frames and titles: {file}')
        label = str(row['sheet'])
        if label in labels:
            raise ValueError(f'Duplicate sheet number: {label}')
        labels.add(label)
        window = row['window']
        if len(window) != 4 or window[2] <= window[0] or window[3] <= window[1]:
            raise ValueError(f'Invalid frame window: {label}')
        if row['width'] <= 0 or row['height'] <= 0:
            raise ValueError(f'Invalid paper dimensions: {label}')
    for extra in plan.get('extra_pdfs', []):
        if extra['after_sheet'] not in labels:
            raise ValueError(f'Unknown insertion sheet: {extra["after_sheet"]}')
        extra['path'] = str(Path(extra['path']).resolve(strict=True))
    for missing, replacement in plan.get('font_fallbacks', {}).items():
        if Path(missing).name != missing or not Path(replacement).is_file():
            raise ValueError(f'Invalid explicit font fallback: {missing}')
    return plan, source


def stage(plan, source, work):
    staged = work / 'source'
    staged.mkdir()
    for directory, dirs, files in os.walk(source):
        dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__')]
        for filename in files:
            original = Path(directory) / filename
            if original.suffix.lower() not in SUPPORTED:
                continue
            target = staged / original.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, target)
    records = []
    for i, row in enumerate(plan['sheets'], 1):
        original = Path(row['file'])
        local = staged / original.relative_to(source)
        original_hash = sha(original)
        if sha(local) != original_hash:
            raise RuntimeError(f'Snapshot differs: {original}')
        row['native_verified'] = row.get('native_verified_sha256', '').lower() == original_hash
        row['source_sha256'] = original_hash
        row['file'] = str(local)
        label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(row['sheet']))
        row['output'] = str(work / 'pages' / f'{i:03}_{label}.pdf')
        records.append(row)
    (work / 'pages').mkdir()
    (work / 'logs').mkdir()
    (work / 'jobs.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    (work / 'font-fallbacks.json').write_text(json.dumps(plan.get('font_fallbacks', {}), ensure_ascii=False), encoding='utf-8')
    return records


def stop_owned_after_timeout(work, began):
    """Only the newly identified automation PID, never the existing CAD instance."""
    log = work / 'com-isolation.txt'
    if not log.exists():
        return
    text = log.read_text(encoding='utf-8-sig', errors='replace')
    match = re.search(r'before=([\d,]*); appPid=(\d+); desktops=(CodexJinhai_[a-f0-9]+)', text)
    if not match or match[2] in match[1].split(','):
        return
    pid = int(match[2])
    # Creation time and executable/command line prevent accidentally acting on a reused PID.
    code = (
        f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}';"
        f"if($p -and $p.CommandLine -match '/Automation -Embedding' -and "
        f"$p.ExecutablePath -eq {ps_string(AUTOCAD)} -and "
        f"$p.CreationDate -ge [datetime]{ps_string(began.isoformat())})"
        f"{{Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue}}"
    )
    subprocess.run([str(POWERSHELL), '-NoProfile', '-Command', code], capture_output=True, timeout=15)


def print_native(work, timeout, probe=False):
    from desktop_worker_autoclose import run
    from native_adapter import build
    from private_pc3 import content
    if ENVIRONMENT is None:
        raise RuntimeError('Environment selection and verification gate required')
    device_name = 'Codex_Isolated_' + uuid.uuid4().hex[:12] + '.pc3'
    device = PLOTTERS / device_name
    if device.exists():
        raise FileExistsError(device)
    code = (HERE / 'native_template.ps1').read_text(encoding='utf-8-sig')
    code = build(code, ENVIRONMENT, work, probe=probe)
    replacements = {
        '__LOG__': ps_string(work / 'com-isolation.txt'),
        '__PLAN__': ps_string(work / 'jobs.json'),
        '__ANCHOR__': ps_string(work / 'anchor.dwg'),
        '__FONTMAP__': ps_string(work / 'font-fallbacks.json'),
        '__PC3NAME__': ps_string(device_name),
    }
    for token, value in replacements.items():
        code = code.replace(token, value)
    script = work / 'run.ps1'
    script.write_text(code, encoding='utf-8-sig')
    private_config = content(ENVIRONMENT, SKILL / 'assets/no-viewer.pc3')
    with device.open('xb') as stream:
        stream.write(private_config)
    began = datetime.now()
    try:
        # Use the same command mode proven on this PC. Do not change execution policies.
        args = [str(POWERSHELL), '-NoProfile', '-Command', code]
        if len(subprocess.list2cmdline(args)) > 32000:
            raise ValueError('Generated command exceeds Windows command line limit')
        result = run(args, work, timeout=timeout)
        log = work / 'com-isolation.txt'
        if not log.exists():
            raise RuntimeError(f'Worker exited without starting CAD (exit {result}); inspect {script}')
        text = log.read_text(encoding='utf-8-sig')
        if result or 'BATCH-COMPLETE' not in text or 'ERROR:' in text:
            raise RuntimeError('Native batch failed. Inspect ' + str(work / 'com-isolation.txt'))
        validate_runtime(ENVIRONMENT, json.loads((work / 'runtime.json').read_text(encoding='utf-8-sig')))
    finally:
        stop_owned_after_timeout(work, began)
        device.unlink(missing_ok=True)


def merge_and_render(plan, jobs, work):
    sys.path.insert(0, str(SKILL / 'vendor'))
    import pikepdf
    final = work / 'merged.pdf'
    expected = 0
    inputs = []
    for job in jobs:
        page = Path(job['output'])
        if not page.is_file() or page.stat().st_size < 1000:
            raise RuntimeError(f'No valid page for {job["sheet"]}')
        inputs.append((str(page), 1))
        for extra in plan.get('extra_pdfs', []):
            if extra['after_sheet'] == job['sheet']:
                inputs.append((extra['path'], None))
    with contextlib.ExitStack() as stack:
        dest = stack.enter_context(pikepdf.Pdf.new())
        for filename, required_count in inputs:
            src = stack.enter_context(pikepdf.open(filename))
            if required_count and len(src.pages) != required_count:
                raise RuntimeError(f'Expected one sheet PDF: {filename}')
            expected += len(src.pages)
            dest.pages.extend(src.pages)
        dest.save(final, object_stream_mode=pikepdf.ObjectStreamMode.disable)
    with pikepdf.open(final) as doc:
        if len(doc.pages) != expected or doc.check_pdf_syntax():
            raise RuntimeError('Merged PDF failed syntax/page count checks')
    preview = work / 'preview'
    preview.mkdir()
    rendered = subprocess.run([str(POPPLER), '-png', '-scale-to', '1100', str(final), str(preview / 'page')], capture_output=True)
    (work / 'render-stderr.txt').write_bytes(rendered.stderr)
    if rendered.returncode or rendered.stderr.strip() or len(list(preview.glob('page-*.png'))) != expected:
        raise RuntimeError('Page rendering failed or emitted warnings; inspect render-stderr.txt')
    return final, expected


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--detect', action='store_true', help='Read-only installed and loaded environment inventory')
    ap.add_argument('--report', type=Path)
    ap.add_argument('--scan-root', type=Path, action='append', default=[])
    ap.add_argument('--environment', help='Detected environment ID; required for an unverified trial')
    ap.add_argument('--trial', action='store_true', help='At most 3 CAD pages; does not grant batch permission')
    ap.add_argument('--probe', action='store_true', help='Isolated compatibility load only; prints no pages')
    ap.add_argument('--approve-run', type=Path, help='Completed trial directory to approve after visual review')
    ap.add_argument('--review', type=Path, help='Review JSON with all five checks and reviewer notes')
    ap.add_argument('--plan', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--work-dir', type=Path)
    ap.add_argument('--output', type=Path)
    ap.add_argument('--timeout', type=int, default=900)
    args = ap.parse_args()
    if args.approve_run:
        if not args.review:
            ap.error('--approve-run requires --review')
        print(approve_run(args.approve_run, args.review))
        return 0
    report = discover(args.scan_root)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
    if args.detect:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if args.check:
        if args.environment:
            select_environment(report, args.environment, trial=True)
        else:
            print('Detected environments: ' + json.dumps([
                {k: e[k] for k in ('id', 'release', 'tarch_version', 'profile', 'batch_allowed')}
                for e in report['environments']], ensure_ascii=False))
            # Preserve the legacy dependency-only check when no combination is approved.
            # This is not permission to print, and does not start CAD.
            print('Batch entry is open by user preference; untested combinations stay unverified.')
            candidates = sorted(report['environments'], key=lambda e: (
                not (e['release'] == '23.1' and e['tarch_version'] == 7 and e['profile'] == 'TArch20V7'),
                not (e['release'] == '20.1' and e['tarch_version'] == 6), e['id']))
            if candidates:
                select_environment(report, candidates[0]['id'], trial=True)
            else:
                print('No complete CAD/TArch profile combination was detected.')
                return 1
        return 0 if check() else 1
    if args.probe:
        env = select_environment(report, args.environment, trial=True)
        if args.work_dir is None or args.work_dir.exists():
            ap.error('--probe requires a new --work-dir')
        if not check():
            raise RuntimeError('Required local dependencies unavailable')
        work = args.work_dir.resolve()
        work.mkdir(parents=True)
        (work / 'logs').mkdir()
        (work / 'environment.json').write_text(json.dumps(env, ensure_ascii=False, indent=2), encoding='utf-8')
        before = scope(env)
        print_native(work, args.timeout, probe=True)
        if before != scope(env):
            raise RuntimeError('Environment changed during compatibility probe')
        (work / 'probe-result.json').write_text(json.dumps({'compatible': True, 'scope': before}, indent=2), encoding='utf-8')
        print('Isolated compatibility probe passed; visual print validation status is unchanged.')
        return 0
    if args.plan is None:
        ap.error('--plan is required')
    plan, source = read_plan(args.plan)
    print(f'Reviewed plan: {len(plan["sheets"])} sheets; source={source}', flush=True)
    if args.dry_run:
        print('DRY RUN OK; CAD not contacted')
        return 0
    env = select_environment(report, args.environment, trial=args.trial)
    if args.trial:
        require_trial(plan)
    if args.output is None or args.work_dir is None:
        ap.error('--output and --work-dir are required for printing')
    output = args.output.resolve()
    work = args.work_dir.resolve()
    if work == source or source in work.parents:
        raise ValueError('Work directory must be outside source_root')
    if output.exists() or work.exists():
        raise FileExistsError('Choose a new output and work directory')
    if not check():
        raise RuntimeError('Required local dependencies unavailable')
    started = datetime.now()
    clock = time.monotonic()
    work.mkdir(parents=True)
    (work / 'environment.json').write_text(json.dumps(env, ensure_ascii=False, indent=2), encoding='utf-8')
    before = scope(env)
    jobs = stage(plan, source, work)
    print_native(work, args.timeout)
    final, pages = merge_and_render(plan, jobs, work)
    if before != scope(env):
        raise RuntimeError('Environment changed during printing; output cannot be approved')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as target, final.open('rb') as src:
        shutil.copyfileobj(src, target)
    if sha(output) != sha(final):
        raise RuntimeError('Output copy hash differs')
    result = {'started': started.isoformat(), 'finished': datetime.now().isoformat(), 'seconds': round(time.monotonic()-clock, 2), 'pages': pages, 'output': str(output), 'sha256': sha(output), 'visual_review_required': True, 'trial': args.trial, 'scope': before, 'environment_id': env['id']}
    (work / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    evidence_paths = [work / 'environment.json', work / 'runtime.json', work / 'com-isolation.txt',
                      work / 'jobs.json', final, output] + list((work / 'preview').glob('page-*.png'))
    evidence_paths += list((work / 'pages').glob('*.pdf'))
    evidence_paths += [Path(job['file']) for job in jobs]
    (work / 'evidence.json').write_text(json.dumps({str(p): digest(p) for p in evidence_paths},
                                                  ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
