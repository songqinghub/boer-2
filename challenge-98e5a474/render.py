from diagram import *
import base64, shutil, contextlib

@contextlib.contextmanager
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        engine=pw.chromium
        exe=next((p for p in [engine.executable_path,*map(shutil.which,['chromium','chromium-browser','google-chrome'])] if p and P(p).is_file()),None)
        b=engine.launch(headless=True,**({'executable_path':exe} if exe else {'channel':'chrome'}))
        try:
            page=b.new_page(java_script_enabled=False,offline=True,service_workers='block')
            page.route('**/*',lambda r:r.abort())
            yield page
        finally:b.close()

def uri(p):return 'data:image/svg+xml;base64,'+base64.b64encode(P(p).read_bytes()).decode()
def dimensions(t):
    units={'':1,'px':1,'pt':96/72,'pc':16,'mm':96/25.4,'cm':96/2.54,'in':96}
    for i,k in enumerate(['width','height']):
        s=t.get(k,'').strip()
        if k not in t.attrib or re.fullmatch(r'(?:\d+(?:\.\d*)?|\.\d+)%',s):
            check(t.get('viewBox','').strip(),k+' missing viewBox')
            box=list(map(float,re.split(r'[\s,]+',t.get('viewBox','').strip())))
            check(len(box)==4,k+' missing viewBox');v=box[i+2]
        else:
            m=re.fullmatch(r'([0-9]+(?:\.[0-9]*)?|\.[0-9]+)([a-z]*)',s)
            check(m and m[2] in units,'invalid '+k+' '+s);v=float(m[1])*units[m[2]]
        check(v>0 and math.isfinite(v),k);yield v

def export(src,dest,dpi):
    from PIL import Image,ImageChops
    t=ET.parse(src).getroot()
    pdf=dest.with_suffix('.pdf');png=dest.with_suffix('.png')
    if shutil.which('inkscape'):
        name='Inkscape'
        subprocess.run(['inkscape',str(src),'--export-filename='+str(pdf)],check=True)
    elif any(local(e) in ('marker','pattern','mask','filter') for e in t.iter()):
        for e in t.iter():
            if local(e)=='image':
                for k in ['href','{http://www.w3.org/1999/xlink}href']:
                    ref=e.get(k,'').strip()
                    check(not ref or ref.startswith(('data:','#')),'external image '+ref)
        w,h=dimensions(t);name='Chromium'
        with browser() as page:
            page.set_content(f'<style>@page{{size:{w}px {h}px;margin:0}}html,body,img{{display:block;margin:0;padding:0;width:{w}px;height:{h}px}}</style><img src="{uri(src)}">')
            check(page.evaluate('document.images[0].complete && document.images[0].naturalWidth>0'),'decode SVG')
            page.pdf(path=str(pdf),width=f'{w}px',height=f'{h}px',prefer_css_page_size=True,print_background=True)
    else:
        try:import cairosvg
        except ImportError:
            import fitz
            name='MuPDF'
            with fitz.open(str(src)) as doc:pdf.write_bytes(doc.convert_to_pdf())
        else:
            name='CairoSVG';cairosvg.svg2pdf(url=str(src),write_to=str(pdf))
    subprocess.run(['pdftoppm','-f','1','-l','1','-singlefile','-r',str(dpi),'-png',str(pdf),str(dest.with_suffix(''))],check=True)
    with Image.open(png) as im:im=im.convert('RGB')
    bounds=ImageChops.difference(im,Image.new('RGB',im.size,'white')).getbbox()
    check(bounds,'blank '+str(src))
    return im,dict(renderer=name,pixels=im.size,ink_bounds=bounds)

def digests(p):
    return {k:hashlib.sha256(ET.canonicalize(ET.tostring(v,encoding='unicode')).encode()).hexdigest() for k,v in index(ET.parse(p)).items()}

def proof(svg,out,before=None,protect=(),dpi=200):
    from PIL import ImageChops
    check(type(dpi)==int and dpi>0,'dpi')
    out=folder(out);svg=P(svg);cur=digests(svg)
    if before:prev=digests(before)
    im,r=export(svg,out/svg.name,dpi)
    r.update(source=svg.name,sha256=sha(svg),dpi=dpi,editable_ids=sorted(cur))
    if before:
        r.update(added=sorted(cur.keys()-prev.keys()),removed=sorted(prev.keys()-cur.keys()),
                 modified=sorted(k for k in cur.keys()&prev.keys() if cur[k]!=prev[k]),
                 protected_changes=[k for k in protect if k not in prev or cur.get(k)!=prev[k]])
        old,_=export(before,folder(out/'reference-render')/'before.svg',dpi)
        if old.size==im.size:
            diff=ImageChops.difference(im,old);diff.save(out/'difference.png');r['changed_pixel_bounds']=diff.getbbox()
        else:r['original_pixels']=old.size
    save(out/'export-check.json',r)
    return int(bool(r.get('protected_changes')))

measure=r"""row=>{
 const root=document.documentElement, inv=root.getScreenCTM().inverse()
 const get=id=>{
   const a=document.querySelectorAll('#'+CSS.escape(id))
   if(a.length!==1)throw Error('missing or ambiguous '+id)
   return a[0]
 }
 function xy(e,p){
   const v=new DOMPoint(p.x,p.y).matrixTransform(e.getScreenCTM()).matrixTransform(inv)
   if(!Number.isFinite(v.x)||!Number.isFinite(v.y))throw Error('nonfinite '+e.id)
   return [v.x,v.y]
 }
 function port(obj){
   const e=get(obj.id),b=e.getBBox()
   if(!(b.width>0&&b.height>0))throw Error('no area '+obj.id)
   return xy(e,{x:b.x+b.width*obj.anchor[0],y:b.y+b.height*obj.anchor[1]})
 }
 const e=get(row.id),n=e.getTotalLength(),s=getComputedStyle(e)
 if(!(n>0&&Number.isFinite(n)))throw Error('length '+e.id)
 const ends=[0,n].map(x=>xy(e,e.getPointAtLength(x)))
 const a=s.markerStart,b=s.markerEnd
 let marker=null,issues=[],distances=null
 const f=port(row.from),t=port(row.to)
 if((a==='none')===(b==='none'))issues.push('need exactly one marker')
 else{
   const start=a!=='none',url=start?a:b
   const m=url.match(/#([^"')]+)["']?\)$/)
   if(!m)throw Error('marker URL '+e.id)
   marker=decodeURIComponent(m[1])
   if(get(marker).localName!=='marker'||marker!==row.marker)issues.push('marker mismatch')
   const semantic=start?[ends[1],ends[0]]:ends
   distances=[f,t].map((p,i)=>Math.hypot(p[0]-semantic[i][0],p[1]-semantic[i][1]))
   distances.forEach((d,i)=>{if(d>row.tolerance)issues.push(['from','to'][i]+' distance')})
 }
 return {id:e.id,source:row.source,from:f,to:t,ends,distances,marker,issues}
}"""
def ports(svg,plan,out):
    rows=read(plan);seen=set()
    check(isinstance(rows,list) and rows,'empty ports')
    def valid(v):return type(v) in (float,int) and math.isfinite(v) and v>=0
    for r in rows:
        k=r['id'];check(k and k not in seen and r['source'] and isinstance(r['marker'],str) and r['marker'].strip() and valid(r['tolerance']),'connector '+k)
        seen.add(k)
        for side in ['from','to']:
            a=r[side]['anchor'];check(r[side]['id'] and len(a)==2 and all(valid(v) and v<=1 for v in a),'anchor '+k)
    with browser() as page:
        page.goto(uri(svg))
        result=[page.evaluate(measure,r) for r in rows]
    save(out,result)
    return int(any(r['issues'] for r in result))

