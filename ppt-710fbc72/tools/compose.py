"""Append the supplied plan to the template, or produce a comparison without it."""
import argparse
from shared import Path,read,save,slot_type,content,CREATE,first,reason,A
from measure import preflight

def choose(layouts,kind):
    i=first([x.name for x in layouts],CREATE.get(kind,CREATE['bullets']))
    if i is not None:return layouts[i]
    return next((x for x in layouts if any(slot_type(s) in ('title','ctrTitle') for s in x.placeholders)),layouts[-1])

def produce(deck,out,path,report,log):
    from pptx import Presentation
    from pptx.util import Inches,Pt
    from pptx.enum.text import PP_ALIGN,MSO_AUTO_SIZE
    from pptx.dml.color import RGBColor
    from pptx.oxml.xmlchemy import OxmlElement
    from PIL import Image
    rgb=RGBColor.from_string
    def rect(*args):return tuple(Inches(v) for v in args)
    if path:
        try:prs=Presentation(path)
        except Exception as e:
            log['warnings'].append(dict(issue='template_unusable',detail=reason(e),fallback='academic_default_layout'))
            path=None
    if not path:
        prs=Presentation()
        prs.slide_width,prs.slide_height=rect(13.333,7.5)
    layouts=list(prs.slide_layouts)
    if not layouts:raise ValueError('no usable layout')
    blank=next((x for x in layouts if x.name.casefold() in ('blank','空白')),layouts[min(6,len(layouts)-1)])
    meta=deck.get('deck_meta',{})
    inherit=path and not (meta.get('font_latin') or meta.get('font_ea'))
    accent=None
    if path and report:
        candidate=next((c for c in report.get('theme_colors',[]) if c and len(c)==6),None)
        if candidate:
            try:accent=rgb(candidate)
            except (ValueError,TypeError):pass
    log.update(font_mode='theme_inherit' if inherit else 'explicit',accent_color=str(accent) if accent else None)
    heading=None if path else rgb('2B3A55')
    gray=rgb('555555');ink=rgb('1A1A1A')
    for i,(p,entry) in enumerate(zip(deck['slides'],log['slides']),1):
        k=entry['layout']
        layout=choose(layouts,k) if path else blank
        slide=prs.slides.add_slide(layout)
        def find(types):
            return next((s for s in slide.placeholders if slot_type(s) in types),None) if path else None
        ts=find(('title','ctrTitle'));bs=find(('body','subTitle','objText'))
        ids=[s.placeholder_format.idx for s in (ts,bs) if s is not None]
        entry.update(template_layout=layout.name,placeholders_used=ids,inheritance='real' if ids else 'standalone')
        def put(slot,box,parts,pt,col=None,bold=None,italic=None,alignment=None,wrap=True):
            free=slot is None
            obj=slide.shapes.add_textbox(*rect(*box)) if free else slot
            tf=obj.text_frame;tf.clear()
            if free:tf.word_wrap=wrap;tf.auto_size=MSO_AUTO_SIZE.NONE
            for n,part in enumerate(parts):
                para=tf.add_paragraph() if n else tf.paragraphs[0]
                if free:
                    para.space_after=Pt(6)
                    if alignment is not None:para.alignment=alignment
                props=part if isinstance(part,dict) else {}
                r=para.add_run();r.text=content(part)
                r.font.size=Pt(props.get('size',pt))
                if free or bold is not None:r.font.bold=props.get('bold',bool(bold))
                if free or italic is not None:r.font.italic=bool(italic)
                color=props.get('color',col)
                if color is not None:r.font.color.rgb=color
                if not inherit:
                    r.font.name=meta.get('font_latin','Arial')
                    ea=OxmlElement('a:ea');ea.set('typeface',meta.get('font_ea','Noto Sans CJK SC'))
                    r._r.get_or_add_rPr().append(ea)
        if not ids:put(None,(12.4,7.05,.7,.35),[str(i)],10,rgb('808080'),alignment=PP_ALIGN.RIGHT,wrap=False)
        title=[p.get('title','')];size=p.get('title_size',28)
        if k in ('title','closing'):
            put(ts,(1,2.7,11.33,1.3),title,size+8,heading,True,alignment=PP_ALIGN.CENTER)
            sub=p.get('subtitle')
            if sub:put(bs,(1,4,11.33,1.4),[sub] if isinstance(sub,str) else sub,16,gray,alignment=PP_ALIGN.CENTER)
        elif k=='section':
            put(ts,(1,3,11.33,1.5),title,34,accent or rgb('2B5BA8'),True,alignment=PP_ALIGN.CENTER)
        else:
            put(ts,(.6,.35,12.13,.9),title,size,heading,True)
            body=p.get('body_size') or 18
            f=p.get('figure') or {};width=12.13
            if f.get('path') and Path(f['path']).exists():
                big=k=='figure'
                x,y,w,h=(1.2,1.35,10.9,5.0) if big else (8.35,1.45,4.35,4.6)
                if not big:width=7.5
                try:
                    with Image.open(f['path']) as im:iw,ih=(v/96 for v in im.size)
                    ratio=min(w/iw,h/ih);u,v=iw*ratio,ih*ratio
                    slide.shapes.add_picture(str(f['path']),*rect(x+(w-u)/2,y+(h-v)/2,u,v))
                except Exception as e:log['warnings'].append(dict(issue='figure_embed_failed',slide=i,detail=reason(e)))
                else:
                    if f.get('caption'):put(None,(x,min(6.9,y+h+.08),w,.5),[f['caption']],10,gray,italic=True,alignment=PP_ALIGN.CENTER if big else None)
            if k=='table':
                rows=p.get('table',{}).get('rows') or p.get('rows',[])
                if rows:
                    table=slide.shapes.add_table(len(rows),max(map(len,rows)),*rect(.7,1.5,11.9,min(.5*len(rows),5.2))).table
                    for y,row in enumerate(rows):
                        for x in range(len(table.columns)):
                            r=table.cell(y,x).text_frame.paragraphs[0].add_run()
                            r.text=row[x] if x<len(row) else ''
                            r.font.bold=not y;r.font.size=Pt(p.get('body_size',13));r.font.color.rgb=ink
            elif k=='two-col':
                for j,col in enumerate(p.get('columns',[[],[]])[:2]):
                    words=[content(e) for e in col]
                    put(None,(.6+j*6.2,1.45,5.85,5.3),[e if e.startswith('• ') else '• '+e for e in words],body,ink)
            elif bs is not None and k!='bullets+figure':
                put(bs,None,['• '+content(e) for e in p.get('bullets',[])],body)
            else:put(None,(.6,1.45,width,5.3),p.get('bullets',[]),body,ink)
        if p.get('notes'):slide.notes_slide.notes_text_frame.text=p['notes']
    prs.save(str(out))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ('deck','out'):cli.add_argument(k)
    cli.add_argument('template',nargs='?');cli.add_argument('--report');cli.add_argument('--log')
    a=cli.parse_args();deck=read(a.deck)
    log=dict(template=a.template,slides=[],warnings=[],builder='python-pptx')
    preflight(deck,log)
    path=a.template
    if path and not Path(path).exists():
        log['warnings'].append(dict(issue='template_not_found',detail=path));path=None
    try:report=read(a.report) if a.report else None
    except (OSError,ValueError):report=None
    try:
        import pptx
        from PIL import Image
    except ImportError:
        from portable import build
        build(deck,a.out)
        log['builder']='pptx_minimal(fallback, stdlib-only)'
        for entry in log['slides']:entry['inheritance']='standalone_minimal_fallback'
        if path:log['warnings'].append(dict(issue='template_requires_pythonpptx'))
    else:produce(deck,a.out,path,report,log)
    dest=a.log or Path(a.out).with_suffix('.layout_log.json')
    save(dest,log);print(a.out,dest,log['builder'])
    for w in log['warnings']:print(w)
if __name__=='__main__':main()
