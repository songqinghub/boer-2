"""Normalize explicit agent decisions, never infer the work order from SVG."""
import hashlib
import json

FIELDS = ('src','dst','predicate')
SCOPES = ('species','cell_type','condition','compartment','state','directness')

def stable(row):
    return 'req_'+hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]

def index(rows):
    result = {}
    for r in rows:
        k = r['id']
        if not isinstance(k,str) or not k.strip() or k in result:
            raise ValueError('empty or duplicate ID '+str(k))
        result[k] = r
    return result

def normalize(rows):
    out = []
    for raw in rows:
        r = dict(raw)
        r.setdefault('id',stable(raw))
        r.setdefault('priority','required' if raw.get('required') is True else 'optional')
        if r['priority'] not in ('required','optional','forbidden'):
            raise ValueError('priority')
        if r['type'] not in ('relation','entity','annotation','compartment','value'):
            raise ValueError('requirement type')
        keys = FIELDS if r['type']=='relation' else ('target',)
        if not all(r.get(k) for k in keys) or not r.get('origin') or r.get('status')!='confirmed':
            r['status']='ambiguous'
        if not isinstance(r.get('scope',{}),dict):
            raise ValueError('scope')
        out.append(r)
    index(out)
    conflicts=set()
    for i,a in enumerate(out):
        for b in out[:i]:
            if a['status']!=b['status'] or a['status']!='confirmed': continue
            if any(a.get(k)!=b.get(k) for k in ('type','src','dst','target','scope')): continue
            opposed={a.get('predicate'),b.get('predicate')}=={'activation','inhibition'}
            priorities={a['priority'],b['priority']}
            if (priorities=={'required','forbidden'} and a.get('predicate')==b.get('predicate')) or (opposed and priorities=={'required'}):
                conflicts.update([a['id'],b['id']])
    return out,sorted(conflicts)
