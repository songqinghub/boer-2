"""Canonical slide records and replay-safe work products."""
import hashlib, json, re, os
from pathlib import Path

def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))

def write(p, obj):
    p=Path(p)
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(obj if isinstance(obj,str) else json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
    os.replace(tmp,p)

def digest(x):
    if isinstance(x,Path): x=x.read_bytes()
    if not isinstance(x,bytes): x=json.dumps(x,sort_keys=True,ensure_ascii=False).encode()
    return hashlib.sha256(x).hexdigest()

def need(ok,msg):
    if not ok: raise ValueError(msg)

def inside(root,path):
    p=(Path(root)/path).resolve()
    need(p.is_relative_to(Path(root).resolve()),'outside source root')
    return p

def unique(rows,key):
    d={}
    for r in rows:
        k=r[key]
        need(k and re.fullmatch(r'[\w.-]+',k) and k not in d,'bad or duplicate '+key+' '+k)
        d[k]=r
    return d

def contract(doc,case):
    need(doc['case_id']==case['case_id'],'case_id')
    c=case.get('output_contract',{})
    fields=c.get('properties',c) if isinstance(c,dict) else {}
    keys=c.get('required',list(fields)) if isinstance(c,dict) and 'properties' in c else fields
    if isinstance(c,list): keys=c
    types={'array':list,'object':dict,'string':str,'boolean':bool,'integer':int,'number':(float,int)}
    for k in keys:
        if not isinstance(k,str): continue
        section=doc if k in doc else doc['result']
        need(k in section,'missing contract field '+k)
        spec=fields.get(k)
        typ=spec.get('type') if isinstance(spec,dict) else spec
        if isinstance(typ,str) and typ in types:
            need(isinstance(section[k],types[typ]) and not (typ in ('integer','number') and type(section[k])==bool),'contract type '+k)

def prepare(d,c):
    r=d['result']
    pages=r['slides']
    need(0<len(pages)<=int(c.get('max_slides') or r.get('max_slides') or 1000),'slide budget')
    unique(pages,'slide_id')
    unique(d['evidence'],'evidence_id')
    assets=[]
    for i,p in enumerate(pages,1):
        sid=p['slide_id']
        need(p.setdefault('sequence',i)==i,'sequence '+sid)
        need(p.setdefault('title',p['claim'])==p['claim'] and p['claim'].strip(),'claim/title '+sid)
        if 'bullets' in p:
            need(p.setdefault('key_points',p['bullets'])==p.pop('bullets'),'two bullet lists')
        for key in ['assets','evidence_refs','uncertainties','modification_history','key_points']:
            p.setdefault(key,[])
        p.setdefault('master_id',0)
        p.setdefault('layout_id',None)
        p.setdefault('object_map',{})
        p.setdefault('claim_type','reported')
        need(p.get('speaker_notes','').strip() or p.get('locked'),'missing notes '+sid)
        need(p['evidence_refs'] or p['role']=='title' or p.get('locked'),'unsupported '+sid)
        need(set(re.findall(r'\[(E[\w.-]+)\]',p['speaker_notes']))==set(p['evidence_refs']),'notes refs '+sid)
        for a in p['assets']:
            need(a['evidence_id'] in p['evidence_refs'],'asset refs '+sid)
            assets.append(a)
        p['verification_status']='pending'
    unique(assets,'asset_id')
    for k,v in [('deck_file','deck.pptx'),('render_file','deck.pdf'),('notes_file','slides.md')]:
        name=r.setdefault(k,v)
        need(Path(name).name==name and name.endswith(Path(v).suffix),'output name '+k)
    d.setdefault('change_record',[])
    d.setdefault('uncertainty',{k:[] for k in ['not_reported','uncertain','inferred','conflicts']})
    d['status']='partial'
    d['status_reason']='Pending checks'
    if 'max_slides' in c:r['max_slides']=c['max_slides']
    for k in ['audience','duration_minutes','language']:
        if k in c:r.setdefault(k,c[k])
    contract(d,c)
    return pages

def markdown(pages):
    return '\n\n'.join('### '+p['slide_id']+' · '+p['title']+'\n'+p['speaker_notes'] for p in pages)+'\n'

def seal(p,ev):
    exclude={'verification_status','verified_digest','object_map','modification_history'}
    return digest([{k:v for k,v in p.items() if k not in exclude},[ev[k] for k in p['evidence_refs']]])

def fresh(p,ev):
    need(p.get('verified_digest')==seal(p,ev),'stale verification '+p['slide_id'])
