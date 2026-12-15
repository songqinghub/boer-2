import argparse, csv, hashlib, json, math, os, re, subprocess, sys, tempfile, zipfile
from pathlib import Path as P
import xml.etree.ElementTree as ET

def check(ok, msg):
    if not ok: raise ValueError(msg)

def read(p): return json.loads(P(p).read_text('utf-8-sig'))
def save(p,data): P(p).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n','utf-8')
def sha(p): return hashlib.sha256(P(p).read_bytes()).hexdigest()
def folder(p):
    p=P(p); p.mkdir(parents=True,exist_ok=True)
    return p
def local(e): return str(e.tag).split('}')[-1]
def inside(root,name):
    path=(P(root)/name).resolve()
    check(path.is_relative_to(P(root).resolve()),f'outside root {name}')
    return path
def index(tree):
    ids={}
    for e in tree.iter():
        k=e.get('id')
        if k:
            check(k not in ids,'duplicate '+k)
            ids[k]=e
    return ids
def rows(p):
    with open(p,encoding='utf-8-sig',newline='') as f:
        data=csv.reader(f); header=next(data,[])
        return [dict(zip(header,r)) for r in data]

def locate(p,terms):
    import fitz,itertools
    with fitz.open(p) as doc:
        if doc.needs_pass:return dict(issue='password_required')
        matches={k:dict(total=0,hits=[]) for k in terms}
        blank=[]
        for n,page in enumerate(doc,1):
            words=page.get_text('words')
            if not words:blank.append(n)
            for _,block in itertools.groupby(words,key=lambda w:w[5]):
                line='';spans=[]
                for w in block:
                    if line:line+=' '
                    spans.append((len(line),len(line)+len(w[4]),w[:4]))
                    line+=w[4]
                for k,m in matches.items():
                    bound='[a-zA-Z0-9]'
                    pattern=('(?<!'+bound+')' if re.fullmatch(bound,k[0]) else '')+re.escape(' '.join(k.split()))+('(?!'+bound+')' if re.fullmatch(bound,k[-1]) else '')
                    for hit in re.finditer(pattern,line,re.I|re.A):
                        m['total']+=1
                        if len(m['hits'])>=12:continue
                        box=fitz.Rect()
                        for a,b,r in spans:
                            if b>hit.start() and a<hit.end():box|=fitz.Rect(r)
                        m['hits'].append(dict(page=n,box_display_pt=[round(v,2) for v in box*page.rotation_matrix],context=line[max(0,hit.start()-100):hit.end()+160]))
        return dict(pages=len(doc),pages_without_text=blank,matches=matches)

def inventory(root,out,find):
    root=P(root);case=read(root/'case.json')
    report={k:case[k] for k in ('case_id','output_contract')}
    report.update(files=[],workorder=[])
    def flatten(obj,key):
        if obj and isinstance(obj,(dict,list)):
            for k,v in (obj.items() if isinstance(obj,dict) else enumerate(obj)):
                flatten(v,key+'/'+str(k).replace('~','~0').replace('/','~1'))
        else: report['workorder'].append(dict(file=name,pointer=key,value=obj))
    if find:report['pdf_sources']={}
    for p in sorted(root.rglob('*'),key=lambda p:p.as_posix()):
        if p.is_symlink() or not p.is_file():continue
        name=p.relative_to(root).as_posix()
        report['files'].append(dict(path=name,bytes=p.stat().st_size))
        if 'workorder' in p.name.lower() and p.suffix.lower()=='.json':flatten(read(p),'')
        if find and p.suffix.lower()=='.pdf':
            try:r=locate(p,find)
            except Exception as e:r=dict(issue=str(e),next='Inspect physical page or OCR')
            report['pdf_sources'][name]=r
    save(out,report)

images={'.jpg':'JPEG','.jpeg':'JPEG','.png':'PNG','.tif':'TIFF','.tiff':'TIFF'}
def inspect_file(p):
    ext=p.suffix.lower()
    if ext=='.svg':
        t=ET.parse(p).getroot()
        check(local(t)=='svg' and any(local(e) in 'text path rect circle ellipse polygon polyline line use'.split() for e in t.iter()),p)
    elif ext=='.pptx':
        from pptx import Presentation
        with zipfile.ZipFile(p) as z:check(not z.testzip(),p)
        slides=Presentation(str(p)).slides
        check(len(slides),p)
        for slide in slides:slide.slide_layout,list(slide.shapes)
        return len(slides)
    elif ext=='.pdf':
        try:import fitz
        except ImportError:
            info=subprocess.check_output(['pdfinfo',str(p)])
            n=int(re.search(rb'Pages:\s*(\d+)',info)[1]);check(n,p);return n
        with fitz.open(p) as doc:
            check(doc.is_pdf and len(doc),p)
            for page in doc:page.get_displaylist()
            return len(doc)
    elif ext in images:
        from PIL import Image
        with Image.open(p) as im:
            check(im.format==images[ext],p); im.verify()
        with Image.open(p) as im:im.load()

def verify(case,root,files,draft):
    c=read(case);root=P(root);dest=root/'result.json';r=read(draft or dest)
    check(isinstance(r,dict) and r['case_id']==c['case_id'] and type(r['case_id'])==type(c['case_id']),'case_id')
    con=c['output_contract']
    required=con if isinstance(con,list) else con.get('required',[] if 'properties' in con else list(con))
    for k in required:check(k in r,'missing '+k)
    types=dict(string=[str],array=[list],object=[dict],boolean=[bool],integer=[int],number=[float,int]);types['null']=[type(None)]
    for k,d in (con.get('properties',{}) if isinstance(con,dict) else {}).items():
        if k in r and 'type' in d:
            ts=d['type'];check(any(type(r[k]) in types.get(t,[]) for t in (ts if isinstance(ts,list) else [ts])),'type '+k)
    def collect(v):
        if isinstance(v,str) and P(v).suffix.lower() in [*images,'.pdf','.pptx','.svg','.eps']:yield v
        elif isinstance(v,list):
            for a in v:yield from collect(a)
        elif isinstance(v,dict):
            for k in 'path file filename files artifacts pdf png pptx svg preview'.split():yield from collect(v.get(k))
    counts={};pair=[]
    for k,ext in zip(['editable_source','export_artifact'],['.pptx','.pdf']):
        found=list(collect(r.get(k)))
        if k in required and str(r.get('status')).casefold() in 'success completed complete ok 成功 完成'.split():check(found,'empty '+k)
        files+=found;pair.append([inside(root,v) for v in found if v.lower().endswith(ext)])
    for v in files:
        p=inside(root,v)
        check(p.is_file() and p.stat().st_size,p)
        if p not in counts:counts[p]=inspect_file(p)
    if all(len(a)==1 for a in pair):check(counts[pair[0][0]]==counts[pair[1][0]],'page mismatch')
    if draft:
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:tmp=P(f.name)
        try:save(tmp,r);os.replace(tmp,dest)
        finally:tmp.unlink(missing_ok=True)
    print('checked',len(counts),'files')

def main():
    cli=argparse.ArgumentParser()
    subs=cli.add_subparsers(dest='action',required=True)
    def command(name,*args):
        parser=subs.add_parser(name)
        for arg in args:parser.add_argument(arg)
        return parser
    command('inventory','root','out').add_argument('--find',action='append',default=[])
    for k in ['draw','tree','layers']:command(k,'spec','out')
    for k in ['links','ports','patch','simple']:command(k,'svg','plan','out')
    command('claims','root','plan','artifact','out')
    q=command('proof','svg','out');q.add_argument('--before');q.add_argument('--protect',action='append',default=[]);q.add_argument('--dpi',type=int,default=200)
    q=command('verify','case','root');q.add_argument('files',nargs='*');q.add_argument('--draft')
    command('demo')
    kw=vars(cli.parse_args());action=kw.pop('action')
    if kw.get('dpi',1)<=0:cli.error('positive dpi required')
    if action=='inventory':
        kw['find']=list(dict.fromkeys(v.strip() for v in kw['find']))
        if '' in kw['find']:cli.error('empty --find')
    module=dict(inventory='diagram',verify='diagram',proof='render',ports='render',draw='scene',layers='scene',tree='scene',patch='editing',simple='editing',links='editing',claims='audit',demo='example')[action]
    return getattr(__import__(module),action)(**kw)
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        print(sys.argv[1],type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
