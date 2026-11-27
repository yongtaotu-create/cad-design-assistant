"""Compose and locally relocate views using the existing Drawing primitives.

No engineering defaults. All source shapes, positions and scales are explicit.
"""
import hashlib, json, math
from pathlib import Path
from cad_runtime import array, retry

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()

def equivalent(a,b):
    if isinstance(a,dict):return isinstance(b,dict) and a.keys()==b.keys() and all(equivalent(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)):return isinstance(b,(list,tuple)) and len(a)==len(b) and all(equivalent(x,y) for x,y in zip(a,b))
    if isinstance(a,float):return isinstance(b,(int,float)) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-6)
    return a==b

def replay_polyline(drawing,row,source_origin,*,layer=None,steel=False):
    if row['type']!='AcDbPolyline':raise ValueError('Only explicit polyline records are supported')
    coords=row['Coordinates']
    vertices=[(coords[i]-source_origin[0],coords[i+1]-source_origin[1]) for i in range(0,len(coords),2)]
    target_layer = layer or drawing.layer_map.get(row['layer'])
    if target_layer is None:raise ValueError('Provide an explicit target layer or project layer mapping')
    retry(lambda:drawing.doc.Layers.Item(target_layer))
    e=drawing.polyline(vertices,row['Closed'],steel=steel)
    retry(lambda:setattr(e,'Layer',target_layer))
    for i,bulge in enumerate(row['bulges']):
        retry(lambda i=i,bulge=bulge:e.SetBulge(i,bulge))
    if not math.isclose(retry(lambda: e.Area),row['Area'],rel_tol=1e-10,abs_tol=1e-5):raise ValueError('Replayed polygon area mismatch')
    if not math.isclose(retry(lambda: e.Length),row['Length'],rel_tol=1e-10,abs_tol=1e-5):raise ValueError('Replayed polygon length mismatch')
    return e

def entity_state(doc,handle):
    e=retry(lambda:doc.HandleToObject(handle))
    row={'handle':handle,'type':e.ObjectName,'layer':e.Layer,'bounds':e.GetBoundingBox()}
    if e.ObjectName=='AcDbLine':
        row.update(start_point=list(e.StartPoint), end_point=list(e.EndPoint))
    elif e.ObjectName=='AcDbPolyline':
        row.update(coordinates=list(e.Coordinates),closed=bool(e.Closed),area=e.Area,length=e.Length,
                   bulges=[e.GetBulge(i) for i in range(len(e.Coordinates)//2)])
    elif e.ObjectName=='TDbDimension2':row.update(scale=e.Scale,style=e.DimStyle)
    elif e.ObjectName=='TDbSymbMultiLeader':row.update(up_text=e.UpText,down_text=e.DownText,style=e.FontStyle,height=e.Height,scale=e.Scale)
    return row

class ViewBook:
    def __init__(self,doc,source,project_root=None):
        self.doc=doc;self.source=source;self.views={};self.events=[]
        self.project_root=Path(project_root).resolve() if project_root else None

    @classmethod
    def restore(cls,doc,checkpoint,project_root=None):
        data=json.loads(Path(checkpoint).read_text(encoding='utf-8'))
        drawing_path = retry(lambda: doc.FullName)
        if hashlib.sha256(Path(drawing_path).read_bytes()).hexdigest()!=data['drawing_sha256']:
            raise ValueError('Checkpoint does not match the saved drawing')
        schema_version = data.get('schema_version', 1)
        if schema_version not in (1, 2, 3):
            raise ValueError(f'Unsupported checkpoint schema: {schema_version}')
        legacy_lines = schema_version < 3 and any(
            row['type'] == 'AcDbLine' for rows in data['states'].values() for row in rows
        )
        if legacy_lines and not retry(lambda: doc.Saved):
            raise ValueError('Reopen an unchanged saved copy before restoring a legacy line checkpoint')

        book=cls(doc,data['source'],project_root);book.views=data['views'];book.events=data['events']
        for key in book.views:
            actual = book.capture(key)
            if legacy_lines:
                # The checked DWG hash and Saved flag protect lines whose old snapshots lack endpoints.
                for row in actual:
                    if row['type'] == 'AcDbLine':
                        del row['start_point'], row['end_point']
            if not equivalent(data['states'][key], actual):
                raise ValueError('Saved view objects differ from the checkpoint')
        return book

    def register(self,key,entities,dependencies,origin):
        if key in self.views:raise ValueError('Duplicate view key')
        handles=[retry(lambda: e.Handle) for e in entities]
        if len(handles)!=len(set(handles)):raise ValueError('Duplicate entity handles')
        occupied={h for v in self.views.values() for h in v['handles']}
        if occupied.intersection(handles):raise ValueError('Views must not share mutable entity handles')
        if len(origin)!=2 or not all(math.isfinite(x) for x in origin):raise ValueError('Invalid view origin')
        self.views[key]={'handles':handles, 'dependencies':list(dependencies),'origin':list(origin)}

    def capture(self, key):
        states = []
        for handle in self.views[key]['handles']:
            states.append(retry(lambda handle=handle: entity_state(self.doc, handle)))
        return states

    def affected(self,changed):
        return [key for key,view in self.views.items() if set(changed)&set(view['dependencies'])]

    def checkpoint(self,path):
        path=Path(path)
        if path.exists():raise FileExistsError(path)
        retry(lambda:self.doc.Save())
        drawing_path = retry(lambda: self.doc.FullName)
        data={'drawing':drawing_path,'drawing_sha256':hashlib.sha256(Path(drawing_path).read_bytes()).hexdigest(),
         'source':self.source,'views':self.views,'states':{k:self.capture(k) for k in self.views},'events':self.events}
        data['schema_version']=3
        data['drawing_original_path']=drawing_path
        if self.project_root:
            try:data['drawing_project_relative']=Path(drawing_path).resolve().relative_to(self.project_root).as_posix()
            except ValueError:data['drawing_project_relative']=None
        temporary=path.with_suffix('.tmp')
        temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(path)
        return data

    def move_view(self, key, delta, expected):
        before_hash = fingerprint(self.capture(key))
        if before_hash != expected:
            raise ValueError('View changed since checkpoint')
        if len(delta) != 2 or not all(math.isfinite(x) for x in delta):
            raise ValueError('Invalid translation')

        view = self.views[key]
        origin = [a + b for a, b in zip(view['origin'], delta)]
        untouched = {k: fingerprint(self.capture(k)) for k in self.views if k != key}
        start = array([0, 0, 0])
        end = array([*delta, 0])
        moved = []

        retry(lambda: self.doc.StartUndoMark())
        try:
            for handle in view['handles']:
                entity = retry(lambda: self.doc.HandleToObject(handle))
                retry(lambda: entity.Move(start, end))
                moved.append(entity)
            if any(fingerprint(self.capture(k)) != saved for k, saved in untouched.items()):
                raise RuntimeError('Unrelated view changed')
            event = {
                'action': 'move_view',
                'view': key,
                'delta': list(delta),
                'untouched_views': list(untouched),
                'geometry_rebuilt': False,
                'before_hash': before_hash,
                'after_hash': fingerprint(self.capture(key)),
            }
            retry(lambda: self.doc.EndUndoMark())
        except Exception as error:
            for entity in reversed(moved):
                try:
                    retry(lambda: entity.Move(end, start))
                except Exception as rollback_error:
                    error.add_note(f'Could not roll back entity move: {rollback_error}')
            try:
                retry(lambda: self.doc.EndUndoMark())
            except Exception as undo_error:
                error.add_note(f'Could not close drawing undo group: {undo_error}')
            raise

        view['origin'] = origin
        self.events.append(event)
