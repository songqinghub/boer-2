"""Strict document IO and reversible artifact publication."""
from pathlib import Path
import hashlib, json, os, tempfile
from decimal import Decimal
from contextlib import contextmanager
from argparse import ArgumentParser

def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError(f'duplicate JSON key {k}')
        d[k]=v
    return d

def decode(s):
    return json.loads(s,object_pairs_hook=unique)

def read(path):
    return decode(Path(path).read_text(encoding='utf-8-sig'))

def encode(obj,indent=2):
    return json.dumps(obj,sort_keys=True,indent=indent,allow_nan=False,ensure_ascii=False)+'\n'

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def number(x):
    if type(x) not in (str,int,float):raise ValueError('not a number')
    n=Decimal(str(x))
    if not n.is_finite():raise ValueError('not finite')
    return n

def text(x):
    return x.strip() if isinstance(x,str) else ''

def space(x):
    return ' '.join(text(x).split())

def write(path,value):
    p=Path(path)
    p.parent.mkdir(parents=True,exist_ok=True)
    data=value if isinstance(value,str) else encode(value)
    fd,name=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(data.encode('utf8'));out.flush();os.fsync(out.fileno())
        os.replace(name,p)
    finally:Path(name).unlink(missing_ok=True)

@contextmanager
def staging(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder,prefix='.prepare-') as tmp:
        yield Path(tmp)

def commit(pairs):
    """Pairs are (prepared file or None, destination). Backups live beside destinations."""
    targets=[p.resolve() for _,p in pairs]
    if len(set(targets))!=len(targets):raise ValueError('duplicate target')
    undo=[]
    try:
        for src,p in pairs:
            p.parent.mkdir(parents=True,exist_ok=True)
            if p.is_symlink() or (p.exists() and not p.is_file()):raise ValueError(f'unsafe path {p}')
            old=None
            if p.exists():
                fd,b=tempfile.mkstemp(dir=p.parent);os.close(fd);old=Path(b)
                try:os.replace(p,old)
                except Exception:old.unlink();raise
            undo.append((p,old))
            if src is not None:os.replace(src,p)
    except BaseException as e:
        damaged=[]
        for p,old in reversed(undo):
            try:
                if old:os.replace(old,p)
                else:p.unlink(missing_ok=True)
            except Exception as er:damaged.append(f'{p} backup={old}: {er}')
        if damaged:raise RuntimeError(f'{e}; rollback incomplete {damaged}') from e
        raise
    for p,old in undo:
        if old:old.unlink(missing_ok=True)

def case_data(path):
    c=read(path)
    if not isinstance(c,dict) or type(c.get('case_id')) not in (int,str):raise ValueError('invalid case_id')
    return c['case_id'],c['output_contract']

def fields(raw):
    if isinstance(raw,dict):return raw
    if not isinstance(raw,list):raise ValueError('contract expects mapping or descriptors')
    pairs=[]
    for item in raw:
        key=item if isinstance(item,str) else item.get('name',item.get('field'))
        if not text(key):raise ValueError('missing field name')
        pairs.append((key,{} if isinstance(item,str) else item))
    return unique(pairs)

def children(rule):
    if isinstance(rule,dict):
        for k in ('properties','fields'):
            if k in rule:return fields(rule[k])

def types(rule):
    t=rule.get('type') if isinstance(rule,dict) else rule
    return t if isinstance(t,list) else [t]

def fill(obj,schema):
    for k,rule in schema.items():
        sub=children(rule)
        if sub is not None:
            if isinstance(obj.setdefault(k,{}),dict):fill(obj[k],sub)
        elif k not in obj:
            kind=next((t for t in types(rule) if t not in (None,'null')),None)
            obj[k]={'string':'','array':[],'object':{}}.get(kind)

def initialize(case,path):
    ident,raw=case_data(case)
    schema=fields(raw.get('properties',raw) if isinstance(raw,dict) else raw)
    fresh=not path.exists()
    obj={'case_id':ident} if fresh else read(path)
    if not isinstance(obj,dict) or type(obj.get('case_id'))!=type(ident) or obj['case_id']!=ident:raise ValueError('case mismatch')
    fill(obj,schema)
    for k in ('status','state'):
        if k in schema and (fresh or k=='status' and obj.get(k) in ('',None)):obj[k]='partial'
    write(path,obj)

def positive(s):
    if int(s)<1:raise ValueError('must be positive')
    return int(s)

def required(parser,*names):
    for k in names:parser.add_argument('--'+k,type=Path,required=True)

def protect_report(path,inputs=()):
    target=path.resolve()
    names='presentation.pptx presentation.pdf talk_plan.json evidence_ledger.json source_inventory.json qa.json evidence_matrix.json evidence_map.json result.json change_log.jsonl qa.md backup_slides.md speaker_notes.md editorial_decisions.md'.split()
    if target in {p.resolve() for p in inputs if p} or (target.exists() and
        (target.name.lower() in names or target.suffix.lower() in ('.pptx','.pdf','.png'))):
        raise ValueError('report would overwrite input or delivery: '+str(path))
