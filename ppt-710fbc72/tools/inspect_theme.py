"""Inspect the default layout collection and the first theme in ZIP order."""
import argparse,json,zipfile
from shared import A,EMU,ET,SUGGEST,first,save,slot_type,reason

def geometry(obj,attr):
    try:return round(getattr(obj,attr)/EMU,2)
    except (ValueError,AttributeError,TypeError):return None

def inspect(file,Presentation):
    d=dict(template=file,ok=False,warnings=[])
    try:
        prs=Presentation(file)
        rows=[]
        for layout in prs.slide_layouts:
            slots=[]
            for s in layout.placeholders:
                g={k:geometry(s,a) for k,a in zip('xywh',['left','top','width','height'])}
                slots.append(dict(idx=s.placeholder_format.idx,type=slot_type(s),name=s.name,geom=g))
            rows.append(dict(name=layout.name,placeholders=slots))
        if not rows:d['warnings'].append('no_layouts')
        if not any(r['placeholders'] for r in rows):d['warnings'].append('no_placeholders')
        names=[r['name'] for r in rows]
        rec={}
        for kind,terms in SUGGEST.items():
            i=first(names,terms)
            rec[kind]=names[i] if i is not None else None
        d.update(ok=True,slide_size=dict(w_in=round(prs.slide_width/EMU,3),h_in=round(prs.slide_height/EMU,3)),
                 masters=len(prs.slide_masters),layouts=rows,recommendation=rec,theme_fonts={},theme_colors=[])
    except Exception as exc:
        d.update(error=reason(exc),fallback='academic_default_layouts',warnings=['template_unusable'])
        return d
    try:
        with zipfile.ZipFile(file) as z:
            name=next(k for k in z.namelist() if 'theme' in k and k.endswith('.xml'))
            xml=ET.fromstring(z.read(name))
        for role in ('majorFont','minorFont'):
            group=xml.find('.//'+A+role)
            if group is not None:
                d['theme_fonts'][role]={k:getattr(group.find(A+k),'attrib',{}).get('typeface') for k in ('latin','ea')}
        for n in range(1,7):
            item=xml.find('.//'+A+'clrScheme/'+A+'accent'+str(n))
            if item is not None:d['theme_colors'].append(getattr(item.find(A+'srgbClr'),'attrib',{}).get('val'))
    except Exception as exc:d['theme_note']=reason(exc)
    return d

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('template');p.add_argument('--out',default='template_report.json')
    a=p.parse_args()
    try:from pptx import Presentation
    except ImportError as exc:
        print(json.dumps(dict(ok=False,error=reason(exc))));raise SystemExit(5)
    info=inspect(a.template,Presentation)
    save(a.out,info)
    print(len(info['layouts']),info['theme_fonts'],a.out) if info['ok'] else print(json.dumps(info,ensure_ascii=False))
