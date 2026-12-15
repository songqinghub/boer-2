"""Render a saved deck with local Office and raster tools. Use an empty destination."""
import argparse,os,subprocess,shutil,json
from shared import Path,save,reason

def find(names):
    return next((shutil.which(n) for n in names if shutil.which(n)),None)

def launch(argv):
    return subprocess.run(argv,capture_output=True,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

def pdf_step(src,dest,log):
    tool=find(['soffice','libreoffice','loffice'])
    if not tool:
        paths=['C:/Program Files/LibreOffice/program/soffice.exe','C:/Program Files (x86)/LibreOffice/program/soffice.exe',
               '/usr/bin/soffice','/usr/local/bin/soffice','/opt/libreoffice/program/soffice']
        tool=next((p for p in paths if Path(p).is_file()),None)
    pdf=dest/(src.stem+'.pdf')
    if tool:
        try:
            r=launch([tool,'--headless','--norestore','--convert-to','pdf','--outdir',str(dest),str(src.resolve())])
            log.append(dict(step='pdf',tool=tool,ok=pdf.exists(),returncode=r.returncode,note=r.stderr.decode(errors='replace')[:300]))
            if pdf.exists():return pdf
        except Exception as e:log.append(dict(step='pdf',tool=tool,ok=False,note=reason(e)))
    else:log.append(dict(step='pdf',tool='soffice',ok=False,note='not installed'))
    try:
        from win32com.client import Dispatch
        app=Dispatch('PowerPoint.Application')
        doc=app.Presentations.Open(str(src.resolve()),ReadOnly=True,WithWindow=False)
        try:doc.SaveAs(str(pdf.resolve()),32)
        finally:doc.Close()
        log.append(dict(step='pdf',tool='PowerPoint COM',ok=pdf.exists()))
        if pdf.exists():return pdf
    except Exception as e:log.append(dict(step='pdf',tool='PowerPoint COM',ok=False,note=reason(e)[:200]))

def raster(pdf,d,log):
    prefix=str(d/pdf.stem)
    for tool,args in [('pdftoppm',['-png','-r','110',str(pdf),prefix]),
            ('mutool',['draw','-o',prefix+'-page%d.png','-r','110',str(pdf)]),
            ('gs',['-sDEVICE=png16m','-r110','-o',prefix+'-page-%03d.png',str(pdf)])]:
        exe=shutil.which(tool)
        if not exe:continue
        try:
            r=launch([exe]+args)
            pics=sorted(str(f) for f in d.iterdir() if f.name.startswith(pdf.stem) and f.suffix=='.png')
            log.append(dict(step='png',tool=tool,returncode=r.returncode,ok=bool(pics),count=len(pics)))
            if pics:return pics,tool
        except Exception as e:log.append(dict(step='png',tool=tool,ok=False,note=reason(e)))
        break
    try:
        import fitz
        pics=[]
        with fitz.open(str(pdf)) as doc:
            for i,page in enumerate(doc,1):
                name=prefix+f'-page{i:02}.png'
                page.get_pixmap(dpi=110).save(name);pics.append(name)
        log.append(dict(step='png',tool='fitz',ok=bool(pics),count=len(pics)))
        return pics,'fitz'
    except Exception as e:
        log.append(dict(step='png',tool='fitz',ok=False,note=reason(e)));return [],None

def main():
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('pptx',type=Path)
    cli.add_argument('--outdir',type=Path);cli.add_argument('--log',type=Path)
    a=cli.parse_args();d=a.outdir or a.pptx.with_name(a.pptx.stem+'_previews')
    d.mkdir(parents=True,exist_ok=True)
    log=a.log or d/'render_log.json'
    if any(d.iterdir()):cli.error('use a fresh empty preview directory')
    steps=[];pdf=pdf_step(a.pptx,d,steps)
    images,tool=raster(pdf,d,steps) if pdf else ([],None)
    status='ok' if pdf and images else 'pdf_only_no_png' if pdf else 'no_renderer'
    result=dict(pdf=str(pdf) if pdf else None,pngs=images,png_tool=tool,sizes_bytes={'pdf':pdf.stat().st_size} if pdf else {})
    cross={'status':'no_pdf'}
    if pdf:
        try:
            from reconcile import rendered
            cross=dict(status='read',**rendered(a.pptx,pdf,images))
        except Exception as exc:cross=dict(status='unavailable',reason=reason(exc))
    save(log,dict(crosscheck=cross,pptx=str(a.pptx),outdir=str(d),steps=steps,status=status,result=result))
    print(json.dumps(dict(status=status,pdf=result['pdf'],pngs=len(images),log=str(log),counts_match=cross.get('counts_match'),review_pages=cross.get('review_pages')),ensure_ascii=False))
    return {'ok':0,'pdf_only_no_png':2,'no_renderer':3}[status]
if __name__=='__main__':raise SystemExit(main())
