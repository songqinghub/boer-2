"""Compare independently stated requirements with rendered object identities."""
from _mechanism_spec import compile_spec
from _task_ledger import index
from _evidence_ledger import compatible
from _edit_audit import extract,edits
import json
from pathlib import Path

COVERAGE=True
EVIDENCE=True

def compare(q,e):
    if q.get('status')=='ambiguous':return 'ambiguous'
    if q['type']!='relation':
        if q['target']!=e['id']:return 'other'
        if q.get('text') and q['text']!=e.get('text'):return 'value'
    else:
        if not e.get('src') or not e.get('dst'):return 'ambiguous'
        if (q['src'],q['dst'])==(e['dst'],e['src']):return 'direction'
        if (q['src'],q['dst'])!=(e['src'],e['dst']):return 'other'
        if not e.get('predicate'):return 'ambiguous'
        if q['predicate']!=e['predicate']:return 'type'
    for k,v in q.get('scope',{}).items():
        if e.get('scope',{}).get(k)!=v:return k
    if q.get('directness') and e.get('directness')!=q['directness']:return 'directness'
    return 'matched'

def audit(plan,text,root,case,man=None,before=None,coverage=None,evidence=None):
    coverage=COVERAGE if coverage is None else coverage
    evidence=EVIDENCE if evidence is None else evidence
    spec=compile_spec(plan,root,case,coverage,evidence)
    report=dict(blockers=[],warnings=[],uncertainty=[],issues=[],requirements=[],legacy_unverified=[],coverage=None,
                objects=[],spec=spec,scope='edit' if before is not None else 'create')
    rel={r.get('svg_id',r['id']):r for r in spec['relations']}
    ev=index(spec['evidence_records'])
    nodes,edges=extract(text,man,spec.get("edit",{}).get("bindings"))
    def issue(sev,kind,i,detail=''):
        rec=rel.get(i,{})
        ref=next((ev[k].get('source',{}) for k in rec.get('evidence_ids',[]) if k in ev),{})
        msg=dict(severity=sev,issue_type=kind,element_id=i,panel_id=rec.get('panel_id'),source_file=ref.get('file'),
                 page_or_region=ref.get('page') or ref.get('region') or ref.get('row'),svg_bbox=rec.get('svg_bbox'),pdf_bbox=None,
                 suggested_action=detail or 'Check the named object against work order and primary evidence')
        report['issues'].append(msg)
        note=f'{kind} {i or ""} {detail}'
        if sev=='error':report['blockers'].append(dict(code='EDPC_'+kind,detail=note,penalty=8))
        if sev in ('warning','unresolved'):report['warnings'].append(dict(code='EDPC_'+kind,detail=note))
        if sev=='unresolved':report['uncertainty'].append(note)

    auth=spec.get('edit',{})
    focus=set(edges)
    active=set()
    if before is not None:
        if evidence:
            changes,focus,active=edits(before,text,edges,auth,issue)
            report['changed_ids']=sorted(changes)
            for i in changes & set(spec.get('prohibited_changes',[])):issue('error','prohibited_change',i)
        else:focus=set()
        report['legacy_unverified']=sorted(set(edges)-focus)
    elif auth:issue('error','missing_original',None)
    aliases={r.get('svg_id',r['id']):r['id'] for r in spec['entities']}
    for e in edges.values():
        for k in ('src','dst'):
            if isinstance(e[k],str):e[k]=aliases.get(e[k],e[k])
    info={x["id"]:x for x in (man or {}).get("entities",[])}
    actual={}
    for r in spec['entities']+spec['annotations']+spec['compartments']:
        uid=r.get('svg_id',r['id'])
        if uid in nodes:
            n=nodes[uid]
            scope={k[5:]:v for k,v in n.attrib.items() if k.startswith('data-')}
            scope.update({k:v for k,v in info.get(r['id'],{}).items() if k in ('species','compartment','state','condition')})
            actual[r['id']]=dict(id=r['id'],scope=scope,text=n.get('value') or ''.join(n.itertext()).strip())
            if evidence and (before is None or uid in report.get('changed_ids',[])) and r.get('evidence_ids'):
                for eid in r['evidence_ids']:
                    if spec['checks'].get(eid)!='verified' or ev[eid].get('target')!=r['id']:
                        issue('unresolved','object_evidence',uid)
    if coverage and not spec['task_requirements'] and before is None:
        issue('unresolved','empty_work_order',None)
    if evidence and before is None:
        for uid,r in rel.items():
            for k in ('src','dst'):
                obj=actual.get(r[k])
                if not obj:issue('error','missing_endpoint',uid,r[k])
    for i in spec['conflicts']:issue('unresolved','conflicting',None,i)
    required=matched=0
    used=set()
    allowed=set()
    related=set()
    counts=dict(missing=0,direction=0,type=0,condition=0,ambiguous=0,compartment=0)
    origin_cache={}
    tasks=sorted(spec['task_requirements'],key=lambda r:(r['priority']!='required',-len(r.get('scope',{}))))
    for q in tasks:
        if q.get('origin'):
            from _science import locate
            origin=q['origin']
            if isinstance(origin,str) and '#' in origin and locate(origin,Path(root).resolve(),origin_cache) in ('absent','outside_input','out_of_range','wrong_unit'):
                issue('unresolved','work_order_location',None,q['id'])
        needed=q['priority']=='required' and q['status']=='confirmed'
        required+=int(needed)
        candidates=edges if q['type']=='relation' else actual
        checks={i:compare(q,r) for i,r in candidates.items() if (q['type'],i) not in used or q['priority']=='forbidden'}
        choices=[i for i,x in checks.items() if x=='matched']
        i=None
        if q['status']!='confirmed':reason='ambiguous'
        elif q['id'] in spec['conflicts']:reason='conflicting'
        elif choices:
            i=choices[0]
            reason='forbidden' if q['priority']=='forbidden' else 'matched'
            if needed:used.add((q['type'],i))
            if q['type']=='relation':allowed.add(i)
        else:
            i=next((k for k,x in checks.items() if x not in ('other','ambiguous')),None)
            reason=checks[i] if i else 'missing'
        if i and q['type']=='relation' and reason not in ('matched','missing') and needed:related.add(i)
        state=reason if reason in ('matched','missing','ambiguous','conflicting') else 'mismatched'
        report['requirements'].append(dict(id=q['id'],state=state,reason=reason,element_id=i))
        if needed and state=='matched':
            matched+=1
            if evidence and q['type']!='relation':
                item=next((x for x in spec['entities']+spec['annotations']+spec['compartments'] if x['id']==q['target']),{})
                if not item.get('evidence_ids'):issue('unresolved','missing_object_evidence',i)
        if (needed and state!='matched') or reason in ('ambiguous','forbidden'):
            counts[reason]=counts.get(reason,0)+1
            issue('unresolved' if reason in ('ambiguous','conflicting') else 'error',reason,i,q['id'])
    counts['unmatched']=required-matched
    report.update(matched=matched,required=required,coverage=matched/required if required else None,
                  coverage_note='matched / confirmed required' if required else 'not applicable',counts=counts)
    for uid in sorted(focus):
        edge=edges[uid]
        r=rel.get(uid,{})
        extra=coverage and uid not in allowed and before is None
        if extra and uid not in related and not (r.get('background') and r.get('purpose')):
            issue('error' if edge.get('src') else 'unresolved','unauthorized_extra',uid)
        if not evidence:continue
        if before is not None and uid not in active and not r:
            report['legacy_unverified'].append(uid)
            issue('unresolved','legacy_unverified',uid)
            continue
        ids=r.get('evidence_ids',[])
        if uid in active:
            op=next(op for op in auth['operations'] if op['target_id']==uid)
            if set(op.get('evidence_ids',[]))!=set(ids):issue('error','edit_evidence_mismatch',uid)
        if not ids:issue('error' if uid in active or extra else 'unresolved','no_evidence',uid)
        if r and (compare(dict(r,type='relation'),edge)!='matched' or edge['scope']!=r.get('scope',{})):
            issue('error','plan_mismatch',uid)
        for k in ids:
            state=spec['checks'].get(k)
            if state!='verified':
                issue('error' if state in (None,'invalid_source','invalid_row','invalid_page','unsupported') else 'unresolved','evidence_'+str(state),uid)
            elif not compatible(ev[k],edge):issue('error','evidence_mismatch',uid,k)
        report['objects'].append(dict(edge,evidence_ids=ids))
    for uid in (rel.keys()-edges.keys() if evidence else []):
        if before is None or uid in active:issue('error','absent_element',uid)
    order=['direction','type','plan_mismatch','missing','no_evidence','unauthorized','compartment','value']
    report['issues'].sort(key=lambda x:order.index(x['issue_type']) if x['issue_type'] in order else 99)
    return report

def run(svg,txt,man,root,case,diff,edited):
    path=Path(svg).parent/'edpc.json'
    try:
        plan=json.loads(path.read_text(encoding='utf-8-sig'))
        if diff and edited and Path(diff).suffix.lower()=='.drawio':
            txt=Path(edited).read_text(encoding='utf-8-sig')
        result=audit(plan,txt,root,case,man,Path(diff).read_text(encoding='utf-8-sig') if diff else None)
    except Exception as exc:
        note=f'{type(exc).__name__}: {exc}'[:240]
        result=dict(blockers=[],warnings=[dict(code='EDPC_UNVERIFIED',detail=note)],uncertainty=[note],
                    issues=[dict(severity='unresolved',issue_type='invalid_or_absent_plan',suggested_action='Check work/edpc.json and original XML')],coverage=None)
    dest=path.with_name('edpc-audit.json')
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result
