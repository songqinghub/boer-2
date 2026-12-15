"""Inspect real Office output; warnings require inspection of the preview."""
import fitz,shutil,tempfile,subprocess,os
from PIL import Image,ImageDraw
from deck_ir import need,write
from pptx import Presentation
from template_geometry import geometry

def render(src,dst):
    exe=shutil.which('soffice.com' if os.name=='nt' else 'soffice') or shutil.which('libreoffice')
    need(exe,'missing office renderer')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as path:
        from pathlib import Path
        tmp=Path(path)
        subprocess.run([exe,'-env:UserInstallation='+(tmp/'profile').as_uri(),'--headless','--convert-to','pdf','--outdir',path,str(src)],timeout=135,check=True,capture_output=True)
        shutil.copyfile(tmp/(src.stem+'.pdf'),dst)

def inspect(pdf,deck,work):
    work.mkdir(parents=True,exist_ok=True)
    prs=Presentation(str(deck))
    issues=[]
    fonts=set()
    with fitz.open(pdf) as doc:
        need(len(doc)==len(prs.slides),'PDF count')
        sheet=Image.new('RGB',(800,315*((len(doc)+1)//2)),'#CBD5E1')
        for i,page in enumerate(doc):
            sl=prs.slides[i]
            pr=page.rect
            sx,sy=pr.width/prs.slide_width.pt,pr.height/prs.slide_height.pt
            zones=geometry(prs,sl.slide_layout)['protected']
            lines=[]
            textblocks=page.get_text('dict',flags=fitz.TEXTFLAGS_TEXT)['blocks']
            def issue(kind,text,b,z=None,level='review'):
                issues.append(dict(page=i+1,type=kind,object=text[:80],bbox=list(b),protected=z,severity=level,fixed=False))
            for block in textblocks:
                for line in block.get('lines',[]):
                    spans=line['spans']
                    txt=''.join(s['text'] for s in spans).strip()
                    if not txt:continue
                    b=fitz.Rect(line['bbox'])
                    fs=max(s['size'] for s in spans)
                    fonts.update(s['font'] for s in spans)
                    if '\ufffd' in txt or '□' in txt:issue('glyph',txt,b)
                    edge=min(pr.width,pr.height)*.0025
                    if not (pr+(edge,edge,-edge,-edge)).contains(b):issue('page_edge',txt,b)
                    for z in zones:
                        if txt==z.get('text') or (z['kind']=='footer/header' and txt.isdigit()):continue
                        l,t,r,h=z['box']
                        hit=b&fitz.Rect(l*sx,t*sy,r*sx,h*sy)
                        if hit.width>fs*.45 and hit.height>fs*.28:issue('protected',txt,b,z)
                    for a,f,other in lines:
                        hit=b&a
                        if hit.height>min(fs,f)*.48 and hit.width>min(fs,f)*.6:
                            issue('line_overlap',txt+' / '+other,b)
                    lines.append((b,fs,txt))
            images=page.get_image_info()
            for im in images:
                b=fitz.Rect(im['bbox'])
                if not (pr+(-1,-1,1,1)).contains(b):issue('picture_crop','image',b)
            for shape in sl.shapes:
                if shape.has_chart or shape.shape_type==13:
                    from template_geometry import box
                    b=fitz.Rect(box(shape))
                    if not (fitz.Rect(0,0,prs.slide_width.pt,prs.slide_height.pt)+(-1,-1,1,1)).contains(b) or any(getattr(shape,'crop_'+k,0) for k in ['left','top','right','bottom']):
                        issue('asset_clip',shape.name,b)
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        for run in para.runs:
                            if run.text.strip() and run.font.name and not any(run.font.name.lower().replace(' ','') in s['font'].lower().replace(' ','') for b in textblocks for l in b.get('lines',[]) for s in l['spans']):
                                issue('font_fallback',run.font.name,pr)
                                break
            if sl.shapes.title is not None:
                import re
                normal=lambda t:re.sub(r'\s+','',t)
                title=sl.shapes.title.text
                if normal(title) not in normal(page.get_text()):issue('title_clipped',title,pr)
            pix=page.get_pixmap(dpi=150,alpha=False)
            image=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
            image.save(work/f'{i+1:03}.png')
            if not lines and not images and not page.get_drawings():issue('blank','page',pr,level='error')
            image.thumbnail((390,286))
            x,y=i%2*400,i//2*315
            sheet.paste(image,(x+4,y+4))
            ImageDraw.Draw(sheet).text((x+5,y+290),str(i+1),fill='black')
        sheet.save(work/'overview.png')
    out=dict(issues=issues,fonts=sorted(fonts),pages=len(prs.slides))
    write(work/'geometry.json',out)
    return out
