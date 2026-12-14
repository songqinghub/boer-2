"""Bind source statements to individual saved shapes, not to a bag of page tokens."""
from opc import *
from evidence import visible,norm,nums,present
from probe_template import validate_rect

def manifests(plan,log,report,spec,out):
    slides=[];facts=[];errors=[];review=[]
    d=pack(out/'deck.pptx')
    for p,row,v in zip(plan['slides'],log['pages'],report['pages']):
        sid=p['id'];ev=v['science'];ids=[]
        def register(f,obj,source,status,kind):
            fid=f.get('fact_id',str(sid)+'-'+str(len(ids)+1))
            ids.append(fid)
            facts.append(dict(fact_id=fid,kind=kind,claim=f.get('claim',p.get('claim',p.get('title',v['id']))),
                subject=f.get('group'),metric=f.get('metric'),value=f.get('value'),unit=f.get('unit'),
                source_locator={k:source.get(k) for k in ('source','page','row','slide','source_sha256')},
                quote=source.get('quote'),target_slide_id=sid,target_object_id=obj,verification_status=status))
            if status!='verified':
                (errors if status=='failed' else review).append(f'page {v["number"]}: inspect {kind} {fid}')
        for e in p.get('evidence',[]):
            hit=next((q for q in ev['evidence'] if all(q.get(k)==e.get(k) for k in ('source','quote','slide','page','row'))),None)
            for f in e.get('facts',[]):
                matches=[]
                for a in v['shapes']:
                    if 'target_object_id' in f and str(f['target_object_id'])!=a['id']:continue
                    if any(visible(f,t) for t in a['text'].splitlines()):matches.append(a['id'])
                for table in ev['native_tables']:
                    if str(f.get('target_object_id',table['shape_id']))!=table['shape_id']:continue
                    for cells in table['cells'][1:]:
                        for col,val in zip(table['cells'][0][1:],cells[1:]):
                            if cells[0]==f.get('group') and present(f['metric'],col) and (not f['unit'] or f['unit'] in col+val) and str(f['value'])==val.removesuffix(f['unit']).strip():matches.append(table['shape_id'])
                ok=hit and f in ev['verified_facts']
                register(f,matches[0] if matches else f.get('target_object_id'),hit or e,
                         'failed' if not ok or not matches else 'verified' if len(matches)==1 else 'needs_review','number')
        if not ids or p.get('claim') and not any(f.get('claim')==p['claim'] and f.get('target_slide_id')==sid for f in facts):
            origin=next(iter(ev['evidence']),{})
            claim=p.get('claim') or p.get('title','')
            obj=next((a['id'] for a in v['shapes'] if claim and norm(claim) in norm(a['text'])),None)
            register({},obj,origin,'verified' if obj and norm(claim) in norm(origin.get('quote','')) else 'needs_review','claim')
        for a in v['shapes']:
            if a['box'] and not validate_rect(spec,a['box']) and (a['text'] or a['kind'] in ('pic','tbl','chart')):
                errors.append(f'page {v["number"]}: out of bounds {a["id"]} {a["box"]}')
        fig=p.get('figure') or {}
        for asset in ev['assets']:
            origin=next((q for q in ev['evidence'] if q['source']==fig.get('source') and q['location']==fig.get('page')),next(iter(ev['evidence']),{}))
            status='needs_review'
            if fig and row['action']=='new':
                def tags(s):return set(re.findall(r'(?:fig(?:ure)?\.?|图)\s*(\d+[a-z]?)',s,re.I))
                cap=tags(fig.get('caption',''));ref=tags(fig.get('source_locator',''));quote=tags(origin.get('quote',''))
                if cap and ((ref and cap!=ref) or (quote and not cap<=quote)):status='failed'
                if fig.get('sha256') and asset['sha256']!=fig['sha256']:status='failed'
                if asset['original_part']!=(fig.get('source') or fig.get('path')):status='failed'
                if fig.get('caption') and not any(norm(fig['caption']) in norm(a['text']) for a in v['shapes']):status='failed'
            register(dict(claim=fig.get('caption') or asset['kind']),asset['shape_id'],origin,status,asset['kind'])
        kinds={a['kind'] for a in v['shapes']}
        for required in p.get('editable_objects_required',[]):
            if str(required) not in kinds|{a['id'] for a in v['shapes']}:errors.append(f'page {v["number"]}: missing editable {required}')
        action=p.get('mapping') or dict(new='create',keep='retain',edit='adapt')[row['action']]
        if action in ('merge','split'):review.append(f'page {v["number"]}: check recomposed content against all original slides')
        slides.append(dict(slide_id=sid,role=p.get('role',p.get('layout','content')),source_slide_ids=p['source_slide_ids'],
            template_layout_id=spec['layouts'][row['layout']]['key'],action=action,
            editable_objects_required=p.get('editable_objects_required',[]),fact_ids=ids,expected_objects=row['expected'],
            notes_required=p.get('notes_required',True),actual_objects=v['shapes'],differences=v['object_changes']))
    if len(set(f['fact_id'] for f in facts))!=len(facts):errors.append('duplicate fact ID')
    changes={k:dict(reason=reason,before=spec['protected'][k],after=sha(d[k]) if k in d else None) for k,reason in spec['allowed_changes'].items()}
    dump(out/'slide_manifest.json',dict(slides=slides,removed=[dict(action='remove',source_slide_ids=[it['slide']],reason=it['reason']) for it in plan.get('drop',[])],template_examples=spec['sample_slides'],policy=plan.get('sample_policy'),part_exceptions=changes))
    dump(out/'fact_registry.json',facts)
    report['errors'].extend(errors);report['review'].extend(review)
    report['status']='fail' if report['errors'] else 'review' if report['review'] else 'pass'
    dump(out/'verify_report.json',report)
