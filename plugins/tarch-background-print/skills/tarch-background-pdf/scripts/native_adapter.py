"""Wrap the byte-preserved 1.0.0 print template with environment assertions."""
import json
from pathlib import Path
from detect_environment import digest, normalized


def ps_string(value):
    return "'" + str(value).replace("'", "''") + "'"


def build(template, environment, work, probe=False):
    code = template
    legacy_paths = (normalized(environment['cad']) == normalized('C:/Program Files/Autodesk/AutoCAD 2020/acad.exe') and
                    normalized(environment['kernel_dir']) == normalized('C:/Tangent/TArchT20V7/sys23x64'))
    if environment['release'] != '23.1' or environment['tarch_version'] != 7 or not legacy_paths:
        # Version-specific COM registration and kernel paths come from detected evidence.
        # Untested combinations are selectable; runtime checks still reject wrong kernels.
        code = code.replace('AutoCAD.Application.23.1', environment['progid'])
        code = code.replace('C:\\Tangent\\TArchT20V7\\sys23x64\\acad.dwt',
                            str(Path(environment['template'])).replace("'", "''"))
        # ARX names/order remain the established template's order. Skip absent optional
        # modules; kernel, utility and initialization modules remain mandatory.
        for file in ('tch_kernal.arx', 'tch_utility.arx', 'tch_initstart.arx'):
            if not (Path(environment['kernel_dir']) / file).is_file():
                raise ValueError('Missing required native TArch module: ' + file)
        import re
        old_root = 'C:/Tangent/TArchT20V7/sys23x64/'
        def replace_load(match):
            name = match.group(1)
            if not (Path(environment['kernel_dir']) / name).is_file():
                return "# Optional module absent: " + name
            path = (Path(environment['kernel_dir']) / name).as_posix()
            # AutoLISP string quoting, not PowerShell quoting.
            path = path.replace('"', '\\"').replace("'", "''")
            return "$doc.SendCommand('(setq bg-result (arxload \"" + path + "\" \"LOAD-FAILED\"))'+\"`n\")"
        code = re.sub(r'\$doc\.SendCommand\(\x27\(setq bg-result \(arxload "' + re.escape(old_root) +
                      r'([^"/]+)" "LOAD-FAILED"\)\)\x27\+"`n"\)', replace_load, code)
    hwnd_guard = r'''
 $comPid=[uint32]0
 [void][DesktopProbe]::GetWindowThreadProcessId([IntPtr]$app.HWND,[ref]$comPid)
 if($comPid -ne $pidValue){$app=$null;throw 'COM HWND is not the owned new CAD PID'}
'''
    code = code.replace(' $pidValue=$new[0].Id', ' $pidValue=$new[0].Id\n' + hwnd_guard)
    guard = r'''
 function Get-IsolatedSHA256([string]$file){
  $stream=[System.IO.File]::OpenRead($file)
  $hasher=[System.Security.Cryptography.SHA256]::Create()
  try {return ([System.BitConverter]::ToString($hasher.ComputeHash($stream))).Replace('-','')}
  finally {$stream.Dispose();$hasher.Dispose()}
 }
 $expected=Get-Content -LiteralPath __ENV__ -Raw -Encoding UTF8 | ConvertFrom-Json
 $actual=Get-Process -Id $pidValue
 if($actual.Path -ine $expected.cad){throw 'CAD executable mismatch'}
 if((Get-IsolatedSHA256 $actual.Path) -ine __CADHASH__){throw 'CAD binary changed'}
 $runtimeVersion=[string]$app.Version
 if($runtimeVersion -notmatch ('^'+[regex]::Escape($expected.release)+'(?:\D|$)')){throw 'CAD runtime release mismatch'}
 $modules=@($actual.Modules | Where-Object {$_.ModuleName -like 'tch*.arx'})
 $loadedKernel=@($modules | Where-Object {$_.ModuleName -ieq 'tch_kernal.arx'})
 if($loadedKernel.Count -ne 1 -or $loadedKernel[0].FileName -ine $expected.kernel){throw 'TArch kernel missing or loaded from a different installation'}
 foreach($mod in $modules){
  if([System.IO.Path]::GetDirectoryName($mod.FileName) -ine $expected.kernel_dir){throw ('Mixed TArch ARX kernels: '+$mod.FileName)}
 }
 if((Get-IsolatedSHA256 $expected.kernel) -ine __KERNELHASH__){throw 'TArch kernel changed'}
 if([string]$app.Preferences.Files.PrinterConfigPath -ine $expected.plotters){throw 'Active printer configuration directory differs from selected environment'}
 if([string]$app.Preferences.Files.PrinterStyleSheetPath -ine $expected.styles){throw 'Active plot style directory differs from selected environment'}
 $runtime=@{compatible=$true;pid=$pidValue;executable=$actual.Path;version=$runtimeVersion;
  kernel=$loadedKernel[0].FileName;profile=[string]$app.Preferences.Profiles.ActiveProfile;
  plotters=[string]$app.Preferences.Files.PrinterConfigPath;styles=[string]$app.Preferences.Files.PrinterStyleSheetPath;
  modules=@($modules | Select-Object ModuleName,FileName)}
 $runtime | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath __RUNTIME__ -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'RUNTIME-COMPATIBILITY-CONFIRMED' -Encoding UTF8
'''
    for token, value in {'__ENV__': ps_string(work / 'environment.json'),
                          '__RUNTIME__': ps_string(work / 'runtime.json'),
                          '__CADHASH__': ps_string(digest(environment['cad'])),
                          '__KERNELHASH__': ps_string(digest(environment['kernel']))}.items():
        guard = guard.replace(token, value)
    anchor = " Add-Content -LiteralPath __LOG__ -Value 'MODULES-READY' -Encoding UTF8"
    if code.count(anchor) != 1:
        raise ValueError('Unrecognized native execution template')
    code = code.replace(anchor, anchor + '\n' + guard)
    if probe:
        start = code.index(' $all=Get-Content -LiteralPath __PLAN__')
        end = code.index('} catch {Add-Content -LiteralPath __LOG__')
        code = code[:start] + " Add-Content -LiteralPath __LOG__ -Value 'BATCH-COMPLETE' -Encoding UTF8\n" + code[end:]
    return code
