from base import *
from datetime import datetime,timezone

def artifact(path):
    p=Path(path);ok=p.is_file()
    return dict(path=str(p),filename=p.name,exists=ok,size_bytes=p.stat().st_size if ok else 0,sha256=digest(p) if ok else None)

def result(a):
    def read(p):return load(p) if p and Path(p).is_file() else {}
    case=load(a.case_json)
    prov,change,mapping,audit,extra=map(read,[a.provenance_json,a.changelog_json,a.data_mapping_json,a.audit_json,a.extra_fields_json])
    edit=list(map(artifact,a.editable_source));exports=list(map(artifact,a.export_file))
    def first(items,ext):return next((x['path'] for x in items if x['exists'] and x['filename'].lower().endswith(ext)),None)
    missing=[x['path'] for x in edit+exports if not x['exists']]
    out=dict(schema_version=V,case_id=a.case_id or case.get('case_id') or case.get('id') or 'unknown-case',
             status='partial' if missing and a.status=='completed' else a.status,generated_at_utc=datetime.now(timezone.utc).isoformat(),summary=a.summary,
             editable_source=dict(files=edit,primary_svg=first(edit,'.svg')),
             exports=dict(files=exports,pdf=first(exports,'.pdf'),png=first(exports,'.png'),audit_status=audit.get('overall_status'),audit_path=a.audit_json),
             provenance_and_changes=dict(provenance_map_path=a.provenance_json,element_count=len(prov.get('elements',[])),sources=prov.get('sources',[]),change_log_path=a.changelog_json,change_summary=change.get('summary'),data_mapping_path=a.data_mapping_json,data_legend_verified=mapping.get('legend_bijection_verified')),
             uncertainties=a.uncertainty+['Missing: '+p for p in missing]+prov.get('uncertainties',[]))
    out.update(extra)
    contract=case.get('output_contract',{})
    keys=contract.get('required_fields') or contract.get('fields') or [k for k in contract if k not in ('description','schema','required_fields','fields')] if isinstance(contract,dict) else contract
    if keys:
        expected=list(map(str,keys))
        out['output_contract_check']=dict(expected_keys=expected,missing_keys=[k for k in expected if k not in out])
    save(a.out,out)
    return out,int(bool(missing))

def fitz_source(src):
    """MuPDF can drop stroke-dasharray. Expand simple strokes only on the export copy."""
    import fitz
    doc=tree(src);changed=False
    for n in doc.iter():
        if tag(n) not in ('line','path') or not n.get('stroke-dasharray') or any(k in n.attrib for k in ('style','stroke-dashoffset','marker-mid','marker-end','marker-start')):continue
        try:
            dash=list(map(float,re.split(r'[\s,]+',n.get('stroke-dasharray').strip())))
            if not dash or min(dash)<.1 or not all(math.isfinite(x) for x in dash):continue
            if len(dash)%2:dash*=2
            if tag(n)=='line':a,b,c,d=[float(n.get(k,'0')) for k in ('x1','y1','x2','y2')];pts=[(a,b),(c,d)]
            else:
                raw=n.get('d','').strip()
                if n.get('fill')!='none' or not re.fullmatch(r'M[\d., +\-]+[LQ][\d., +\-]+',raw):continue
                values=list(map(float,re.split(r'[\s,]+',re.sub('[MLQ]',' ',raw).strip())))
                if 'Q' in raw:
                    a,b,u,v,c,d=values
                    pts=[((1-t)**2*a+2*t*(1-t)*u+t*t*c,(1-t)**2*b+2*t*(1-t)*v+t*t*d) for t in (j/96 for j in range(97))]
                else:a,b,c,d=values;pts=[(a,b),(c,d)]
            length=sum(math.dist(i,j) for i,j in zip(pts,pts[1:]))
            if not 0<length/min(dash)<50000:continue
        except ValueError:continue
        rem=dash[0];j=0;pieces=[];pen=False
        for (x,y),(u,v) in zip(pts,pts[1:]):
            length=math.hypot(u-x,v-y);s=0
            def pos(t):return '%.4f,%.4f'%(x+(u-x)*t/length,y+(v-y)*t/length)
            while s<length-1e-9:
                step=min(length-s,rem)
                if not j%2:
                    if not pen:pieces.append('M'+pos(s))
                    pieces.append('L'+pos(s+step));pen=True
                else:pen=False
                s+=step;rem-=step
                if rem<1e-9:j=(j+1)%len(dash);rem=dash[j]
        if pieces:
            n.tag='{'+SVG+'}path'
            for k in ['x1','x2','y1','y2','stroke-dasharray']:n.attrib.pop(k,None)
            n.set('fill','none');n.set('d',' '.join(pieces));changed=True
    return fitz.open('svg',xml(doc)) if changed else fitz.open(src)

def export(ext,src,out,dpi,pdf=None,png=None):
    from importlib.util import find_spec
    attempts=[]
    out.parent.mkdir(exist_ok=True,parents=True)
    methods={'pdf':['rsvg-convert','inkscape','cairosvg','chromium','chromium-browser','google-chrome','fitz','libreoffice','soffice'],
             'png':['rsvg-convert','inkscape','cairosvg','fitz','pdftoppm'],
             'tiff':['PIL'],'eps':['inkscape','pdftops','gs','gswin64c']}[ext]
    for tool in methods:
        exe=shutil.which(tool)
        if tool in ('fitz','cairosvg','PIL'):
            if not find_spec(tool):continue
        elif not exe:continue
        try:
            with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
                dest=Path(tmp)/('output.'+ext)
                if tool=='rsvg-convert':
                    command([exe,'-f',ext,'-o',dest]+(['-z',f'{max(1,dpi/96):.3f}'] if ext=='png' else [])+[src])
                elif tool=='inkscape':
                    command([exe,src,'--export-type='+ext,'--export-filename='+str(dest),'--export-dpi='+str(dpi)])
                elif tool=='cairosvg':
                    import cairosvg
                    if ext=='png':cairosvg.svg2png(url=str(src),write_to=str(dest),scale=max(1,dpi/96))
                    else:cairosvg.svg2pdf(url=str(src),write_to=str(dest))
                elif tool in ('chromium','chromium-browser','google-chrome'):
                    root=tree(src).getroot()
                    if any(tag(n) in ('script','foreignObject') or any(k.startswith('on') for k in n.attrib) for n in root.iter()):raise ValueError('Active SVG')
                    w=root.get('width','800px');h=root.get('height','600px')
                    if number(w):w+='px'
                    if number(h):h+='px'
                    page=Path(tmp)/'print.html'
                    save(page,'<!doctype html><meta charset="utf-8"><style>@page{size:'+w+' '+h+';margin:0}body{margin:0}svg{display:block}</style>'+xml(root).decode().split('?>',1)[1])
                    command([exe,'--headless','--disable-gpu','--no-pdf-header-footer','--user-data-dir='+str(Path(tmp)/'profile'),'--print-to-pdf='+str(dest),page.as_uri()],30)
                elif tool=='fitz':
                    import fitz
                    with (fitz.open(pdf) if ext=='png' and pdf else fitz_source(src)) as doc:
                        if ext=='pdf':dest.write_bytes(doc.convert_to_pdf())
                        else:doc[0].get_pixmap(dpi=dpi).save(str(dest))
                elif tool in ('libreoffice','soffice'):
                    command([exe,'-env:UserInstallation='+(Path(tmp)/'user').as_uri(),'--headless','--convert-to','pdf','--outdir',tmp,src],60)
                    dest=Path(tmp)/(src.stem+'.pdf')
                elif tool=='PIL':
                    from PIL import Image
                    if not png:raise ValueError('Missing PNG')
                    with Image.open(png) as im:im.convert('RGB').save(dest,compression='tiff_lzw',dpi=(dpi,dpi))
                elif not pdf:raise ValueError('Missing PDF')
                elif tool=='pdftoppm':command([exe,'-singlefile','-r',dpi,'-png',pdf,dest.with_suffix('')])
                elif tool=='pdftops':command([exe,'-eps',pdf,dest])
                else:command([exe,'-dBATCH','-dNOPAUSE','-sDEVICE=eps2write','-sOutputFile='+str(dest),pdf])
                if not dest.is_file() or dest.stat().st_size<=200:raise ValueError('Missing or too small')
                if ext=='png':
                    from PIL import Image
                    with Image.open(dest) as im:
                        im.load()
                        if not im.info.get('dpi') or abs(im.info['dpi'][0]-dpi)>.5:
                            im.save(Path(tmp)/'dpi.png',dpi=(dpi,dpi));dest=Path(tmp)/'dpi.png'
                if ext=='pdf':
                    if not dest.read_bytes().startswith(b'%PDF-'):raise ValueError('Not PDF')
                    if find_spec('fitz'):
                        import fitz
                        with fitz.open(dest) as check:
                            if not len(check):raise ValueError('Empty PDF')
                save(out,dest.read_bytes())
            attempts.append(dict(backend=tool,success=True))
            return dict(ok=True,backend=tool,attempts=attempts)
        except Exception as e:attempts.append(dict(backend=tool,success=False,error=str(e)))
    return dict(ok=False,backend=None,attempts=attempts,error='No successful backend')

def check(ok,level='WARN',**detail):return dict(status='PASS' if ok else level,**detail)
def svg_checks(src,preset):
    try:root=tree(src).getroot()
    except Exception as e:return {'svg_xml_valid':check(False,'FAIL',error=str(e))},{}
    view=[];err=''
    try:view=list(map(float,re.split(r'[\s,]+',root.get('viewBox','').strip())))
    except ValueError as e:err=str(e)
    valid=len(view)==4 and min(view[2:])>0
    c={'svg_xml_valid':check(valid,viewBox=view,error=err)}
    items=list(root.iter());texts=[n for n in items if tag(n)=='text' and text(n)]
    groups=[n for n in root if tag(n)=='g' and n.get('id')]
    raster=sum(tag(n)=='image' for n in items)
    c.update(editable_text_present=check(texts,'FAIL',count=len(texts)),semantic_layers_present=check(len(groups)>=2,count=len(groups)),no_raster_fake=check(not raster,count=raster),
             provenance_traceability=check(any(tag(n)=='metadata' or n.get('data-source-ref','').strip() for n in items)))
    outside=[];nodes={};overlap=[]
    def box(n):
        vals=[number(n.get(k)) for k in ['x','y','width','height']]
        return vals if None not in vals else None
    if valid:
        u,v,W,H=view
        for n in items:
            if tag(n)!='rect' or n.get('id')=='canvas-bg' or any(o.get('transform') or (tag(o)=='svg' and o!=root) for o in [n,*n.iterancestors()]):continue
            b=box(n)
            if not b:continue
            x,y,w,h=b
            if min(x-u,y-v,u+W-x-w,v+H-y-h)<-3:outside.append(n.get('id') or b)
    for g in groups:
        if g.get('id')!='layer-nodes':continue
        for j,n in enumerate(g):
            if tag(n)!='g':continue
            first=next((r for r in n if tag(r)=='rect'),None)
            if first is None or not box(first):continue
            k=n.get('id',str(j));b=box(first)
            for old,ob in nodes.items():
                if min(boxover(b,ob))>1:overlap.append([k,old])
            nodes[k]=b
    def minimum(ns,k):
        vals=[]
        for n in ns:
            match=re.match(r'\s*([-+.\d]+)',n.get(k,''))
            if match and number(match[1]) is not None and (k=='font-size' or number(match[1])>0):vals.append(float(match[1]))
        return min(vals,default=None)
    f=minimum([n for n in items if tag(n)=='text'],'font-size');sw=minimum(items,'stroke-width')
    c.update(bbox_within_viewbox=check(not outside,'FAIL',outside=outside,view_available=valid),node_overlap_check=check(not overlap,'FAIL',pairs=overlap),
             font_compliance=check(f is not None and f>=preset[2],minimum=f),stroke_width_compliance=check(sw is not None and sw>=preset[3],minimum=sw),
             legend_presence=check(any('legend' in n.get('id','').lower() for n in items)))
    return c,dict(viewBox=view,width=root.get('width'),height=root.get('height'),texts=len(texts),layers=len(groups),min_font=f,min_stroke=sw)

def raster(path):
    if not path:return check(False,'FAIL',error='Missing PNG'),check(False,error='No grayscale')
    try:
        from PIL import Image
        import numpy as np
        with Image.open(path) as im:
            w,h=im.size;data=np.asarray(im.convert('RGB'));m=data.min(axis=2)
            ink=float((m<248).mean())
            border=sum(int((a<220).sum()) for a in [m[:2],m[-2:],m[:,:2],m[:,-2:]])
            png=check(ink>=.002 and w>=300 and h>=150 and border<=max(20,int(.01*(w+h))),'FAIL' if ink<.002 else 'WARN',width=w,height=h,ink=ink,dark_border=border,dpi=im.info.get('dpi'),mode=im.mode,bytes=path.stat().st_size)
            Y=data@np.array([.299,.587,.114])
            fg=Y[Y<245]
            if len(fg)<100:return png,check(False,pixels=len(fg))
            q=np.percentile(fg,[5,50,95]).tolist()
            span=round(q[2]-q[0],1);dark=float((fg<115).mean())
            return png,check(span>=75 and dark>=.01,percentiles=q,span=span,dark_ratio=dark)
    except Exception as e:return check(False,error=str(e)),check(False,error=str(e))
def pdf_check(path,preset):
    if not path:return check(False,'FAIL',error='Missing PDF')
    try:
        import fitz
        with fitz.open(path) as d:
            if not len(d):return check(False,'FAIL',pages=0)
            p=d[0];w,h=[round(x*25.4/72,1) for x in (p.rect.width,p.rect.height)]
            count=len(p.get_text().strip())
            return check(count and w<=preset[0]+8 and h<=preset[1]+8,width_mm=w,height_mm=h,pages=len(d),characters=count,backend='fitz')
    except Exception as e:
        try:
            data=command(['pdftotext',path,'-'])
            return check(bool(data.strip()),backend='pdftotext',dimensions='unknown',characters=len(data.strip()))
        except Exception:return check(False,error=str(e))
def audit(a):
    src=Path(a.svg).resolve()
    preset=PRE.get(a.preset,PRE['elsevier_ga'])[:]
    if a.width_mm:preset[0]=a.width_mm
    checks,metrics=svg_checks(src,preset)
    files={'svg':str(src)};methods={}
    for ext in ('pdf','png','tiff','eps'):
        path=getattr(a,'out_'+ext)
        if not path and ext in ('eps','tiff'):continue
        dest=Path(path).resolve() if path else src.with_suffix('.'+ext)
        if str(dest) in files.values() or dest==src:raise ValueError('Output path collision')
        if a.skip_export and ext in ('pdf','png'):
            methods[ext]=dict(skipped=True,ok=dest.is_file())
        else:methods[ext]=export(ext,src,dest,a.dpi,files.get('pdf'),files.get('png'))
        files[ext]=str(dest) if methods[ext]['ok'] else None
    png,gray=raster(Path(files['png']) if files['png'] else None)
    checks.update(png_visual_sanity=png,grayscale_contrast_sanity=gray,pdf_vector_sanity=pdf_check(files['pdf'],preset))
    states={i['status'] for i in checks.values()}
    state='FAIL' if 'FAIL' in states else 'PASS_WITH_WARNINGS' if 'WARN' in states else 'PASS'
    out=dict(schema_version=V,overall_status=state,journal_preset=a.preset,files=files,export_backends=methods,svg_metrics=metrics,checks=checks)
    save(a.out_audit,out)
    return out,int(state=='FAIL')

