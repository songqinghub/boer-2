from base import *
from art import label
def bounds(root):
    try:
        x,y,w,h=map(float,re.split('[, ]+',root.get('viewBox','').strip()))
        if w>0 and h>0:return x,y,w,h
    except ValueError:pass
    def dim(k,d):
        m=re.search(r'[\d.]+',root.get(k,''))
        return (number(m[0]) or d) if m else d
    return 0,0,dim('width',800),dim('height',600)
def compose(a):
    panels=[];cols=min(len(a.panel),max(1,a.cols));rows=math.ceil(len(a.panel)/cols)
    heights=[0]*rows
    for i,item in enumerate(a.panel):
        key,sep,file=item.partition(':')
        if not sep or not Path(file).is_file():raise ValueError('Missing panel '+item)
        n=tree(file).getroot();x,y,w,h=bounds(n)
        for t in list(n.iter()):
            if tag(t)=='text' and t.get('id','').endswith('figure-panel-label'):t.getparent().remove(t)
        prefix='p%d_'%(i+1)
        names=sorted({t.get('id') for t in n.iter() if t.get('id')},key=len,reverse=True)
        if names:
            pattern='|'.join(map(re.escape,names))
            url=re.compile(r"""url\(\s*['"]?#("""+pattern+r""")['"]?\s*\)""")
            def fix(s):return url.sub(lambda m:'url(#'+prefix+m[1]+')',s)
            for t in n.iter():
                if tag(t)=='style' and t.text:t.text=fix(t.text)
                for k,v in list(t.attrib.items()):
                    if k=='id':t.set(k,prefix+v)
                    elif k.split('}')[-1]=='href' and v.startswith('#') and v[1:] in names:t.set(k,'#'+prefix+v[1:])
                    else:t.set(k,fix(v))
        scale=560/w;heights[i//cols]=max(heights[i//cols],h*scale+24)
        panels.append((n,key,file,x,y,h,scale))
    W=56+560*cols+28*(cols-1);head=44 if a.title else 8;H=56+head+sum(heights)+28*(rows-1)
    mm=a.width_mm if (a.width_mm or 0)>0 else PRE.get(a.preset,[180])[0]
    root=canvas(mm,mm*H/W,f'0 0 {W} {H}');report=[]
    if a.title:label(root,a.title,W/2,42,20,bold=True)
    for i,(n,key,file,x,y,h,s) in enumerate(panels):
        row=i//cols;u=28+588*(i%cols);v=28+head+sum(heights[:row])+28*row+24
        pid='panel-'+str(i+1)
        g=el(root,'g',id=pid)
        label(g,key,u,v-6,18,bold=True,align='start',id=pid+'-figure-panel-label')
        inner=el(g,'g',transform=f'translate({u} {v}) scale({s}) translate({-x} {-y})')
        group=el(inner,'g')
        for k,val in n.attrib.items():
            if k not in ('version','width','height','viewBox','x','y','preserveAspectRatio'):group.set(k,val)
        group.extend(list(n))
        report.append(dict(panel_label=key,panel_id=pid,source_svg=file,placement=dict(x=u,y=v,width=560,height=s*h,scale=s)))
    data=dict(schema_version=V,width_mm=mm,height_mm=mm*H/W,viewBox=root.get('viewBox'),rows=rows,cols=cols,panels=report)
    save(a.out_svg,xml(root));save(a.out_manifest,data);return data,0
