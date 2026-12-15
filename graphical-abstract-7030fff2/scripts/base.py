import csv, hashlib, json, math, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from collections import Counter,defaultdict

ROOT=Path(__file__).resolve().parents[1]
def load(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def string(o):return json.dumps(o,ensure_ascii=False,allow_nan=False,default=str)
def save(path,data):
    if not path:return
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    raw=data if isinstance(data,bytes) else (data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False,default=str)).encode()
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(raw)
    os.replace(f.name,p)
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def number(x):
    try:
        n=float(x)
        if not isinstance(x,bool) and math.isfinite(n):return n
    except (ValueError,TypeError):pass
def numeric(x):return isinstance(x,(float,int)) and number(x)!=None
def seq(s,*keys):return next((s[k] for k in keys if s.get(k)),[])
def parts(s):
    return seq(s,'panels','stages','compartments'),seq(s,'nodes','entities'),seq(s,'edges','relations'),s.get('embedded_bars',[])
def owner(n):return n.get('panel') or n.get('stage') or n.get('compartment')
def relation(e):return e.get('relation_type') or e.get('flow_type') or 'causal'
def safe(k):
    name=re.sub('[^a-zA-Z0-9._-]+','_',str(k))
    return name if re.match('[a-zA-Z]',name) else 'el_'+name
def eid(e,i):return e.get('id','e'+str(i))
def table(file,sheet=None,objects=True):
    p=Path(file);ext=p.suffix.lower();names=[]
    if ext in ('.csv','.tsv'):
        with p.open(encoding='utf-8-sig',newline='') as f:
            r=csv.DictReader(f,delimiter=',' if ext=='.csv' else '\t')
            return r.fieldnames or [],list(r),names
    if ext=='.json':
        rows=load(p)
        if objects and isinstance(rows,dict):rows=rows.get('rows',rows.get('data'))
        if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):raise ValueError('Expected JSON row array')
        return list(dict.fromkeys(k for r in rows for k in r)),rows,names
    if ext in ('.xlsx','.xlsm','.xls'):
        if ext=='.xls':
            import xlrd
            b=xlrd.open_workbook(str(p));names=b.sheet_names()
            page=b.sheet_by_name(sheet) if isinstance(sheet,str) else b.sheet_by_index(sheet or 0)
            data=[page.row_values(i) for i in range(page.nrows)]
        else:
            import openpyxl
            b=openpyxl.load_workbook(p,read_only=True,data_only=True)
            try:
                names=b.sheetnames
                data=list(b[sheet if isinstance(sheet,str) else names[sheet or 0]].values)
            finally:b.close()
        fields=list(map(str,data[0]))
        return fields,[dict(zip(fields,r)) for r in data[1:]],names
    raise ValueError('Unsupported table '+ext)
def command(args,timeout=45):
    proc=subprocess.run(list(map(str,args)),capture_output=True,timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode:raise RuntimeError((proc.stderr or proc.stdout).decode(errors='replace')[-500:] or str(proc.returncode))
    return proc.stdout.decode('utf8',errors='replace')
def fonts(zh=False):
    if shutil.which('fc-list'):
        try:
            rows=command(['fc-list']+([':lang=zh'] if zh else [])+['--format=%{family}\\n'],8)
            families=sorted(set(v.strip() for row in rows.splitlines() for v in row.split(',') if v.strip()))
            if families:return families
        except Exception:pass
    if os.name=='nt':
        files={x.stem.lower() for x in Path(os.environ.get('WINDIR','C:/Windows'),'Fonts').glob('*')}
        mapping={'msyh':'Microsoft YaHei','simhei':'SimHei','simsun':'SimSun','notosanssc-vf':'Noto Sans SC','arial':'Arial','calibri':'Calibri'}
        return [n for k,n in mapping.items() if k in files and (not zh or k not in ('arial','calibri'))]+([] if zh else sorted(files))
    return []
def preferred(families,zh):
    order=['Noto Sans CJK SC','Noto Sans SC','WenQuanYi Micro Hei','Source Han Sans SC','Droid Sans Fallback','Microsoft YaHei','SimHei'] if zh else ['Arial','Helvetica','Liberation Sans','DejaVu Sans']
    return [x for x in order if x in families]
def stack(s,override):
    default=s.get('font_family') or 'Arial, Helvetica, Liberation Sans, DejaVu Sans, sans-serif'
    if override:return override
    if re.search('[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]',string(s)):
        f=fonts(True)
        if f:default=(preferred(f,True) or f)[0]+', '+default
    return default
V='1.0.0'
CFG=load(ROOT/'guide/presets.json')
PRE=CFG['presets']
SVG='http://www.w3.org/2000/svg'
def tree(file):
    from lxml import etree as et
    return et.parse(str(file),et.XMLParser(resolve_entities=False,no_network=True))
def tag(n):return n.tag.split('}')[-1] if isinstance(n.tag,str) else ''
def fmt(x):return str(round(x,1)) if isinstance(x,float) else str(x)
def attr(n,**kw):
    for k,v in kw.items():
        if v is not None:n.set(k.replace('_','-'),fmt(v))
    return n
def el(p,name,**kw):
    from lxml import etree as et
    return attr(et.SubElement(p,'{'+SVG+'}'+name),**kw)
def canvas(w,h,view):
    from lxml import etree as et
    return attr(et.Element('{'+SVG+'}svg',nsmap={None:SVG}),version='1.1',width=f'{w:g}mm',height=f'{h:g}mm',viewBox=view)
def xml(n):
    from lxml import etree as et
    return et.tostring(n,encoding='utf-8',xml_declaration=True)
def text(n):return ''.join(n.itertext()).strip()
def boxover(a,b):return [min(x+w,u+z)-max(x,u) for x,w,u,z in zip(a[:2],a[2:],b[:2],b[2:])]

