"""Geometry in PDF points. Rendering completeness comes from the independent export check."""
from opc import *
from probe_template import get_keepout_zones

def overlap(a,b):
    x=max(0,min(a[2],b[2])-max(a[0],b[0]))
    y=max(0,min(a[3],b[3])-max(a[1],b[1]))
    return x*y/max(1,min((z[2]-z[0])*(z[3]-z[1]) for z in (a,b)))

def rect(box):
    x,y,w,h=box
    return [x/PT,y/PT,(x+w)/PT,(y+h)/PT]

def audit_pdf(folder,check,spec,render,cfg):
    errors=list(render['errors']);review=list(render['review']);pages=[]
    try:
        import fitz
        from PIL import Image,ImageStat
        with fitz.open(folder/'deck.pdf') as pdf:
            if len(pdf)!=check['count']:errors.append('PDF page count')
            for i,page in enumerate(pdf):
                v=check['pages'][i] if i<len(check['pages']) else {}
                png='previews/page-%03d.png'%(i+1)
                rows=[];issues=[];images=[]
                pages.append(dict(number=i+1,slide_id=v.get('id'),screenshot=png,manual='pending',issues=issues,text=rows,images=images,size=list(page.rect)))
                def issue(category,actual,hard=False):
                    issues.append(dict(category=category,actual=actual,severity='error' if hard else 'review'))
                    (errors if hard else review).append(f'page {i+1}: {category}')
                if not (folder/png).is_file():issue('missing preview',png,True)
                else:
                    with Image.open(folder/png) as im:
                        if ImageStat.Stat(im.convert('L')).stddev[0]<.45:issue('blank preview',png,True)
                if not v:issue('unexpected page',i+1,True);continue
                zones=[rect(z['box']) for z in get_keepout_zones(spec,v['layout'])]
                tables=[rect(s['box']) for s in v['shapes'] if s['kind']=='tbl' and s['box']]
                for block in page.get_text('dict',flags=fitz.TEXTFLAGS_TEXT)['blocks']:
                    for line in block.get('lines',[]):
                        spans=line['spans'];txt=''.join(s['text'] for s in spans).strip()
                        if not txt:continue
                        b=line['bbox'];r=dict(text=txt,box=b,fonts=sorted(set(s['font'] for s in spans)),sup=any(s['flags']&1 for s in spans))
                        if not page.rect.contains(fitz.Rect(b)):issue('text beyond page',r)
                        if any(overlap(b,z)>cfg.get('zone',.22) for z in zones):issue('decoration conflict',r)
                        for q in rows:
                            if q['sup'] or r['sup']:continue
                            t=q['box'];ratio=overlap(b,t)
                            inside=any(overlap(b,z)>.9 and overlap(t,z)>.9 for z in tables)
                            if ratio>cfg.get('table' if inside else 'text',.55 if inside else .30):
                                issue('text collision',[r,q,ratio])
                        rows.append(r)
                if not rows:issue('no text layer',i+1)
                for item in page.get_image_info():
                    b=item['bbox'];ratio=(b[2]-b[0])/max(.001,b[3]-b[1])
                    images.append(dict(box=b,pixels=[item['width'],item['height']]))
                    if abs(ratio*item['height']/max(item['width'],1)-1)>cfg.get('aspect',.06):issue('check image crop or aspect',images[-1])
                for name in cfg.get('required_fonts',[]):
                    if not any(name.replace(' ','').lower() in f.replace(' ','').lower() for r in rows for f in r['fonts']):issue('font not observed',name)
    except Exception as exc:errors.append('PDF geometry incomplete: '+str(exc)[:180])
    data=dict(status='fail' if errors else 'review' if review else 'pass',errors=errors,review=review,pages=pages,manual='pending')
    dump(folder/'pdf_audit.json',data)
    return data
