from base import *
def sync(a,s):
    cats=[];vals={};errors=[]
    if not a.source_data or not a.category_col:return None,errors
    try:
        if Path(a.source_data).suffix.lower() not in ('.csv','.tsv','.json'):raise ValueError('CSV, TSV or JSON only')
        cols,rows,_=table(a.source_data)
        for row in rows:
            key=row.get(a.category_col)
            name=str(key).strip() if key!=None else ''
            if not name:continue
            if name not in cats:cats.append(name)
            val=number(row.get(a.value_col))
            if a.value_col and val!=None:vals[name]=val
        if not cats:errors.append('No readable categories in '+a.category_col)
    except Exception as exc:errors.append(str(exc))
    items=[item for g in s.get('embedded_bars',[]) for item in g.get('items',[])]
    keys=[str(e.get('data_category') or e.get('label') or '').strip() for e in s.get('legend',[]) if e.get('kind') in ('node','series','category','bar')]
    shown=list(dict.fromkeys(k for k in keys if k)) if keys else list(dict.fromkeys(str(b['label']).strip() for b in items if str(b.get('label') or '').strip()))
    missing=[k for k in cats if k not in shown];extra=[k for k in shown if k not in cats]
    mismatch=[]
    for b in items:
        k=str(b.get('label','')).strip();v=b.get('value')
        if k in vals and numeric(v):
            from decimal import Decimal as D
            z=D(str(vals[k]))
            if abs(D(str(v))-z)>max(D('.001'),D('.01')*abs(z)):mismatch.append(dict(label=k,source=vals[k],figure=v))
    for key,t in [('missing',missing),('extra',extra),('values',mismatch)]:
        if t:errors.append(key+': '+string(t))
    return dict(source_categories=cats,figure_categories=shown,missing_in_figure=missing,extra_in_figure=extra,value_col_checked=a.value_col if vals else None,value_mismatches=mismatch),errors

def validate(a):
    s=load(a.spec);p,n,e,b=parts(s)
    err=[];warn=[]
    if not isinstance(s.get('nodes',[]),list) or not isinstance(n,list):
        err.append('nodes must be a list');n=[]
    if not n and not b:err.append('Need nodes or embedded bars')
    ids=[]
    for kind,items in [('panel',p),('node',n),('edge',e)]:
        seen=set()
        for i,o in enumerate(items,1):
            key=eid(o,i) if kind=='edge' else o.get('id')
            if not str(key or '').strip() or key in seen:err.append(f'{kind} missing or duplicate id {key}')
            seen.add(key)
        ids.append(seen)
    pid,nid,_=ids
    known=pid|nid
    mode=s.get('layout',{}).get('mode','four_stage')
    roles=[g.get('role','') for g in p]
    uncertain={u.get('element_id') for u in s.get('uncertainties',[])}
    if not s.get('title'):warn.append('Missing title')
    if mode=='four_stage':
        for k in ('problem','method','results','conclusion'):
            if k not in roles and not(k=='method' and 'mechanism' in roles):warn.append('Missing role '+k)
    def sourced(o):
        t=o.get('source_ref')
        if isinstance(t,dict):return any(t.values())
        return bool(t.strip()) if isinstance(t,str) else isinstance(t,list) and bool(t)
    def source(o,k):
        if not sourced(o) and k not in uncertain:warn.append(f'{k}: missing source')
    for obj in n:
        k=obj.get('id');label=str(obj.get('label') or '').strip()
        if not label:err.append(f'{k}: empty label')
        if len(label)>48:warn.append(f'{k}: long label')
        if p and owner(obj) and owner(obj) not in pid:err.append(f'{k}: unknown panel {owner(obj)}')
        source(obj,k)
    for i,obj in enumerate(e,1):
        k=eid(obj,i)
        for f in ('source','target'):
            if obj.get(f) not in known:err.append(f'{k}: missing {f} {obj.get(f)}')
        if relation(obj) not in CFG['edges']:warn.append(f'{k}: unknown relation')
        if relation(obj)=='unconfirmed' and k not in uncertain:warn.append(f'{k}: unresolved relation not recorded')
        source(obj,k)
    for i,g in enumerate(b,1):
        k=g.get('id',f'b{i}')
        if not g.get('items'):err.append(f'{k}: empty bars')
        if not g.get('panel') or g['panel'] not in pid:err.append(f'{k}: unknown bar panel')
        for x in g.get('items',[]):
            if not numeric(x.get('value')):err.append(f'{k}: nonnumeric bar {x.get("label")}')
        source(g,k)
    if (b or e) and not s.get('legend'):warn.append('Missing legend')
    den=round(len(e)/max(1,len(n)),2);dense=den>2.2 or len(n)>22
    if dense:warn.append('Crowded layout')
    coverage=lambda items:round(sum(map(sourced,items))/max(1,len(items)),4)
    metrics=dict(layout=mode,roles=roles,panel_count=len(p),node_count=len(n),edge_count=len(e),bar_group_count=len(b),edge_density=den,overcrowded=dense,node_source_coverage=coverage(n),edge_source_coverage=coverage(e),scale_bar=bool(s.get('scale_bar',{}).get('label')))
    match,errors=sync(a,s);err.extend(errors)
    encoding=None
    from encoding import inspect
    encoding=inspect(s);err.extend(encoding['hard_errors']);warn.extend(encoding['issues'])
    out=dict(status='FAIL' if err else 'PASS_WITH_WARNINGS' if warn else 'PASS',errors=err,warnings=warn,metrics=metrics,data_legend_sync=match,encoding=encoding)
    save(a.out,out)
    return out,1 if err else 2 if warn and a.strict else 0

