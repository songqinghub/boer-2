from base import *
from art import line,marker,label,rect
from plan import vector
def spans(n):return [x for x in n if tag(x)=='tspan']
def content(n):return '\n'.join(text(x) for x in spans(n)) if spans(n) else n.text or ''
def rewrite(n,s):
    a=spans(n)
    if not a:n.text=s
    elif len(a)==1 and '\n' not in s:a[0].text=s
    else:
        x=a[0].get('x',n.get('x','0'));n.text=None
        for child in a:n.remove(child)
        for i,t in enumerate(s.split('\n')):el(n,'tspan',x=x,dy=14 if i else 0).text=t
def change(n,d,css=True):
    inline=css and 'style' in n.attrib
    attrs={k.strip():v.strip() for k,v in (x.split(':',1) for x in n.get('style').split(';') if ':' in x)} if inline else n.attrib
    old={k:attrs.get(k) for k in d}
    for k,v in d.items():
        if v is None:attrs.pop(k,None)
        else:attrs[k]=str(v)
    if inline:n.set('style',';'.join(k+':'+v for k,v in attrs.items()))
    return old
def first(n,*tags):return next((x for x in n.iter() if tag(x) in tags),None) if n is not None else None
class Miss(Exception):pass
def need(n):
    if n is None:raise Miss('target missing')
    return n
def dump(n):return xml(n).decode()
def negative(rel):return rel in ('inhibits','suppresses','feedback_negative')
def ink(rel):return '#D55E00' if negative(rel) else '#0072B2'
def edit(a):
    doc=tree(a.input_svg);root=doc.getroot()
    ops=load(a.ops);log=[];changed=set()
    def ids():return {n.get('id'):n for n in root.iter() if n.get('id')}
    before=set(ids())
    def touch(n):
        while n is not None and not n.get('id'):n=n.getparent()
        if n is not None:changed.add(n.get('id'))
    for i,o in enumerate(ops if isinstance(ops,list) else ops['operations']):
        op=o.get('op') or o.get('action');k=o.get('target_id','');n=ids().get(k)
        r=dict(index=i,op=op,status='applied',reason=o.get('reason',''),target_id=k)
        log.append(r)
        try:
            if op in ('update_text','update_scale_bar'):
                t=first(n,'text')
                if op=='update_scale_bar':t=need(first(ids().get('scale-bar-label'),'text'));s=o['new_label']
                else:
                    if t is None:t=need(first(ids().get(k+'-label'),'text'))
                    s=o['new_text']
                r.update(before=content(t),after=s);rewrite(t,s);touch(t)
            elif op=='replace_text':
                edits=[]
                for t in list(root.iter()):
                    if tag(t)!='text':continue
                    s=content(t);v=re.sub(o['find'],o['replace'],s) if o.get('regex') else s.replace(o['find'],o['replace'])
                    if v!=s:
                        edits.append(dict(id=t.get('id'),before=s,after=v));rewrite(t,v);touch(t)
                r.update(count=len(edits),changes=edits)
            elif op in ('update_style','update_attr','update_viewbox'):
                if op=='update_viewbox':
                    n=root;d={x:o[x] for x in ('viewBox','width','height') if x in o}
                else:d=o['style' if op=='update_style' else 'attrs']
                touch(need(n));r.update(before=change(n,d,op=='update_style'),after=d)
            elif op in ('add_node','add_edge','add_annotation'):
                lid=o.get('layer_id','layer-'+op[4:]+'s');layer=ids().get(lid)
                key=o.get('id',op[4:]+'-'+str(i))
                if key in ids() or key==lid:raise Miss('duplicate ID')
                if layer is None:layer=el(root,'g',id=lid)
                g=el(layer,'g',id=key,data_source_ref=string(o['source_ref']) if o.get('source_ref') else None)
                if op=='add_node':
                    x,y,w,h=[o.get(f,v) for f,v in zip(('x','y','width','height'),(60,60,148,48))]
                    rect(g,x,y,w,h,o.get('fill','#EFF6FF'),8,stroke=o.get('stroke','#0072B2'))
                    label(g,o.get('label',key),x+w/2,y+h/2+4,o.get('font_size',11.4))
                elif op=='add_annotation':label(g,o['text'],o.get('x',34),o.get('y',24),o.get('font_size',9.5),o.get('color','#334155'),align='start')
                else:
                    x,y,u,v=[o.get(f,z) for f,z in zip(('x1','y1','x2','y2'),(50,50,180,50))]
                    rel=relation(o);attr(g,data_relation_type=rel);c=o.get('stroke',ink(rel))
                    line(g,x,y,u,v,c,o.get('stroke_width',2));marker(g,'tee' if negative(rel) else 'arrow',u,v,*vector((x,y),(u,v)),c,key+'-marker-end')
                r.update(after=dump(g),target_id=key)
            elif op=='flip_edge_polarity':
                p=need(first(n,'path','line'));rel=o.get('new_relation_type') or o.get('new_flow_type') or 'inhibits'
                c=o.get('stroke',ink(rel));r.update(before=dump(n),geometry_changed=False)
                attr(n,data_relation_type=rel);change(p,{'stroke':c});touch(p);touch(n)
                for m in list(n):
                    if not m.get('id','').endswith('-marker-end'):continue
                    touch(m)
                    if tag(m)=='polygon' and negative(rel):
                        coords=list(map(float,re.findall(r'[-+]?(?:\d*\.)?\d+(?:[eE][+-]?\d+)?',m.get('points',''))))
                        if len(coords)==6:
                            x,y,u,v,w,h=coords
                            t=marker(n,'tee',x,y,*vector(((u+w)/2,(v+h)/2),(x,y)),c,m.get('id'))
                            if m.get('transform'):t.set('transform',m.get('transform'))
                            t.tail=m.tail;n.replace(m,t);r['geometry_changed']=True;continue
                    change(m,{'fill' if tag(m)=='polygon' else 'stroke':c})
                r['after']=dump(n)
            elif op=='sync_legend':
                layer=need(ids().get(o.get('layer_id','layer-legend')));r.update(before=[],after=[])
                for it in o['items']:
                    item=next((v for v in layer.iter() if it.get('target_id') and v.get('id')==it['target_id']),None)
                    if item is None:item=next((v.getparent() for v in layer.iter() if tag(v)=='text' and content(v)==it.get('match_label')),None)
                    if item is None:continue
                    r['before'].append(dump(item));t=first(item,'text');m=first(item,'rect','line','circle')
                    if t is not None and 'new_label' in it:rewrite(t,it['new_label']);touch(t)
                    if m is not None:change(m,{x:it[x] for x in ('fill','stroke') if x in it});touch(m)
                    r['after'].append(dump(item))
            elif op=='translate_element':
                old=need(n).get('transform','');new=(old+' translate('+str(o.get('dx',0))+' '+str(o.get('dy',0))+')').strip()
                n.set('transform',new);r.update(before=old,after=new);touch(n)
            elif op=='remove_element':
                r.update(before=dump(need(n))[:400],after=None);need(n.getparent()).remove(n)
            else:raise Miss('unsupported operation')
        except Miss as e:r.update(status='failed',error=str(e))
    end=set(ids());same=end&before;modified=same&changed
    failed=sum(r['status']=='failed' for r in log)
    summary=dict(total_operations=len(log),applied=len(log)-failed,failed=failed,preserved_id_count=len(same-modified),modified_id_count=len(modified),added_id_count=len(end-before),removed_id_count=len(before-end))
    data=dict(schema_version=V,input=a.input_svg,output=a.out_svg,source_preserving=True,operations=log,summary=summary,modified_ids=sorted(modified),added_ids=sorted(end-before),removed_ids=sorted(before-end))
    save(a.out_svg,xml(doc));save(a.out_changelog,data)
    return data,int(bool(failed))
