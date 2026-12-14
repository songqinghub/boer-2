"""One serializable EMU specification. The verifier also inspects the saved file."""
from opc import *

def probe(path,policy):
    d=pack(path)
    spec=inspect(d)
    w,h=spec['size']
    if min(w,h)<=0:raise ValueError('invalid template size')
    spec.update(schema_version='tcbv/1',sha256=digest(path),units='EMU',
                inches=[w/914400,h/914400],aspect=w/h,warnings=[],allowed_changes=policy.get('allow_changes',{}))
    for key in policy.get('protect_parts',[]):
        spec['protected'][key]=sha(d[key])
    for key,why in spec['allowed_changes'].items():
        if not why or key not in spec['protected']:raise ValueError('invalid protection exception '+key)
    for path,lay in spec['layouts'].items():
        lay['layout_id']=lay['key']
        if not lay['slots']:spec['warnings'].append(path+' no placeholders')
        for ph in lay['slots']:
            if not ph['box']:spec['warnings'].append(path+' unresolved '+str(ph['idx']))
    return spec

def get_slide_bounds(s):return [0,0,*s['size']]
def get_layout(s,key):return next(v for p,v in s['layouts'].items() if key in (p,v['key']))
def get_placeholder(s,key,idx):return next((v for v in get_layout(s,key)['slots'] if v['idx']==idx),None)
def get_keepout_zones(s,key):
    w,h=s['size']
    return [z for z in get_layout(s,key)['fixed'] if 0<z['box'][2]*z['box'][3]<.65*w*h]
def validate_rect(s,b):
    if not b:return False
    x,y,w,h=b
    return min(x,y)>=0 and min(w,h)>0 and x+w<=s['size'][0] and y+h<=s['size'][1]

def normalize(plan,info,start):
    import copy
    plan=copy.deepcopy(plan)
    sample=plan.get('sample_policy')
    if info['sample_slides'] and sample not in ('omit','as_source'):
        raise ValueError('template has examples: choose sample_policy omit or as_source')
    if sample=='as_source' and (not start or digest(start)!=info['sha256']):
        raise ValueError('set same_deck_as_template and select template as start')
    seen=set(plan.get('recomposed',[]))
    for n,p in enumerate(plan['slides'],1):
        p.setdefault('id',str(p.get('slide_id',p.get('no',n))))
        if p.get('template_layout_id'):p.setdefault('layout_key',p['template_layout_id'])
        if p.get('notes_required') is False and not p.get('notes'):p.setdefault('notes','')
        a=p.get('action','new')
        ids=p.get('source_slide_ids') or ([p['source_slide']] if p.get('source_slide') else [])
        if a in ('merge','split'):
            if len(ids)<(2 if a=='merge' else 1) or not start:raise ValueError('missing page mapping')
            if p.get('editable_objects_required'):raise ValueError('use retain/adapt for preserved objects')
            p['action']='new'
            p['mapping']=a
            p.pop('source_slide',None)
            seen.update(ids)
        else:
            p['action']={'retain':'keep','adapt':'edit','create':'new'}.get(a,a)
            if ids:
                if len(ids)!=1:raise ValueError('use merge')
                p['source_slide']=ids[0]
        p['source_slide_ids']=ids
        for e in p.get('evidence',[]):
            for f in e.get('facts',[]):
                if 'subject' in f:f.setdefault('group',f['subject'])
    plan['recomposed']=sorted(seen)
    return plan
