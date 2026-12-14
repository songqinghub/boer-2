"""Build a serializable evidence graph from a pre-drawing plan."""
from _task_ledger import normalize,index
from _evidence_ledger import check

def compile_spec(plan,root,case,coverage=True,evidence=True):
    if not case or plan['case_id']!=case: raise ValueError('case_id mismatch')
    s=dict(plan)
    if not isinstance(case,str):raise ValueError('case_id must be a string')
    if not isinstance(s.get('edit',{}),dict):raise ValueError('edit schema')
    for key in ('entities','relations','compartments','annotations','requirements','evidence'):
        s.setdefault(key,[])
        if not isinstance(s[key],list):raise ValueError(key)
    for row in s['relations']:
        if not isinstance(row.get('evidence_ids',[]),list) or not isinstance(row.get('scope',{}),dict):
            raise ValueError('relation schema')
    for key in ('entities','relations'):
        mapped=[r.get('svg_id',r['id']) for r in s[key]]
        if len(set(mapped))!=len(mapped):raise ValueError('duplicate element mapping')
    objects=index(sum((s[k] for k in ('entities','relations','compartments','annotations')),[]))
    entities=index(s['entities'])
    req,conflicts=normalize(s['requirements'] if coverage else [])
    ev=index(s['evidence']) if evidence else {}
    cache={}
    checks={k:check(v,root,cache) for k,v in ev.items()}
    pending=[]
    for r in s['relations']:
        if not r.get('predicate') or any(r.get(k) not in entities for k in ('src','dst')):
            raise ValueError('invalid relation '+r['id'])
        if evidence and (not r.get('evidence_ids') or any(checks.get(i)!='verified' for i in r['evidence_ids'])):
            pending.append(r['id'])
    for k,x in ev.items():
        if checks[k]=='conflicting':conflicts.append(k)
    for r in req:
        if r['type']=='relation' and r['status']=='confirmed' and any(r[k] not in entities for k in ('src','dst')):
            raise ValueError('dangling required entity')
    links={}
    for r in req:
        ids=[o['id'] for o in objects.values() if (r['type']=='relation' and all(o.get(k)==r.get(k) for k in ('src','dst','predicate')) and o.get('scope',{})==r.get('scope',{})) or o['id']==r.get('target')]
        links[r['id']]={'objects':ids,'evidence':sorted({v for i in ids for v in objects[i].get('evidence_ids',[])})}
    s.update(task_requirements=req,evidence_records=list(ev.values()),requirement_evidence_links=links,
             unresolved_items=pending+[q['id'] for q in req if q['status']!='confirmed'],conflicts=conflicts,checks=checks)
    return s
