from base import *
from itertools import combinations

def width(s,f):
    return f*sum(1.02 if '\u4e00'<=c<='\u9fff' else .8 if c in 'MW@#%&' else .34 if c in "ijlI1.,:;!|' " else .58 for c in s)
def wrap(s,maxw,f):
    out=[]
    for row in str(s or '').splitlines():
        glue='' if ' ' not in row and re.search('[\u4e00-\u9fff]',row) else ' '
        line=''
        for word in list(row) if not glue else row.split():
            more=line+glue+word if line else word
            if line and width(more,f)>maxw:out.append(line);line=word
            else:line=more
        out.append(line)
    return out

def layout(s,a):
    pp,nn,ee,bb=parts(s)
    conf=s.get('layout',{});get=conf.get
    mode=get('mode','four_stage')
    f=s.get('font_size',11.4);small=s.get('sub_font_size',max(9.2,f-2))
    X=34;Y=74 if s.get('subtitle') else 54 if s.get('title') else 28
    dx,dy=get('h_gap',36),get('v_gap',28)
    boards={};nodes={};bars={}
    def size(n,default):
        w=n.get('width',default)
        label=wrap(n['label'],max(84,w-20),f)
        sub=wrap(n.get('sublabel'),max(84,w-20),small)
        h=n.get('height',max(44,16+len(label)*1.3*f+(4+len(sub)*1.25*small if sub else 0)))
        if n.get('entity_type')=='cylinder':h=max(54,h)
        n['_lines']=(label,sub)
        from encoding import prepare
        dims=prepare(s,n)
        if dims:return dims
        return w,h
    def members(p):
        return sorted([o for o in nn if (owner(o) or pp[0]['id'])==p['id']],key=lambda n:(n.get('rank',999),n['id']))
    for i,g in enumerate(bb,1):g.setdefault('id','b'+str(i))
    def groups(p):
        return [(g['id'],(20 if g.get('title') else 6)+26*len(g['items'])+16) for g in bb if g['panel']==p['id']]
    if pp and mode in ('four_stage','three_stage'):
        w=get('panel_width',220 if len(pp)<=3 else 196)
        for i,p in enumerate(pp):
            x=X+i*(w+dx);y=48
            for n in members(p):
                nw,nh=size(n,w-28)
                nodes[n['id']]=[x+(w-nw)/2,Y+y,nw,nh];y+=nh+dy
            for k,h in groups(p):
                bars[k]=[x+12,Y+y,w-24,h];y+=h+12
            if y==48:y+=60
            boards[p['id']]=[x,Y,w,max(190,y+(38 if p.get('takeaway') else 6))]
        high=max(b[3] for b in boards.values())
        for b in boards.values():b[3]=high
    elif pp and mode=='compartment':
        gap=get('inner_h_gap',96)
        lines=[[(n,*size(n,160)) for n in members(p)] for p in pp]
        lengths=[sum(w for n,w,h in line)+max(0,len(line)-1)*gap for line in lines]
        w=max(800,max(lengths)+56)
        for p,line,occupied in zip(pp,lines,lengths):
            high=max((h for n,nw,h in line),default=48)
            x=X+(w-occupied)/2
            for n,nw,h in line:
                aligned=n.get('_symbol',(0,0,0,''))[3]=='length'
                nodes[n['id']]=[x,Y+40+(high-h)/(1 if aligned else 2),nw,h];x+=nw+gap
            y=Y+40+high+12
            for k,h in groups(p):
                bars[k]=[X+22,y,w-44,h];y+=h+10
            height=60+high+sum(h+10 for k,h in groups(p))+(26 if p.get('takeaway') else 0)
            boards[p['id']]=[X,Y,w,height];Y+=height+get('panel_gap',22)
    else:
        cols=get('cols',4);nw=get('node_width',168)
        for i,n in enumerate(nn):
            x,y=(n['x'],n['y']) if 'x' in n and 'y' in n else (X+i%cols*(nw+dx),Y+i//cols*(76+dy))
            nodes[n['id']]=[x,y,*size(n,nw)]
    rects=[*boards.values(),*nodes.values(),*bars.values()]
    right=max((x+w for x,y,w,h in rects),default=800)
    bottom=max((y+h for x,y,w,h in rects),default=300)
    insets=s.get('insets',[])
    ih=44+15.5*max(1,max(len(g.get('details',[])) for g in insets)) if insets else 0
    legends=s.get('legend',[]) or [dict(kind='edge',relation_type=k,label=k.replace('_',' ')) for k in dict.fromkeys(map(relation,ee))]
    lh=36+23*math.ceil(len(legends)/4) if legends else 0
    lh+=60*math.ceil(len(s.get('data_encoding',[]))/4)
    notes=[n for n in s.get('annotations',[]) if 'x' not in n or 'y' not in n]
    total=28+(ih+16 if ih else 0)+(26 if s.get('scale_bar',{}).get('label') else 0)+(len(notes)*16.5+12 if notes else 0)+(lh+16 if lh else 0)
    canvas_cfg=s.get('canvas',{})
    W=max(right+34,canvas_cfg.get('min_width',860));H=max(bottom+total,canvas_cfg.get('min_height',340))
    preset=a.preset or s.get('journal_preset')
    if preset not in PRE:preset='elsevier_ga'
    mm=a.width_mm or canvas_cfg.get('width_mm') or PRE[preset][0]
    limit=canvas_cfg.get('max_height_mm') or PRE[preset][1]
    h_mm=round(H*mm/W,1)
    if h_mm>limit:mm,h_mm=round(limit*W/H,1),limit
    pairs=[[u,v] for u,v in combinations(nodes,2) if min(boxover(nodes[u],nodes[v]))>0]
    return dict(mode=mode,panels=boards,nodes=nodes,bars=bars,canvas=[W,H],physical_mm=[mm,h_mm],font=stack(s,a.font_family),F=f,S=small,
                panel_count=len(boards),node_count=len(nodes),bar_group_count=len(bars),edge_count=len(ee),preset=preset,
                overlap_pairs=pairs,overlap_free=not pairs,bottom=bottom,inset_height=ih,legends=legends,legend_height=lh)

def port(box,other,side,delta):
    x,y,w,h=box
    if side in ('left','right','top','bottom'):
        return dict(left=(x,y+h/2),right=(x+w,y+h/2),top=(x+w/2,y),bottom=(x+w/2,y+h))[side]
    dx=other[0]+other[2]/2-x-w/2;dy=other[1]+other[3]/2-y-h/2
    t=1/(max(abs(dx)/(w/2+delta),abs(dy)/(h/2+delta)) or 1)
    return x+w/2+t*dx,y+h/2+t*dy

def vector(a,b):
    dx=b[0]-a[0];dy=b[1]-a[1];length=math.hypot(dx,dy)
    return (dx/length,dy/length) if length else (1,0)

def route_label(a,b,c,w,h,limit,blocks,used):
    def point(t):
        return tuple((1-t)**2*x+2*t*(1-t)*z+t*t*y for x,y,z in zip(a,b,c))
    mid=point(.5);dx,dy=vector(a,b)
    candidates=[]
    if abs(b[1]-a[1])<22 and math.dist(c,mid)<1e-8:
        candidates.extend((mid[0],mid[1]+y) for y in (-14,15,-24,25,0))
    for t in (.5,.38,.62,.28,.72):
        x,y=point(t)
        candidates.extend([(x,y-12),(x,y+12),(x,y),(x-18*dy,y+18*dx),(x+18*dy,y-18*dx)])
    for x,y in candidates:
        r=[x-w/2,y-h/2,w,h]
        if r[0]<6 or r[0]+w>limit-6:continue
        if any(min(boxover(r,q))>-pad for group,pad in ((blocks,2.5),(used,3.5)) for q in group):continue
        return x,y
    return candidates[0]

