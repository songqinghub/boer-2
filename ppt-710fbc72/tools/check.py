"""Check paired page structure and planned tokens against same-page evidence."""
import argparse,json,re,zipfile
from measure import notes
from shared import Path,ET,A,P,EMU,read,save,content,reason

def actual(file):
    try:
        from pptx import Presentation
        result=[]
        for s in Presentation(file).slides:
            frames=[x for x in s.shapes if x.has_text_frame]
            boxes=[[round(v/EMU,2) for v in (x.left,x.top,x.width,x.height)] for x in frames]
            result.append(dict(texts=[x.text.strip() for x in frames if x.text.strip()],boxes_in=boxes,
                notes=s.notes_slide.notes_text_frame.text.strip() if s.has_notes_slide else '',
                images=sum(x.shape_type==13 or hasattr(x,'image') for x in s.shapes)))
        return result,'python-pptx'
    except Exception as e:print('raw-xml:',reason(e))
    result=[]
    with zipfile.ZipFile(file) as z:
        def texts(root):return [x.text.strip() for x in root.iter(A+'t') if x.text and x.text.strip()]
        for n in sorted(int(m[1]) for k in z.namelist() for m in [re.fullmatch(r'ppt/slides/slide(\d+)\.xml',k)] if m):
            s=ET.fromstring(z.read(f'ppt/slides/slide{n}.xml'));path=f'ppt/notesSlides/notesSlide{n}.xml'
            note=' '.join(texts(ET.fromstring(z.read(path)))) if path in z.namelist() else ''
            result.append(dict(texts=texts(s),notes=note,images=len(list(s.iter(P+'pic'))),boxes_in=[]))
    return result,'raw-xml'

TOKEN=re.compile(r'\d+(?:\.\d+)?\s*%|\d+\.\d+|\d+(?:\.\d+)?\s*(?:x|×|倍|万|亿|GB|MB|ms|s|h|K|k)')
def tokens(p):
    parts=[p.get('title',''),*p.get('bullets',[])]
    for col in p.get('columns',[]):parts.extend(col)
    for row in p.get('table',{}).get('rows') or p.get('rows',[]):parts.extend(map(str,row))
    parts.append((p.get('figure') or {}).get('caption',''))
    return list(dict.fromkeys(''.join(m.split()) for m in TOKEN.findall(' '.join(map(content,parts)))))

def coverage(plan,rows):
    out=[]
    for p in plan:
        matches=[r for r in rows if r['slide_no']==p['no']]
        quote=''.join(''.join(str(r.get('quote') or '').split()) for r in matches)
        numbers=tokens(p);missing=[s for s in numbers if s not in quote]
        out.append(dict(slide_no=p['no'],role=p.get('role'),evidence_rows=len(matches),
            has_locator=bool(matches) and all((r.get('locator') or '').strip() for r in matches),
            notes_chars=len(p.get('notes') or ''),numeric_tokens=numbers,numeric_unbacked=missing,
            verdict='fail' if not matches else 'warn' if missing else 'pass'))
    return out

def check(file,plan,ev):
    seen,engine=actual(file)
    count=len(seen);fail=int(count!=len(plan));warn=0;slides=[]
    for i,(s,p) in enumerate(zip(seen,plan),1):
        t=s['texts'];body=' '.join(t);kind=p.get('layout','bullets')
        title=bool(body.strip()) if kind in ('title','section','closing') else bool(t)
        n=sum(map(len,t));nt=notes(s['notes'],body)
        fig=bool(p.get('figure'));img=dict(planned=fig,embedded_images=s['images'],ok=not fig or s['images']>0)
        geo=all(x>=-.05 and y>=-.05 and x+w<=13.4 and y+h<=7.6 for x,y,w,h in s['boxes_in'])
        tests=dict(has_text=bool(t),title=title,body_density=dict(chars=n,over_limit=n>700),notes=nt,figure=img,geometry_in_bounds=geo)
        if not t:fail+=1;tests['has_text_verdict']='fail'
        if not title and kind not in ('figure','blank'):fail+=1;tests['title_verdict']='fail'
        if n>700:tests['body_density']['verdict']='warn';warn+=1
        for obj in (nt,img):
            if not obj['ok']:obj['verdict']='fail';fail+=1
        fail+=not geo
        slides.append(dict(no=i,checks=tests))
    ids=sorted({e['slide_no'] for e in ev})
    full=bool(ids and ids[0]==1 and ids[-1]==count and len(ids)>=count)
    cov=coverage(plan,ev) if ev else []
    absent=[q['slide_no'] for q in cov if q['verdict']=='fail']
    bad={q['slide_no']:q['numeric_unbacked'] for q in cov if q['numeric_unbacked']}
    warnings=sum(q['verdict']=='warn' for q in cov)
    fail+=len(absent);warn+=warnings+int(not full)
    gate=dict(status='enforced',fail_slides=len(absent),warn_slides=warnings) if ev else dict(status='skipped_no_evidence',note='no usable evidence rows')
    summary=dict(fail=fail,warn=warn,verdict='fail' if fail else 'pass',numeric_unbacked=bad,coverage_fail_slides=absent)
    return dict(pptx=file,engine=engine,slide_count=dict(actual=count,planned=len(plan),match=count==len(plan)),slides=slides,fail=fail,warn=warn,
        evidence_map=dict(rows=len(ev),slides_covered=ids,covers_all=full),coverage_gate=gate,slide_coverage=cov,summary=summary)
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('pptx');cli.add_argument('deck')
    cli.add_argument('--evidence');cli.add_argument('--out')
    cli.add_argument('--source',action='append',default=[],help='original PDF or UTF-8 source; repeat for each file')
    a=cli.parse_args();ev=[]
    if a.evidence and Path(a.evidence).exists():
        for line in Path(a.evidence).read_text('utf-8-sig').splitlines():
            try:row=json.loads(line)
            except ValueError:continue
            if isinstance(row,dict) and 'slide_no' in row:ev.append(row)
    plan=read(a.deck)['slides']
    report=check(a.pptx,plan,ev)
    from reconcile import compare
    extra=report['reconciliation']=compare(a.pptx,plan,ev,a.source)
    report['summary']['review_pages']=sorted({it['slide'] for it in extra['review']})
    report['summary']['unverified_quotes']=extra['unverified']
    dest=a.out or Path(a.pptx).with_suffix('.verify_report.json');save(dest,report)
    print(report['summary'],dest,report['coverage_gate'])
    for row in report['slides']:
        if 'verdict' in str(row) or not row['checks']['geometry_in_bounds']:print(row)
    raise SystemExit(int(bool(report['fail'])))
