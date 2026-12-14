"""Adapted from local round-158255/B _visibility. Layout and output checks for Canvas figures. All positions are local to each format."""
import math
import re
import xml.etree.ElementTree as ET


def flatten(points, depth=0):
    # Bound deviation from the chord at matching parameters by the largest
    # control point residual. Recursive subdivision also handles backtracking.
    a,b = points[0],points[-1]
    n=len(points)-1
    if n==1 or depth>=12 or all(
        math.hypot(*(p[j]-a[j]-(b[j]-a[j])*i/n for j in (0,1)))<=.20
        for i,p in enumerate(points[1:-1],1)):
        yield b
        return
    left,right=[a],[b]
    while len(points)>1:
        points=[((x+u)*.5,(y+v)*.5) for (x,y),(u,v) in zip(points,points[1:])]
        left.append(points[0])
        right.append(points[-1])
    yield from flatten(left,depth+1)
    yield from flatten(right[::-1],depth+1)


def poly(d):
    # The Canvas emitter writes explicit uppercase absolute commands, one subpath.
    tokens=re.findall(r'[A-Za-z]|[-+]?(?:\d*\.?\d+)(?:[Ee][-+]?\d+)?',d)
    i=0
    line=[]
    while i<len(tokens):
        cmd=tokens[i]
        i+=1
        count={'M':1,'L':1,'Q':2,'C':3}.get(cmd)
        if not count or (cmd=='M')==bool(line) or i+count*2>len(tokens):
            raise ValueError('unsupported path')
        pts=[(float(tokens[j]),float(tokens[j+1])) for j in range(i,i+2*count,2)]
        i+=count*2
        if not line:
            line=pts
        else:
            line.extend(flatten([line[-1]]+pts))
    if len(line)<2:
        raise ValueError('empty path')
    return line


def bottom(y, paths, boxes):
    for _,_,fallback,_,d,sw,_ in paths:
        try:
            points=poly(d)
        except ValueError:
            points=fallback
        y=max(y,max(p[1] for p in points)+max(9,sw*.5+1))
    return max([y]+[by+h for bx,by,w,h in boxes])


def hits(line,rect):
    # Clip all short segments to the inner rectangle. Exclude border-only
    # tangencies. Corners are rounded on the standard legend.
    x,y,w,h = (float(rect.get(k)) for k in ('x','y','width','height'))
    for p,q in zip(line,line[1:]):
        a,b=0.,1.
        for start,end,left,right in zip(p,q,(x+3,y+3),(x+w-3,y+h-3)):
            if start==end:
                if not left<=start<=right:
                    a,b=1.,0.
                    break
                continue
            u,v=sorted(((left-start)/(end-start),(right-start)/(end-start)))
            a,b=max(a,u),min(b,v)
        if b>a:
            return True
    return False


def covered(text):
    root=ET.fromstring(text)
    panel=root.find(".//*[@id='auto-legend']")
    layer=root.find(".//*[@id='layer-edges']")
    if panel is None or layer is None:
        return [],[]
    box=panel.find('{*}rect')
    if box is None or any(o.get('transform') for o in (root,panel,box,layer)):
        return [],['legend transform']
    problems,manual=[],[]
    for g in layer:
        if not g.get('data-polarity'):
            continue
        path=g.find('{*}path')
        if path is None or path.get('transform') or g.get('transform'):
            manual.append(g.get('id','edge'))
            continue
        try:
            if hits(poly(path.get('d','')),box):
                problems.append(g.get('id','edge'))
        except (TypeError,ValueError):
            manual.append(g.get('id','edge'))
    return problems,manual


def pdf_checks(pdf):
    import fitz
    clashes=[]
    pages=[]
    words=0
    with fitz.open(str(pdf)) as doc:
        for index,page in enumerate(doc,1):
            pages.append((page.rect.width,page.rect.height))
            active=[]
            # Compare rendered word boxes, discard ordinary leading and kerning.
            for w in sorted(page.get_text('words'),key=lambda z:z[0]):
                x,y,r,b,txt=w[:5]
                if not txt.strip() or r-x<1 or b-y<2:
                    continue
                words+=1
                active=[p for p in active if p[2]>x]
                for p in active:
                    if w[5:7]==p[5:7]:
                        continue
                    dx=min(p[2],r)-x
                    dy=min(p[3],b)-max(p[1],y)
                    if dx<2 or dy<.58*min(b-y,p[3]-p[1]):
                        continue
                    overlap=dx*dy/min((b-y)*(r-x),(p[3]-p[1])*(p[2]-p[0]))
                    if overlap>=.34 and len(clashes)<10:
                        clashes.append([index,p[4][:24],txt[:24],round(overlap,2),round(x),round(y)])
                active.append(w)
    return dict(page_points=pages,words=words,overlaps=clashes)


def raster_checks(png, pages):
    from PIL import Image
    with Image.open(png) as im:
        w,h=im.size
        value={'size':[w,h],'border_ink':[]}
        if len(pages)==1 and min(pages[0])>0:
            value['dpi_from_pdf']=[round(72*v/s,1) for v,s in zip(im.size,pages[0])]
        for side,area in [('top',(0,0,w,1)),('bottom',(0,h-1,w,h)),
                          ('left',(0,0,1,h)),('right',(w-1,0,w,h))]:
            stripe=im.crop(area).convert('RGBA')
            pix=[a>=128 and (r+g+b)<555 for r,g,b,a in stripe.getdata()]
            if sum(pix)<.60*len(pix) and '11111' in ''.join('1' if v else '0' for v in pix):
                value['border_ink'].append(side)
    return value



def diagnose(text,pdf,png,fonts=()):
    """Report measured coordinates. Border ink and font substitutions need visual review."""
    findings=[]
    def add(name,action,uid=None,box=None):
        findings.append(dict(issue_type=name,element_id=uid,panel_id=None,source_file=None,
                             page_or_region=1 if box else None,svg_bbox=None,pdf_bbox=box,
                             severity='warning',suggested_action=action))
    try:
        for uid in covered(text)[0]:
            add('legend_overlap','Move the legend away from the relation.',uid)
        import fitz
        with fitz.open(str(pdf)) as doc:
            page=doc[0]
            for block in page.get_text('dict',flags=0,clip=fitz.INFINITE_RECT())['blocks']:
                for line in block.get('lines',[]):
                    for span in line['spans']:
                        box=span['bbox']
                        if not page.rect.contains(fitz.Rect(box)):
                            add('pdf_bounds','Inspect text outside the page.',box=box)
                        if fonts and not any(f.lower() in span['font'].lower() for f in fonts):
                            add('font_substitution','Verify fallback font '+span['font'],box=box)
                        if len(findings)>=16:break
            size=(page.rect.width,page.rect.height)
        for side in raster_checks(png,[size])['border_ink']:
            add('png_border','Inspect clipping on the '+side+' edge.')
    except Exception as exc:
        add('manual_export_review',str(exc)[:130])
    return findings[:16]
