from base import *
from plan import layout,port,vector,route_label,width,wrap
INK='#16263B'
SLATE='#475569'
PALETTE='#0072B2 #009E73 #D55E00 #E69F00 #6D28D9 #56B4E9 #334155'.split()
def rect(p,x,y,w,h,fill,rx=0,**kw):
    return el(p,'rect',x=x,y=y,width=w,height=h,rx=rx,fill=fill,**kw)
def line(p,x,y,u,v,color=SLATE,sw=1,**kw):
    return el(p,'line',x1=x,y1=y,x2=u,y2=v,stroke=color,stroke_width=sw,**kw)
def points(xy):return ' '.join(fmt(x)+','+fmt(y) for x,y in xy)
def label(p,t,x,y,f,color=INK,bold=False,align='middle',leading=None,**kw):
    o=el(p,'text',x=x,y=y,font_size=f,text_anchor=align,font_weight='bold' if bold else None,fill=color,**kw)
    if isinstance(t,list):
        for i,s in enumerate(t):el(o,'tspan',x=x,dy=0 if not i else leading or f*1.30).text=s
    else:o.text=str(t)
    return o
def marker(g,m,x,y,dx,dy,c,id):
    def pt(t,u):return x-t*dx-u*dy,y-t*dy+u*dx
    if m in ('arrow','open','triangle','hollow'):
        hollow=m in ('open','hollow')
        return el(g,'polygon',id=id,points=points([pt(0,0),pt(10,4.4),pt(10,-4.4)]),fill='white' if hollow else c,stroke=c if hollow else 'none',stroke_width=1.5 if hollow else None)
    if m in ('tee','T','bar','inhibition'):
        return line(g,*pt(0,-7.2),*pt(0,7.2),c,2.6,id=id)
    if m in ('circle','dot'):
        u,v=pt(3.5,0)
        return el(g,'circle',cx=u,cy=v,r=4,id=id,fill=c)

def wire(g,sid,a,b,offset,e):
    dx,dy=vector(a,b)
    m,color,sw,dash=CFG['edges'].get(relation(e),CFG['edges']['causal'])
    m=e.get('marker_end',m);color=e.get('stroke',color)
    if abs(offset)<=.001:offset=0
    ctrl=((a[0]+b[0])/2-offset*dy,(a[1]+b[1])/2+offset*dx)
    ux,uy=vector(ctrl,b)
    end=8 if m in ('arrow','open','triangle','hollow') else 2.5 if m in ('tee','T','bar','inhibition') else 0
    path='M '+points([a])+(' Q '+points([ctrl])+' ' if offset else ' L ')+points([(b[0]-ux*end,b[1]-uy*end)])
    el(g,'path',id=sid+'-path',d=path,fill='none',stroke=color,stroke_width=e.get('stroke_width',sw),stroke_dasharray=e.get('stroke_dasharray',dash) or None)
    marker(g,m,*b,ux,uy,color,sid+'-marker-end')
    return ctrl

def shape(g,kind,b,fill,c,sw,relative=False):
    x,y,w,h=b;cx=x+w/2;cy=y+h/2
    props=dict(fill=fill,stroke=c,stroke_width=sw)
    if kind in ('circle','ellipse'):
        return el(g,'ellipse',cx=cx,cy=cy,rx=w/2,ry=h/2,**props)
    if kind in ('hexagon','diamond','parallelogram','receptor'):
        z=w/4 if relative else min(14,.14*w)
        coords={'hexagon':[(0,h/2),(z,0),(w-z,0),(w,h/2),(w-z,h),(z,h)],
                'diamond':[(0,h/2),(w/2,0),(w,h/2),(w/2,h)],
                'parallelogram':[(9,0),(w+9,0),(w-9,h),(-9,h)],
                'receptor':[(0,0),(w/2-10,0),(w/2,8),(w/2+10,0),(w,0),(w,h),(0,h)]}
        return el(g,'polygon',points=points([(x+a,y+b) for a,b in coords[kind]+coords[kind][:1]]),**props)
    if kind=='cylinder':
        el(g,'path',d=f'M{x} {y+6} V{y+h-6} a{w/2} 6 0 0 0 {w} 0 V{y+6} Z',**props)
        return el(g,'ellipse',cx=cx,cy=y+6,rx=w/2,ry=6,**props)
    r=rect(g,x,y,w,h,rx=h/2 if kind in ('pill','capsule') else 2 if kind in ('rect','rectangle') else 5 if kind=='gene' else 10,**props)
    if kind in ('double','double_rect'):rect(g,x+3.5,y+3.5,w-7,h-7,'none',7,stroke=c,stroke_width=.8)
    if kind in ('card','kpi_card'):rect(g,x,y,6,h,c,3)
    if kind=='gene':
        el(g,'path',d=f'M{x+10} {y} v-7 h16 l-4 -3 m4 3 l-4 3',fill='none',stroke=c,stroke_width=1.5)
    return r

def bars(g,sid,data,b):
    x,y,w,h=b
    rect(g,x,y,w,h,'#FFFFFF',6,stroke='#CBD5E1',stroke_width=1)
    if data.get('title'):label(g,data['title'],x+9,y+14,10,INK,True,'start')
    y+=20 if data.get('title') else 6
    items=data['items'];unit=data.get('unit','')
    W=max(50,w-64)
    signed=any(q['value']<0 for q in items)
    M=number(data.get('max_value')) or 0
    if M<=0:M=max(abs(q['value'])+(q.get('error') or 0) for q in items) or 1
    start=x+9
    for i,q in enumerate(items):
        val=q['value'];err=q.get('error') or 0
        key=sid+'-bar-'+str(i+1)
        ink=q.get('color') or ('#D55E00' if val<0 else PALETTE[i%7])
        label(g,q.get('label',''),start,y+10,9.4,INK,False,'start',id=key+'-category')
        top=y+13
        rect(g,start,top,W,8.5,'#E2E8F0',2)
        length=max(3 if signed else 4,W*abs(val)/M/(2 if signed else 1))
        anchor=start+W/2 if signed else start
        if signed:line(g,anchor,top-1,anchor,top+10)
        rect(g,anchor-(length if val<0 else 0),top,length,8.5,ink,1,id=key,data_value=val,data_source_ref=string(q.get('source_ref') or data.get('source_ref')))
        if not signed and err>0:
            lo=start+min(1,max(0,(val-err)/M))*W;hi=start+min(1,(val+err)/M)*W
            line(g,lo,top+4.25,hi,top+4.25,INK,id=key+'-interval')
            for pos in (lo,hi):line(g,pos,top,pos,top+8.5,INK)
        txt=f'{val:g}'+(f'±{err:g}' if err>0 else '')+(' ' if unit and (unit!='%' or err>0) else '')+unit
        label(g,txt,start+W+4,y+21,9.3,INK,True,'start',id=key+'-value')
        y+=26

def draw(a):
    s=load(a.spec);pp,nn,ee,bb=parts(s)
    plan=layout(s,a)
    f,S=plan['F'],plan['S']
    W,H=plan['canvas'];w,h=plan['physical_mm']
    root=canvas(w,h,'0 0 '+fmt(W)+' '+fmt(H))
    meta=el(root,'metadata',id='scientific-provenance')
    layers={k:el(root,'g',id='layer-'+k,font_family=plan['font']) for k in 'background panels edges nodes data-visuals edge-labels insets annotations legend titles-panels'.split()}
    rect(layers['background'],0,0,W,H,'white',id='canvas-bg')
    facts=[]
    def obj(layer,sid,kind,d,k,**atts):
        ref=d.get('source_ref')
        facts.append(dict(id=k,svg_id=sid,kind=kind,source_ref=ref,**{key:v for key,v in d.items() if not key.startswith('_') and key not in ('id','source_ref','kind','svg_id')}))
        return el(layers[layer],'g',id=sid,data_entity_id=k,data_source_ref=string(ref) if ref else '',**atts)
    for i,p in enumerate(pp):
        k=p['id']
        if k not in plan['panels']:continue
        x,y,u,v=plan['panels'][k]
        role=p.get('role','')
        g=obj('panels','panel-'+safe(k),'panel',p,k,data_role=role)
        bg,c,hb=['#'+t for t in CFG['panels'].get(role,CFG['panels']['device']).split()]
        c=p.get('stroke',c);tc=p.get('text_color',c)
        rect(g,x,y,u,v,p.get('fill',bg),10,stroke=c,stroke_width=1.5)
        rect(g,x+1,y+1,u-2,29,p.get('header_bg',hb),9)
        comp=plan['mode']=='compartment'
        label(g,p.get('title',k),x+12 if comp else x+u/2,y+20,f+.2,tc,True,'start' if comp else 'middle')
        if p.get('takeaway'):
            lines=wrap(p['takeaway'],u-24,S-.3)
            top=y+v-9-(len(lines)-1)*11.5
            if not comp:line(g,x+12,top-14,x+u-12,top-14,c,.7)
            label(g,lines,x+u-12 if comp else x+u/2,top,S-.3,tc,True,'end' if comp else 'middle',11.5)
        if not comp and i<len(pp)-1 and s.get('layout',{}).get('show_stage_arrows',True):
            xx=x+u+s.get('layout',{}).get('h_gap',36)/2
            el(g,'polygon',points=points([(xx-4,y+10),(xx+5,y+15),(xx-4,y+20)]),fill=c,id='reading-'+str(i))
    bounds={**plan['panels'],**plan['nodes']}
    counts=Counter(tuple(sorted([e['source'],e['target']])) for e in ee)
    used=[];seen=Counter();orientation={}
    for i,e in enumerate(ee,1):
        k=eid(e,i);sid='edge-'+safe(k)
        src,dst=e['source'],e['target'];pair=tuple(sorted((src,dst)))
        if src not in bounds or dst not in bounds:
            plan.setdefault('omitted_edges',[]).append(k)
            continue
        r,t=bounds[src],bounds[dst]
        A=port(r,t,e.get('source_port'),2);B=port(t,r,e.get('target_port'),3)
        delta=e.get('curve_offset',0)
        if not delta and counts[pair]>1:
            j=seen[pair];delta=26*(j//2+1)*(-1 if j%2 else 1);seen[pair]+=1
            if src!=orientation.setdefault(pair,src):delta=-delta
        kind=relation(e)
        g=obj('edges',sid,'edge',e,k,data_source=src,data_target=dst,data_relation_type=kind)
        mid=wire(g,sid,A,B,delta,e)
        txt=e.get('label','')
        if kind=='unconfirmed':txt=(txt.replace('[?]','').strip()+' [?]').strip()
        if txt:
            fs=max(8.8,f-2.3);lw=width(txt,fs)+10;lh=fs+6
            xx,yy=route_label(A,B,mid,lw,lh,W,[*plan['nodes'].values(),*plan['bars'].values()],used)
            used.append([xx-lw/2,yy-lh/2,lw,lh])
            rect(layers['edge-labels'],*used[-1],'white',3)
            label(layers['edge-labels'],txt,xx,yy+.32*fs,fs,id=sid+'-label')
    for n in nn:
        k=n['id'];sid='node-'+safe(k);b=plan['nodes'][k];x,y,u,v=b
        kind=n.get('entity_type') or n.get('role','default')
        default,fill,c=CFG['entities'].get(kind,CFG['entities']['default'])
        typ=n.get('shape',default)
        g=obj('nodes',sid,'entity',n,k,data_entity_type=kind)
        if '_symbol' in n:
            from encoding import paint
            paint(g,n,b,sid);continue
        fill=n.get('_fill',n.get('fill',fill))
        shape(g,typ,b,fill,n.get('stroke',c),n.get('stroke_width',1.6))
        title,sub=n['_lines']
        cx=x+u/2+(2 if typ in ('card','kpi_card') else 0)
        step=1.3*f;sec=1.24*S
        ty=y+(v-len(title)*step-(len(sub)*sec+3 if sub else 0))/2+f
        label(g,title,cx,ty,f,n.get('text_color',INK),True,id=sid+'-label')
        if sub:label(g,sub,cx,ty+step*len(title)+3,S,SLATE,leading=sec,id=sid+'-sub')
        if n.get('badge'):
            bw=max(24,width(str(n['badge']),8.5)+10)
            rect(g,x+u-bw+4,y-8,bw,15,n.get('stroke',c),7)
            label(g,n['badge'],x+u-bw/2+4,y+3,8.5,'white',True)
    for group in bb:
        k=group['id']
        if k in plan['bars']:
            sid='data-'+safe(k)
            bars(obj('data-visuals',sid,'bars',group,k),sid,group,plan['bars'][k])
    y=plan['bottom']+20
    insets=s.get('insets',[])
    for i,d in enumerate(insets):
        k=d.get('id','i'+str(i+1));g=obj('insets','inset-'+safe(k),'inset',d,k)
        u=(W-68-18*(len(insets)-1))/len(insets);x=34+i*(u+18)
        if d.get('target_node') in plan['nodes']:
            a1,b1,c1,h1=plan['nodes'][d['target_node']]
            for ratio in (.35,.65):line(g,a1+ratio*c1,b1+h1,x+u*ratio,y,SLATE,1,stroke_dasharray='4,3')
        rect(g,x,y,u,plan['inset_height'],'#F8FAFC',7,stroke='#94A3B8')
        label(g,d.get('title',''),x+14,y+19,f,INK,True,'start')
        label(g,d.get('details',[]),x+14,y+38,S,SLATE,False,'start',15.5)
    if insets:y+=plan['inset_height']+16
    scale=s.get('scale_bar',{})
    if scale.get('label'):
        g=obj('annotations','scale-bar','scale',scale,scale.get('id','scale-bar'))
        u=scale.get('width_px',68);x=W-34-u
        line(g,x,y,W-34,y,INK,2.4,id='scale-bar-line')
        for xx in (x,W-34):line(g,xx,y-4,xx,y+4,INK,1.5)
        label(g,scale['label'],x+u/2,y+14,S,id='scale-bar-label')
        y+=26
    for i,d in enumerate(s.get('annotations',[])):
        k=d.get('id','a'+str(i+1));g=obj('annotations','ann-'+safe(k),'annotation',d,k)
        explicit='x' in d and 'y' in d
        label(g,d['text'],d['x'] if explicit else 34,d['y'] if explicit else y+9,S,SLATE,False,'start',font_style='italic')
        if not explicit:y+=16.5
    if any('x' not in d or 'y' not in d for d in s.get('annotations',[])):y+=12
    if plan['legend_height']:
        g=layers['legend']
        rect(g,34,y,W-68,plan['legend_height'],'#F6F8FB',7)
        legends=plan['legends']
        if legends:
            label(g,'图例' if re.search('[一-龥]',s.get('title','')) else 'Legend',46,y+17,10,INK,True,'start')
            cols=min(4,len(legends))
            for i,d in enumerate(legends):
                sid='legend-item-'+str(i+1);kind=d.get('kind','edge')
                q=el(g,'g',id=sid,data_kind=kind)
                x=46+i%cols*((W-92)/cols);yy=y+35+23*(i//cols)
                if kind in ('edge','relation'):
                    wire(q,sid,(x,yy),(x+31,yy),0,d);x+=37
                elif kind=='colorbar':
                    colors=d.get('colors') or ['#440154','#3B528B','#21918C','#5EC962','#FDE725']
                    for j,c in enumerate(colors):rect(q,x+50*j/len(colors),yy-7,50/len(colors),8,c)
                    label(q,d.get('min_label','Low'),x,yy+10,8,align='start')
                    label(q,d.get('max_label','High'),x+50,yy+10,8,align='end');x+=56
                else:
                    rect(q,x,yy-6,18,11,d.get('color') or d.get('fill') or CFG['entities'].get(d.get('entity_type'),CFG['entities']['method'])[1],2,stroke=d.get('stroke',SLATE));x+=24
                label(q,d.get('label',''),x,yy+3,S,align='start')
        if s.get('data_encoding'):
            from encoding import legend
            legend(g,s['data_encoding'],y+(36+23*math.ceil(len(legends)/4) if legends else 0))
    g=layers['titles-panels']
    if s.get('title'):label(g,s['title'],W/2,28,f+3.4,INK,True)
    if s.get('subtitle'):label(g,s['subtitle'],W/2,48,S+.4,SLATE)
    if s.get('panel_label'):label(g,s['panel_label'],12,24,f+5.5,INK,True,id='figure-panel-label')
    origin=dict(schema_version=s.get('schema_version',V),case_id=s.get('case_id'),diagram_type=s.get('diagram_type','graphical_abstract'),uncertainties=s.get('uncertainties',[]))
    meta.text=string(dict(**origin,layout=plan['mode'],title=s.get('title'),element_count=len(facts)))
    save(a.out_svg,xml(root))
    save(a.out_layout,plan)
    save(a.out_provenance,dict(**origin,sources=s.get('sources',[]),elements=facts,data_encoding=s.get('data_encoding',[])))
    return dict(svg=a.out_svg,physical_mm=[w,h],overlap_free=plan['overlap_free']),0

