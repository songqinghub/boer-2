"""Build a new talk from an authored plan. Never use to preserve original slides."""
from support import *
from model import Review,title,admin
import sys,zipfile,datetime,io

def choose(layouts,s,i):
    from pptx.enum.shapes import PP_PLACEHOLDER as Ph
    if not layouts:raise ValueError('empty layout collection')
    key=s.get('layout')
    if key:
        matches=[l for l in layouts if str(l.part.partname).lstrip('/')==key.lstrip('/')]
        if not matches:matches=[l for l in layouts if l.name==key]
        if len(matches)!=1:raise ValueError(f'layout {key}: choose exact part {[str(l.part.partname) for l in matches or layouts]}')
        return matches[0]
    if i==1:
        for l in layouts:
            if 'title' in l.name.lower() and 'content' not in l.name.lower():return l
    for l in layouts:
        if any(p.placeholder_format.type in (Ph.BODY,Ph.OBJECT) for p in l.placeholders):return l
    return layouts[min(6,len(layouts)-1)]

def paragraphs(frame,lines,pt):
    from pptx.util import Pt
    frame.clear();frame.word_wrap=True
    for i,line in enumerate(lines):
        p=frame.add_paragraph() if i else frame.paragraphs[0]
        p.text=line;p.space_after=Pt(6);p.font.size=Pt(pt)
        for r in p.runs:r.font.size=Pt(pt)

def cite(ref):
    return f"{ref['source_id']} {ref['locator']}"

def create(pr,s,layout,data):
    from pptx.enum.shapes import PP_PLACEHOLDER as Ph
    from pptx.util import Inches as I
    from PIL import Image
    source,lines,nums,image=data
    label=space(title(s));i=s['slide'];vis=image or {};pic=vis.get('path')
    slide=pr.slides.add_slide(layout)
    w,h=pr.slide_width,pr.slide_height
    a,b=w-I(1.30),h-I(2.05)
    x,y=I(.65),I(1.30)
    def frame(shape,bounds,words,pt):
        if shape is None:shape=slide.shapes.add_textbox(*bounds)
        elif bounds:shape.left,shape.top,shape.width,shape.height=bounds
        paragraphs(shape.text_frame,words,pt)
    top=slide.shapes.title
    frame(top,None if top is not None else (I(.55),I(.30),w-I(1.10),I(.65)),[label],28)
    holder=next((p for p in slide.placeholders if p.placeholder_format.type in (Ph.BODY,Ph.OBJECT,Ph.SUBTITLE)),None)
    frame(holder,(x,y,int(a*.5) if pic else a,b-I(.35)),lines,18)
    if pic:
        with Image.open(pic) as im:pw,ph=im.size
        uw,uh=int(.46*a),b-I(.25)
        if min(uw,uh,pw,ph)<=0:raise ValueError('image bounds')
        ratio=min(uw/pw,uh/ph);cw,ch=int(pw*ratio),int(ph*ratio)
        if min(cw,ch)<=0:raise ValueError('image dimension underflow')
        slide.shapes.add_picture(pic,x+int(.54*a)+(uw-cw)//2,y+(uh-ch)//2,cw,ch).name=f'Evidence {i:03d}'
    if source:
        line='Sources: '+' | '.join(e['evidence_id']+' '+cite(e) for e in source)
        frame(None,(x,h-I(.62),a,I(.35)),[line],12)
    uncertainty=text(s.get('uncertainty')) or ' '.join(e['uncertainty'] for e in source) or 'No additional limitation stated.'
    chunks=[str(s.get('speaker_notes',s.get('notes',''))).strip()]
    if not admin(s):chunks.append('Delivery claim: '+s['claim'])
    chunks.extend(['Audience purpose: '+s['audience_reason'],f"Timing: {s['planned_seconds']} s including transition"])
    cue=vis.get('pointer',vis.get('use',vis.get('locator')))
    if cue:chunks.append('Point at: '+cue)
    chunks+=['Caveat: '+uncertainty,'Transition: '+s['transition']]
    script='\n'.join(filter(None,chunks))
    paragraphs(slide.notes_slide.notes_text_frame,script.split('\n'),12)
    page={k:s.get(k) for k in ('slide','claim','story_role','evidence_strength','planned_seconds')}
    page.update(kind=s.get('kind','evidence'),action_title=label,key_numbers=nums,visual=image,speaker_notes=script,uncertainty=uncertainty,
        evidence=[dict(evidence_id=e['evidence_id'],source_id=e['source_id'],locator=e['locator'],supports=e['proposition']) for e in source])
    proof=dict(slide=i,title=label,layout=layout.name,layout_part=str(layout.part.partname).lstrip('/'),
          native_text_shapes=sum(bool(obj.has_text_frame and obj.text.strip()) for obj in slide.shapes),
          pictures=sum(obj.shape_type==13 for obj in slide.shapes),notes_characters=len(script),evidence_ids=s['evidence_ids'])
    return page,proof

def save(pr,path):
    buff=io.BytesIO();pr.save(buff)
    with zipfile.ZipFile(buff) as src,zipfile.ZipFile(path,'w') as dst:
        for name in sorted(src.namelist()):
            meta=zipfile.ZipInfo(name);meta.create_system=0;meta.external_attr=0o600<<16
            dst.writestr(meta,src.read(name),compress_type=zipfile.ZIP_DEFLATED)

def make(check,template,folder,report):
    import pptx
    from PIL import Image
    p=check.plan
    pr=pptx.Presentation(str(template)) if template else pptx.Presentation()
    layouts=[l for master in pr.slide_masters for l in master.slide_layouts]
    old=pr.slides._sldIdLst
    for ref in list(old):
        pr.part.drop_rel(ref.rId);old.remove(ref)
    props=pr.core_properties
    props.title=str(p.get('case_id','Academic briefing'));props.subject='Oral research briefing'
    props.comments='Editable slides and evidence links';props.revision=1
    props.last_modified_by='';props.created=props.modified=datetime.datetime(2000,1,1)
    mapped=[];objects=[]
    for i,s in enumerate(p['slides'],1):
        m,t=create(pr,s,choose(layouts,s,i),check.index[i]);mapped.append(m);objects.append(t)
    path=folder/'presentation.pptx';save(pr,path)
    report.update(template_mode='supplied' if template else 'default; not compliant when template required',template_sha256=digest(template) if template else None,
        python=sys.version.split()[0],pptx_version=pptx.__version__,pptx=path.name,pptx_sha256=digest(path),slide_count=len(mapped),
        total_seconds=p['constraints']['total_seconds'],scope='Rebuilt deck; export and human checks pending',slides=objects)
    write(folder/'evidence_map.json',dict(slides=mapped))
    write(folder/'evidence_matrix.json',dict(case_id=p.get('case_id'),slides=mapped,evidence_coverage=check.coverage(),scope='Authored evidence links'))
    def notes(name,rows):
        write(folder/(name+'.md'),'\n\n'.join('## '+str(row[0])+'\n\n'+'\n\n'.join(map(str,row[1:])) for row in rows)+'\n')
    notes('speaker_notes',[(f"{m['slide']} · {m['action_title']}",m['speaker_notes']) for m in mapped])
    notes('editorial_decisions',[(d['candidate'],d['decision'],d['rationale'],d['disposition'],', '.join(d.get('evidence_ids',[])) or 'No evidence ID') for d in p['decisions']])
    if check.qa:
        for key,file in [('questions','qa'),('backup_slides','backup_slides')]:
            parts=[]
            for row in check.qa[key]:
                line=[row['id']]
                if key=='questions':line.extend([row['question'],row['challenge_type'],row['answerability'],' '.join(row['answer_points']),row['backup_slide']])
                else:line.extend([row['claim'],row['speaker_notes']])
                parts.append(line+[' | '.join(map(cite,row['sources'])),row['uncertainty']])
            notes(file,parts)

def execute(a):
    report_path=a.report if a.mode=='editorial-check' else a.output_dir/'build_report.json'
    ins={k:getattr(a,k) for k in ('plan','ledger','qa')}
    protected={p.resolve() for p in [*ins.values(),getattr(a,'template',None)] if p}
    protect_report(report_path,protected)
    if report_path.resolve() in protected:raise ValueError('report conflicts with input')
    try:
        review=Review(read(a.plan),read(a.ledger),read(a.qa) if a.qa else None)
        report=review.report()
        if a.mode=='build':
            report.update(inputs={k:str(f) if f else None for k,f in ins.items()},input_sha256={k:digest(f) if f else None for k,f in ins.items()})
        if review.problems or a.mode=='editorial-check':
            write(report_path,report)
            return int(bool(review.problems))
        out=a.output_dir
        with staging(out) as stage:
            make(review,a.template,stage,report)
            write(stage/'build_report.json',report)
            log=Path('versions/change_log.jsonl');prev=(out/log).read_text('utf8') if (out/log).exists() else ''
            event=dict(version='build',change='New slide list and linked notes',reason='Apply authored plan',files=sorted(f.name for f in stage.iterdir()),affected_slides=list(review.index),status='built_export_pending')
            write(stage/log,prev+('\n' if prev and not prev.endswith('\n') else '')+encode(event,None))
            batch=[(f,out/f.relative_to(stage)) for f in sorted(stage.rglob('*')) if f.is_file()]
            if any(p.resolve() in protected for _,p in batch):raise ValueError('input in target set')
            commit(batch)
        return 0
    except Exception as e:
        write(report_path,dict(status='fail',errors=[str(e)]));raise

def main():
    cli=ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(required=True,dest='mode')
    for mode in ('editorial-check','build'):
        cmd=modes.add_parser(mode,description='Check before writing; no automatic editing')
        required(cmd,'plan','ledger','report' if mode=='editorial-check' else 'output-dir')
        cmd.add_argument('--qa',type=Path)
    cmd.add_argument('--template',type=Path,help='Rebuild using these masters; all original slides removed from copy')
    try:return execute(cli.parse_args())
    except Exception as e:print(str(e),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
