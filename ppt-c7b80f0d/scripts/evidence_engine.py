"""Match evidence to physical source regions. Semantic review remains explicit."""
import re
from decimal import Decimal as D
import fitz
from deck_ir import need,digest,unique,inside,seal,write

def norm(s):
    return ' '.join(s.replace('\u00ad','').split())

def dag(ev):
    done=set()
    def visit(k,path):
        need(k in ev and k not in path,'missing/cyclic evidence '+k)
        if k in done:return
        e=ev[k]
        parents=e.get('depends_on') or []
        if e['kind']=='inferred':
            need(parents and e.get('reasoning'),'unsupported inference '+k)
        else:need(not parents and not e.get('reasoning'),'mislabelled inference '+k)
        for v in parents:
            visit(v,path|{k})
            need(ev[v]['kind'] in ('reported','inferred'),'weak premise '+v)
        done.add(k)
    for k in ev:visit(k,set())

def compare(q,ev):
    left,right=[ev[q[k]]['measurement'] for k in ('test','control')]
    for key in 'dataset metric unit setup statistic'.split():
        need(left.get(key) and left[key]==right.get(key) and left[key] not in ('unknown','?'),'incompatible '+key)
    need(left['group']!=right['group'],'identical groups')
    a,b=D(left['value']),D(right['value'])
    need(a.is_finite() and b.is_finite(),'nonfinite')
    unit=left['unit']
    if q['mode']=='relative':
        need(b>0,'relative denominator')
        v=(a-b)*100/b
        unit='%'
    else:
        need(q['mode']=='absolute','unknown mode')
        v=a-b
        if unit=='%':unit=q.get('points','pp')
        if left['unit']=='%':need(unit in ['pp','percentage points','个百分点'],'percentage points')
    need(D(q['delta'])==v and q['unit']==unit,'wrong delta/unit')
    return [left['group'],right['group'],left['metric'],q['delta']+' '+unit]

def crop(page,e,a,work):
    key=a['asset_id']
    box=fitz.Rect(a['bbox'])
    need(not page.rotation and not box.is_empty and page.rect.contains(box),'check orientation/crop '+key)
    an=e['anchor']
    cap=an['caption']
    caps=page.search_for(cap)
    need(an['figure'] in cap and len(caps)==1,'ambiguous caption '+key)
    rect=caps[0]
    gap=lambda b:max(0,box.y0-b.y1,b.y0-box.y1)+max(0,box.x0-b.x1,b.x0-box.x1)
    others=[fitz.Rect(b[:4]) for b in page.get_text('blocks') if re.match(r'^\s*(?:Fig(?:ure)?\.?|图)\s*\d',b[4],re.I) and not fitz.Rect(b[:4]).intersects(rect)]
    need(gap(rect)<page.rect.height*.18 and all(gap(z)>gap(rect) for z in others),'competing caption '+key)
    if an.get('panel'):
        tags=[w[4] for w in page.get_text('words') if box.intersects(fitz.Rect(w[:4])) and re.fullmatch(r'\([a-zA-Z]\)|[A-H]',w[4])]
        need(tags==[an['panel']] and a.get('panel')==an['panel'],'ambiguous panel '+key)
    work.mkdir(parents=True,exist_ok=True)
    full=work/(digest([e['source_hash'],page.number])+'.png')
    if not full.exists():page.get_pixmap(dpi=200).save(full)
    img=work/(key+'.png')
    page.get_pixmap(clip=box,dpi=200).save(img)
    a.update(original=full.name,caption_box=list(rect),file=img.name)
    return img

def verify(doc,root,work):
    pages=doc['result']['slides']
    ev=unique(doc['evidence'],'evidence_id')
    dag(ev)
    sources={x['source_id']:x['path'] for x in doc['sources']}
    documents={}
    warnings=[]
    def load(e):
        file=inside(root,e['source_file'])
        if file not in documents:documents[file]=fitz.open(file)
        pdf=documents[file]
        n=e['anchor']['page']
        need(isinstance(n,int) and 1<=n<=len(pdf),'physical page')
        return pdf[n-1]
    try:
        for k,e in ev.items():
            e['verification_status']='pending'
            if e['kind'] in ('pending','unsupported'):
                warnings.append(k+' unresolved')
                continue
            need(e['kind'] in ['reported','illustrative','inferred'],'kind '+k)
            if e['kind']=='inferred':continue
            e.setdefault('source_file',sources.get(e.get('source_id')))
            f=inside(root,e['source_file'])
            e['source_hash']=digest(f)
            an=e['anchor']
            s=norm(an['quote'])
            raw=load(e).get_text() if f.suffix.lower()=='.pdf' else f.read_text(encoding='utf-8-sig')
            need(s and s in norm(raw),'excerpt not found '+k)
            e['verification_note']='Located excerpt; independently review scope and ownership'
            if e.get('measurement'):
                m=e['measurement']
                for name in 'dataset metric group setup statistic'.split():
                    need(m[name] and m[name] in s,'measurement context '+name)
                value=re.escape(m['value'])+r'\s*'+re.escape(m['unit'])
                need(len(re.findall(r'(?<![\d.\-+])'+value+r'(?![\w%])',s))==1,'readout '+k)
                need(len(re.findall(r'[-+]?\d+(?:\.\d+)?\s*'+re.escape(m['unit']),s))==1,'isolate one group '+k)
            e['verification_status']='located'
        for k,e in ev.items():
            if e['kind']=='inferred':
                if e.get('comparison'):
                    q=e['comparison']
                    need(set(e['depends_on'])=={q['test'],q['control']},'comparison parents')
                    e['required_text']=compare(q,ev)
                e.update(verification_status='derived',verification_note='Check reasoning against parent excerpts')
        for p in pages:
            sid=p['slide_id']
            refs=[ev[k] for k in p['evidence_refs']]
            if refs:
                need(any(e['claim']==p['claim'] and e['kind']==p['claim_type'] for e in refs),'claim binding '+sid)
            for e in refs:
                need(e['kind'] not in ('unsupported','pending'),'unresolved '+sid)
                need(not (e['kind']=='illustrative' and p['role']=='result'),'illustration as result')
                if e.get('slide_ids'):need(sid in e['slide_ids'],'scope '+sid)
                for term in e.get('required_text',[]):
                    def has(s):
                        return re.search(r'(?<![\d.\-−])'+re.escape(term)+r'(?![\w%])',s) if term[0].isdigit() else term in s
                    need(has(p['title']) and has(p['speaker_notes']),'missing quantitative term '+term)
                if e.get('comparison'):
                    q=e['comparison']
                    left,right=[ev[q[key]]['measurement']['group'] for key in ('test','control')]
                    need(p['title'].index(left)<p['title'].index(right),'check group order: test before control')
            for a in p['assets']:
                e=ev[a['evidence_id']]
                need(a.get('figure_id')==e.get('anchor',{}).get('figure'),'figure mismatch')
                if a['kind']=='crop':data=crop(load(e),e,a,work)
                elif a['kind']=='image':data=inside(root,a['file'])
                else:data=a['rows']
                if a['kind']=='chart' and e.get('comparison'):
                    q=e['comparison']
                    readings={str(row[0]).casefold():D(str(row[1])) for row in data[1:]}
                    for side in ['test','control']:
                        m=ev[q[side]]['measurement']
                        need(readings.get(m.get('group_label',m['group']).casefold())==D(m['value']),'chart reading')
                h=digest(data)
                need(a.setdefault('sha256',h)==h,'replaced asset '+a['asset_id'])
                if a['kind']!='crop' and not a.get('source_checked'):warnings.append('check asset '+a['asset_id'])
            sig=seal(p,ev)
            if p.get('verified_digest') and sig!=p['verified_digest']:
                p['modification_history'].append('Invalidated previous review')
                warnings.append('review changed page '+sid)
            p.update(verified_digest=sig,verification_status='mechanical_checks_only')
    finally:
        for d in documents.values():d.close()
    return warnings
