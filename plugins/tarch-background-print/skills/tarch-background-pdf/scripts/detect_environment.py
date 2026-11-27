"""Read-only Windows CAD/TArch inventory. Never creates a COM instance."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import winreg

# Release labels are descriptive, never a print-compatibility whitelist.
# Autodesk's 2026 ObjectARX compatibility table is the source through 2026.
RELEASE_YEARS = {'20.1': 2016, '21.0': 2017, '22.0': 2018, '23.0': 2019,
                 '23.1': 2020, '24.0': 2021, '24.1': 2022, '24.2': 2023,
                 '24.3': 2024, '25.0': 2025, '25.1': 2026}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def normalized(path):
    return os.path.normcase(os.path.abspath(str(path)))


def children(root, name, view=0):
    try:
        with winreg.OpenKey(root, name, 0, winreg.KEY_READ | view) as key:
            return [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
    except OSError:
        return []


def values(root, name, view=0):
    result = {}
    try:
        with winreg.OpenKey(root, name, 0, winreg.KEY_READ | view) as key:
            for i in range(winreg.QueryInfoKey(key)[1]):
                label, value, _ = winreg.EnumValue(key, i)
                if isinstance(value, bytes):
                    try:
                        value = value.decode('utf-16-le').rstrip('\0')
                    except UnicodeError:
                        continue
                if isinstance(value, str):
                    result[label] = os.path.expandvars(value)
    except OSError:
        pass
    return result


def files(directory, patterns):
    result = []
    if directory and Path(directory).is_dir():
        for pattern in patterns:
            result.extend(str(p.resolve()) for p in Path(directory).glob(pattern) if p.is_file())
    return sorted(set(result))


def powershell_inventory():
    script = r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false)
$issues=@();$running=@();$printers=@()
try {$printers=@(Get-CimInstance Win32_Printer | Select-Object Name,DriverName,PortName,Default)}catch{$issues+=('printers: '+$_.Exception.Message)}
foreach($proc in @(Get-Process acad -ErrorAction SilentlyContinue)){
 try {$running+=@{pid=$proc.Id;executable=$proc.Path;module_status='read';modules=@($proc.Modules | Where-Object {$_.ModuleName -like 'tch*' -or $_.ModuleName -like '*.arx'} | Select-Object ModuleName,FileName,@{Name='file_version';Expression={$_.FileVersionInfo.FileVersion}},@{Name='product_version';Expression={$_.FileVersionInfo.ProductVersion}})}}
 catch {$running+=@{pid=$proc.Id;module_status='unavailable';error=$_.Exception.Message}}
}
@{printers=$printers;running=$running;issues=$issues} | ConvertTo-Json -Depth 8 -Compress
'''
    exe = Path(os.environ['WINDIR']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        run = subprocess.run([str(exe), '-NoProfile', '-Command', script], capture_output=True,
                             encoding='utf-8-sig', errors='replace', timeout=45,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        if run.returncode:
            raise RuntimeError(run.stderr.strip())
        return json.loads(run.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired, RuntimeError) as exc:
        return {'printers': [], 'running': [], 'issues': [str(exc)]}


def inventory(extra_roots=()):
    base = r'SOFTWARE\Autodesk\AutoCAD'
    cad = {}
    roots = {Path('C:/Tangent'), Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Tangent'}
    roots.update(Path(p) for p in extra_roots)
    uninstall = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            for key in children(hive, uninstall, view):
                data = values(hive, uninstall + '\\' + key, view)
                if re.search(r'TArch|天正', data.get('DisplayName', ''), re.I):
                    location = data.get('InstallLocation')
                    if location:
                        roots.add(Path(location))
            for release in children(hive, base, view):
                for product in children(hive, base + '\\' + release, view):
                    address = base + '\\' + release + '\\' + product
                    data = values(hive, address, view)
                    location = data.get('AcadLocation') or data.get('InstallLocation')
                    if not location or not (Path(location) / 'acad.exe').is_file():
                        continue
                    exe = (Path(location) / 'acad.exe').resolve()
                    item = cad.setdefault(normalized(exe), {'executable': str(exe), 'release': release.removeprefix('R'),
                        'product': data.get('ProductName', product), 'profiles': [], 'registry_sources': []})
                    item['registry_sources'].append(address)
                    # Profiles are per user, regardless of installation hive.
                    for profile in children(winreg.HKEY_CURRENT_USER, address + '\\Profiles', view):
                        general = values(winreg.HKEY_CURRENT_USER, address + '\\Profiles\\' + profile + '\\General', view)
                        general = {k: v for k, v in general.items() if k in (
                            'TemplatePath', 'PrinterConfigDir', 'PrinterStyleSheetDir', 'PrinterDescDir',
                            'ACAD', 'AltFontFile', 'FontMapFile', 'QnewTemplate')}
                        row = {'name': profile, 'registry': address, 'general': general}
                        if row not in item['profiles']:
                            item['profiles'].append(row)
                        template = general.get('TemplatePath', '')
                        if re.search(r'TArch', template, re.I):
                            roots.add(Path(template).parent)
    # Discover installations in standard Autodesk folders even when registration is missing.
    for pf in ('ProgramFiles', 'ProgramFiles(x86)'):
        parent = Path(os.environ.get(pf, 'C:/Program Files')) / 'Autodesk'
        if parent.is_dir():
            for exe in parent.glob('AutoCAD*/acad.exe'):
                cad.setdefault(normalized(exe), {'executable': str(exe.resolve()), 'release': None,
                    'product': exe.parent.name, 'profiles': [], 'registry_sources': []})
    tarch = {}
    tarch_installations = {}
    for root in sorted(roots, key=str):
        locations = [root]
        if root.is_dir():
            locations += [p for p in root.iterdir() if p.is_dir() and re.search(r'TArch', p.name, re.I)]
        for location in locations:
            if not location.is_dir():
                continue
            match = re.search(r'TArch.*?V(\d+)', str(location), re.I)
            if match:
                kernels = sorted(location.glob('sys*/tch_kernal.arx'))
                tarch_installations[normalized(location)] = {
                    'root': str(location.resolve()), 'version': int(match[1]),
                    'status': 'kernel_files_found' if kernels else 'directory_only_no_kernel',
                    'kernel_files': [str(p.resolve()) for p in kernels],
                    'template_dirs': [str(p) for p in (location / 'SYS', *location.glob('sys*')) if p.is_dir()],
                    'templates': sorted({f for p in (location / 'SYS', *location.glob('sys*'))
                                         for f in files(p, ('*.dwt',))})}
            for kernel in location.glob('sys*/tch_kernal.arx'):
                kernel_dir = kernel.parent.resolve()
                abi = re.fullmatch(r'sys(\d+)(x64)?', kernel_dir.name, re.I)
                tarch[normalized(kernel)] = {'root': str(location.resolve()), 'version': int(match[1]) if match else None,
                    'kernel': str(kernel.resolve()), 'kernel_dir': str(kernel_dir),
                    'abi_candidate': int(abi[1]) if abi else None,
                    'architecture_candidate': 'x64' if abi and abi[2] else 'unknown',
                    'templates': files(kernel_dir, ('*.dwt',)),
                    'arx': files(kernel_dir, ('tch*.arx',)), 'status': 'installed_only'}
    machine = powershell_inventory()
    for tangent in tarch.values():
        tangent['loaded_in_pids'] = [proc['pid'] for proc in machine['running']
            if any(normalized(mod['FileName']) == normalized(tangent['kernel'])
                   for mod in proc.get('modules', []))]
        if tangent['loaded_in_pids']:
            tangent['status'] = 'observed_loaded_not_print_validated'
    environments = []
    for item in cad.values():
        release = item['release']
        year_match = re.search(r'AutoCAD\s+(20\d{2})', item['executable'], re.I)
        item['year'] = RELEASE_YEARS.get(release) or (int(year_match[1]) if year_match else None)
        progid = 'AutoCAD.Application.' + release if release else None
        clsid = values(winreg.HKEY_CLASSES_ROOT, progid + '\\CLSID').get('') if progid else None
        server = values(winreg.HKEY_CLASSES_ROOT, 'CLSID\\' + clsid + '\\LocalServer32').get('') if clsid else None
        for profile in item['profiles']:
            general = profile['general']
            profile['template_dirs'] = [p for p in general.get('TemplatePath', '').split(';') if p]
            profile['plotters'] = general.get('PrinterConfigDir', '')
            profile['styles'] = general.get('PrinterStyleSheetDir', '')
            profile['pc3'] = files(profile['plotters'], ('*.pc3',))
            profile['plot_styles'] = files(profile['styles'], ('*.ctb', '*.stb'))
            profile['templates'] = sorted({f for p in profile['template_dirs'] for f in files(p, ('*.dwt',))})
        item['progid'] = progid
        item['com_server'] = server
        for tangent in tarch.values():
            if not release or tangent['abi_candidate'] != int(release.split('.')[0]):
                continue  # Folder names produce candidates, never compatibility approval.
            matching_profiles = [profile for profile in item['profiles'] if
                any(normalized(p) == normalized(tangent['kernel_dir']) for p in profile['template_dirs'])]
            # A TArch install need not own a named CAD profile. Reuse a detected CAD
            # printer/style path, without modifying or activating the user's profile.
            if not matching_profiles:
                valid_profiles = [p for p in item['profiles'] if p['plotters'] and p['styles']]
                matching_profiles = sorted(valid_profiles, key=lambda p: ('TArch' not in p['name'], p['name']))[:1]
            for profile in matching_profiles:
                identity = '|'.join((normalized(item['executable']), normalized(tangent['kernel']), profile['name']))
                env = {'id': hashlib.sha256(identity.encode()).hexdigest()[:16], 'cad': item['executable'],
                       'release': release, 'year': item['year'], 'progid': progid, 'com_server': server, 'tarch_version': tangent['version'],
                       'kernel_dir': tangent['kernel_dir'], 'kernel': tangent['kernel'], 'profile': profile['name'],
                       'template': str(Path(tangent['kernel_dir']) / 'acad.dwt'),
                       'plotters': profile['plotters'], 'styles': profile['styles'],
                       'pc3_source': next((p for p in profile['pc3'] if Path(p).name.lower() == 'dwg to pdf.pc3'),
                                          next((p for p in profile['pc3'] if Path(p).name.lower().startswith('autocad pdf')), None)),
                       'compatibility': 'unverified', 'batch_allowed': True,
                       'adapter': '2016-v6' if release == '20.1' and tangent['version'] == 6 else 'native-probe'}
                environments.append(env)
    return {'schema': 1, 'computer': os.environ.get('COMPUTERNAME'), 'autocad': list(cad.values()),
            'tarch_installations': list(tarch_installations.values()),
            'tarch': list(tarch.values()), 'environments': environments, **machine,
            'limitations': ['Directory ABI and version names identify candidates only.',
                'Running process modules are a read-only snapshot, not isolated printing validation.',
                'Unregistered nonstandard installations require --scan-root and a CAD profile; missing facts block printing.']}


def fingerprint(environment, pc3):
    paths = [Path(environment['cad']), Path(environment['template']), Path(pc3)]
    if environment.get('pc3_source'):
        paths.append(Path(environment['pc3_source']))
    paths += sorted(Path(environment['kernel_dir']).glob('tch*.arx'))
    # Fonts and styles affect the validation scope; a change invalidates the record.
    paths += sorted(Path(environment['styles']).glob('*.ctb'))
    paths += sorted(Path(environment['styles']).glob('*.stb'))
    for directory in {Path(environment['cad']).parent / 'Fonts', Path(environment['kernel_dir']),
                      Path(environment['kernel_dir']).parent / 'SYS'}:
        paths += sorted(directory.glob('*.shx'))
    stable_environment = {k: v for k, v in environment.items() if k not in ('compatibility', 'batch_allowed')}
    state = {'computer': os.environ.get('COMPUTERNAME'), 'environment': stable_environment,
             'files': {normalized(p): digest(p) for p in paths}}
    return hashlib.sha256(json.dumps(state, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
