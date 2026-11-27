"""Read configured CAD/Python/resources; never install software or launch CAD."""
import argparse
import importlib.util
import json
import platform
import sys
from pathlib import Path

from tools.cad_session import normalize_dwg_limit

def probe(config_path):
    config=json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
    machine=config.get('machine',{})
    required=('autocad','python','tarch_template','tarch_modules')
    paths={key:{'path':machine.get(key),'exists':bool(machine.get(key)) and Path(machine[key]).is_file()} for key in required}
    modules={key:importlib.util.find_spec(key) is not None for key in ('pythoncom','win32com')}
    resources={key:{'path':row['path'],'exists':Path(row['path']).exists()} for key,row in config.get('resources',{}).items()}
    profile = machine.get('profile')
    maximum = machine.get('max_dwg_header')
    configuration_errors = {}
    if not isinstance(profile, str) or not profile.strip():
        configuration_errors['profile'] = 'Provide the target CAD profile name'
    try:
        maximum = normalize_dwg_limit(maximum)
    except ValueError as error:
        configuration_errors['max_dwg_header'] = str(error)
    return {'python':sys.executable,'platform':platform.platform(),'paths':paths,'modules':modules,'resources':resources,
            'progid':machine.get('progid'),'profile':profile,'max_dwg_header':maximum,
            'configuration_errors':configuration_errors,
            'prerequisites_present':all(row['exists'] for row in paths.values()) and all(modules.values()) and bool(machine.get('progid')) and not configuration_errors,
            'cad_started':False,'runtime_validation':'not performed by this probe'}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device',type=Path,required=True)
    args=parser.parse_args()
    result=probe(args.device)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['prerequisites_present'] else 1)
