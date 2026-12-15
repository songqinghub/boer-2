from diagram import *
def draw(spec,out):
    import matplotlib as mpl
    mpl.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrowPatch,FancyBboxPatch
    from matplotlib.path import Path
    data=read(spec);dest=folder(out)
    mpl.rcParams.update({'font.family':data.get('font','DejaVu Sans'),'svg.fonttype':'none','pdf.fonttype':42})
    fig,ax=plt.subplots(figsize=data.get('size',(9,5)),layout='constrained')
    ax.set_title(data.get('title',''))
    if data.get('legend'):fig.text(.02,.01,data['legend'],fontsize=9)
    evidence={}
    def register(obj):
        k=obj['id'];check(k not in evidence and obj['source'],'duplicate or unsourced '+k)
        evidence[k]=obj['source'];return k
    if 'series' in data:
        for s in data['series']:
            k=register(s);records=rows(P(spec).parent/s['csv']);check(records,k+' empty')
            def column(name):
                values=[float(row[s[name]]) for row in records]
                check(all(map(math.isfinite,values)),k+' nonfinite '+name)
                return values
            x,y=column('x'),column('y')
            kind=s.get('kind','scatter');check(kind in ('line','scatter'),kind)
            if kind=='line':ax.plot(x,y,'o-',label=s['label'],gid=k)
            else:ax.scatter(x,y,label=s['label'],gid=k)
            if s.get('error'):
                err=column('error');check(min(err)>=0,k+' negative error')
                ax.errorbar(x,y,yerr=err,fmt='none',ecolor='0.3',capsize=3)
        ax.set(xlabel=data['xlabel'],ylabel=data['ylabel']);ax.legend()
    else:
        ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off');nodes={}
        for n in data['nodes']:
            k=register(n);x,y=n['xy'];w,h=n.get('wh',(.22,.13))
            check(0<w/2<=min(x,1-x) and 0<h/2<=min(y,1-y),k+' bounds')
            box=FancyBboxPatch((x-w/2,y-h/2),w,h,boxstyle='round,pad=0.006',facecolor=n.get('fill','#e7f1f3'),edgecolor='#245066',gid=k,zorder=3)
            ax.add_patch(box);nodes[k]=(x,y,h,box)
            ax.text(x,y,n['label'],ha='center',va='center',gid=k+'-label',fontsize=n.get('fontsize',11),zorder=4)
        for e in data.get('edges',[]):
            k=register(e);a,b,h,A=nodes[e['from']];x,y,g,B=nodes[e['to']]
            style=dict(flow='-|>',activation='-|>',inhibition='-[',association='-',transport='->')[e['type']]
            pt=((a+x)/2,(b+y)/2)
            if 'return_y' in e:
                v=e['return_y'];pt=(pt[0],v)
                if (a,b)==(x,y):a-=.035;x+=.035
                args=dict(path=Path([(a,b+h/2),(a,v),(x,v),(x,y+g/2)]))
            else:args=dict(posA=(a,b),posB=(x,y),patchA=A,patchB=B,connectionstyle='arc3,rad='+str(e.get('bend',0)))
            ax.add_patch(FancyArrowPatch(**args,arrowstyle=style,mutation_scale=13,color='#364952',gid=k,zorder=2,linestyle='--' if e.get('uncertain') else '-'))
            if e.get('label'):
                ax.annotate(e['label'],e.get('label_xy',pt),xytext=(0,3),textcoords='offset points',ha='center',fontsize=8,bbox=dict(fc='white',ec='none',pad=1),gid=k+'-label',zorder=5)
    for ext in ['svg','pdf','png']:fig.savefig(dest/('figure.'+ext),dpi=data.get('dpi',220))
    plt.close(fig);save(dest/'evidence.json',evidence)

def layers(spec,out):
    import graphlib,textwrap
    data=read(spec);nodes=data['nodes'];parents={n['id']:set() for n in nodes}
    check(nodes and len(parents)==len(nodes) and all(parents),'empty or duplicate nodes')
    returns=[]
    for e in data.get('edges',[]):
        a,b=e['from'],e['to'];check(a in parents and b in parents,'endpoint '+e['id'])
        if e.get('feedback'):returns.append(e);e.setdefault('bend',.38)
        else:parents[b].add(a)
    level={}
    for k in graphlib.TopologicalSorter(parents).static_order():
        level[k]=max((level[p]+1 for p in parents[k]),default=0)
    C=max(level.values())+1;cols=[[] for _ in range(C)]
    for n in nodes:cols[level[n['id']]].append(n)
    M=max(map(len,cols));F=len(returns);m=min(.28,.08+.04*F) if F else 0
    for j,e in enumerate(returns):e['return_y']=1-m*(j+.5)/F
    pos={}
    def center(n):
        ps=parents[n['id']]
        return math.fsum(pos[p] for p in ps)/len(ps) if ps else .5
    for c,col in enumerate(cols):
        col.sort(key=center)
        for i,n in enumerate(col):
            u=pos[n['id']]=(i+.5)/len(col)
            n.update(xy=[(c+.5)/C,(1-m)*(1-u)],wh=[.72/C,.49*(1-m)/M],label='\n'.join(textwrap.wrap(n['label'],21,break_on_hyphens=False)))
    data.setdefault('size',[max(6,2.6*C),max(4,1.6*M)])
    path=folder(out)/'placed.json';save(path,data)
    return draw(path,out)

def tree(spec,out):
    from matplotlib.font_manager import findfont
    from PIL import ImageFont
    from render import proof
    d=read(spec);root=d['root'];family=d.get('font','DejaVu Sans')
    font=ImageFont.truetype(findfont(family),15);sizes={};objects={}
    def measure(n,top=False):
        k=n['id'];check(k and not re.search(r'\s',k) and k not in sizes,'invalid id '+k)
        sizes[k]=None
        check(n['label'].strip() and n['source'].strip() and (top or n['membership_source'].strip()),'missing evidence or label '+k)
        lines=n['label'].strip().split('\n');H=16+21*len(lines);T=math.ceil(max(map(font.getlength,lines)))+32
        kids=n.get('members',[]);count=len(kids);offset=[]
        w,h=max(108,T),H+16
        if kids:
            C=n.get('columns',min(2,count));check(type(C)==int and 1<=C<=count,'columns '+k)
            W=[0]*C;B=[0]*math.ceil(count/C)
            for i,child in enumerate(kids):
                cw,ch=measure(child);a,b=divmod(i,C)
                W[b]=max(W[b],cw);B[a]=max(B[a],ch)
            w=max(T,32+sum(W)+12*(C-1));h=H+12+sum(B)+12*(len(B)-1)+16
            for i in range(count):
                a,b=divmod(i,C);offset.append((16+sum(W[:b])+12*b,H+12+sum(B[:a])+12*a))
        sizes[k]=w,h,lines,offset
        return w,h
    w,h=measure(root,True)
    svg=ET.Element('svg',xmlns='http://www.w3.org/2000/svg',width=str(w+24),height=str(h+24),viewBox=f'0 0 {w+24} {h+24}')
    add=ET.SubElement
    add(svg,'title').text=d.get('title') or root['label']
    add(svg,'desc').text='Enclosure denotes documented membership only. Area and distance are not to scale.'
    def place(n,parent,x,y,left,top,depth):
        k=n['id'];w,h,lines,offset=sizes[k];left+=x;top+=y
        objects[k]=dict(parent=parent.get('id'),label=n['label'],source=n['source'],membership_source=n.get('membership_source'),box_viewbox=[left,top,w,h])
        g=add(parent,'g',id=k,transform=f'translate({x} {y})')
        add(g,'title').text=n['label'];add(g,'desc').text=n['source']
        add(g,'rect',width=str(w),height=str(h),rx='8',stroke='#476774',fill=n.get('fill',['#eff5f7','#e5efec'][depth%2] if offset else 'white'))
        t=add(g,'text',{'font-family':family,'font-size':'15'},fill='#203d4b',x='16',y='31')
        for j,line in enumerate(lines):add(t,'tspan',x='16',dy='21' if j else '0').text=line
        for child,(a,b) in zip(n.get('members',[]),offset):place(child,g,a,b,left,top,depth+1)
    place(root,svg,12,12,0,0,0)
    out=folder(out);p=out/'hierarchy.svg';ET.ElementTree(svg).write(p,encoding='utf-8',xml_declaration=True)
    save(out/'hierarchy-map.json',dict(figure=p.name,objects=objects))
    return proof(p,out,dpi=d.get('dpi',180))
