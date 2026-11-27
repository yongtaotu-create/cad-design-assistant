"""Optional evidence-bound validation labels, independent of batch access."""
from __future__ import annotations
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from detect_environment import digest, fingerprint, normalized

CHECKS = ('sheet_numbers', 'fonts', 'order', 'content', 'configuration_and_paper')
HERE = Path(__file__).resolve().parent
PC3 = HERE.parent / 'assets/no-viewer.pc3'


def state_dir():
    return Path(os.environ['LOCALAPPDATA']) / 'Codex/TArchBackgroundPrint/validation-v1'


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def engine_hash():
    # Any implementation change requires renewed approval or explicit stable-baseline migration.
    return {p.name: digest(p) for p in sorted(HERE.glob('*')) if p.suffix in ('.py', '.ps1')}


def scope(env):
    return {'environment_fingerprint': fingerprint(env, PC3), 'engine': engine_hash()}


def approval(env):
    path = state_dir() / (env['id'] + '.json')
    if not path.is_file():
        return None
    record = load_json(path)
    if record.get('status') != 'verified' or record.get('scope') != scope(env):
        return None
    # Evidence changes or deletion invalidate approval, including visual review and run artifacts.
    evidence = record.get('evidence', {})
    if not evidence or any(not Path(p).is_file() or digest(p) != h for p, h in evidence.items()):
        return None
    return record


def require_trial(plan):
    sheets = plan['sheets']
    if not 1 <= len(sheets) <= 3 or len({row['file'] for row in sheets}) > 3:
        raise ValueError('A trial must contain 1 to 3 CAD pages, at most 3 drawings')
    if plan.get('extra_pdfs'):
        raise ValueError('Trial only supports CAD pages, without extra PDFs')


def validate_runtime(env, runtime):
    if runtime.get('compatible') is not True:
        raise ValueError('Isolated kernel compatibility was not established')
    if normalized(runtime['executable']) != normalized(env['cad']):
        raise ValueError('Runtime CAD executable differs')
    if normalized(runtime['kernel']) != normalized(env['kernel']):
        raise ValueError('Runtime TArch kernel differs')
    if not str(runtime['version']).startswith(env['release'] + '.'):
        # AutoCAD may return "23.1s (...)" rather than a dotted full file version.
        if not str(runtime['version']).startswith(env['release']):
            raise ValueError('Runtime release differs')


def approve_run(work, review_path):
    work = Path(work).resolve(strict=True)
    result = load_json(work / 'result.json')
    if not result.get('trial') or not 1 <= result.get('pages', 0) <= 3:
        raise ValueError('Only a completed small trial can be approved')
    env = load_json(work / 'environment.json')
    if result.get('scope') != scope(env):
        raise ValueError('Environment or engine changed after the trial')
    runtime = load_json(work / 'runtime.json')
    validate_runtime(env, runtime)
    review = load_json(review_path)
    review_directory = Path(review.get('run_directory', ''))
    if not review_directory.is_absolute() or review_directory.resolve() != work:
        raise ValueError('Review must identify this exact absolute run_directory')
    if not str(review.get('reviewer', '')).strip():
        raise ValueError('Reviewer is required')
    for label in CHECKS:
        item = review.get(label, {})
        if item.get('passed') is not True or not str(item.get('notes', '')).strip():
            raise ValueError('Review failed or missing evidence notes: ' + label)
    manifest = load_json(work / 'evidence.json')
    if not manifest or any(not Path(p).is_file() or digest(p) != h for p, h in manifest.items()):
        raise ValueError('Trial artifacts changed or are unavailable')
    if digest(Path(result['output'])) != result['sha256']:
        raise ValueError('Delivered trial PDF changed')
    evidence = dict(manifest)
    for p in (work / 'result.json', work / 'evidence.json', Path(review_path).resolve()):
        evidence[str(p)] = digest(p)
    return save_record(env, 'reviewed_trial', evidence, review=review)


def save_record(env, provenance, evidence, **extra):
    state_dir().mkdir(parents=True, exist_ok=True)
    record = {'schema': 1, 'status': 'verified', 'environment_id': env['id'], 'scope': scope(env),
              'provenance': provenance, 'evidence': evidence,
              'approved_at': datetime.now(timezone.utc).isoformat(), **extra}
    target = state_dir() / (env['id'] + '.json')
    # Keep prior approval records for audit; do not discard previous validation.
    if target.exists():
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
        target.rename(target.with_suffix('.' + stamp + '.json'))
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    return target


def preserve_legacy(env, baseline, runtime_path, provenance_path):
    """Explicit local migration of the user's already validated 2020/V7 combination.

    Not a new-combination approval. Requires unchanged 1.0.0 execution engine plus
    a fresh, isolated compatibility probe. Never runs automatically on installation.
    """
    if env['release'] != '23.1' or env['tarch_version'] != 7:
        raise ValueError('Historical migration only permits AutoCAD 2020 + TArch V7')
    expected = {
        'print_set.py': '3BC9F8F93A03A1C2C0E916C1F2746011751142C1E50EE7C58B61943C4D67FC43',
        'native_template.ps1': '4C566648310E45AF559CA21D998B18154B217B09BA14402968480E8DB3B3C4F9',
        'desktop_worker_autoclose.py': 'A437FD44A3A8586C64F823171CF99067E6DAEF8F010804F14732B7540413E696'}
    baseline = Path(baseline).resolve()
    for label, expected_hash in expected.items():
        if digest(baseline / label).upper() != expected_hash:
            raise ValueError('Unknown historical engine: ' + label)
    if digest(HERE / 'native_template.ps1').upper() != expected['native_template.ps1']:
        raise ValueError('Historical printing template changed')
    if digest(HERE / 'desktop_worker_autoclose.py').upper() != expected['desktop_worker_autoclose.py']:
        raise ValueError('Historical isolation worker changed')
    runtime_path = Path(runtime_path).resolve()
    runtime = load_json(runtime_path)
    validate_runtime(env, runtime)
    probe_env = load_json(runtime_path.parent / 'environment.json')
    probe = load_json(runtime_path.parent / 'probe-result.json')
    if probe_env != env or probe.get('scope') != scope(env) or probe.get('compatible') is not True:
        raise ValueError('Historical probe scope differs')
    provenance_path = Path(provenance_path).resolve()
    provenance = load_json(provenance_path)
    if provenance.get('computer') != os.environ.get('COMPUTERNAME') or provenance.get('environment_id') != env['id']:
        raise ValueError('Historical provenance must name this computer and environment')
    if not provenance.get('user_authorized_preservation') or not provenance.get('historical_validation'):
        raise ValueError('Historical provenance and preservation authorization required')
    paths = [baseline / p for p in expected] + [runtime_path, runtime_path.parent / 'probe-result.json',
             runtime_path.parent / 'environment.json', provenance_path]
    return save_record(env, 'preserved_2020_v7_history', {str(p): digest(p) for p in paths},
                       historical_validation=provenance['historical_validation'],
                       note='Existing verified combination preserved; fresh probe is not a new visual trial.')
