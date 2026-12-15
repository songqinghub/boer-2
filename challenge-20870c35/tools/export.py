"""Render an actual deck and install a coherent set of previews."""
from support import *
import platform,sys,shutil,subprocess,importlib.metadata as meta

KEYS='claims_sources notes layout_text images_fonts export_consistency'.split()
LIMIT='Python projection cannot ensure Office themes, CJK glyphs, grouping, SmartArt, charts, fonts, wrapping or animation. Inspect actual pages.'
def discover():
    result=dict(os=platform.platform(),python=sys.version.split()[0])
    for k in ['soffice','libreoffice','pdftoppm']:result[k]=shutil.which(k)
    for k in ['python-pptx','Pillow','PyMuPDF']:
        try:result[k]=meta.version(k)
        except meta.PackageNotFoundError:result[k]=None
    return result

def verify(rows,n):
    if not isinstance(rows,list) or len(rows)!=n:raise ValueError('review length')
    for i,row in enumerate(rows,1):
        state=row['status'];checks=row['checks']
        if type(row['slide'])!=int or row['slide']!=i or not text(row['observations']) or state not in ('pass','unknown','fail'):
            raise ValueError(f'review slide {i}: order/status/observations')
        allowed={'pass','not_applicable'}
        if state!='pass':allowed.update(['fail','unknown'])
        if set(checks)!=set(KEYS) or set(checks.values())-allowed:raise ValueError(f'review slide {i}: invalid checks')

def run(command,commands):
    cmd=list(map(str,command));entry=dict(command=cmd);commands.append(entry)
    proc=subprocess.run(cmd,timeout=180,capture_output=True)
    entry.update(returncode=proc.returncode,stdout=proc.stdout.decode('utf8','replace')[-4000:],stderr=proc.stderr.decode('utf8','replace')[-4000:])
    if proc.returncode:raise RuntimeError(str(entry))

def com(source,target,commands):
    if sys.platform!='win32':raise OSError('PowerPoint requires Windows')
    import pythoncom,win32com.client
    pythoncom.CoInitialize()
    app=doc=None
    try:
        app=win32com.client.DispatchEx('PowerPoint.Application')
        prior=app.Presentations.Count
        commands.append(dict(command=['PowerPoint','SaveAs',32],version=app.Version))
        doc=app.Presentations.Open(str(source),ReadOnly=True,WithWindow=False)
        doc.SaveAs(str(target),32)
    finally:
        try:
            if doc is not None:doc.Close()
        finally:
            try:
                if app is not None and not app.Presentations.Count:app.Quit()
            finally:pythoncom.CoUninitialize()

def project(source,target,warnings):
    import pptx,fitz
    warnings.append(LIMIT)
    pr=pptx.Presentation(source)
    with fitz.open() as doc:
        doc.set_metadata(dict(title=source.stem,creationDate='D:20000101000000',modDate='D:20000101000000'))
        for i,s in enumerate(pr.slides,1):
            page=doc.new_page(width=pr.slide_width/12700,height=pr.slide_height/12700)
            page.draw_rect(page.rect,fill=(1,1,1),color=None)
            for obj in s.shapes:
                name=f'{i}: {obj.name}'
                def print_text(box,value,size):
                    if page.insert_textbox(box,value,fontname='helv',fontsize=size,color=(.08,)*3,align=0)<0:
                        warnings.append(name+' overflow')
                try:
                    x,y,w,h=[v/12700 for v in (obj.left,obj.top,obj.width,obj.height)]
                    if min(w,h)<=0:raise ValueError('invalid geometry')
                    rect=fitz.Rect(x,y,x+w,y+h)
                    if obj.shape_type==13:
                        page.insert_image(rect,stream=obj.image.blob,keep_proportion=True)
                        if any(getattr(obj,'crop_'+side) for side in ('left','right','top','bottom')):warnings.append(name+' verify crop')
                    elif obj.has_table:
                        t=obj.table;cw=w/len(t.columns);rh=h/len(t.rows)
                        for j,row in enumerate(t.rows):
                            for k,cell in enumerate(row.cells):print_text(fitz.Rect(x+k*cw,y+j*rh,x+(k+1)*cw,y+(j+1)*rh),cell.text,12)
                    elif obj.has_text_frame and obj.text.strip():
                        sizes=[f.size.pt for p in obj.text_frame.paragraphs for f in [p.font]+[r.font for r in p.runs] if f.size]
                        print_text(rect,obj.text,max(sizes,default=18))
                    elif obj.has_chart or obj.shape_type==6:warnings.append(name+' unsupported chart/group')
                except Exception as e:warnings.append(name+' '+str(e))
        doc.save(target,deflate=True)

def export(a):
    source=a.pptx.resolve();out=a.output_dir
    report=a.report or out/'render_report.json'
    protect_report(report,[source,a.review])
    tools=discover();commands=[];warnings=[]
    if report.resolve() in [(out/name).resolve() for name in ('result.json','talk_plan.json','qa.json','source_inventory.json','evidence_ledger.json','evidence_map.json','evidence_matrix.json','presentation.pptx','versions/change_log.jsonl')] or report.resolve() in [source,(out/'presentation.pdf').resolve()] or report.resolve().parent==(out/'previews').resolve() or (a.review and report.resolve()==a.review.resolve()):
        raise ValueError('unsafe report target')
    try:
        if not source.is_file():raise FileNotFoundError(source)
        if a.review:
            rows=read(a.review)['slides'];verify(rows,a.expected_slides)
        else:rows=[dict(slide=i+1,status='unknown',observations='Page count checked; visual review pending.',checks={k:'pass' if k=='export_consistency' else 'unknown' for k in KEYS}) for i in range(a.expected_slides)]
        engine=a.exporter;exe=a.soffice or tools['soffice'] or tools['libreoffice']
        if engine=='auto':engine='libreoffice' if exe else 'python'
        with staging(out) as tmp:
            pdf=tmp/'presentation.pdf'
            if engine=='python':
                commands.append(dict(command=['python-pptx','PyMuPDF',str(source)]));project(source,pdf,warnings)
            elif engine=='powerpoint':com(source,pdf,commands)
            else:
                if not exe:raise FileNotFoundError('LibreOffice')
                run([exe,'--headless','-env:UserInstallation='+(tmp/'profile').resolve().as_uri(),'--convert-to','pdf','--outdir',tmp.resolve(),source],commands)
                actual=tmp/(source.stem+'.pdf')
                if actual!=pdf:actual.replace(pdf)
            if not pdf.read_bytes().startswith(b'%PDF-'):raise ValueError('bad PDF')
            if tools['pdftoppm']:
                run([tools['pdftoppm'],'-png','-r',a.dpi,pdf,tmp/'image'],commands)
                pages=sorted(tmp.glob('image-*.png'),key=lambda p:int(p.stem.split('-')[-1]))
            else:
                import fitz
                commands.append(dict(command=['PyMuPDF','get_pixmap',a.dpi]));pages=[]
                with fitz.open(pdf) as doc:
                    for i,p in enumerate(doc):
                        dest=tmp/f'image-{i}.png';p.get_pixmap(dpi=a.dpi,alpha=False).save(dest);pages.append(dest)
            if len(pages)!=a.expected_slides or not all(f.stat().st_size for f in pages):raise ValueError(f'actual pages {len(pages)}, expected {a.expected_slides}')
            files=[f'previews/slide-{i+1:03}.png' for i in range(len(pages))]
            status='pass' if all(r['status']=='pass' for r in rows) else 'review_required'
            info=dict(status=status,exporter=engine,tools=tools,commands=commands,warnings=sorted(set(warnings)),pptx_sha256=digest(source),pdf_sha256=digest(pdf),pdf=pdf.name,previews=files,slides=rows,limitations=LIMIT if engine=='python' else 'Check actual fonts and final slide fidelity.')
            write(tmp/'summary',info)
            batch=[(pdf,out/pdf.name),(tmp/'summary',report)]+[(p,out/f) for p,f in zip(pages,files)]
            batch.extend((None,p) for p in (out/'previews').glob('*.png') if p.relative_to(out).as_posix() not in files)
            if any(p.resolve()==source for _,p in batch):raise ValueError('would overwrite original')
            commit(batch)
        print(status,engine)
        return int(a.require_reviewed and status!='pass')
    except Exception as exc:
        write(report,dict(status='fail',errors=[str(exc)],tools=tools,commands=commands,slides=[]));raise

def main():
    p=ArgumentParser(description=__doc__)
    required(p,'pptx','output-dir')
    p.add_argument('--expected-slides',required=True,type=positive)
    p.add_argument('--exporter',choices=['auto','libreoffice','powerpoint','python'],default='auto')
    for k in ['soffice','review','report']:p.add_argument('--'+k,type=Path)
    p.add_argument('--dpi',type=int,default=144)
    p.add_argument('--require-reviewed',action='store_true')
    a=p.parse_args()
    if a.dpi<72:p.error('dpi >= 72')
    try:return export(a)
    except Exception as exc:print(str(exc),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
