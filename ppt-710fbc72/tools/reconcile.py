"""Read-only checks of supplied evidence, native objects and rendered pages."""
import re
from pathlib import Path

def compact(x):
    return ''.join(str(x).split()).replace('\u00ad','')

def present(value,scope):
    s=compact(value)
    if not s:return False
    # Do not allow partial decimal or a suffix of another number.
    left=r'(?<![\d.])' if s[0].isdigit() else ''
    right=r'(?!\d|\.\d)' if s[-1].isdigit() else ''
    return bool(re.search(left+re.escape(s)+right,compact(scope)))

def load_source(path):
    p=Path(path)
    try:
        if p.suffix.lower()=='.pdf':
            import fitz
            with fitz.open(p) as doc:pages=[pg.get_text() for pg in doc]
        elif p.suffix.lower() in {'.md','.txt','.csv','.tsv','.json','.jsonl'}:
            pages=p.read_text('utf-8-sig').split('\f')
        else:return None,'unsupported'
        return [compact(s) for s in pages],None
    except Exception as exc:return None,type(exc).__name__

def matrix(s):
    return [[[cell.text for cell in row.cells] for row in x.table.rows]
            for x in s.shapes if x.has_table]

def compare(file,plan,evidence,sources):
    catalog={str(p):load_source(p) for p in dict.fromkeys(sources)}
    rows=[];issues=[];unknown=0
    try:
        from pptx import Presentation
        prs=Presentation(file)
    except Exception:prs=None
    def flag(i,kind,**details):
        issues.append(dict(slide=i,issue=kind,**details))
    for i,p in enumerate(plan,1):
        wanted=p.get('table',{}).get('rows') or p.get('rows') or []
        actual=[]
        if prs is not None and i<=len(prs.slides):
            s=prs.slides[i-1];tables=matrix(s)
            if wanted:
                width=max(map(len,wanted))
                expected=[[str(c) for c in line]+['']*(width-len(line)) for line in wanted]
                if len(tables)!=1 or tables[0]!=expected:flag(i,'table_changed',tables=len(tables))
                if len(tables)==1:actual=tables[0]
            if p.get('notes') and (not s.has_notes_slide or s.notes_slide.notes_text_frame.text.strip()!=p['notes'].strip()):
                flag(i,'notes_changed')
            values=[compact(o.text) for o in s.shapes if o.has_text_frame]
            if p.get('title') and compact(p['title']) not in values:flag(i,'title_changed')
            for o in s.shapes:
                if o.is_placeholder and o.has_text_frame and not o.text.strip() and o.shape_type!=13:continue
                box=(o.left,o.top,o.width,o.height)
                if None in box:continue
                x,y,w,h=box
                if min(x,y)<-9144 or x+w>prs.slide_width+9144 or y+h>prs.slide_height+9144:
                    flag(i,'outside_canvas',shape=o.shape_id)
                if o.shape_type==13 and h:
                    try:
                        iw,ih=o.image.size
                        ratio=iw*(1-o.crop_left-o.crop_right)/(ih*(1-o.crop_top-o.crop_bottom))
                        if abs(w/h/ratio-1)>.03:flag(i,'picture_stretch',shape=o.shape_id)
                    except Exception:flag(i,'picture_ratio_unknown',shape=o.shape_id)
        for index,ev in enumerate(evidence,1):
            if ev.get('slide_no')!=p['no']:continue
            tag=ev.get('source');quote=ev.get('quote') or ''
            choices=[key for key in catalog if not tag or tag==key or tag==Path(key).name]
            page=ev.get('page')
            if page is None:
                m=re.search(r'(?i)\bp\.?\s*(\d+)|第\s*(\d+)\s*页',str(ev.get('locator','')))
                if m:page=int(m[1] or m[2])
            status='no_source';hits=[]
            if not quote or not str(ev.get('locator') or '').strip():status='missing_quote_or_locator'
            elif len(choices)!=1:status='ambiguous_or_missing_source' if catalog else 'no_source'
            else:
                pages,error=catalog[choices[0]]
                if error:status='unreadable'
                elif page is not None and (type(page)!=int or not 1<=page<=len(pages)):status='bad_page'
                else:
                    scope=[page] if page else range(1,len(pages)+1)
                    hits=[j for j in scope if present(quote,pages[j-1])]
                    status=('page_hit' if page else 'document_hit') if hits else (
                        'miss' if any(pages[j-1] for j in scope) else 'no_text_layer')
            if not hits:
                unknown+=1
                if status!='no_source':flag(i,status,evidence=index)
            item=dict(slide=i,evidence=index,status=status,page=page,hits=hits[:6])
            if 'table_row' in ev:
                n=ev['table_row']
                if type(n)!=int or not 1<=n<=len(actual):flag(i,'unresolved_row',evidence=index)
                else:
                    absent=[j for j,v in enumerate(actual[n-1],1) if v.strip() and not present(v,quote)]
                    item.update(table_row=n,unmatched_columns=absent)
                    if absent:flag(i,'row_quote_mismatch',row=n,columns=absent)
            rows.append(item)
    return dict(native_read=prs is not None,source_count=len(catalog),unverified=unknown,
                evidence=rows,review=issues)

def rendered(file,pdf,pngs):
    """No OCR, no second conversion. Report review candidates, never rewrite slides."""
    import fitz
    from collections import Counter
    from pptx import Presentation
    prs=Presentation(file);pages=[]
    with fitz.open(pdf) as doc:
        for i,(s,pg) in enumerate(zip(prs.slides,doc),1):
            expected=[]
            for o in s.shapes:
                if o.has_text_frame:expected.extend(p.text for p in o.text_frame.paragraphs)
            for table in matrix(s):
                for row in table:expected.extend(row)
            visible=compact(pg.get_text())
            missing=[v[:90] for v in expected if compact(v) and compact(v).lstrip('•') not in visible]
            # A repeated value in a heading must not hide a lost table value.
            def numbers(t):
                return Counter(re.findall(r'[-−+]?\d+(?:[.,]\d+)?%?',t.replace(' %','%')))
            deficit=numbers('\n'.join(expected))-numbers(pg.get_text())
            pictures=sum(o.shape_type==13 for o in s.shapes)
            images=len(pg.get_image_info())
            fonts=sorted({v[3].split('+')[-1] for v in pg.get_fonts()})
            pages.append(dict(slide=i,numeric_deficit=dict(deficit),missing=missing,pictures=pictures,pdf_images=images,
                              image_review=pictures>images,fonts=fonts))
        return dict(pptx_pages=len(prs.slides),pdf_pages=len(doc),png_count=len(pngs),
                    counts_match=len(prs.slides)==len(doc)==len(pngs),
                    review_pages=[r['slide'] for r in pages if r['missing'] or r['numeric_deficit'] or r['image_review']],pages=pages)
