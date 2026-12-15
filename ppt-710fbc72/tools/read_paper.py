"""Extract PDF images and metadata. Only the Poppler route writes paper_text.txt."""
import argparse,json,subprocess,shutil,tempfile
from shared import Path,save,reason

def images(pdf,d,minimum):
    import fitz
    pages=[];total=0
    (d/'figures').mkdir(exist_ok=True)
    with fitz.open(pdf) as doc:
        for i,page in enumerate(doc,1):
            pics=[]
            for j,image in enumerate(page.get_images(full=True),1):
                try:
                    pix=fitz.Pixmap(doc,image[0])
                    w,h=pix.width,pix.height
                    if min(w,h)<minimum:continue
                    if pix.n-pix.alpha>3:pix=fitz.Pixmap(fitz.csRGB,pix)
                    total+=1
                    path=f'figures/fig_p{i}_{j}.png'
                    pix.save(str(d/path))
                    pics.append(dict(file=path,w=w,h=h,page=i))
                except Exception as exc:print(i,j,reason(exc))
            pics.sort(key=lambda f:-f['w']*f['h'])
            pages.append(dict(page=i,chars=len(page.get_text('text')),images=pics))
    return dict(ok=True,tool='pymupdf',pages=len(pages),text_file='paper_text.txt',pages_meta=pages,
                figures_total=total,scanned=bool(pages) and all(p['chars']<40 for p in pages))

def extract(pdf,d,minimum):
    d.mkdir(parents=True,exist_ok=True)
    try:return images(pdf,d,minimum)
    except Exception as exc:note=reason(exc)
    try:
        path=d/'paper_text.txt'
        if path.exists():raise FileExistsError('use a fresh directory to avoid stale text')
        tool=shutil.which('pdftotext')
        if not tool:raise FileNotFoundError('pdftotext')
        subprocess.run([tool,'-layout',pdf,str(path)],check=True,timeout=120)
        txt=path.read_text('utf8',errors='replace')
        n=txt.count('\f')+1
        return dict(ok=True,tool='pdftotext',pages=n,text_file=path.name,pages_meta=[],figures_total=0,
                    scanned=len(txt)<400 and n<=3,note='text only; '+note)
    except Exception as exc:return dict(ok=False,error=note+'; '+reason(exc))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pdf');p.add_argument('--outdir',type=Path,default=Path('extracted'));p.add_argument('--min-size',type=int,default=180)
    a=p.parse_args();info=extract(a.pdf,a.outdir,a.min_size)
    save(a.outdir/'manifest.json',info)
    print(json.dumps({**{k:v for k,v in info.items() if k!='pages_meta'},'figures':info.get('figures_total'),'outdir':str(a.outdir)},ensure_ascii=False))
    raise SystemExit(0 if info['ok'] else 4)
