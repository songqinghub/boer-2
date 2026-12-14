"""Bounded deterministic reflow. Never invent or correct experimental data."""
from opc import *
import copy,shutil,time

def propose(folder,plan,spec,attempt):
    p=copy.deepcopy(plan);issues=[];changed=set()
    docs=[load(folder/k) for k in ('verify_report.json','pdf_audit.json')]
    slides=load(folder/'slide_manifest.json')['slides']
    facts=load(folder/'fact_registry.json')
    for doc in docs:
        for level in ('errors','review'):
            for msg in doc[level]:
                m=re.match(r'page (\d+): (.*)',msg)
                i=int(m[1])-1 if m else -1
                row=slides[i] if 0<=i<len(slides) else {}
                sid=row.get('slide_id');obj=None
                fact=next((f for f in facts if msg.endswith(' '+str(f['fact_id']))),None)
                if fact:obj=fact['target_object_id']
                if not obj:obj=next((a['id'] for a in row.get('actual_objects',[]) if a['name'] and a['name'] in msg),None)
                category='layout' if any(key in msg for key in ('out of bounds','insufficient space','table exceeds','reflow before','required slot','no body space')) else 'visual' if doc is docs[1] else 'source or structure'
                item=dict(issue_id=f'R{attempt}-{len(issues)+1}',slide_id=sid,object_id=obj,category=category,severity=level,actual=msg,
                          expected='fit original constraints and verified material',proposed_action='inspect evidence or preview',status='pending_review')
                issues.append(item)
                if attempt>=2 or category!='layout' or not row or i in changed:continue
                pg=p['slides'][i]
                if row['action']!='create' or pg.get('lock_layout'):continue
                opts=[]
                for path,lay in spec['layouts'].items():
                    if lay['key'] in [row['template_layout_id'],*pg.get('tried',[])]:continue
                    slots={s['idx'] for s in lay['slots'] if s['box']}
                    if not set(pg.get('require_slots',[]))<=slots:continue
                    bodies=[s['box'] for s in lay['slots'] if s['box'] and s['type'] in ('body','obj')]
                    if not bodies or not any(s['type'] in ('title','ctrTitle') for s in lay['slots']):continue
                    opts.append((sum(b[2]*b[3] for b in bodies),lay['key']))
                if opts:
                    pg.setdefault('tried',[]).append(row['template_layout_id'])
                    pg['layout_key']=max(opts)[1];changed.add(i)
                    item.update(proposed_action='rebind '+pg['layout_key'],status='scheduled')
    dump(folder/'repair_plan.json',issues)
    return p,issues,changed

def control(args,execute):
    out=Path(args.output).resolve();work=Path(args.work).resolve()
    begin=time.monotonic();deadline=begin+min(args.seconds,850)
    history=[];args.deadline=deadline
    for n in range(3):
        result=execute(args)
        if args.command!='build' or not (out/'pdf_audit.json').exists() or result['stage']!='delivered':break
        plan=load(out/'plan.json')
        new,issues,change=propose(out,plan,load(out/'template_spec.json'),n)
        if time.monotonic()+max(10,(time.monotonic()-begin)/(n+1)*1.5)>deadline:change=set()
        run=work/'versions'/result['run_id']
        run.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(out,run)
        history.append(dict(round=n,run=result['run_id'],version=str(run),issues=issues,seconds=result['elapsed_seconds'],errors=result['audit_errors'],review=result['pending_review']))
        if not change:
            for issue in issues:
                if issue['status']=='scheduled':issue['status']='budget_exhausted'
            dump(out/'repair_plan.json',issues)
            break
        args.plan=run/'next.json'
        dump(args.plan,new)
    if args.command=='build':
        if history and (result['stage']!='delivered' or len(history)>1):
            best=min(history,key=lambda a:(len(a['errors']),len(a['review']),a['round']))
            if best['run']!=result['run_id']:
                backup=work/'rejected'/result['run_id'];backup.parent.mkdir(parents=True,exist_ok=True)
                shutil.move(str(out),str(backup));shutil.copytree(best['version'],out);result=load(out/'result.json')
        for a,b in zip(history,history[1:]):
            a['remaining']=b['errors']+b['review']
            for it in a['issues']:
                if it['status']=='scheduled':it['status']='unresolved' if it['actual'] in a['remaining'] else 'rechecked'
        if history:
            chosen=next(h for h in history if h['run']==result['run_id'])
            dump(out/'repair_plan.json',chosen['issues'])
        result['repair_rounds']=n
        result['total_seconds']=round(time.monotonic()-begin,3)
        dump(out/'repair_log.json',dict(selected=result['run_id'],versions=history))
        dump(out/'result.json',result)
    return result
