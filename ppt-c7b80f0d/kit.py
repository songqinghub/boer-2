"""Read-only measurements and basic structural diagnostics for academic slides."""
import argparse
import importlib
import importlib.metadata
import json
import platform
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def environment():
    packages = {}
    for dist, module in [('python-pptx', 'pptx'), ('pymupdf', 'fitz'),
                         ('pdfplumber', 'pdfplumber'), ('pypdf', 'pypdf'), ('Pillow', 'PIL')]:
        item = packages[dist] = dict(module=module, available=False, version=None)
        try:
            importlib.import_module(module)
            item['available'] = True
        except Exception as exc:
            item['reason'] = str(exc)
        try:
            item['version'] = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            pass
    tools = {}
    for cmd in ('soffice', 'libreoffice', 'pdftoppm', 'pdftotext'):
        exe = shutil.which(cmd)
        entry = tools[cmd] = dict(path=exe, available=bool(exe), version=None)
        if exe:
            try:
                proc = subprocess.run([exe, '-v' if cmd.startswith('pdf') else '--version'],
                                      timeout=5, capture_output=True,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                if proc.returncode == 0:
                    msg = (proc.stdout or proc.stderr).decode('utf8', 'replace').strip()
                    if msg:
                        entry['version'] = msg.splitlines()[0]
            except (OSError, subprocess.TimeoutExpired):
                pass
    return dict(python_version=platform.python_version(), platform=platform.platform(),
                python_packages=packages, cli_tools=tools)


def inch(n):
    return round(int(n) / 914400, 3) if n is not None else None


def slots(layout):
    for shape in layout.placeholders:
        ph = shape.placeholder_format
        row = dict(idx=ph.idx, name=shape.name, type=str(ph.type))
        for axis in ('left', 'top', 'width', 'height'):
            row[axis + '_in'] = inch(getattr(shape, axis))
        yield row


def review_tools():
    # Resolve the companion even under isolated Python, without searching the cwd.
    import importlib.util
    spec = importlib.util.spec_from_file_location('briefing_review',Path(__file__).resolve().with_name('review.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def layout_info(deck):
    fixed = review_tools().fixed
    def zones(owner):
        return list(fixed(owner.shapes, deck.slide_width, deck.slide_height))
    existing = []
    for n, slide in enumerate(deck.slides, 1):
        title = slide.shapes.title
        existing.append(dict(index=n, title=title.text if title is not None else '',
                             layout_name=slide.slide_layout.name, shape_count=len(slide.shapes),
                             objects=[dict(id=s.shape_id, name=s.name) for s in slide.shapes]))
    masters = []
    for n, master in enumerate(deck.slide_masters):
        layouts = [dict(layout_index=i, name=l.name, placeholders=list(slots(l)), fixed=zones(l))
                   for i, l in enumerate(master.slide_layouts)]
        masters.append(dict(master_index=n, fixed=zones(master), layouts=layouts))
    return dict(slide_width_in=inch(deck.slide_width), slide_height_in=inch(deck.slide_height),
                existing_slides_count=len(existing), existing_slides=existing, masters=masters)


def deck_info(deck):
    for slide in deck.slides:
        words, sizes = 0, []
        picture = table = False
        for obj in slide.shapes:
            picture |= obj.shape_type == 13
            table |= obj.has_table
            if obj.has_text_frame:
                words += len(obj.text.strip())
                for para in obj.text_frame.paragraphs:
                    sizes.extend(round(r.font.size.pt, 1) for r in para.runs if r.font.size is not None)
        frame = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        yield dict(chars=words, picture=picture, table=table, notes=bool(frame and frame.text.strip()),
                   min_pt=min(sizes, default=None))


NS = {'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}


def xml_read(path, measure):
    with zipfile.ZipFile(path) as z:
        def xml(part):
            return ET.fromstring(z.read(part))

        def content(part):
            return '\n'.join(t.text for t in part.findall('.//a:t', NS)
                             if t.text and t.text.strip())

        def parts(kind):
            pattern = r'ppt/'+kind+'s/'+kind+r'(\d+)\.xml'
            return sorted((int(m[1]), n) for n in z.namelist() if (m := re.fullmatch(pattern, n)))

        doc = xml('ppt/presentation.xml')
        count = len(doc.findall('p:sldIdLst/p:sldId', NS))
        if count != len(parts('slide')):
            raise ValueError('presentation/slide part count mismatch')
        if measure:
            size = doc.find('p:sldSz', NS)
            dims = size.attrib if size is not None else {}
            layouts = []
            for _, filename in parts('slideLayout'):
                cs = xml(filename).find('p:cSld', NS)
                items = []
                for obj in cs.findall('p:spTree/*', NS):
                    ph = obj.find('.//p:ph', NS)
                    if ph is None:
                        continue
                    name = obj.find('.//p:cNvPr', NS)
                    items.append(dict(name=name.get('name') if name is not None else None,
                                      type=ph.get('type', 'obj'), idx=int(ph.get('idx', '0'))))
                layouts.append(dict(file=filename, name=cs.get('name'), placeholders=items))
            return dict(slide_width_in=inch(dims.get('cx')), slide_height_in=inch(dims.get('cy')),
                        existing_slides_count=count, layouts=layouts, limited=True)
        pages = []
        for i, n in parts('slide'):
            s = xml(n)
            note = 'ppt/notesSlides/notesSlide%d.xml' % i
            pages.append(dict(chars=len(content(s)), picture=s.find('.//p:pic', NS) is not None,
                              table=s.find('.//a:tbl', NS) is not None, min_pt=None,
                              notes=note in z.namelist() and bool(content(xml(note)))))
        return pages


def presentation(path, measure):
    try:
        import pptx
    except ImportError:
        engine = 'stdlib-xml'
        data = xml_read(path, measure)
    else:
        engine = 'python-pptx'
        deck = pptx.Presentation(str(path))
        data = layout_info(deck) if measure else list(deck_info(deck))
    if measure:
        return dict(file=str(path), parser=engine, **data)
    return dict(parser=engine, pages=data)


def nonempty(x):
    return isinstance(x, str) and bool(x.strip())


def limit(case, result):
    for container in (case, result):
        if type(container.get('max_slides')) is int:
            return container['max_slides']


class Check:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = {}

    def expect(self, truth, message, warning=False):
        if not truth:
            (self.warnings if warning else self.errors).append(message)
        return bool(truth)

    def obj(self, x, p):
        return x if self.expect(isinstance(x, dict), p+' expected object') else {}

    def arr(self, x, p):
        return x if self.expect(isinstance(x, list), p+' expected array') else []

    def result(self, raw, case):
        d = self.obj(raw, 'root')
        for name in 'case_id status status_reason result evidence sources change_record uncertainty'.split():
            self.expect(name in d, 'missing '+name)
        self.expect(nonempty(d.get('case_id')), 'case_id empty')
        if 'case_id' in case:
            self.expect(d.get('case_id') == case['case_id'], 'case_id mismatch')
        status = d.get('status')
        self.expect(status in ['success','failed','stuck','partial'], 'status invalid')
        if status != 'success':
            self.expect(nonempty(d.get('status_reason')), 'status_reason empty')
        for name in ('sources', 'change_record'):
            self.arr(d.get(name), name)
        r = self.obj(d.get('result'), 'result')
        contract = case.get('output_contract', {})
        if isinstance(contract, (dict, list)):
            for name in contract:
                if isinstance(name, str):
                    self.expect(name in r or name in d, 'contract missing '+name)
        self.expect(r.get('task_type') == 'paper_to_ppt', 'task_type mismatch', True)
        self.expect(nonempty(r.get('deck_file')), 'deck_file missing', True)
        outline = self.obj(r.get('narrative_outline'), 'result.narrative_outline')
        for name in 'research_question background_gap methods key_evidence conclusions limitations'.split():
            v = outline.get(name)
            self.expect(v.strip() if isinstance(v, str) else v, 'outline empty '+name, True)
        u = self.obj(d.get('uncertainty'), 'uncertainty')
        for name in ('uncertain','inferred','conflicts','not_reported'):
            self.arr(u.get(name), 'uncertainty.'+name)
        ev = self.arr(d.get('evidence'), 'evidence')
        pages = self.arr(r.get('slides'), 'result.slides')
        if status == 'success':
            self.expect(ev, 'no evidence')
            self.expect(pages, 'no slides')
        cap = limit(case, r)
        self.expect(cap is None or len(pages) <= cap, 'slides exceed limit')
        defined, used, ids, dependencies = set(), set(), set(), []

        def register(row, key, where, known):
            value = row.get(key)
            if self.expect(nonempty(value), where+' missing '+key):
                self.expect(value not in known, where+' duplicate '+value)
                known.add(value)

        def references(refs, where, direct=False):
            for ref in refs:
                if self.expect(nonempty(ref) and ref in defined, where+' unknown '+str(ref)) and direct:
                    used.add(ref)

        for i, item in enumerate(ev):
            loc = 'evidence[%d]' % i
            e = self.obj(item, loc)
            register(e,'evidence_id',loc,defined)
            self.expect(nonempty(e.get('claim')), loc+' empty claim')
            self.expect(e.get('kind') in ['reported','inferred'], loc+' kind')
            a = self.obj(e.get('anchor'), loc+'.anchor')
            self.expect(a.get('page') is not None or nonempty(a.get('section')), loc+' no locator')
            if e.get('kind') == 'inferred':
                parents = self.arr(e.get('depends_on'), loc+'.depends_on')
                self.expect(parents, loc+' no parents')
                self.expect(e.get('evidence_id') not in parents, loc+' self reference')
                self.expect(nonempty(e.get('reasoning')), loc+' no reasoning')
                dependencies.append((parents,loc))
        for parents, loc in dependencies:
            references(parents, loc)
        self.expect(not dependencies or u.get('inferred'), 'missing inference summary', True)
        if isinstance(outline.get('key_evidence'), list):
            for i, entry in enumerate(outline['key_evidence']):
                if isinstance(entry, dict) and isinstance(entry.get('evidence_refs'),list):
                    references(entry['evidence_refs'], 'key_evidence[%d]' % i)
        for i, item in enumerate(pages):
            loc = 'slides[%d]' % i
            p = self.obj(item, loc)
            register(p, 'slide_id', loc, ids)
            for name in ('title','claim','speaker_notes'):
                self.expect(nonempty(p.get(name)), loc+' empty '+name)
            self.expect(p.get('role') in [None,'title','method','result','background','discussion','conclusion'], loc+' role')
            bullets = self.arr(p.get('key_points'), loc+'.key_points')
            refs = self.arr(p.get('evidence_refs'), loc+'.evidence_refs')
            if p.get('role') != 'title':
                self.expect(2 <= len(bullets) <= 4, loc+' key_points outside 2..4', True)
                self.expect(refs, loc+' no evidence', True)
            references(refs, loc, True)
        self.expect(not defined-used, 'not cited directly '+str(sorted(defined-used)), True)
        self.info.update(slides=len(pages), evidence=len(ev))

    def notes(self, text, doc):
        defined = {e['evidence_id'] for e in doc['evidence'] if nonempty(e.get('evidence_id'))}
        found = set(re.findall(r'\[(E[0-9]+)\]', text))
        for key in sorted(found-defined):
            self.errors.append('unknown '+key)
        self.expect(not defined-found, 'unused '+str(sorted(defined-found)), True)
        self.expect(not defined or found, 'no citations', True)
        order = re.findall(r'^###[ \t]+(S[0-9]+)(?![A-Za-z0-9_])', text, re.M)
        wanted = [p['slide_id'] for p in doc['result']['slides'] if p.get('slide_id')]
        self.expect(not wanted or order==wanted, 'page order '+str(order)+' expected '+str(wanted), True)
        for m in re.finditer(r'\{(research_question|background_gap|methods|conclusions|limitations|claim|role|layout_ref)\}', text):
            self.errors.append('unfilled '+m[0]+' at '+str(m.start()))
        self.info.update(pages=order, citations=sorted(found))

    def deck(self, file, doc, case):
        self.info = presentation(file, False)
        pages = self.info['pages']
        self.expect(pages, 'no pages')
        r = doc['result'] if doc is not None else {}
        if doc is not None:
            self.expect(len(r['slides']) == len(pages), 'page count differs from result')
        cap = limit(case, r)
        self.expect(cap is None or len(pages)<=cap, 'page limit exceeded')
        for n, s in enumerate(pages, 1):
            loc = 'page '+str(n)+': '
            self.expect(s['chars'] or s['picture'] or s['table'], loc+'empty')
            self.expect(s['chars']<=420, loc+'more than 420 chars', True)
            self.expect(s['min_pt'] is None or s['min_pt']>=10, loc+'below 10 pt', True)
            self.expect(s['notes'], loc+'no notes', True)


def main():
    parser = argparse.ArgumentParser(description='Measure or check structure. No slide generation.')
    cmds = parser.add_subparsers(dest='command', required=True)
    for name in ('env','layout','result','notes','deck'):
        sub = cmds.add_parser(name)
        if name in ('layout','result','deck'):
            sub.add_argument('file', type=Path)
        if name in ('env','layout'):
            sub.add_argument('-o','--output',type=Path)
        if name in ('result','deck'):
            sub.add_argument('--case', type=Path)
        if name in ('notes','deck'):
            sub.add_argument('--result', type=Path, required=name=='notes')
        if name=='notes':
            sub.add_argument('--notes',type=Path,required=True)
            sub.add_argument('--by-page', action='store_true', help='compare per-slide evidence sets')
            sub.add_argument('--source', nargs=2, action='append', metavar=('ID','PDF'), help='locate quotes on referenced PDF pages, repeat for supplements')
        if name=='deck':
            sub.add_argument('--preview',type=Path,help='compare against current exported PDF')
    args = parser.parse_args()
    mode = args.command
    check = Check()

    def read(p):
        try:
            return json.loads(p.read_text(encoding='utf-8-sig'))
        except (ValueError,UnicodeError) as exc:
            parser.error(str(p)+' '+str(exc))

    try:
        for key,p in vars(args).items():
            if isinstance(p,Path) and key!='output' and not p.is_file():
                parser.error('missing '+str(p))
        if mode in ('env','layout'):
            if mode=='layout' and args.output and args.output.exists() and args.output.samefile(args.file):
                parser.error('output must differ from input')
            obj = environment() if mode=='env' else presentation(args.file,True)
            data = json.dumps(obj,ensure_ascii=False,indent=2)
            if args.output:
                args.output.parent.mkdir(parents=True,exist_ok=True)
                args.output.write_text(data+'\n', encoding='utf8')
            else:
                print(data)
            return 0
        case = check.obj(read(args.case),'case') if getattr(args,'case',None) else {}
        if mode=='result':
            check.result(read(args.file),case)
        elif mode=='notes':
            text = args.notes.read_text(encoding='utf-8-sig')
            doc = read(args.result)
            check.notes(text,doc)
            if args.by_page or args.source:
                tools = review_tools()
                audit = tools.Review()
                try:
                    audit.notes(text,doc,args.source)
                except Exception as exc:
                    audit.skip('page comparison',exc)
                check.info['review'] = audit.data
        else:
            doc = read(args.result) if args.result else None
            check.deck(args.file, doc, case)
            if args.preview:
                tools = review_tools()
                audit = tools.Review()
                tools.preview(audit,args.file,args.preview,doc)
                check.info['review'] = audit.data
    except Exception as exc:
        check.errors.append('%s %s: %s: %s' % (mode,getattr(args,'file',''),type(exc).__name__,exc))
    print(json.dumps(dict(errors=check.errors,warnings=check.warnings,
                          error_count=len(check.errors),warning_count=len(check.warnings),
                          details=check.info),ensure_ascii=False))
    return int(bool(check.errors))


if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf8')
    sys.exit(main())
