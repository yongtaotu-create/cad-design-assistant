"""Create a project record without supplying engineering defaults or changing DWGs."""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

def inspect_source(path):
    p = Path(path).resolve(strict=True)
    with p.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    with p.open('rb') as f:
        header = f.read(6).decode('ascii', 'replace') if p.suffix.lower()=='.dwg' else None
    return {'original_path':str(p), 'sha256':digest, 'bytes':p.stat().st_size, 'dwg_header':header}

def initialize(root, name, source_paths=()):
    root=Path(root).resolve()
    record=root/'.cad-assistant/project.json'
    if record.exists():
        raise FileExistsError(f'Project record already exists: {record}')
    sources=[]
    for source in source_paths:
        row=inspect_source(source)
        try:row['project_relative_path']=Path(row['original_path']).relative_to(root).as_posix()
        except ValueError:row['project_relative_path']=None
        sources.append(row)
    payload={'schema_version':1,'name':name,'created_at':datetime.now(timezone.utc).isoformat(),
             'units':None,'coordinate_system':None,'scale':None,'device_config':None,
             'sources':sources,'confirmed_inputs':{},'pending_inputs':[],
             'layer_map':{},'templates':[],'views':{},'validation_records':[],
             'experience_library':None}
    record.parent.mkdir(parents=True, exist_ok=True)
    draft = NamedTemporaryFile(mode='w', encoding='utf-8', dir=record.parent, delete=False)
    draft_path = Path(draft.name)
    try:
        with draft:
            json.dump(payload, draft, ensure_ascii=False, indent=2)
        # A Windows rename refuses an existing target. On POSIX, use an exclusive link.
        if os.name == 'nt':
            draft_path.rename(record)
        else:
            record.hardlink_to(draft_path)
    finally:
        draft_path.unlink(missing_ok=True)
    return record

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init')
    init.add_argument('--project',type=Path,required=True)
    init.add_argument('--name',required=True)
    init.add_argument('--source',type=Path,action='append',default=[])
    audit=sub.add_parser('inspect-source')
    audit.add_argument('path',type=Path)
    args=parser.parse_args()
    if args.command=='init':
        print(initialize(args.project,args.name,args.source))
    else:
        print(json.dumps(inspect_source(args.path),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
