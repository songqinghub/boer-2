"""Build in a content-addressed work folder. Review images before approval."""
import argparse,shutil,time,sys,os
from deck_ir import *
from inspect_template import inspect_with_pptx
from evidence_engine import verify
from build_deck import build
from validate_pptx import audit
from pdf_inspector import render,inspect

def run(plan,root,work,out,approval=None,interrupt=None):
    root,work,out=map(Path,(root,work,out))
    work.mkdir(parents=True,exist_ok=True)
    out.mkdir(parents=True,exist_ok=True)
    d=read(plan)
    case=read(root/'case.json')
    inputs={str(f.relative_to(root)):digest(f) for f in root.rglob('*') if f.is_file()}
    signature=digest([d,inputs,[digest(x) for x in sorted(Path(__file__).parent.glob('*.py'))]])
    cache=work/signature[:16]
    cache.mkdir(exist_ok=True)
    state=cache/'stages.json'
    history=read(state) if state.exists() else {}
    def stage(name,f,paths,restore=None):
        entry=history.get(name,{})
        if restore and entry.get('status')=='ok' and all(x.is_file() and digest(x)==entry['hash'].get(x.name) for x in paths):
            return restore()
        t=time.monotonic()
        row=history[name]=dict(input=signature,output=[str(x) for x in paths],error=None,status='running')
        write(state,history)
        try:
            if interrupt==name:raise InterruptedError(name)
            value=f()
            row.update(status='ok',hash={x.name:digest(x) for x in paths})
            return value
        except Exception as ex:
            row.update(status='failed',error=str(ex))
            raise
        finally:
            row['seconds']=time.monotonic()-t
            write(state,history)
    def publish(files):
        # A failed revision never replaces a successful published set.
        old=out/'result.json'
        if old.exists() and read(old).get('status')=='success':
            if d['status']!='success':return
            backup=work/'backups'/digest(old)[:16]
            backup.mkdir(parents=True,exist_ok=True)
            for orig in out.iterdir():
                if orig.is_file():shutil.copy2(orig,backup/orig.name)
        for f in files:
            if f.is_file():
                tmp=out/(f.name+'.tmp')
                shutil.copyfile(f,tmp)
                os.replace(tmp,out/f.name)
    result=cache/'result.json'
    files=[]
    try:
        stage('input_validated',lambda:need(d['case_id']==case['case_id'],'case_id'),[])
        tpl=inside(root,d.get('starter') or d['template'])
        report=cache/'template.json'
        stage('template_inspected',lambda:write(report,inspect_with_pptx(tpl)),[report],lambda:None)
        pages=stage('content_planned',lambda:prepare(d,case),[])
        r=d['result']
        ppt,pdf,md=[cache/r[k] for k in ('deck_file','render_file','notes_file')]
        verified=cache/'verified.json'
        def check():
            warnings=verify(d,root,cache/'assets')
            write(verified,dict(plan=d,warnings=warnings))
            return warnings
        def reuse():
            saved=read(verified)
            d.update(saved['plan'])
            return saved['warnings']
        warnings=stage('evidence_verified',check,[verified],reuse if all((cache/'assets'/str(a['asset_id']+'.png')).exists() for p in pages for a in p['assets'] if a['kind']=='crop') else None)
        pages=d['result']['slides']
        built=cache/'built.json'
        def make():
            build(d,root,cache/'assets',ppt,cache=cache,stop_after=1 if interrupt=='after_slide' else None)
            write(md,markdown(pages))
            write(built,d)
        stage('deck_built',make,[ppt,built,md],lambda:d.update(read(built)))
        files=[ppt,md]
        structural=stage('pptx_validated',lambda:audit(ppt,d,case,root,md),[])
        stage('pdf_rendered',lambda:render(ppt,pdf),[pdf],lambda:None)
        files.append(pdf)
        preview=cache/'preview'
        visual=stage('pdf_inspected',lambda:inspect(pdf,ppt,preview),[preview/'geometry.json',preview/'overview.png'])
        key=digest([signature,digest(ppt),digest(pdf),structural,visual,warnings])[:20]
        write(work/'review.json',dict(key=key,folder=str(cache),structure=structural,visual=visual,review=warnings))
        def finish():
            need(not any(a['severity']=='error' for a in visual['issues']),'critical visual errors')
            contract(d,case)
            if approval:
                review=read(approval)
                need(review['key']==key and review.get('science') and review.get('visual') and review.get('resolution'),'review required')
                d['change_record'].append(dict(step='human_or_agent_review',reason=review))
                d.update(status='success',status_reason='')
            else:d.update(status='partial',status_reason='Check source support and preview; see review.json')
            if d['status']=='success':
                need(not any(e['kind'] in ('unsupported','pending') for e in d['evidence']),'unresolved evidence')
            write(result,d)
            publish(files+[result])
        stage('deliverables_validated',finish,[result])
        return d
    except Exception as ex:
        d.update(status='partial' if files else 'failed',status_reason=type(ex).__name__+': '+str(ex))
        failure=cache/'failure'/'result.json'
        write(failure,d)
        publish(files+[failure])
        raise

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('plan',type=Path)
    for name,default in [('input','/input'),('work','/app/work'),('out','/app/output'),('approval',None)]:
        p.add_argument('--'+name,type=Path,default=default)
    a=p.parse_args()
    print(run(a.plan,a.input,a.work,a.out,a.approval)['status'])
