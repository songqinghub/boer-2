"""Compare XML at object granularity, including anonymous descendants and order."""
import xml.etree.ElementTree as ET
import re

def snapshot(text):
    tree=ET.fromstring(text)
    ids={}
    def visit(e,top=False):
        uid=e.get('id')
        fields=(e.tag,tuple(sorted(e.attrib.items())),(e.text or '').strip(),
                tuple((visit(c),(c.tail or '').strip()) for c in e))
        if not uid and not top:return fields
        key=uid or '@document'
        if key in ids:raise ValueError('duplicate XML id '+key)
        ids[key]=fields
        return ('ref',key)
    visit(tree,True)
    return ids

def extract(text,man=None,bindings=None):
    tree=ET.fromstring(text)
    if any((o.text or '').strip() and not len(o) for o in tree.iter() if o.tag.split('}')[-1]=='diagram'):
        raise ValueError('compressed draw.io requires review')
    nodes={e.get('id'):e for e in tree.iter() if e.get('id')}
    if len(nodes)!=sum(bool(e.get('id')) for e in tree.iter()):raise ValueError('duplicate XML id')
    meta={e.get('svg_id',e['id']):e for e in (man or {}).get('edges',[])}
    edges={}
    seen=set()
    for e in tree.iter():
        uid=e.get('id')
        if not uid:continue
        binding=(bindings or {}).get(uid,{})
        cell=e.get('edge')=='1'
        if uid in seen:continue
        if not (cell or binding or 'data-polarity' in e.attrib or uid in meta or e.get('data-src')):continue
        m=meta.get(uid,{})
        path=e.find('{*}path')
        if path is None:path=e
        props=dict(re.findall(r'([\w-]+)\s*[:=]\s*([^;]+)',path.get('style','')))
        a=e.get('source' if cell else 'data-src',m.get('src'))
        b=e.get('target' if cell else 'data-dst',m.get('dst'))
        if not cell:
            a=a or binding.get('src')
            b=b or binding.get('dst')
        pred=e.get('data-polarity',m.get('polarity'))
        rev=False
        if cell:
            end=props.get('endArrow')
            start=props.get('startArrow')
            rev=start not in (None,'none') and end=='none'
            pred={'classic':'activation','block':'activation','oval':'binding','none':'association','ERone':'inhibition','tee':'inhibition'}.get(start if rev else end,binding.get('markers',{}).get(start if rev else end))
        else:
            end=props.get('marker-end',path.get('marker-end'))
            start=props.get('marker-start',path.get('marker-start'))
            rev=start not in (None,'none') and end in (None,'none')
            mark=start if rev else end
            if mark and mark!='none':
                hit=re.search(r'#(?:mk-)?(activation|inhibition|binding|conversion|translocation|catalysis|cleavage|recruitment|reversible)(?:-|\))',mark)
                if hit and pred not in ('binding','reversible'):pred=hit[1]
                elif not hit and not m:pred=binding.get('markers',{}).get(mark)
            elif pred in ('activation','inhibition'):pred=None
            if m.get('noncausal') and pred=='unspecified':pred=m.get('declared_relation','association')
            if path is not e and path.get('id'):seen.add(path.get('id'))
        if rev:a,b=b,a
        scope=dict(binding.get('scope') or m.get('scope') or {})
        for k in ('condition','species','compartment','cell_type','state'):
            v=e.get('data-'+k,m.get(k))
            if v is not None:scope[k]=v
        edges[uid]=dict(id=uid,src=a,dst=b,predicate=pred,scope=scope,
                        directness=e.get('data-directness',m.get('directness',binding.get('directness'))),support=m.get('support'))
    for uid,e in nodes.items():
        if uid in seen or uid in edges:continue
        if e.get('marker-end') or e.get('marker-start'):
            edges[uid]=dict(id=uid,src=None,dst=None,predicate=None,scope={})
    for e in tree.iter():
        if e.get('id') or not (e.get('marker-end') or e.get('marker-start')):continue
        if any(e in list(g.iter()) for g in nodes.values() if g.get('id') in ('auto-legend','layer-legend','layer-annotations')):continue
        if any(e is g.find('{*}path') for g in nodes.values() if g.get('id') in edges):continue
        raise ValueError('unmapped marker path without id')
    return nodes,edges

def edits(before,after,edges,auth,issue):
    from _svg_edit import object_snapshot
    old,new=object_snapshot(before),object_snapshot(after)
    original,prior=extract(before,bindings=auth.get('bindings'))
    edited={o.get('id'):o for o in ET.fromstring(after).iter() if o.get('id')}
    changed={i for i in old.keys()|new.keys() if old.get(i)!=new.get(i)}
    # A Canvas edge owns its child path. Attribute marker edits belong to its ID.
    for group in original.values():
        if group.get('id') not in prior:continue
        for child in group.findall('{*}path'):
            k=child.get('id')
            if k and k in changed and k in new:
                changed.remove(k)
                changed.add(group.get('id'))
    ops=auth.get('operations',[])
    allowed=set(auth.get('allowed_changes',[]))
    targets={op['target_id'] for op in ops}
    if not ops:issue('unresolved','no_authorization',None)
    for i in sorted(changed-allowed):issue('error','unauthorized',i)
    for i in prior.keys()-edges.keys():issue('error','deleted_relation',i)
    for i in sorted(changed & allowed - targets):issue('error','undeclared_change',i)
    active=set()
    if len(targets)!=len(ops):issue('error','duplicate_operation',None)
    for op in ops:
        i=op['target_id']
        if i not in allowed or i not in changed or i not in new:
            issue('error','target_not_modified',i)
            continue
        if op['operation']=='text':
            if i in edges or i in prior or not op.get('nonsemantic') or i not in original:
                issue('error','semantic_text',i)
                continue
            def strip(v):
                if len(v)==2:return v
                tag,attrs,txt,children=v
                return tag,tuple((k,t) for k,t in attrs if k!='value'),tuple(strip(c) for c,_ in children)
            if strip(old[i])!=strip(new[i]):issue('error','text_scope',i)
            obj=edited.get(i)
            if obj is None or (obj.get('value') or ''.join(obj.itertext()))!=op.get('new_text'):
                issue('error','wrong_text',i)
            continue
        if op['operation']!='change_relation' or i not in edges or i not in prior:
            issue('unresolved','unsupported_operation',i)
            continue
        if any(not edges[i].get(k) for k in ('src','dst','predicate')):
            issue('unresolved','unmapped_relation',i)
        def geometry(obj):
            return [(c.get('d'),c.get('points'),c.get('transform'),c.get('x1'),c.get('y1'),c.get('x2'),c.get('y2')) for c in obj.iter()]
        if geometry(original[i])!=geometry(edited[i]) and all(edges[i][k]==prior[i][k] for k in ('src','dst')):
            issue('unresolved','review_route_direction',i)
        if not op.get('evidence_ids'):issue('error','missing_edit_evidence',i)
        if not op.get('old_relation') or prior[i]['predicate']!=op.get('old_relation') or edges[i]['predicate']!=op.get('new_relation'):
            issue('error','edit_relation_mismatch',i)
        for k in ('src','dst'):
            if edges[i][k]!=op.get('new_'+k,prior[i][k]):issue('error','edit_direction',i)
        active.add(i)
    around={v for i in active for v in (edges[i]['src'],edges[i]['dst']) if isinstance(v,str)}
    adjacent={i for i,r in edges.items() if any(isinstance(r[k],str) and r[k] in around for k in ('src','dst'))}
    return changed,active|adjacent|(changed & edges.keys()),active
