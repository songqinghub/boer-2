from base import *
import platform, importlib, statistics

def probe(a):
    inp=Path(a.input_dir)
    report=dict(os=platform.platform(),python=sys.version,interpreter=sys.executable,cwd=os.getcwd(),files=[],modules={},commands={},errors=[])
    for key in ['work_dir','output_dir']:
        Path(getattr(a,key)).mkdir(parents=True,exist_ok=True)
    if not inp.is_dir():report['errors'].append('Missing input directory')
    for p in sorted(inp.rglob('*')):
        if p.is_file():report['files'].append(dict(relative=str(p.relative_to(inp)),full=str(p.resolve()),extension=p.suffix,bytes=p.stat().st_size))
    for p in [a.resources_file,'environment/resources.yaml','/app/environment/resources.yaml',inp/'resources.yaml']:
        if p and Path(p).is_file():
            report.update(resources_file=str(p),resources=Path(p).read_text(encoding='utf8')[:4000]);break
    try:
        case=load(inp/'case.json')
        if not isinstance(case,dict):raise ValueError('case must be an object')
        report.update(case=case,case_id=case.get('case_id') or case.get('id'),output_contract=case.get('output_contract'))
    except Exception as e:report['errors'].append(str(e))
    try:
        task=(inp/'task.md').read_text(encoding='utf-8-sig')
        report.update(task_preview=task[:12000],task_length=len(task))
    except Exception as e:report['errors'].append(str(e))
    for name in 'pdftotext pdfimages pdftoppm pdfinfo pdffonts tesseract rsvg-convert inkscape cairosvg chromium chromium-browser google-chrome chrome msedge playwright libreoffice soffice latex pdflatex xelatex gs gswin64c fc-list fc-match mutool magick convert'.split():
        report['commands'][name]=shutil.which(name)
    for name in 'fitz pdfplumber pypdf matplotlib numpy pandas scipy PIL lxml cairosvg svgwrite reportlab openpyxl yaml weasyprint playwright pytesseract xlrd'.split():
        try:report['modules'][name]=str(getattr(importlib.import_module(name),'__version__','present'))
        except Exception as e:report['modules'][name]=dict(error=str(e))
    f=fonts()
    report.update(fonts=f,font_stack=preferred(f,False)[:3]+preferred(f,True)[:2]+['sans-serif'],
                  missing=[k for k,v in report['commands'].items() if not v]+[k for k,v in report['modules'].items() if isinstance(v,dict)],
                  suggested=[n for n in ['rsvg-convert','inkscape','cairosvg','chromium','chromium-browser','google-chrome','fitz','soffice'] if report['commands'].get(n) or isinstance(report['modules'].get(n),str)])
    save(a.out,report)
    return report,int(bool(report['errors']))

def pdf(p,a,r):
    pages=[];tables=[];images={};warnings=r['warnings']
    dest=Path(a.render_pages_dir) if a.render_pages_dir else None
    if dest:dest.mkdir(parents=True,exist_ok=True)
    def add(t,backend):pages.append(dict(page=len(pages)+1,text=t,char_count=len(t.strip()),backend=backend,ocr_used=False))
    def render(dir,dpi):
        try:
            import fitz
            with fitz.open(p) as doc:
                for i,page in enumerate(doc,1):
                    if i>12:break
                    file=dir/f'page-{i}.png'
                    page.get_pixmap(dpi=dpi).save(file);images[i]=file
        except Exception as e:warnings.append('render '+str(e))
        if len(images)<min(12,len(pages)) or not images:
            if shutil.which('pdftoppm'):
                try:
                    command(['pdftoppm','-png','-r',dpi,'-l',12,p,dir/'fallback'])
                    for x in dir.glob('fallback-*.png'):images.setdefault(int(x.stem.split('-')[-1]),x)
                except Exception as e:warnings.append(str(e))
    try:
        import fitz
        with fitz.open(p) as doc:
            for page in doc:add(page.get_text(),'fitz')
    except Exception as e:warnings.append('fitz '+str(e))
    try:
        import pdfplumber
        with pdfplumber.open(p) as doc:
            for i,page in enumerate(doc.pages,1):
                if i>len(pages):add(page.extract_text() or '','pdfplumber')
                try:
                    for j,t in enumerate(page.extract_tables(),1):
                        rows=[row for row in t if any(str(c or '').strip() for c in row)]
                        tables.append(dict(page=i,index=j,row_count=len(rows),rows=rows[:50]))
                except Exception as e:warnings.append(f'Tables page {i}: {e}')
    except Exception as e:warnings.append('pdfplumber '+str(e))
    if not pages:
        try:
            for t in command(['pdftotext','-layout',p,'-']).rstrip('\f').split('\f'):add(t,'pdftotext')
        except Exception as e:warnings.append(str(e))
    if dest:render(dest,150)
    r.update(pages=pages,tables=tables,page_images={str(i):str(f) for i,f in images.items()})
    sparse=[row for row in pages if row['char_count']<20]
    if sparse:
        where=dest or (Path(a.out).parent if a.out else Path('/app/work'))
        where.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=where) as tmp:
            exe=shutil.which('tesseract') if not a.no_ocr else None
            if exe and not images:render(Path(tmp),200)
            for row in sparse:
                i=row['page']
                if exe and i in images:
                    try:
                        recognized=command([exe,images[i],'stdout']).strip()
                        if recognized:
                            row.update(text=recognized,char_count=len(recognized),ocr_used=True,backend='Tesseract');continue
                    except Exception as e:warnings.append(str(e))
                warnings.append(f'Page {i}: inspect original, OCR disabled, unavailable or empty')
    if not pages:raise ValueError('No page records')

def extract(a):
    p=Path(a.file);ext=p.suffix.lower()
    r=dict(file=str(p),warnings=[])
    try:
        r['sha256']=digest(p)
        if ext=='.pdf':pdf(p,a,r)
        elif ext=='.json' and isinstance((obj:=load(p)),dict):
            r.update(keys=list(obj),content=obj)
        elif ext in ('.csv','.tsv','.xls','.xlsx','.xlsm','.json'):
            cols,rows,names=table(p)
            profile={}
            for k in cols:
                values=[row[k] for row in rows if row.get(k)!=None and str(row[k]).strip()]
                item=dict(nonempty=len(values),missing=len(rows)-len(values))
                nums=list(map(number,values))
                if nums and None not in nums:item.update(min=min(nums),max=max(nums),mean=round(statistics.mean(nums),6))
                else:
                    cats=list(dict.fromkeys(map(str,values)))
                    item.update(category_count=len(cats),categories=cats[:30])
                profile[k]=item
            r.update(columns=cols,row_count=len(rows),sheets=names,sample=rows[:15],profile=profile)
        elif ext=='.svg':
            root=tree(p).getroot()
            items=list(root.iter())
            r.update(viewBox=root.get('viewBox'),width=root.get('width'),height=root.get('height'),
                     layers=[dict(id=n.get('id'),label=n.get('{http://www.inkscape.org/namespaces/inkscape}label') or n.get('label'),children=len(n)) for n in root if tag(n)=='g'],
                     elements=len(items),markers=[n.get('id') for n in items if tag(n)=='marker'],images=sum(tag(n)=='image' for n in items),
                     texts=[dict(id=n.get('id'),entity_id=n.get('data-entity-id'),x=n.get('x'),y=n.get('y'),size=n.get('font-size'),text=text(n)) for n in items if tag(n)=='text'],
                     fonts=sorted({s for n in items for s in [n.get('font-family'),*re.findall(r'font-family\s*:\s*([^;]+)',n.get('style',''))] if s}))
        else:
            full=p.read_text(encoding='utf-8-sig');lines=full.splitlines()
            hints=[dict(line=i,value=m[0],context=s[max(0,m.start()-70):m.start()+90]) for i,s in enumerate(lines,1) for m in re.finditer(r'[+-]?\d+(?:\.\d+)?\s*(?:[μµnumkMG]?mol/L|[μµnumkMG]?(?:Pa|Hz|W|V|A|g|m|M|s|L)|°C|min|h|倍|×|%)',s)]
            r.update(text=full,line_count=len(lines),characters=len(full),headings=[(i,s) for i,s in enumerate(lines,1) if re.match(r'^#+\s',s)][:50],quantities=hints[:100])
    except Exception as e:r['error']=str(e)
    save(a.out,r)
    if 'text' in r:r['text']=r['text'][:500]
    return r,int('error' in r)

