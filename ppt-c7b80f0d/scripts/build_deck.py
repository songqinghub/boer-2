"""Create an editable deck or make allowlisted in-place changes."""
import io, re, os
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml.xmlchemy import OxmlElement
from PIL import Image
import fitz
from deck_ir import digest,need,inside,write,unique,seal
from template_geometry import box,geometry

def record(s):
    d=dict(id=s.shape_id,name=s.name,box=box(s),xml=digest(s._element.xml))
    if s.has_text_frame:d['text']=s.text
    if s.shape_type==13:d['image']=digest(s.image.blob)
    if s.has_chart:
        d['chart']=digest(s.chart.part.blob)
        wb=s.chart.part.chart_workbook.xlsx_part
        if wb:d['workbook']=digest(wb.blob)
    if s.has_table:d['cells']=[[c.text for c in row.cells] for row in s.table.rows]
    return d

def inventory(sl):
    return {**{str(s.shape_id):record(s) for s in sl.shapes},
            'layout':str(sl.slide_layout.part.partname),'notes':sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ''}

def diff(old,new,allow):
    changes=sorted(k for k in old.keys()|new.keys() if old.get(k)!=new.get(k))
    need(set(changes)<=set(map(str,allow)),'locked content changed '+str(changes))
    return changes

def textshape(sl,name,b,lines,pt,font,color,placeholder=None):
    x,y,x1,y1=b
    s=placeholder if placeholder is not None else sl.shapes.add_textbox(Pt(x),Pt(y),Pt(x1-x),Pt(y1-y))
    s.left,s.top,s.width,s.height=map(Pt,(x,y,x1-x,y1-y))
    s.name=name
    t=s.text_frame
    t.clear()
    t.word_wrap=True
    t.auto_size=None
    t.vertical_anchor=MSO_ANCHOR.MIDDLE
    t.margin_left=t.margin_right=t.margin_top=t.margin_bottom=Pt(2)
    for i,line in enumerate(lines):
        par=t.add_paragraph() if i else t.paragraphs[0]
        par.space_before=Pt(8 if i else 0)
        par.space_after=Pt(0)
        par.line_spacing=1.12
        run=par.add_run()
        run.text=line
        run.font.name=font
        run.font.size=Pt(pt)
        run.font.bold=name.endswith('/title')
        run.font.color.rgb=RGBColor.from_string(color)
        east=OxmlElement('a:ea')
        east.set('typeface',font)
        run._r.get_or_add_rPr().append(east)
    return s

def asset(sl,a,b,root,work):
    r=fitz.Rect(b)
    x,y,w,h=map(Pt,[r.x0,r.y0,r.width,r.height])
    if a['kind'] in ['image','crop']:
        f=inside(work if a['kind']=='crop' else root,a['file'])
        need(digest(f)==a['sha256'],'changed picture')
        with Image.open(f) as im:iw,ih=im.size
        scale=min(w/iw,h/ih)
        width,height=int(iw*scale),int(ih*scale)
        return sl.shapes.add_picture(str(f),x+(w-width)//2,y+(h-height)//2,width,height)
    rows=a['rows']
    if a['kind']=='table':
        s=sl.shapes.add_table(len(rows),len(rows[0]),x,y+max(0,(h-Pt(36*len(rows)))//2),w,min(h,Pt(36*len(rows))))
        for i,row in enumerate(rows):
            for j,v in enumerate(row):s.table.cell(i,j).text=str(v)
        return s
    need(a['kind']=='chart','asset kind')
    data=CategoryChartData()
    data.categories=[str(row[0]) for row in rows[1:]]
    for j,label in enumerate(rows[0][1:],1):data.add_series(str(label),[float(row[j]) for row in rows[1:]])
    return sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,x,y,w,h,data)

def new_slide(prs,p,root,work,style):
    layouts=prs.slide_masters[p['master_id']].slide_layouts
    if p['layout_id'] is None:
        pattern='title slide|封面|标题幻灯片' if p['role']=='title' else 'two content|两栏' if p['assets'] else 'title and content|标题和内容'
        p['layout_id']=next((i for i,l in enumerate(layouts) if re.search(pattern,l.name,re.I)),min(1,len(layouts)-1))
    layout=layouts[p['layout_id']]
    sl=prs.slides.add_slide(layout)
    g=geometry(prs,layout)
    sid=p['slide_id']
    title=sl.shapes.title
    for s in list(sl.placeholders):
        if title is None or s.shape_id!=title.shape_id:s._element.getparent().remove(s._element)
    p['layout_ref']=layout.name
    font=style.get('font','Arial')
    tb=p.get('title_box',g['title'])
    textshape(sl,sid+'/title',tb,[p['title']],p.get('title_pt',26),font,style.get('ink','153454'),title)
    r=fitz.Rect(g['content'])
    need(r.width>100 and r.height>60,'no usable space')
    middle=r.x0+.42*r.width
    if p['key_points']:
        b=p.get('body_box',[r.x0,r.y0,middle-12 if p['assets'] else r.x1,r.y1])
        textshape(sl,sid+'/body',b,p['key_points'],p.get('body_pt',18),font,style.get('body','244463'))
    for j,a in enumerate(p['assets']):
        line=r.height/len(p['assets'])
        b=a.get('target',[middle if p['key_points'] else r.x0,r.y0+line*j,r.x1,r.y0+line*(j+1)-6])
        asset(sl,a,b,root,work).name=sid+'/'+a['asset_id']
    if p['evidence_refs']:
        W,H=prs.slide_width.pt,prs.slide_height.pt
        from template_geometry import reserve
        b=reserve([.055*W,.888*H,.94*W,.953*H],g['protected'])
        textshape(sl,sid+'/source',b,[p['source_line']],12,font,style.get('accent','116E75'))
    sl.notes_slide.notes_text_frame.text=p['speaker_notes']
    return sl

def build(d,root,work,target,cache=None,stop_after=None):
    editing=bool(d.get('starter'))
    original=inside(root,d.get('starter') or d['template'])
    prs=Presentation(str(original))
    pages=d['result']['slides']
    ev=unique(d['evidence'],'evidence_id')
    if not editing:
        for node in list(prs.slides._sldIdLst):
            prs.part.drop_rel(node.rId)
            prs.slides._sldIdLst.remove(node)
    else:need(len(prs.slides)==len(pages),'edit page count')
    log=[]
    start=0
    if cache and (cache/'progress.json').exists():
        from deck_ir import read
        memo=read(cache/'progress.json')
        snap=cache/'progress.pptx'
        if snap.exists() and digest(snap)==memo.get('hash'):
            prs=Presentation(str(snap))
            start=memo['count']
            pages[:start]=memo['pages']
            log=memo['log']
    for i,p in enumerate(pages):
        if i<start:continue
        sid=p['slide_id']
        if editing:
            sl=prs.slides[i]
            need(sl.slide_id==p['original_id'],'original slide identity')
            before=inventory(sl)
            allow=[] if p.get('locked') else p.get('allow',[])
            for key,field in p.get('edits',{}).items():
                need(str(key) in list(map(str,allow)),'not editable '+key)
                s=next(s for s in sl.shapes if str(s.shape_id)==key)
                if field.startswith('asset:'):
                    a=next(a for a in p['assets'] if a['asset_id']==field[6:])
                    replacement=asset(sl,a,box(s),root,work)
                    replacement.name=s.name
                    elem=replacement._element
                    elem.xpath('.//p:cNvPr')[0].set('id',key)
                    s._element.getparent().replace(s._element,elem)
                else:
                    value=p[field]
                    value='\n'.join(value) if isinstance(value,list) else value
                    paras=s.text_frame.paragraphs
                    for j,line in enumerate(value.splitlines()):
                        para=paras[j] if j<len(paras) else s.text_frame.add_paragraph()
                        runs=para.runs
                        if not runs:para.text=line
                        else:
                            runs[0].text=line
                            for run in runs[1:]:run.text=''
                    for para in paras[len(value.splitlines()):]:para.clear()
            if 'notes' in allow:sl.notes_slide.notes_text_frame.text=p['speaker_notes']
            changes=diff(before,inventory(sl),allow)
            p['layout_ref']=sl.slide_layout.name
            p['layout_id']=list(sl.slide_layout.slide_master.slide_layouts).index(sl.slide_layout)
            p['master_id']=list(prs.slide_masters).index(sl.slide_layout.slide_master)
            log.append(dict(original_id=sl.slide_id,slide_id=sid,changed=changes,before=before))
        else:
            def cite(k):
                a=ev[k].get('anchor',{})
                return ' '.join(str(x) for x in ('['+k+']',a.get('figure') or a.get('table') or a.get('section'),('p.'+str(a['page'])) if a.get('page') else None) if x)
            p['source_line']='   '.join(map(cite,p['evidence_refs']))
            sl=new_slide(prs,p,root,work,d.get('style',{}))
        p['object_map']={sid+'/'+str(s.shape_id):record(s) for s in sl.shapes}
        p['verified_digest']=seal(p,ev)
        if cache:
            prs.save(str(cache/'progress.pptx'))
            write(cache/'progress.json',dict(count=i+1,pages=pages[:i+1],log=log,hash=digest(cache/'progress.pptx')))
        if stop_after==i+1:raise InterruptedError('slide checkpoint')
    prs.save(str(target))
    write(work.parent/'edit-diff.json',log)
    return log
