"""Optional local reading aids. Nothing here writes a slide or chooses a claim."""
import re
import unicodedata
from collections import defaultdict


def compact(value):
    # Join line wraps but preserve signs, decimal points and units.
    return ''.join(unicodedata.normalize('NFKC', value or '').split()).replace('\u00ad', '')


class Review:
    def __init__(self):
        self.data = dict(checked={}, count=0, inspect=[], unavailable=[])

    def hit(self, group):
        counts = self.data['checked']
        counts[group] = counts.get(group, 0) + 1

    def flag(self, location, reason, detail=''):
        self.data['count'] += 1
        if len(self.data['inspect']) < 16:
            self.data['inspect'].append([location, reason, str(detail)[:100]])

    def skip(self, label, exc=None):
        if len(self.data['unavailable']) < 8:
            self.data['unavailable'].append(label + (': '+type(exc).__name__ if exc else ''))
        else:
            self.data['other_skips'] = self.data.get('other_skips',0) + 1

    def notes(self, text, doc, sources):
        rows = doc['result']['slides']
        by_id = {e['evidence_id']: e for e in doc['evidence']}
        users = defaultdict(set)
        headers = list(re.finditer(r'^##[ \t]+|^###[ \t]+(S\d+)(?![A-Za-z0-9_])', text, re.M))
        blocks = {m[1]: text[m.end():headers[i+1].start() if i+1 < len(headers) else None]
                  for i,m in enumerate(headers) if m[1]}
        for row in rows:
            sid = row['slide_id']
            refs = set(row['evidence_refs'])
            if sid in blocks:
                self.hit('page_refs')
                inline = set(re.findall(r'\[(E\d+)\]', blocks[sid]))
                if refs != inline:
                    self.flag(sid, 'page_refs', dict(md_only=sorted(inline-refs), plan_only=sorted(refs-inline)))
            else:
                self.flag(sid, 'no_markdown_section')
            # Visit edges on this slide only. Shared parents do not imply a cycle.
            done, visiting = set(), set()
            stack = [(x, False) for x in sorted(refs)]
            while stack:
                key, leave = stack.pop()
                if leave:
                    visiting.discard(key)
                    done.add(key)
                elif key in visiting:
                    self.flag(sid, 'dependency_loop', key)
                elif key not in done and key in by_id:
                    ev = by_id[key]
                    users[key].add(sid)
                    visiting.add(key)
                    stack.append((key, True))
                    if ev['kind'] == 'inferred':
                        stack.extend((k, False) for k in ev.get('depends_on') or [])
        registered = {s['source_id'] for s in doc['sources'] if isinstance(s, dict) and 'source_id' in s}
        files = dict(sources or [])
        grouped = defaultdict(list)
        for key, ev in by_id.items():
            src = ev.get('source_id')
            where = ','.join(sorted(users[key])) + '/' + key
            if src not in registered:
                self.flag(where, 'unknown_source', src)
            elif src in files:
                grouped[src].append((where, ev))
        for src, path in files.items():
            if src not in grouped:
                self.skip(src+' no linked evidence')
                continue
            try:
                import fitz
                with fitz.open(path) as pdf:
                    if pdf.needs_pass or not pdf.is_pdf:
                        self.skip(src+' locked or non-PDF')
                        continue
                    cache = {}
                    for where, ev in grouped[src]:
                        anchor = ev['anchor']
                        n, quote = anchor.get('page'), anchor.get('quote')
                        loc = where + '/' + src + ':' + str(n)
                        if type(n) is not int or not 1 <= n <= len(pdf):
                            self.flag(loc, 'check_physical_page', anchor.get('section'))
                            continue
                        if not compact(quote):
                            self.flag(loc, 'locate_original', ev.get('depends_on') or anchor.get('figure'))
                            continue
                        if n not in cache:
                            cache[n] = compact(pdf[n-1].get_text())
                        self.hit('quote_lookups')
                        if not cache[n]:
                            self.flag(loc, 'no_text_layer')
                        elif compact(quote) not in cache[n]:
                            self.flag(loc, 'quote_not_located', quote)
            except Exception as exc:
                self.skip(src, exc)


def fixed(shapes, width, height):
    """Local coordinates only. Avoid treating a background or a rule as a logo."""
    for s in shapes:
        if s.is_placeholder or not (s.shape_type in (6,13) or (s.has_text_frame and s.text.strip())):
            continue
        b = (s.left, s.top, s.width, s.height)
        if None in b or min(b[2:]) <= 0 or b[2]*b[3] > .35*width*height:
            continue
        yield dict(name=s.name, xywh_in=[round(x/914400,3) for x in b])


def regions(s):
    """Yield the visible object or individual table cells, in EMU."""
    if None in (s.left,s.top,s.width,s.height):
        return
    if s.has_table:
        t = s.table
        y = s.top
        for i, row in enumerate(t.rows):
            x = s.left
            for j, col in enumerate(t.columns):
                c = t.cell(i,j)
                if not c.is_spanned and c.text.strip():
                    w = sum(t.columns[k].width for k in range(j,j+c.span_width))
                    h = sum(t.rows[k].height for k in range(i,i+c.span_height))
                    yield f'{s.name}[{i+1},{j+1}]', (x,y,w,h), c.text
                x += col.width
            y += row.height
    elif s.shape_type == 13 or (s.has_text_frame and s.text.strip()):
        yield s.name, (s.left,s.top,s.width,s.height), s.text if s.has_text_frame else ''


def compare_slide(review, prs, slide, page, sid):
    import fitz
    W,H = prs.slide_width,prs.slide_height
    sx,sy = page.rect.width/W,page.rect.height/H
    if page.rotation or abs(sx/sy-1) > .015:
        review.flag(sid, 'page_geometry')
        return
    def rect(b):
        x,y,w,h = b
        return fitz.Rect(x*sx,y*sy,(x+w)*sx,(y+h)*sy)
    layout = slide.slide_layout
    owners = [layout]
    if all(o._element.get('showMasterSp','1') not in ('false','0') for o in (slide,layout)):
        owners.append(layout.slide_master)
    zones = [(z['name'],rect([v*914400 for v in z['xywh_in']]))
             for owner in owners for z in fixed(owner.shapes,W,H)]
    # Extract once per page, then compare using the original table/shape coordinates.
    words = page.get_text('words')
    if not words:
        review.flag(sid,'preview_no_text_layer')
    for s in slide.shapes:
        if s.rotation:
            review.skip(sid+' rotated '+s.name)
            continue
        for name,b,text in regions(s):
            loc = sid+'/'+name
            box = rect(b)
            if box.is_empty:
                continue
            review.hit('regions')
            if not (page.rect + (-1,-1,1,1)).contains(box):
                review.flag(loc,'off_canvas',list(map(round,box)))
            for title,zone in zones:
                if (box & zone).get_area() > .2*min(box.get_area(),zone.get_area()):
                    review.flag(loc,'check_template_overlap',title)
            if not text or not words:
                continue
            review.hit('text_regions')
            actual = compact(''.join(w[4] for w in words if box.x0-2 <= (w[0]+w[2])/2 <= box.x1+2
                                      and box.y0-2 <= (w[1]+w[3])/2 <= box.y1+2))
            for line in text.splitlines():
                token = compact(line)
                # A clipped or stale numeric cell "130" must not satisfy "30".
                mismatch = (token != actual if s.has_table and len(text.splitlines()) == 1
                            else token not in actual)
                if token and mismatch:
                    review.flag(loc,'preview_text','pptx='+line[:43]+' pdf='+actual[:43])
                    break


def preview(review, deck_path, pdf_path, doc):
    try:
        import fitz
        from pptx import Presentation
        prs = Presentation(str(deck_path))
        rows = doc['result']['slides'] if doc else []
        with fitz.open(pdf_path) as pdf:
            if not pdf.is_pdf or pdf.needs_pass:
                review.skip('locked or non-PDF preview')
                return
            if len(pdf) != len(prs.slides):
                review.flag('PDF','page_count',len(pdf))
            for i, slide in enumerate(prs.slides):
                row = rows[i] if i < len(rows) else None
                sid = row['slide_id'] if row else 'page '+str(i+1)
                if row:
                    title = slide.shapes.title
                    if title is not None and compact(title.text) != compact(row['title']):
                        review.flag(sid,'physical_title',title.text)
                    if slide.has_notes_slide:
                        frame = slide.notes_slide.notes_text_frame
                        if not frame or compact(frame.text) != compact(row['speaker_notes']):
                            review.flag(sid,'speaker_notes')
                if i < len(pdf):
                    compare_slide(review,prs,slide,pdf[i],sid)
    except Exception as exc:
        review.skip('preview',exc)
