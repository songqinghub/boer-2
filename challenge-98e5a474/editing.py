from diagram import *
small=set('x y transform fill stroke stroke-width d style width height'.split())
large=small|set('stroke-dasharray marker-start marker-end points cx cy x1 y1 x2 y2'.split())

def modify(svg,plan,out,strict):
    from lxml import etree as X
    check(P(svg).resolve()!=P(out).resolve(),'same path')
    tree=X.parse(str(svg),X.XMLParser(remove_blank_text=False,no_network=True,resolve_entities=False))
    data=read(plan)
    def digest(e):return hashlib.sha256(X.tostring(e,method='c14n',with_comments=True)).hexdigest()
    if strict:
        ids=index(tree)
        before={k:digest(ids[k]) for k in data.get('protected',[])}
        log=[]
    for op in (data['edits'] if strict else data):
        k=op['id']
        if strict:
            e=ids[k];check(op['reason'].strip() and op['source'].strip(),'empty reason/source '+k)
        else:
            hits=tree.xpath('//*[@id=$k]',k=k);check(len(hits)==1,'ambiguous or missing '+k);e=hits[0]
        def set_field(key,old,new):
            if key=='text':
                check(not len(e) and e.text==old,'mixed or old text '+k);e.text=new
            else:
                check(key in (large if strict else small),'field '+key)
                check(e.get(key)==old,'old '+k+' '+key)
                if key.startswith('marker-') and new!='none':
                    m=re.fullmatch(r'url\(#([^()\s]+)\)',new)
                    check(m and m[1] in ids and local(ids[m[1]])=='marker','marker '+k)
                e.set(key,new)
        if strict and 'bar' in op:
            check(local(e)=='rect','not rect '+k)
            bar=op['bar'];(a,b),(c,d)=bar['ticks'];v=bar['value'];z=bar['baseline']
            check(all(math.isfinite(q) for q in (a,b,c,d,v,z)) and a!=c and b!=d,'ticks '+k)
            def f(t):return b+(t-a)*(d-b)/(c-a)
            y,h=min(f(v),f(z)),abs(f(v)-f(z))
            check(math.isfinite(y) and math.isfinite(h),'overflow '+k)
            for field,value in [('y',y),('height',h)]:set_field(field,op['old'][field],format(value,'.10g'))
        else:set_field(op['field'],op.get('old') if strict else op['old'],op['new'])
        if strict:log.append(dict(op,after=digest(e)))
    if strict:
        for k,val in before.items():check(digest(ids[k])==val,'protected '+k)
    tree.write(str(out),encoding='UTF-8',xml_declaration=True)
    if strict:save(P(out).with_suffix('.edit-log.json'),dict(source_sha256=sha(svg),edits=log,protected=before))

def patch(svg,plan,out):modify(svg,plan,out,True)
def simple(svg,plan,out):modify(svg,plan,out,False)

def links(svg,plan,out):
    ids=index(ET.parse(svg));data=read(plan);issues=[];elements=[]
    declared={n['id'] for n in data['objects']}
    for n in data['objects']:
        k=n['id']
        if k not in ids:issues.append('missing '+k);continue
        e=ids[k];label=ids.get(n.get('label_id',k+'-label'),e)
        observed=' '.join(t.strip() for t in label.itertext() if t.strip())
        if not n.get('source'):issues.append('source '+k)
        if n.get('label') and n['label'] not in observed:issues.append('label '+k)
        elements.append(dict(n,svg_tag=local(e),observed=observed))
    for e in data['edges']:
        k=e['id']
        if k not in ids or not e.get('source') or not {e['from'],e['to']}<=declared:
            issues.append('edge '+k);continue
        markers=[v.get(a) for v in ids[k].iter() for a in ('marker-start','marker-end','style') if 'url(' in v.get(a,'')]
        elements.append(dict(e,observed_markers=markers,check_visually='Check actual ends, condition and legend against source.'))
    save(out,dict(elements=elements,issues=issues))
    return int(bool(issues))
