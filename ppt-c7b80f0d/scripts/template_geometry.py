"""All coordinates in slide points, x0 y0 x1 y1."""
from pptx.enum.shapes import PP_PLACEHOLDER as PH
import fitz

def box(s):
    try:return [round(t/12700,2) for t in (s.left,s.top,s.left+s.width,s.top+s.height)]
    except TypeError:return None

def inspect(shapes,w,h):
    rows=[]
    for s in shapes:
        b=box(s)
        if not b:continue
        ph=s.placeholder_format if s.is_placeholder else None
        furniture=ph and ph.type in (PH.DATE,PH.FOOTER,PH.SLIDE_NUMBER,PH.HEADER)
        area=fitz.Rect(b).get_area()
        kind='footer/header' if furniture else 'slot' if ph else 'background?' if area>w*h*.6 else 'logo/decoration?'
        rows.append(dict(name=s.name,text=s.text.strip() if s.has_text_frame else "",id=s.shape_id,box=b,kind=kind,idx=ph.idx if ph else None,
                         protect=kind in ('footer/header','logo/decoration?'),review=not bool(ph)))
    return rows

def reserve(region,zones):
    r=fitz.Rect(region)
    for z in zones:
        b=fitz.Rect(z['box'])
        if not z['protect'] or not r.intersects(b):continue
        options=[fitz.Rect(r.x0,r.y0,b.x0-4,r.y1),fitz.Rect(b.x1+4,r.y0,r.x1,r.y1),
                 fitz.Rect(r.x0,r.y0,r.x1,b.y0-4),fitz.Rect(r.x0,b.y1+4,r.x1,r.y1)]
        r=max(options,key=lambda q:q.get_area())
    return list(r)

def geometry(prs,layout):
    w,h=prs.slide_width.pt,prs.slide_height.pt
    master=inspect(layout.slide_master.shapes,w,h)
    local=inspect(layout.shapes,w,h)
    z=[x for x in master+local if x['protect']]
    return dict(master_shapes=master,layout_shapes=local,protected=z,
                content=reserve([w*.055,h*.21,w*.945,h*.875],z),
                title=reserve([w*.055,h*.045,w*.945,h*.188],z))
