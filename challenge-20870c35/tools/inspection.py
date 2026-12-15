"""Read saved artifacts independently of the presentation libraries."""
from support import *
from model import Review,title,admin,loc,GROUPS
from export import KEYS
import posixpath,re,zipfile,zlib,struct
import xml.etree.ElementTree as ET

P='{http://schemas.openxmlformats.org/presentationml/2006/main}'
A='{http://schemas.openxmlformats.org/drawingml/2006/main}'
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

def contents(path):
    def words(node):return ' '.join(el.text or '' for el in node.iter(A+'t')).strip()
    result=[]
    with zipfile.ZipFile(path) as z:
        if z.testzip():raise ValueError('CRC')
        def links(file):
            parent,leaf=posixpath.split(file)
            rel=posixpath.join(parent,'_rels',leaf+'.rels')
            if rel not in z.namelist():return {}
            return {x.get('Id'):(x.get('Type').split('/')[-1],posixpath.normpath(posixpath.join(parent,x.get('Target'))).lstrip('/')) for x in ET.fromstring(z.read(rel)) if x.get('TargetMode')!='External'}
        root='ppt/presentation.xml';parts=links(root)
        for sl in ET.fromstring(z.read(root)).findall(f'{P}sldIdLst/{P}sldId'):
            kind,name=parts[sl.get(R+'id')]
            if kind!='slide':raise ValueError(name)
            notes=''
            for k,f in links(name).values():
                if k!='notesSlide':continue
                node=ET.fromstring(z.read(f))
                frames=[obj for obj in node.iter(P+'sp') if any(ph.get('type','body')=='body' for ph in obj.iter(P+'ph'))]
                notes=' '.join(map(words,frames)) if frames else words(node)
                break
            result.append((words(ET.fromstring(z.read(name))),notes))
    return result

def dimensions(path):
    buf=path.read_bytes()
    if not buf.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('signature')
    pos=8;wh=None
    while pos<len(buf):
        length,tag=struct.unpack_from('>I4s',buf,pos)
        pos+=8;end=pos+length
        if end+4>len(buf) or zlib.crc32(buf[pos-4:end])!=struct.unpack_from('>I',buf,end)[0]:raise ValueError('chunk length or CRC')
        if tag==b'IHDR':
            if wh or length!=13:raise ValueError('IHDR')
            wh=struct.unpack_from('>II',buf,pos)
        if not wh or min(wh)<=0:raise ValueError('size')
        pos=end+4
        if tag==b'IEND':
            if length or pos!=len(buf):raise ValueError('trailing data')
            return wh
    raise ValueError('no IEND')

def schema(obj,rules,errors,label='result'):
    permitted={'string':(str,),'integer':(int,),'number':(int,float),'array':(list,),'object':(dict,),'boolean':(bool,),'null':(type(None),)}
    for k,rule in rules.items():
        key=f'{label}.{k}'
        if k not in obj:errors.append(key+' missing');continue
        x=obj[k];sub=children(rule)
        if sub is not None:
            if isinstance(x,dict):schema(x,sub,errors,key)
            else:errors.append(key+' needs nested structure')
        allowed=[t for t in types(rule) if t in permitted]
        if x is not None and allowed and not any(type(x) in permitted[t] for t in allowed):errors.append(key+' wrong type')

def artifacts(out,n,render,errors,warn):
    for f in ('presentation.pptx presentation.pdf source_inventory.json evidence_ledger.json evidence_map.json evidence_matrix.json talk_plan.json editorial_decisions.md speaker_notes.md qa.json qa.md backup_slides.md render_report.json versions/change_log.jsonl').split():
        path=out/f
        if not path.is_file() or not path.stat().st_size:errors.append(f+' missing or empty')
    pages=[]
    try:
        pages=contents(out/'presentation.pptx')
        if len(pages)!=n:errors.append('PPTX count')
    except Exception as exc:errors.append('PPTX '+str(exc))
    try:
        pdf=(out/'presentation.pdf').read_bytes()
        if not pdf.startswith(b'%PDF-') or b'%%EOF' not in pdf[-2048:] or len(re.findall(rb'/Type\s*/Page\b',pdf))!=n:errors.append('PDF header, EOF or raw page count (object streams may hide pages)')
    except OSError as e:errors.append(str(e))
    previews=out/'previews';sizes=set()
    if {p.name for p in previews.glob('*.png')}!={f'slide-{i:03}.png' for i in range(1,n+1)}:errors.append('PNG inventory')
    for page in previews.glob('*.png'):
        try:sizes.add(dimensions(page))
        except Exception as exc:errors.append(f'{page.name}: {exc}')
    if len(sizes)>1:warn.append('different PNG sizes')
    for ext in ['pptx','pdf']:
        artifact=out/('presentation.'+ext)
        if artifact.is_file() and digest(artifact)!=render.get(ext+'_sha256'):errors.append(ext+' render hash mismatch')
    if not render.get('commands'):errors.append('render commands missing')
    rows=render.get('slides',[])
    if len(rows)!=n:errors.append('render review count')
    for i,row in enumerate(rows,1):
        if row.get('slide')!=i or type(row.get('slide'))!=int or row.get('status')!='pass' or not text(row.get('observations')):errors.append(f'page {i} review pending')
        for k in KEYS:
            if row.get('checks',{}).get(k) not in ('pass','not_applicable'):errors.append(f'page {i} {k} unresolved')
    try:
        logs=[decode(l) for l in (out/'versions/change_log.jsonl').read_text('utf8').splitlines() if l.strip()]
        if not logs:errors.append('empty history')
        for j,row in enumerate(logs,1):
            if any(row.get(k) in (None,'',[]) for k in ('version','change','reason','files','status')):errors.append(f'event {j} missing fields')
    except Exception as e:errors.append('history '+str(e))
    return pages

def reconcile(check,mapped,matrix,pages,errors):
    plan=check.plan
    if len(mapped)!=len(plan['slides']):errors.append('mapping length')
    if matrix.get('slides')!=mapped or matrix.get('case_id')!=plan.get('case_id'):errors.append('matrix slides or case differ')
    for i,(s,row) in enumerate(zip(plan['slides'],mapped),1):
        def fail(what):errors.append(f'slide {i}: {what}')
        try:
            records,_,nums,visual=check.index[i]
            for key in ('slide','claim','story_role','evidence_strength'):
                if row.get(key)!=s.get(key):fail(key)
            if row.get('kind')!=s.get('kind','evidence') or row.get('action_title')!=space(title(s)):fail('kind/title')
            if number(row['planned_seconds'])!=number(s['planned_seconds']):fail('seconds')
            if row.get('visual')!=visual:fail('visual')
            if not text(row.get('uncertainty')) or not text(row.get('speaker_notes')):fail('notes/uncertainty')
            if [x['evidence_id'] for x in row['evidence']]!=s['evidence_ids']:fail('evidence order')
            for ref,expected in zip(row['evidence'],records):
                if loc(ref)!=loc(expected):fail('locator '+str(ref.get('evidence_id')))
            numbers=row['key_numbers']
            if len(numbers)!=len(nums) or {x['number_id'] for x in numbers}!={x['number_id'] for x in nums}:fail('number set')
            for x in numbers:
                if x not in nums or isinstance(x.get('value'),bool):fail('number data '+str(x.get('number_id')))
            visible,notes=pages[i-1]
            if not admin(s) and not space(visible):fail('no editable text')
            if not space(notes) or space(row['speaker_notes']) not in space(notes) or space(notes)==space(visible):fail('native notes differ or duplicate body')
            for x in nums:
                if x['display'] not in visible:fail('native display absent '+x['number_id'])
        except Exception as exc:fail(str(exc))
    try:
        actual=matrix['evidence_coverage'];expected=check.coverage()
        if set(actual)!=set(expected):errors.append('coverage IDs')
        for k,x in expected.items():
            y=actual[k]
            if loc(x)!=loc(y):errors.append(k+' reverse locator')
            for f in ('main_slides','qa_questions','backup_slides','editorial_dispositions'):
                if x[f]!=y.get(f):errors.append(k+' reverse '+f)
    except Exception as e:errors.append('coverage '+str(e))

def audit(a):
    protect_report(a.report,[a.case])
    out=a.output;ident,raw=case_data(a.case)
    if not out.is_dir():raise NotADirectoryError(out)
    if a.report.resolve()==a.case.resolve() or (a.report.resolve().is_relative_to(out.resolve()) and a.report.name in ("result.json","source_inventory.json","talk_plan.json","evidence_ledger.json","qa.json","render_report.json","evidence_matrix.json","evidence_map.json","presentation.pptx","presentation.pdf","change_log.jsonl","speaker_notes.md","qa.md","editorial_decisions.md","backup_slides.md","build_report.json","editorial_check.json")):
        raise ValueError("report would overwrite protected input")
    def item(name):return read(out/(name+'.json'))
    result,plan,book,inventory,qa,mapping,matrix,render=map(item,['result','talk_plan','evidence_ledger','source_inventory','qa','evidence_map','evidence_matrix','render_report'])
    n,t=a.expected_slides,a.expected_seconds
    errors=[];warn=[]
    for key,obj in [('result',result),('plan',plan)]:
        if type(obj.get('case_id'))!=type(ident) or obj['case_id']!=ident:errors.append(key+' case mismatch')
    schema(result,fields(raw.get('properties',raw['fields'] if set(raw)=={'fields'} else raw) if isinstance(raw,dict) else raw),errors)
    pages=artifacts(out,n,render,errors,warn)
    check=Review(plan,book,qa,True);errors.extend(check.problems);warn.extend(check.warnings)
    try:
        if plan['constraints']['slide_count']!=n or number(plan['constraints']['total_seconds'])!=t:errors.append('external N/T mismatch')
    except Exception:errors.append('external constraints missing')
    seen=set()
    if not isinstance(inventory.get('sources'),list):errors.append('inventory array')
    for entry in inventory.get('sources',[]):
        k=entry.get('source_id')
        if not text(k) or k in seen or not text(entry.get('path')) or not re.fullmatch('[0-9a-f]{64}',entry.get('sha256') or ''):errors.append('invalid source '+str(k))
        seen.add(k)
    for k,x in check.entries.items():
        if x.get('source_id') not in seen:errors.append('unknown source '+k)
    reconcile(check,mapping.get('slides',[]),matrix,pages,errors)
    if not check.problems and len(pages)==n and len(mapping.get('slides',[]))==n:
        from stage import verify_guidance
        try:verify_guidance(check,out,mapping['slides'],pages,errors)
        except Exception as exc:errors.append('presenter guidance: '+str(exc))
    if errors and text(result.get('status')).lower() in ('complete','completed','success','succeeded'):errors.append('false completion declaration')
    report=dict(case_id=ident,status='fail' if errors else 'pass',expected_slides=n,expected_seconds=t,errors=sorted(set(errors)),warnings=sorted(set(warn)),
        editorial_checks={k:'fail' if v else 'pass' for k,v in check.groups.items()},group_details=check.groups,narrative_audit=check.narrative,
        scope='Technical consistency only. Verify original evidence, visible projection and oral delivery separately.')
    write(a.report,report)
    print(report['status'],report['errors'])
    return int(bool(errors))
