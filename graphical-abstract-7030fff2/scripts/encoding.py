from base import *
def inspect(s):
    hard=[];issues=[];names=set();decl=s.get('data_encoding',[]);count=0
    for i,d in enumerate(decl):
        if d.get('channel') not in ('color','brightness','length','area'):hard.append(f'Invalid channel [{i}]')
        for k in ('field','unit'):
            if not isinstance(d.get(k),str) or not d[k].strip():hard.append(f'Missing {k} [{i}]')
        names.add(d.get('field'))
        if d.get('min',0)>=d.get('max',1):issues.append(f'Invalid range [{i}]')
    for n in parts(s)[1]:
        if 'encoding' not in n:continue
        count+=1;v=n['encoding']
        if v.get('field') not in names:hard.append('Unknown field '+str(n.get('id')))
        if not numeric(v.get('value')):issues.append('Missing value '+str(n.get('id')))
    return dict(hard_errors=hard,issues=issues,counts=dict(declarations=len(decl),objects=count,errors=len(hard),issues=len(issues)))
def encode(a):
    report=inspect(load(a.spec));save(a.out,report)
    return report,2 if report['hard_errors'] else 0
def shade(d,t):
    if d['channel']=='brightness':return '#'+('%02x'%round(255*(.92-.78*t)))*3
    from matplotlib import colormaps,colors
    return colors.to_hex(colormaps[d.get('palette','viridis')](float(t)))
def prepare(s,n):
    enc=n.get('encoding')
    if enc is None:return
    d=next((x for x in s.get('data_encoding',[]) if x['field']==enc['field']),None)
    if not d:raise ValueError('undeclared encoding')
    cat=n.get('category') or n.get('entity_type')
    c=next((x.get('color') or x.get('fill') for x in s.get('legend',[]) if cat and cat in (x.get('category'),x.get('data_category'),x.get('entity_type'),x.get('label')) and x.get('kind') in ('category','series','node','bar')),None)
    n['_fill']=c or n.get('color') or n.get('fill') or '#4F81BD'
    v=enc.get('value')
    if not numeric(v):return
    lo=d.get('min',0);hi=d.get('max',1);t=max(0,min(1,(v-lo)/(hi-lo))) if hi>lo else .5
    ch=d['channel'];f=.55+.85*t;typ=n.get('shape','rounded_rect')
    w=max(44,7*len(n['label'])+26);h=w if typ=='circle' else 36
    if typ in ('diamond','hexagon'):w*=1.4
    if ch=='length':typ='rect';h*=f
    else:
        if ch=='area':w*=math.sqrt(f);h*=math.sqrt(f)
        else:n['_fill']=shade(d,t)
        if typ=='ellipse':w*=1.1;h*=.72
    val=f"{v:g} {d['unit']}"
    n['_symbol']=(typ,w,h,ch,val)
    return max(w+(18 if typ=='parallelogram' else 0),len(val)*6,len(n['label'])*9), (max(1.4*36,h)+32 if ch=='length' else h+18)
def paint(g,n,b,sid):
    from art import shape,label
    x,y,W,H=b;cx=x+W/2;typ,w,h,ch,val=n['_symbol'];c=n['_fill']
    top=y+H-16-h if ch=='length' else y
    mark=shape(g,typ,(cx-w/2,top,w,h),c,n.get('stroke','#333333'),n.get('stroke_width',1.2),True)
    attr(mark,id=sid+'-symbol')
    if ch=='length':
        label(g,val,cx,top-5,8.5,bold=True,id=sid+'-value')
        label(g,n['label'],cx,top+h+10,8,id=sid+'-label')
    else:
        from matplotlib.colors import to_rgb
        lum=sum(z*((v+.055)/1.055)**2.4 for z,v in zip([.2126,.7152,.0722],to_rgb(c)))
        label(g,n['label'],cx,top+h/2+1,9,n.get('text_color','#fff' if lum<.18 else '#111'),dominant_baseline='central',id=sid+'-label')
        label(g,val,cx,top+h+10,8,bold=True,id=sid+'-value')
def legend(g,decl,y):
    from art import label,rect
    parent=el(g,'g',id='quantitative-key')
    x=46
    for i,d in enumerate(decl):
        if i and i%4==0:x=46;y+=60
        k=el(parent,'g',id='scale-'+str(i+1))
        label(k,d['field']+' ('+d['unit']+')',x,y+13,10,bold=True,align='start')
        if d['channel'] in ('color','brightness'):
            for j in range(24):rect(k,x+j*5,y+22,5.3,9,shade(d,j/23))
            label(k,d.get('min',0),x,y+44,8,align='start')
            label(k,d.get('max',1),x+120,y+44,8,align='end');x+=160
        else:
            for j,q in enumerate((.15,.55,1)):
                z=x+18+j*44
                if d['channel']=='length':
                    w=10+26*q;rect(k,z-w/2,y+24,w,8,'#475569')
                else:el(k,'circle',cx=z,cy=y+28,r=.7*(6+8*q),fill='#475569')
                label(k,'小中大'[j],z,y+49,8)
            x+=162
