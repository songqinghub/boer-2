"""Compile the evidence-bearing input into the existing renderer's graph."""
from copy import deepcopy
from pathlib import Path
from collections import Counter
import csv
import re


def check(ok, message):
    if not ok:
        raise ValueError(message)


def string(x):
    return isinstance(x, str) and bool(x.strip()) and not re.search(r'[\x00-\x1f]', x)


def issue(obj, kind, expected, actual, where, blocks=True):
    return dict(object_id=obj, type=kind, expected=expected, actual=actual,
                location=where, blocking=blocks)


def verify(ev, base):
    loc = ev['locator']
    path = base / loc['file']
    quote = ev.get('quote', '')
    if not quote.strip():
        return 'missing_quote'
    if loc.get('region') or loc.get('figure') or loc.get('ocr') or path.suffix.lower() in ('.jpg','.png','.tif','.jpeg'):
        return 'manual_review'
    try:
        if path.suffix.lower() == '.pdf':
            import fitz
            with fitz.open(path) as doc:
                page = loc.get('page')
                if not page:
                    return 'manual_review'
                if page > len(doc):
                    return 'wrong_page'
                text = doc[page-1].get_text()
        else:
            text = path.read_text('utf-8-sig')
            if 'page' in loc:
                text = text.split('\f')[loc['page']-1]
        if 'paragraph' in loc:
            text = re.split(r'\n\s*\n', text)[loc['paragraph']-1]
        if 'row' in loc:
            table = list(csv.reader(text.splitlines(), delimiter='\t' if path.suffix == '.tsv' else ','))
            text = table[loc['row']-1][loc['column']-1]
        if quote in text:
            return 'literal_match'
        if path.suffix.lower()=='.pdf' or ' '.join(quote.split()) in ' '.join(text.split()):
            return 'manual_review'
        return 'not_found'
    except (OSError, ValueError, RuntimeError, IndexError, ImportError, csv.Error):
        return 'unreadable_or_invalid_locator'


def compile_model(raw, base=Path('.')):
    m = deepcopy(raw)
    check(isinstance(m,dict) and isinstance(m.get('nodes'),list),'expected nodes')
    evidence, files, problems, audit = {}, {}, [], {}
    check(isinstance(m.get('evidence',[]),list),'evidence list required')
    for e in m.get('evidence', []):
        check(isinstance(e,dict) and all(string(e.get(k)) for k in ('evidence_id','source_id')), 'bad evidence identity')
        key, src, loc = e['evidence_id'], e['source_id'], e.get('locator')
        check(key not in evidence and isinstance(loc,dict) and string(loc.get('file')), 'bad evidence locator or duplicate')
        check(files.setdefault(src,loc['file'])==loc['file'], 'source_id maps to different files')
        check(set(loc)<=set('file page paragraph row column figure region ocr'.split()), 'unknown locator field')
        for k in ('page','paragraph','row','column'):
            if k in loc:
                check(type(loc[k]) is int and loc[k]>0,'use positive one-based indices')
        check(('row' in loc)==('column' in loc) and type(loc.get('ocr',False)) is bool,'bad table or OCR locator')
        check(all(string(loc[k]) for k in ('figure','region') if k in loc),'bad figure locator')
        check(e.get('supports') in ('direct','partial','ambiguous','none','conflict') and isinstance(e.get('quote',''),str),'bad support')
        result = verify(e, Path(base))
        audit[key] = dict(locator=loc, match=result, supports=e['supports'], source_id=src)
        evidence[key] = e

    def bind(obj, key):
        refs = obj.get('evidence_ids',[])
        check(isinstance(refs,list) and all(string(i) and i in evidence for i in refs), f'{key}: unresolved evidence reference')
        if refs:
            obj.setdefault('source', ', '.join(refs))
        check(string(obj.get('source')) or (isinstance(obj.get('source'),str) and obj['source'].strip()), f'{key}: missing source')
        for i in refs:
            r = audit[i]
            if r['supports']!='direct' or r['match']!='literal_match':
                problems.append(issue(key,'evidence','direct with literal match',r,i))
        if not refs:
            problems.append(issue(key,'locator_only','review source manually',obj['source'],key,False))
        return not refs or all(audit[i]['supports']=='direct' and audit[i]['match']=='literal_match' for i in refs)

    ports, use = {}, Counter()
    for node in m['nodes']:
        check(isinstance(node,dict) and string(node.get('id')),'bad node')
        owner = node['id']
        bind(node,owner)
        check(isinstance(node.get('ports',[]),list),'ports must be a list')
        for p in node.get('ports',[]):
            check(isinstance(p,dict) and string(p.get('id')) and string(p.get('label')), 'bad port')
            k = (owner,p['id'])
            check(k not in ports and p.get('side') in ('top','bottom','left','right'), 'duplicate port or invalid side')
            check(type(p.get('offset')) in (float,int) and 0<=p['offset']<=1,'port offset outside [0,1]')
            check(p.get('direction') in ('input','output','bidirectional','unknown'),'invalid port direction')
            check(p.setdefault('position_basis','layout') in ('layout','source'),'bad position basis')
            check(type(p.get('enforce_direction',False)) is bool,'invalid direction policy')
            if 'capacity' in p:
                check(type(p['capacity']) is int and p['capacity']>=1,'bad capacity')
            p['_supported']=bind(p,':'.join(k))
            ports[k]=p

    for i,e in enumerate(m.get('edges',[]),1):
        key = f'edge-{i}'
        check(isinstance(e,dict) and string(e.get('kind')), 'bad relation')
        ok = bind(e,key)
        f = e.get('flow')
        check('flow' not in e or isinstance(f,dict),'flow must be object')
        for side in ('from','to'):
            e.pop('_'+side,None)
            if side+'_port' not in e:
                continue
            k = (e[side],e[side+'_port'])
            check(k in ports, f'{key}: port not owned by endpoint {k}')
            p = ports[k]
            check(e.setdefault(side+'_side',p['side'])==p['side'],'side conflicts with port')
            ok=ok and p['_supported']
            e['_'+side]=p
            use[k]+=1
            check(use[k]<=p.get('capacity',use[k]),'declared capacity exceeded')
        if f is not None:
            check(e['kind']=='physical' and f.get('direction') in ('forward','reverse','unknown'),'invalid physical flow')
            check(string(f.get('medium')),'missing flow medium')
            direction = f['direction']
            if direction=='unknown' and (f.get('source') or f.get('evidence_ids')):
                bind(f,key+'.flow')
            if direction!='unknown':
                if not f.get('source') and not f.get('evidence_ids'):
                    problems.append(issue(key,'flow evidence','direction evidence',None,'flow'))
                    direction='unknown'
                elif not bind(f,key+'.flow') or not ok:
                    direction='unknown'
            if direction=='reverse':
                for a,b in [('from','to'),('from_side','to_side'),('from_port','to_port'),('_from','_to')]:
                    x,y=e.pop(a,None),e.pop(b,None)
                    if x is not None:e[b]=x
                    if y is not None:e[a]=y
            if direction!='unknown':
                e['kind']='transport'
            e['label']=' | '.join(filter(None,[e.get('label'),'physical',f['medium'],direction if direction=='unknown' else 'flow']))
        if not ok and e['kind'] in ('activation','inhibition','transport','signal','dependency','sequence'):
            e['label']=e['kind']+' unresolved '+e.get('label','')
            e['kind']='association'
        if not ok and e['kind']=='physical':
            e['label']='unresolved '+e.get('label','')
        for side,bad in [('from','input'),('to','output')]:
            p=e.get('_'+side)
            if p:
                if e['kind'] in ('transport','signal') and p.get('enforce_direction'):
                    check(p['direction']!=bad, f'{key}: incompatible port direction')
                e['label']=(e.get('label','')+' '+side+' '+p['label']).strip()
    m['_science']=dict(evidence=audit, issues=problems, interpretation='requires source review')
    return m


def anchor(box,p):
    x,y,w,h=box
    f=p['offset']
    return {'left':(x,y+h*f),'right':(x+w,y+h*f),'top':(x+w*f,y),'bottom':(x+w*f,y+h)}[p['side']]
