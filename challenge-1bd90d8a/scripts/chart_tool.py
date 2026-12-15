"""Traceable science charts. Python 3.10+."""
import argparse,ast,csv,hashlib,json,math,os,posixpath,re,shutil,struct,subprocess,sys,tempfile,zipfile,zlib
from decimal import Decimal,InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as E
from copy import deepcopy
from collections import defaultdict

VERSION='1.1.0'
META=dict(schema_version='1.0',tool_version=VERSION)
P=Path
def check(condition,msg):
    if not condition: raise ValueError(msg)
def num(x):return type(x) in (int,float) and math.isfinite(x)
def string(x):return isinstance(x,str) and x.strip()
def ident(x):return string(x) and re.fullmatch('[A-Za-z_][A-Za-z0-9_.-]*',x)
def unique(items,key):
    result={}
    for item in items:
        name=item[key]
        check(ident(name) and name not in result,f'invalid/duplicate {key} {name}')
        result[name]=item
    return result
def pairs(items):
    d={}
    for k,v in items:
        check(k not in d,'duplicate key '+k)
        d[k]=v
    return d
def finite(s):
    n=float(s)
    check(num(n),'nonfinite '+str(s))
    return n
def parse(s):return json.loads(s,object_pairs_hook=pairs,parse_float=finite,parse_constant=finite)
def read(p):return parse(P(p).read_text('utf8'))
def dump(obj):return (json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def eq(a,b):return dump(a)==dump(b)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(P(p).read_bytes())
def put(p,b):
    p=P(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    f=tempfile.NamedTemporaryFile(dir=p.parent,delete=False)
    try:
        with f:
            f.write(b if isinstance(b,bytes) else dump(b))
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name,p)
    finally:P(f.name).unlink(missing_ok=True)
def snap(paths):
    return {p:p.read_bytes() if p.exists() else None for p in paths}
def restore(old):
    for p,b in old.items():
        if b is None:p.unlink(missing_ok=True)
        elif not p.exists() or p.read_bytes()!=b:put(p,b)
def batch(items):
    check(len({p.resolve() for p,b in items})==len(items),'duplicate destination')
    old=snap(p for p,b in items)
    try:
        for p,b in items:put(p,b)
    except Exception:
        restore(old)
        raise
def problem(where,msg,code='invalid',severity='error'):
    return dict(location=where,reason=str(msg),severity=severity,code=code)
def report(issues,strict=False,**kw):
    status='failed' if strict and issues or any(i['severity']=='error' for i in issues) else 'pass_with_warnings' if issues else 'pass'
    return dict(**META,status=status,issues=issues,**kw)
def blank(x):
    if type(x)!=dict:return '' if type(x)==str else [] if type(x)==list else None
    for k in ('const','default'):
        if k in x:return x[k]
    if x.get('enum'):return x['enum'][0]
    t=x.get('type')
    if type(t)==list:t=next((i for i in t if i not in ('null',None)),'null')
    if t=='object':return {k:blank(v) for k,v in x.get('properties',{}).items()}
    if isinstance(t,str):return dict(string='',integer=0,number=0,boolean=False,array=[]).get(t)
    return {k:blank(v) for k,v in x.items()}
def init(a):
    c=read(a.case)
    i,o=c['case_id'],c['output_contract']
    check(type(i) in (int,str) and type(o)==dict,'case/contract')
    tree=o['properties'] if o.get('type')=='object' and type(o.get('properties'))==dict else o
    r={k:blank(v) for k,v in tree.items()}
    r.update(case_id=i,status='partial',unresolved=[{'issue':'initialization'}],failures=[],provenance=dict(tool_version=VERSION,state='initialization',case_path=str(a.case)))
    put(a.output,r)
    if a.contract_snapshot:put(a.contract_snapshot,o)
def col(i):
    return (col((i-1)//26) if i>26 else '')+chr(65+(i-1)%26)
def loc(obj,sources):
    L=obj['source_locators']
    check(type(L)==list and L and all(v['source_id'] in sources and string(v['locator']) for v in L),'source_locators')
def tables(j,verify=False):
    check(string(j['case_id']),'case_id must be nonempty string')
    ss=unique(j['sources'],'source_id')
    tt=unique(j['tables'],'table_id')
    check(ss and tt,'empty freeze')
    cells={}
    for k,s in ss.items():
        check(string(s['kind']) and string(s['path']) and re.fullmatch('[a-f0-9]{64}',s['sha256']),k+' source')
        if verify:check(not s['path'].startswith('synthetic://') and digest(s['path'])==s['sha256'],k+' source hash')
    for k,t in tt.items():
        check(t['source_id'] in ss and string(t['locator']),k+' locator')
        cc=unique(t['columns'],'name')
        rr=unique(t['rows'],'row_id')
        check(cc and rr,k+' empty')
        if verify:
            check(len({str(r['source_row']) for r in rr.values()})==len(rr) and all(re.fullmatch('[1-9][0-9]*',str(r['source_row'])) for r in rr.values()),k+' row locators')
            check(len({c['source_column'].upper() for c in cc.values()})==len(cc),k+' column locators')
        for c in cc.values():check(string(c['label']) and string(c['unit']) and re.fullmatch('[A-Za-z]+',c['source_column']),str(c))
        for rid,r in rr.items():
            check(r['cells'].keys()==cc.keys() and str(r['source_row']).strip(),rid+' columns')
            for f,v in r['cells'].items():
                valid=(num(v['value']) or type(v['value'])==str) if v['status']=='present' else v['status'] in ('missing','not_applicable') and v['value'] is None
                check(valid and v['unit']==cc[f]['unit'] and type(v['raw'])==str,rid+' '+f+' cell/status/unit')
                cells[k,rid,f]=v
    return ss,tt,cells
def grid(t,path):
    if P(path).suffix.lower()=='.csv':
        with open(path,encoding='utf-8-sig',newline='') as f:
            return {i:{col(a):b for a,b in enumerate(r,1)} for i,r in enumerate(csv.reader(f,strict=True))},0,'record after header'
    check(P(path).suffix.lower()=='.xlsx','manual evidence required')
    with zipfile.ZipFile(path) as z:
        xml=lambda p:E.fromstring(z.read(p))
        sheets=pairs([(s.get('name'),next(v for k,v in s.attrib.items() if k.endswith('}id'))) for s in xml('xl/workbook.xml').findall('.//{*}sheet')])
        m=re.search(r"sheet '([^']+)'",t['locator'])
        name=t.get('sheet') or (m[1] if m else next(iter(sheets)) if len(sheets)==1 else '')
        check(name in sheets,'sheet required or unknown')
        rel=next(r.get('Target') for r in xml('xl/_rels/workbook.xml.rels') if r.get('Id')==sheets[name])
        shared=[''.join(v.text or '' for v in s.iterfind('.//{*}t')) for s in xml('xl/sharedStrings.xml')] if 'xl/sharedStrings.xml' in z.namelist() else []
        g=defaultdict(dict)
        for c in xml(posixpath.normpath(posixpath.join('xl',rel)).lstrip('/')).findall('.//{*}c'):
            m=re.fullmatch('([A-Z]+)([1-9][0-9]*)',c.get('r'))
            k,i=m[1],int(m[2])
            check(k not in g[i],'duplicate XLSX locator')
            v=c.findtext('{*}v')
            check(v not in ('',None) or c.find('{*}f') is None,'missing cache '+m[0])
            kind=c.get('t','n')
            check(kind in ('s','inlineStr','str','n','b','d'),'unsupported '+kind)
            g[i][k]=shared[int(v)] if kind=='s' else ''.join(x.text or '' for x in c.findall('.//{*}t')) if kind=='inlineStr' else v or ''
        h=t.get('header_row',1)
        check(re.fullmatch('[1-9][0-9]*',str(h)),'header_row')
        return g,int(h),'physical row in '+name
def compare(raw,c):
    errors=[]
    if raw!=c['raw']:errors.append('raw differs')
    v=c['value']
    try:d=Decimal(raw.strip())
    except InvalidOperation:d=None
    if d is not None and (not d.is_finite() or not math.isfinite(float(d))):errors.append('nonfinite')
    if type(v)==str and v!=raw or num(v) and d!=Decimal(str(v)):errors.append('typed differs')
    if v is None and d is not None and d.is_finite():errors.append('number masked as missing')
    if v is not None and not raw.strip():errors.append('blank present')
    return errors
def verify_identity(proof,ss,t):
    src=ss[proof['source_id']]
    check(digest(src['path'])==src['sha256'],'identity hash')
    lines=P(src['path']).read_text('utf-8-sig').splitlines()
    i=proof['line']
    check(type(i)==int and 1<=i<=len(lines) and proof['quote'] in lines[i-1],'identity quote differs')
    c=unique(t['columns'],'name')[proof['field']]
    check(string(c.get('source_header')) and c['source_header'] in proof['quote'],'field not in identity quote')

def audit(j):
    ss,tt,cells=tables(j)
    issues=[]; results=[]
    for k,t in tt.items():
        s=ss[t['source_id']];path=s['path']
        a=dict(table_id=k,source=s,cells=0,missing=0,zero=0,nonfinite=0,duplicates=[],issues=[])
        results.append(a)
        if path.startswith('synthetic://'):
            a['status']='synthetic_skip';continue
        def err(p,msg):a['issues'].append(problem(k+' '+p,msg,'source'))
        try:
            a['actual_sha256']=digest(path)
            if a['actual_sha256']!=s['sha256']:err(path,'hash mismatch')
            check(P(path).suffix.lower()=='.'+s['kind'].lower(),'source kind')
            g,h,a['convention']=grid(t,path)
            check(h in g,'header absent')
            a['headers']=g[h]
            for label,values in [('headers',[v for v in g[h].values() if v]),('columns',[c['source_column'].upper() for c in t['columns']]),('rows',[str(r['source_row']) for r in t['rows']])]:
                dup=sorted({v for v in values if values.count(v)>1})
                if dup:a['duplicates']+=dup;err(label,'duplicate '+str(dup))
            for r in t['rows']:
                n=str(r['source_row'])
                check(re.fullmatch('[1-9][0-9]*',n) and int(n)!=h,'bad source_row '+n)
                for c in t['columns']:
                    key=c['source_column'].upper()
                    v=r['cells'][c['name']]
                    if 'source_header' in c and g[h].get(key)!=c['source_header']:err(key,'source header differs')
                    if key not in g[h]:err(key,'missing column header')
                    bad=compare(g.get(int(n),{}).get(key,''),v)
                    a['cells']+=1;a['zero']+=v['value']==0;a['missing']+=v['value'] is None;a['nonfinite']+='nonfinite' in bad
                    for msg in bad:err(key+n,msg)
        except Exception as e:err(path,e)
        issues+=a['issues'];a['status']='failed' if a['issues'] else 'pass'
    for se in j.get('series',[]):
        if 'identity' in se:
            try:
                q=se['identity']
                check(se['label']==q['label'] and se['y_field']==q['field'] and string(q['subject']) and q['subject'] in q['label'] and q['subject'] in q['quote'],'identity mismatch')
                verify_identity(q,ss,tt[se['table_id']])
            except Exception as e:issues.append(problem(se['series_id'],e,'identity'))
    return report(issues,tables=results)

DEFAULT=dict(schema_version='1.0',background='#FFFFFF',font_family='Arial, Helvetica, DejaVu Sans, sans-serif',font_size=12,axis_color='#263238',axis_stroke_width=1.2,grid=True,grid_color='#CFD8DC',grid_stroke_width=.7,tick_count=5,bar_width_fraction=.64,bar_baseline=0,error_stroke_width=1.2,error_cap_width=8,point_radius=5,line_stroke_width=1.8,legend_visible=True,title=None,heatmap_low='#F7FBFF',heatmap_high='#08306B')
def color(c):return isinstance(c,str) and re.fullmatch('#[0-9a-fA-F]{6}',c)
def style(s):
    s=DEFAULT|s
    check(set(s)<=set(DEFAULT)|{'width','height','legend_wrap','tick_wrap'} and {'width','height'}<=set(s),'style keys')
    for k,v in s.items():
        if k in ('grid','legend_visible'):ok=type(v)==bool
        elif k=='title':ok=v is None or type(v)==str
        elif k in ('schema_version','font_family'):ok=string(v)
        elif k.endswith('color') or k.startswith('heatmap') or k=='background':ok=color(v)
        elif k=='tick_count':ok=type(v)==int and v>=2
        else:ok=num(v) and (k=='bar_baseline' or v>0)
        check(ok,'style '+k)
    check(s['width']>=200 and s['height']>=160 and s['bar_width_fraction']<=1,'canvas/fraction')
    return s
def ink(s):
    v=dict(color='#2166AC',symbol='circle',line_dash='solid')|s['style']
    d=v['line_dash']
    check(color(v['color']) and v['symbol'] in ('circle','triangle','diamond','square') and (d=='solid' or re.fullmatch(r'\d+(?:\.\d+)?(?: \d+(?:\.\d+)?)*',d) and any(finite(x)>0 for x in d.split())),s['series_id']+' ink')
    return v['color'],v['symbol'],d
def cat(s):return s['type'] in ('band','categorical')
def transform(s,v):
    check(num(v),'number required')
    return math.log10(v) if s['type']=='log' else v
def pos(s,v):
    a,b=s['range'];d=s['domain']
    if cat(s):return a+(d.index(v)+.5)*(b-a)/len(d)
    l,h=map(lambda x:transform(s,x),d)
    return a+(transform(s,v)-l)*(b-a)/(h-l)
def inv(s,x):
    a,b=s['range'];d=s['domain']
    if cat(s):return d[max(0,min(len(d)-1,math.floor((x-a)*len(d)/(b-a))))]
    l,h=[transform(s,v) for v in d]
    z=l+(x-a)*(h-l)/(b-a)
    return 10**z if s['type']=='log' else z
def inside(s,x):return min(s['domain'])<=x<=max(s['domain'])
def key(m):return (m['table_id'],m['row_id'],m['field'])
def idx(j):
    a,b=defaultdict(list),defaultdict(list)
    for m in j['mappings']:
        a['|'.join(key(m))].append(m['mapping_id']);b[m['mark_id']].append(m['mapping_id'])
    return {k:sorted(v) for k,v in a.items()},{k:sorted(v) for k,v in b.items()}
def errinfo(s,c):
    e=s.get('error')
    if not e:return None
    y=c['y']['value'];rep=e['representation']
    if rep=='symmetric':
        v=c['error']['value'];check(num(v) and v>=0,'negative error')
        return y-v,y+v
    l,h=c['error_low']['value'],c['error_high']['value']
    check(num(l) and num(h),'error numbers')
    if rep=='bounds':
        check(l<=h,'inverted bounds')
        return l,h
    check(min(l,h)>=0,'negative magnitude')
    return y-l,y+h
def expected(m,s,c,Y):
    ch=m['channel'];v=m['value']
    if ch=='color' or cat(Y):return {}
    if ch in ('x','y') or s['error']['representation']=='bounds':return dict(expected_coordinate=pos(Y,v))
    l,h=errinfo(s,c)
    if ch=='error':z=abs(pos(Y,h)-pos(Y,l)) if Y['type']=='log' else abs(pos(Y,v)-pos(Y,0))
    else:z=abs(pos(Y,l if ch=='error_low' else h)-pos(Y,c['y']['value']))
    return dict(expected_length=z)
def continuity(j):
    """Only evidence-designated sampling slots determine missing times."""
    tables_by_id=unique(j['tables'],'table_id')
    gaps=[];blocked=set()
    for se in j['series']:
        sid=se['series_id']
        if 'sampling' not in se:continue
        plan=se['sampling'];t=tables_by_id[se['table_id']];schedule=tables_by_id[plan['table_id']]
        check(all(g['mark_type'] in ('line','area') for g in j['marks'] if g['series_id']==sid),sid+' sampling needs line or area')
        def slots(tab,field,keys):
            rows=unique(tab['rows'],'row_id')
            check(type(keys)==list and keys and len(set(keys))==len(keys),sid+' sampling rows')
            times={}
            for rid in keys:
                c=rows[rid]['cells'][field]
                value=c['value']
                check(num(value) and value not in times,sid+' duplicate/invalid sampling time '+str(value))
                times[value]=rid
            return times,unique(tab['columns'],'name')[field]['unit']
        times,unit=slots(schedule,plan['field'],plan['row_ids'])
        observed,u=slots(t,se['x_field'],plan['observations'])
        check(u==unit and observed.keys()<=times.keys(),sid+' sampling unit or time outside plan')
        rr=unique(t['rows'],'row_id')
        ordered=[];pending=False
        for instant,rid in sorted(times.items()):
            r=observed.get(instant)
            if r is None or rr[r]['cells'][se['y_field']]['status']!='present':
                gaps.append(dict(series_id=sid,time=instant,unit=u,planned_cell='|'.join([plan['table_id'],rid,plan['field']]),observed_row=r,kind='absent_row' if r is None else 'missing_cell'))
                pending=True
            else:
                if pending and ordered:blocked.add((sid,ordered[-1]))
                ordered.append(r);pending=False
        check(ordered==se['row_ids'],sid+' row_ids must equal all valid observations in increasing time order')
    return gaps,blocked

def wrap_label(value,limit,font):
    """Break at a word boundary when possible. Keep source spelling and spaces."""
    lines=[]
    while value:
        width=0;cut=0;space=0
        for char in value:
            width+=font*(1 if ord(char)>0x2e80 else .34 if char.isspace() else .6)
            if width>limit:break
            cut+=1
            if char.isspace():space=cut
        check(cut>0,'label width too small')
        if cut<len(value) and space:cut=space
        lines.append(value[:cut]);value=value[cut:]
    return lines
def visible(n):
    if n.tag=='text':return n.text
    if n.get('data-wrap')=='true':return ''.join(v.text or '' for v in n.findall('text'))
    return None

def validate(j,strict=False,verify=False,build=False,refresh=False):
    ss,tt,cells=tables(j,verify)
    check(string(j['schema_version']),'schema_version')
    for k in 'sources tables series scales marks mappings legend_entries uncertainties'.split():check(type(j[k])==list,k)
    series=unique(j['series'],'series_id');scales=unique(j['scales'],'scale_id');marks=unique(j['marks'],'mark_id')
    unique(j['mappings'],'mapping_id');unique(j['legend_entries'],'legend_id');unique(j['uncertainties'],'id')
    for u in j['uncertainties']:check(string(u['issue']) and string(u['impact']) and u['status'] in ('open','resolved') and type(u['affected_ids'])==list,'uncertainty')
    issues=[];ids=set()
    def reserve(i):
        check(ident(i) and i not in ids,'svg id '+str(i));ids.add(i)
    for k,s in scales.items():
        loc(s,ss);reserve(s['label_svg_id'])
        d=s['domain'];r=s['range']
        check(s['axis'] in ('x','y','color') and string(s['label']) and string(s['unit']) and (s['unit']=='unitless' or s['unit'] in s['label']),k+' label/unit')
        check(type(r)==list and len(r)==2 and all(map(num,r)) and type(d)==list,k+' range/domain')
        if cat(s):
            check(d and all(map(string,d)) and len(set(d))==len(d),k+' categories')
            if s['type']=='band':check(set(s['tick_svg_ids'])==set(d),k+' ticks')
            for i in s.get('tick_svg_ids',{}).values():reserve(i)
        else:check(s['type'] in ('linear','log') and len(d)==2 and all(map(num,d)) and d[0]!=d[1] and (s['type']!='log' or min(d)>0),k+' domain')
    wants={};bands=defaultdict(list)
    for k,s in series.items():
        ink(s);loc(s,ss)
        t=tt[s['table_id']];rr=unique(t['rows'],'row_id');cc=unique(t['columns'],'name')
        rows=s['row_ids']
        check(string(s['label']) and type(rows)==list and rows and len(set(rows))==len(rows) and set(rows)<=rr.keys(),k+' rows')
        fields={'x':s['x_field'],'y':s['y_field']}
        if 'error' in s:
            e=s['error'];rep=e['representation']
            check(rep in ('symmetric','bounds','magnitudes') and string(e['kind']),k+' error')
            if rep=='symmetric':fields['error']=e['field']
            else:fields.update(error_low=e['low_field'],error_high=e['high_field'])
        for r in rows:
            for ch,f in fields.items():
                check(f in cc and (not ch.startswith('error') or cc[f]['unit']==cc[fields['y']]['unit']),k+' '+ch+' field/unit')
                wants[k,r,ch]=f
    check(series and marks and sorted(s['series_id'] for s in j['legend_entries'])==sorted(series),'legend count')
    for l in j['legend_entries']:
        reserve(l['svg_id']);loc(l,ss)
        s=series[l['series_id']]
        check(l['label']==s['label'] and eq(l['style'],s['style']),'legend mismatch')
    by=defaultdict(dict)
    for k,g in marks.items():
        reserve(g['svg_id']);loc(g,ss)
        check(g['row_id'] in series[g['series_id']]['row_ids'] and g['mark_type'] in 'bar point line area errorbar text heatmap_cell'.split(),k+' mark')
    for m in j['mappings']:
        loc(m,ss);i=m['mapping_id'];k=m['series_id'];s=series[k];ch=m['channel'];r=m['row_id'];sid=m['scale_id'];sc=scales[sid];g=marks[m['mark_id']]
        check((k,r,s['table_id'])==(g['series_id'],g['row_id'],m['table_id']) and ch not in by[m['mark_id']],i+' link')
        check(sc['axis']==('y' if ch.startswith('error') else ch),i+' scale axis')
        if ch=='color':check(g['mark_type']=='heatmap_cell' and not cat(sc),i+' color mapping')
        if ch!='color':check(wants.pop((k,r,ch),None)==m['field'],i+' channel')
        v=cells[key(m)]
        check(v['status']=='present' and sc['unit']==v['unit'] and all(eq(v[f],m[f]) for f in ('raw','value','unit')),i+' cell or unit')
        x=m['value']
        if cat(sc):check(x in sc['domain'],i+' category')
        else:
            check(num(x),i+' numeric')
            if not build and sc['type']=='log' and ch!='color':check(x>0,i+' nonpositive log')
            if ch in ('x','y') or ch.startswith('error') and s['error']['representation']=='bounds':
                if not inside(sc,x):
                    check(not build,i+' domain')
                    issues.append(problem(i,'outside domain','domain','warning'))
        if ch=='x' and sc['type']=='band':bands[k,sid].append(x)
        by[m['mark_id']][ch]=m
    check(not wants,'missing channels '+str(list(wants)[:2]))
    for (k,sid),xs in bands.items():check(sorted(xs)==sorted(scales[sid]['domain']),k+' band coverage')
    for k,g in marks.items():
        c=by[k];s=series[g['series_id']]
        check('x' in c and 'y' in c,k+' x/y')
        if g['mark_type']=='heatmap_cell':check('color' in c,k+' color')
        ends=errinfo(s,c)
        if ends and build:check(all(inside(scales[c['y']['scale_id']],v) for v in ends),k+' error endpoint')
        for ch,m in c.items():
            if ch.startswith('error'):check(m['scale_id']==c['y']['scale_id'],k+' error scale')
            tol=m.get('tolerance',1e-6)
            check(num(tol) and tol>=0,k+' tolerance')
            want=expected(m,s,c,scales[m['scale_id']])
            for f in ('expected_coordinate','expected_length'):
                if f not in want:
                    if refresh:m.pop(f,None)
                    else:check(f not in m,k+' extra '+f)
                elif not num(m.get(f)) or abs(m[f]-want[f])>tol:
                    check(refresh,m['mapping_id']+' '+f)
                    m[f]=want[f]
    a,b=idx(j)
    if refresh:j.update(cell_to_marks=a,mark_to_cells=b)
    check(a==j['cell_to_marks'] and b==j['mark_to_cells'],'index mismatch')
    if build:check(all(len({c[ch]['scale_id'] for c in by.values()})==1 for ch in 'xy'),'one x/y only')
    gaps,_=continuity(j)
    for se in series.values():
        if 'identity' in se:
            proof=se['identity']
            check(proof['source_id'] in ss and string(proof['quote']) and string(proof['subject']),se['series_id']+' source identity')
            check(proof['field']==se['y_field'] and proof['label']==se['label'] and proof['subject'] in proof['label'] and proof['subject'] in proof['quote'],se['series_id']+' subject/label mismatch')
            if verify:verify_identity(proof,ss,tt[se['table_id']])
    return report(issues,strict,gaps=gaps,marks=len(marks),mappings=len(j['mappings']))
def lookup(j,a):
    validate(j)
    if a.row:
        t,r=a.row.split('|')
        check(any(z['table_id']==t and any(x['row_id']==r for x in z['rows']) for z in j['tables']),'unknown row')
        ids=[m['mapping_id'] for m in j['mappings'] if key(m)[:2]==(t,r)]
    else:ids=j['mark_to_cells'][a.mark] if a.mark else j['cell_to_marks'][a.cell]
    out=[];rows={};mm=unique(j['mappings'],'mapping_id')
    for i in sorted(ids):
        m=mm[i];t,r,f=key(m);table=unique(j['tables'],'table_id')[t];row=unique(table['rows'],'row_id')[r]
        rows[t+'|'+r]=dict(row,table_id=t)
        out.append(dict(m,source_row=row['source_row'],source_column=unique(table['columns'],'name')[f]['source_column']))
    return report([],query=a.mark or a.row or a.cell,case_id=j['case_id'],sources=j['sources'],reverse_links=out,frozen_rows=list(rows.values()))

def fmt(v,n=12):return format(0 if abs(v)<5e-13 else v,f'.{n}g')
def el(p,tag,i=None,**attrs):
    a={k.replace('_','-'):fmt(v) if num(v) else str(v) for k,v in attrs.items() if v is not None}
    if i:a['id']=i
    return E.SubElement(p,tag,a)
def xml(data):
    root=E.fromstring(data);ids={}
    for n in root.iter():
        n.tag=n.tag.split('}')[-1]
        if 'id' in n.attrib:
            i=n.get('id');check(i not in ids,'duplicate ID '+i);ids[i]=n
    return root,ids
def channels(j):
    by=defaultdict(dict)
    for m in j['mappings']:by[m['mark_id']][m['channel']]=m
    return by
def bind(g,c):
    y=c['y']
    return dict(data_mark_id=g['mark_id'],data_table_id=y['table_id'],data_row_id=g['row_id'],data_series_id=g['series_id'],data_mapping_ids=' '.join(sorted(m['mapping_id'] for m in c.values())),data_source_ids=' '.join(sorted({l['source_id'] for v in [g,*c.values()] for l in v['source_locators']})),data_raw=y['raw'],data_value=str(y['value']),data_unit=y['unit'])
def rgb(s):return [int(s[i:i+2],16) for i in (1,3,5)]
def heat(s,scale,v):
    l,h=scale['domain'];q=min(1,max(0,(v-l)/(h-l)))
    return '#'+''.join('%02X'%round(a+(b-a)*q) for a,b in zip(rgb(s['heatmap_low']),rgb(s['heatmap_high'])))
def step(sc):return abs(sc['range'][1]-sc['range'][0])/len(sc['domain']) if cat(sc) else 20
def glyph(p,i,x,y,r,sym,fill,**a):
    kw=dict(fill=fill,stroke='#263238',stroke_width=.7,**a)
    if sym=='circle':return el(p,'circle',i,cx=x,cy=y,r=r,**kw)
    if sym=='square':return el(p,'rect',i,x=x-r,y=y-r,width=2*r,height=2*r,**kw)
    pts=[(x,y-r),(x+r,y+r),(x-r,y+r)] if sym=='triangle' else [(x,y-r),(x+r,y),(x,y+r),(x-r,y)]
    return el(p,'path',i,d='M'+' L'.join(fmt(u)+' '+fmt(v) for u,v in pts)+' Z',**kw)
def sortedmarks(j):
    order={(se['series_id'],r):(i,k) for i,se in enumerate(j['series']) for k,r in enumerate(se['row_ids'])}
    return sorted(j['marks'],key=lambda g:(order[g['series_id'],g['row_id']],g['mark_id']))
def hashes(d,j,s):return {k:sha(dump(v)) for k,v in zip(('data','mapping','style'),(d,j,s))}
def draw(d,j,s):
    check(eq(d,{k:j[k] for k in ('case_id','sources','tables')}),'D/J mismatch')
    validate(j,build=True)
    s=style(s);W,H,F=s['width'],s['height'],s['font_size'];axis=s['axis_color']
    root=E.Element('svg',dict(xmlns='http://www.w3.org/2000/svg',width=fmt(W),height=fmt(H),viewBox=f'0 0 {fmt(W)} {fmt(H)}',**{'data-schema-version':j['schema_version'],'data-case-id':j['case_id'],'data-tool-version':VERSION,**{'data-'+k+'-sha256':v for k,v in hashes(d,j,s).items()}}))
    el(root,'title').text=s['title'] or j['case_id']
    el(root,'desc').text=' | '.join(x['label'] for x in j['scales']+j['series'])
    defs=el(root,'defs')
    ss=unique(j['series'],'series_id');sc=unique(j['scales'],'scale_id');by=channels(j)
    fills={}
    for b,(k,v) in enumerate(ss.items()):
        colr=ink(v)[0];fills[k]=colr
        if b:
            pat=el(defs,'pattern','hatch-'+k,width=6,height=6,patternUnits='userSpaceOnUse')
            el(pat,'rect',width=6,height=6,fill=colr)
            el(pat,'path',d=['M0 6 L6 0','M0 0 L6 6','M3 0 V6 M0 3 H6'][(b-1)%3],stroke='#263238',stroke_width=.8,opacity=.55)
            fills[k]='url(#hatch-'+k+')'
    el(root,'rect','chart-background',x=0,y=0,width=W,height=H,fill=s['background'])
    axes,labels,data,legend=[el(root,'g','layer-'+k,data_layer=k) for k in ('axes','labels','data','legend')]
    def text(p,i,x,y,v,size=F,anchor='middle',fill=axis,**kw):
        el(p,'text',i,x=x,y=y,font_family=s['font_family'],font_size=size,text_anchor=anchor,fill=fill,**kw).text=v
    def line(p,i,x,y,u,v,col=axis,w=s['axis_stroke_width'],dash='solid',**kw):
        el(p,'line',i,x1=x,y1=y,x2=u,y2=v,stroke=col,stroke_width=w,stroke_dasharray=None if dash=='solid' else dash,**kw)
    X,Y=[sc[next(iter(by.values()))[ch]['scale_id']] for ch in 'xy']
    x0,x1=X['range'];y0,y1=Y['range']
    for z in (X,Y):check(z['range'][0]!=z['range'][1],'collapsed range')
    if s['grid'] and not cat(Y):
        for b in range(s['tick_count']):
            y=y0+b*(y1-y0)/(s['tick_count']-1)
            line(axes,'grid-y-'+str(b),x0,y,x1,y,s['grid_color'],s['grid_stroke_width'])
    line(axes,'axis-line-x',x0,y0,x1,y0);line(axes,'axis-line-y',x0,y0,x0,y1)
    for z in (X,Y):
        a,b=z['range']
        vals=z['domain'] if cat(z) else [inv(z,a+i*(b-a)/(s['tick_count']-1)) for i in range(s['tick_count'])]
        for i,v in enumerate(vals):
            u=pos(z,v);label=v if cat(z) else fmt(v,4);name='tick-'+z['scale_id']+'-'+str(i)
            if z is X:
                line(axes,name+'-line',u,y0,u,y0+5)
                tid=z.get('tick_svg_ids',{}).get(v,name)
                if cat(z) and 'tick_wrap' in s:
                    group=el(labels,'g',tid,data_wrap='true')
                    for row,part in enumerate(wrap_label(label,min(step(z)-6,s['tick_wrap']),F)):
                        text(group,tid+'-part'+str(row),u,y0+20+row*F*1.35,part)
                else:text(labels,tid,u,y0+20,label)
            else:
                line(axes,name+'-line',x0,u,x0-5,u)
                text(labels,name,x0-9,u+4,label,anchor='end')
    text(labels,X['label_svg_id'],(x0+x1)/2,H-16,X['label'],F+1,font_weight='bold')
    cy=(y0+y1)/2
    text(labels,Y['label_svg_id'],22,cy,Y['label'],F+1,font_weight='bold',transform='rotate(-90 22 '+fmt(cy)+')')
    if s['title']:text(labels,'chart-title',W/2,24,s['title'],F+3,font_weight='bold')
    gaps,blocked=continuity(j)
    marks=sortedmarks(j);types=defaultdict(set)
    for b,g in enumerate(marks):
        k=g['series_id'];se=ss[k];i=g['svg_id'];kind=g['mark_type'];types[k].add(kind)
        c=by[g['mark_id']];colr,sym,dash=ink(se)
        p=el(data,'g',i,**bind(g,c))
        x=pos(X,c['x']['value']);y=pos(Y,c['y']['value'])
        if kind=='bar':
            check(Y['type']=='linear' and inside(Y,s['bar_baseline']),'bar baseline')
            base=pos(Y,s['bar_baseline']);w=step(X)*s['bar_width_fraction']/len(ss)
            x+=(list(ss).index(k)-(len(ss)-1)/2)*w
            el(p,'rect',i+'-bar',x=x-w/2,y=min(y,base),width=w,height=abs(y-base),data_scale_y=Y['scale_id'],fill=fills[k],stroke='#263238',stroke_width=.7)
        elif kind=='text':text(p,i+'-text',x,y,c['y']['raw'],fill=colr)
        elif kind=='heatmap_cell':
            check(cat(X) and cat(Y),'heat axes')
            v=c['color']['value'];w,h=step(X),step(Y)
            el(p,'rect',i+'-cell',x=x-w/2,y=y-h/2,width=w,height=h,stroke='#263238',stroke_width=.5,data_color_value=str(v),fill=heat(s,sc[c['color']['scale_id']],v))
        else:
            if kind in ('line','area') and (k,g['row_id']) not in blocked and b+1<len(marks) and marks[b+1]['series_id']==k:
                nxt=by[marks[b+1]['mark_id']];u=pos(X,nxt['x']['value']);v=pos(Y,nxt['y']['value'])
                if kind=='area':
                    base=pos(Y,s['bar_baseline'])
                    el(p,'polygon',i+'-area',points=' '.join(fmt(a)+','+fmt(b) for a,b in [(x,y),(u,v),(u,base),(x,base)]),fill=colr,opacity=.2,stroke='none')
                line(p,i+'-segment',x,y,u,v,colr,s['line_stroke_width'],dash)
            glyph(p,i+'-symbol',x,y,s['point_radius'],sym,colr)
        if se.get('error'):
            l,h=errinfo(se,c);e=se['error'];lo,hi=pos(Y,l),pos(Y,h);cap=s['error_cap_width']/2
            ep=el(p,'g',i+'-error',data_error_kind=e['kind'],data_error_representation=e['representation'],data_low_value=fmt(l),data_high_value=fmt(h))
            for suffix,coords in [('stem',(x,lo,x,hi)),('low',(x-cap,lo,x+cap,lo)),('high',(x-cap,hi,x+cap,hi))]:
                line(ep,i+'-'+suffix,*coords,'#263238',s['error_stroke_width'])
    if gaps:
        note='Gaps: '+', '.join(x['series_id']+' '+str(x['time'])+' '+x['unit'] for x in gaps)
        text(labels,'sampling-gaps',max(x0,x1),min(y0,y1)-12,note,anchor='end')
    colors={c['color']['scale_id'] for c in by.values() if 'color' in c}
    if colors:
        check(len(colors)==1,'split different color scales into separate panels')
        z=sc[next(iter(colors))]
        if z.get('colorbar') is True:
            check(z['type']=='linear','heat color uses linear scale only')
            x=max(x0,x1)+24;top=min(y0,y1);h=abs(y1-y0)
            check(x+50<W,'reserve right margin for colorbar')
            grad=el(defs,'linearGradient','heat-gradient',x1='0%',x2='0%',y1='100%',y2='0%')
            for off,key in [('0%','heatmap_low'),('100%','heatmap_high')]:el(grad,'stop',offset=off,stop_color=s[key])
            el(legend,'rect','heat-key',x=x,y=top,width=14,height=h,fill='url(#heat-gradient)',stroke=axis,stroke_width=.7)
            text(legend,z['label_svg_id'],x,top-F*1.5,z['label'],anchor='start',font_weight='bold')
            lo,hi=z['domain']
            for ix in range(s['tick_count']):
                q=ix/(s['tick_count']-1);v=lo+q*(hi-lo);yy=top+h*(1-q)
                line(legend,'heat-rule-'+str(ix),x+14,yy,x+18,yy)
                text(legend,'heat-tick-'+str(ix),x+22,yy+4,fmt(v,4),anchor='start')
    if s['legend_visible']:
        x=min(x0,x1);y=48 if s['title'] else 18;advance=22
        for l in j['legend_entries']:
            k=l['series_id'];i=l['svg_id'];colr,sym,dash=ink(ss[k])
            parts=wrap_label(l['label'],s['legend_wrap'],F) if 'legend_wrap' in s else [l['label']]
            size=30+F*max(sum(1 if ord(c)>0x2e80 else .6 for c in v) for v in parts)
            if x+size>W-12:x=min(x0,x1);y+=advance;advance=22
            extent=(len(parts)-1)*F*1.35
            advance=max(advance,extent+max(22,1.5*F))
            check(y+extent<min(y0,y1)-8 and x+size<=W-12,'legend space')
            p=el(legend,'g',i,data_series_id=k,data_legend_id=l['legend_id'])
            if types[k]=={'heatmap_cell'} and 'heat-key' in [node.get('id') for node in legend]:
                el(p,'rect',i+'-ramp',x=x,y=y-11,width=12,height=10,fill='url(#heat-gradient)',data_legend_role='ramp')
            elif types[k]=={'bar'}:el(p,'rect',i+'-bar',x=x,y=y-11,width=12,height=10,fill=fills[k],data_legend_role='bar')
            else:
                if types[k]&{'line','area'}:line(p,i+'-line',x,y-4,x+12,y-4,colr,s['line_stroke_width'],dash,data_legend_role='line')
                glyph(p,i+'-symbol',x+6,y-4,4,sym,colr,data_legend_role='symbol')
            if len(parts)>1:
                group=el(p,'g',i+'-text',data_wrap='true')
                for row,part in enumerate(parts):text(group,i+'-part'+str(row),x+18,y+row*F*1.35,part,anchor='start',data_legend_role='label')
            else:text(p,i+'-text',x+18,y,l['label'],anchor='start',data_legend_role='label')
            x+=size
    out=E.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n'
    xml(out)
    return out

def coords(n,keys):return [finite(n.attrib[k]) for k in keys.split()]
def center(n):
    if n.tag=='circle':return coords(n,'cx cy')
    if n.tag=='rect':
        x,y,w,h=coords(n,'x y width height');return x+w/2,y+h/2
    if n.tag=='text':return coords(n,'x y')
    pts=[finite(x) for x in re.findall(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?',n.get('d'))]
    return [(min(t)+max(t))/2 for t in (pts[::2],pts[1::2])]
def close(x,y,m):return abs(x-y)<=m.get('tolerance',1e-6)+6e-12*max(1,abs(y))+1e-12
def labels_check(ids,j,issues):
    for s in j['scales']:
        for i,v in [(s['label_svg_id'],s['label']),*[(i,v) for v,i in s.get('tick_svg_ids',{}).items()]]:
            if i not in ids or visible(ids[i])!=v:issues.append(problem(i,'label/tick '+v))
    for l in j['legend_entries']:
        i=l['svg_id']
        if i not in ids or ids[i].get('data-series-id')!=l['series_id'] or ids[i].get('data-legend-id')!=l['legend_id'] or not any(visible(n)==l['label'] for n in ids[i]):issues.append(problem(i,'legend'))
def recover(d,j,s,b):
    check(color(s.get('background')),'explicit background required')
    _,ids=xml(b);_,ref=xml(draw(d,j,s));s=style(s);by=channels(j);sc=unique(j['scales'],'scale_id');ss=unique(j['series'],'series_id')
    issues=[];records=[];count=0;total=sum(num(m['value']) for m in j['mappings'])
    for name in ('heat-key','heat-gradient','sampling-gaps'):
        if tree(ref.get(name))!=tree(ids.get(name)):issues.append(problem(name,'guide mismatch'))
    for l in j['legend_entries']:
        i=l['svg_id']
        if i not in ids or E.tostring(ids[i])!=E.tostring(ref[i]):issues.append(problem(i,'legend swatch or text'))
    for g in j['marks']:
        i=g['svg_id'];k=g['series_id'];kind=g['mark_type'];c=by[g['mark_id']];se=ss[k]
        def test(ok,msg):
            if not ok:issues.append(problem(i,msg,'geometry'))
        try:
            X,Y=[sc[c[ch]['scale_id']] for ch in 'xy']
            for name,v in bind(g,c).items():test(ids[i].get(name.replace('_','-'))==v,name)
            suffix=dict(bar='bar',text='text',heatmap_cell='cell').get(kind,'symbol')
            p=i+'-'+suffix;n=ids[p]
            test(n.tag==ref[p].tag and n.get('fill')==ref[p].get('fill'),'shape/fill')
            x,y=center(n);offset=0;values={};locations={}
            if kind=='bar':
                w=step(X)*s['bar_width_fraction']/len(ss);offset=(list(ss).index(k)-(len(ss)-1)/2)*w
                top,h,width=coords(n,'y height width');base=pos(Y,s['bar_baseline']);want=pos(Y,c['y']['value'])
                y,end=(top,top+h) if want<=base else (top+h,top)
                if abs(h)<1e-12:y=base
                test(close(end,base,c['y']) and close(h,abs(want-base),c['y']),'baseline/height')
                test(close(width,w,c['x']) and n.get('data-scale-y')==Y['scale_id'],'width/scale')
            if kind=='text':test(n.text==c['y']['raw'],'raw text')
            if kind=='heatmap_cell':
                values['color']=finite(n.get('data-color-value'));locations['color']=n.get('fill')
            for suffix in ('-segment','-area','-low','-high','-stem','-symbol','-cell'):
                node=i+suffix
                if node in ref or node in ids:
                    test(node in ids and node in ref and tree(ids[node])==tree(ref[node]),'changed geometry '+node)
            if i+'-segment' in ids:
                for a in ['stroke','stroke-dasharray']:test(ids[i+'-segment'].get(a)==ref[i+'-segment'].get(a),a)
            values.update(x=inv(X,x-offset),y=inv(Y,y));locations.update(x=x,y=y)
            if 'error' in se:
                ep=ids[i+'-error'];l,h=errinfo(se,c)
                test(ep.attrib==ref[i+'-error'].attrib,'error metadata')
                stems=[];caps=[]
                for line in ep.findall('line'):
                    a1,b1,a2,b2=coords(line,'x1 y1 x2 y2')
                    test(close((a1+a2)/2,x,c['x']),'error center')
                    if abs(a1-a2)<=1e-9:stems.append((b1,b2))
                    elif abs(b1-b2)<=1e-9:caps.append(line)
                check(len(stems)==1 and len(caps)==2 and len(ep)==3,'stem/caps')
                lo,hi=sorted(stems[0],reverse=pos(Y,l)>pos(Y,h))
                L,H=inv(Y,lo),inv(Y,hi)
                for ch in c:
                    if not ch.startswith('error'):continue
                    bound=se['error']['representation']=='bounds'
                    if ch=='error':
                        values[ch]=(H-L)/2
                        locations[ch]=abs(hi-lo) if Y['type']=='log' else abs(hi-lo)/2
                        test(close(lo,pos(Y,l),c[ch]) and close(hi,pos(Y,h),c[ch]),'endpoints')
                    else:
                        low=ch=='error_low';u=lo if low else hi
                        values[ch]=(L if low else H) if bound else (values['y']-L if low else H-values['y'])
                        locations[ch]=u if bound else abs(u-y)
                        test(close(u,pos(Y,l if low else h),c[ch]),ch+' endpoint')
            for ch,m in c.items():
                v=values[ch];u=locations[ch]
                if ch in ('x','y'):
                    target=pos(sc[m['scale_id']],m['value'])+(offset if ch=='x' else 0)
                    ok=close(u,target,m) and (num(m['value']) or m['value']==v)
                elif ch=='color':ok=close(v,m['value'],m) and n.get('fill')==ref[p].get('fill')
                else:ok=close(u,next(iter(expected(m,se,c,Y).values())),m)
                test(ok,ch+' recovered')
                count+=int(ok and num(m['value']))
                records.append(dict(mapping_id=m['mapping_id'],mark_id=g['mark_id'],source_locators=m['source_locators'],actual=v,geometry=u,tolerance=m.get('tolerance',1e-6),status='pass' if ok else 'failed'))
        except Exception as e:issues.append(problem(i,e))
    if total!=count:issues.append(problem('count','incomplete'))
    return report(issues,gaps=continuity(j)[0],marks=len(j['marks']),mappings=records,expected_numeric=total,recovered_numeric=count,svg_sha256=sha(b))
def dispatch(a):
    cmd=a.cmd
    if cmd=='compose':return compose(a)
    if cmd=='export':return export(a.svg,a.formats,a.out_dir,a.renderer,a.audit)
    if cmd=='check-revision':return revision(a)
    j=read(a.mapping)
    if cmd=='reverse-lookup':return lookup(j,a)
    d=read(a.data)
    if cmd=='update-cell':return update(a,d,j)
    s=read(a.style)
    if cmd=='build':return checked(a,d,j,s) if a.checked_row else build(a,d,j,s)
    b=P(a.svg).read_bytes()
    if cmd=='verify-rerender':
        v=draw(d,j,s)
        return report([] if b==v else [problem(a.svg,'different bytes')],actual_sha256=sha(b),expected_sha256=sha(v),byte_identical=b==v)
    if cmd=='recover-marks':return recover(d,j,s,b)
    return design(a,d,j,s,b)
def direct(a):
    b=draw(read(a.data),read(a.mapping),read(a.style))
    paths={k:P(getattr(a,k)) for k in ['png','pdf'] if getattr(a,k)}
    p=P(a.output)
    if not paths:put(p,b);return
    with tempfile.TemporaryDirectory() as tmp:
        v=P(tmp)/p.name;put(v,b)
        r=export(v,','.join(paths),tmp,a.renderer,None)
        check(r['status']!='failed',str(r['errors']))
        batch([(p,b)]+[(path,P(r['artifacts'][k]['path']).read_bytes()) for k,path in paths.items()])

def lum(c):
    def convert(x):return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    return sum(w*convert(v/255) for w,v in zip([.2126,.7152,.0722],rgb(c)))
def box(n):
    f=finite(n.get('font-size','12'))
    w=f*sum(1 if ord(x)>0x2e80 else .34 if x.isspace() else .6 for x in n.text)
    x,y=coords(n,'x y')
    if n.get('transform','').startswith('rotate(-90'):
        x,y=map(finite,n.get('transform').rstrip(')').split()[1:])
        return x-f,y-w/2,1.25*f,w
    return x-w*{'start':0,'middle':.5,'end':1}[n.get('text-anchor','start')],y-f,w,1.25*f
def overlap(a,b):
    x,y,w,h=a;u,v,r,t=b
    return max(0,min(x+w,u+r)-max(x,u))*max(0,min(y+h,v+t)-max(y,v))
def design(a,d,j,s,b):
    check(min(a.final_scale,a.min_font_size,a.min_stroke)>0,'positive display thresholds')
    s=style(s);root,ids=xml(b);rec=recover(d,j,s,b);issues=rec['issues'][:]
    match=b==draw(d,j,s)
    if not match:issues.append(problem('svg','rerender mismatch'))
    labels_check(ids,j,issues)
    if {n.get('data-mark-id') for n in root.iter() if 'data-mark-id' in n.attrib}!=set(j['mark_to_cells']) or {v for n in root.iter() for v in n.get('data-mapping-ids','').split()}!={m['mapping_id'] for m in j['mappings']}:issues.append(problem('svg','binding sets'))
    boxes={}
    for n in root.iter():
        i=n.get('id',n.tag)
        def err(msg,sev='error'):issues.append(problem(i,msg,'design',sev))
        def ratio(c):
            l,h=sorted([lum(c),lum(s['background'])])
            return (h+.05)/(l+.05)
        if n.tag=='text' and n.text:
            if finite(n.get('font-size','12'))*a.final_scale<a.min_font_size:err('small font')
            if color(n.get('fill')) and ratio(n.get('fill'))<4.5:err('text contrast')
            x,y,w,h=rect=box(n)
            if min(x,y,s['width']-x-w,s['height']-y-h)<-.5:err('outside canvas')
            for k,v in boxes.items():
                if overlap(rect,v)>1:err('overlap '+k)
            boxes[i]=rect
        if n.get('stroke','none')!='none':
            if finite(n.get('stroke-width','1'))*a.final_scale<a.min_stroke:err('thin stroke')
            if not i.startswith('grid-') and color(n.get('stroke')) and ratio(n.get('stroke'))<3:err('stroke contrast','warning')
    return report(issues,a.strict,final_scale=a.final_scale,byte_identical=match,numeric_mark_recovery=rec,text_boxes=boxes)
def update(a,d,j):
    check(validate(j,True)['status']=='pass','invalid previous mapping')
    check(eq(d,{k:j[k] for k in ('case_id','sources','tables')}),'D/J')
    ss,tt,cells=tables(d);k=a.table,a.row,a.field
    cell=cells[k];before=cell.copy();t=tt[a.table];src=ss[t['source_id']]
    ids=j['cell_to_marks']['|'.join(k)]
    check(cell['unit']==a.unit and digest(a.source)==a.source_sha256,'unit/hash')
    check(P(a.source).suffix.lower()=='.'+src['kind'].lower(),'source kind')
    g,h,_=grid(t,a.source)
    r=unique(t['rows'],'row_id')[a.row];c=unique(t['columns'],'name')[a.field]
    n=str(r['source_row']);check(re.fullmatch('[1-9][0-9]*',n) and int(n)!=h,'source row')
    raw=g[int(n)][c['source_column'].upper()]
    v=parse(a.value)
    cell.update(value=v,raw=a.raw,status='present')
    check((num(v) or isinstance(v,str)) and not compare(raw,cell),'raw/value mismatch')
    src.update(path=a.source,sha256=a.source_sha256)
    j.update(d)
    for m in j['mappings']:
        if key(m)==k:m.update(raw=raw,value=v,unit=a.unit)
    check(validate(j,True,refresh=True)['status']=='pass','updated domain')
    paths=[P(p).resolve() for p in [a.out_data,a.out_mapping,a.record]]
    check(len(set(paths))==3 and not set(paths)&{P(p).resolve() for p in (a.data,a.mapping,a.source)},'candidate paths')
    batch([(paths[0],d),(paths[1],j)])
    rec=report([],table_id=a.table,row_id=a.row,field=a.field,before=before,after=cell,source_path=a.source,source_sha256=a.source_sha256,affected_mapping_ids=ids,unchanged_cell_count=len(cells)-1)
    put(a.record,rec)
    return rec
def tree(n):
    if n is None:return None
    return [n.tag,dict(sorted(n.attrib.items())),(n.text or '').strip(),(n.tail or '').strip(),[tree(x) for x in n]]
def signature(n):
    return [(x.tag,{k:v for k,v in x.attrib.items() if k.startswith('data-') or k in 'id x y x1 y1 x2 y2 cx cy r width height d points transform'.split()},x.text if x.tag=='text' else None) for x in n.iter()]
def diff(a,b):return sorted(k for k in set(a)|set(b) if not eq(a.get(k),b.get(k)))
def revision(a):
    js=[read(v) for v in (a.before_mapping,a.after_mapping)]
    svgs=[P(p).read_bytes() for p in (a.before_svg,a.after_svg)]
    before,after=[xml(b)[1] for b in svgs]
    cs=[{'|'.join(k):v for k,v in tables(j)[2].items()} for j in js]
    ms=[unique(j['mappings'],'mapping_id') for j in js];gs=[unique(j['marks'],'mark_id') for j in js]
    allowed=set(a.allow_cell);elements=set(a.allow_element)
    hits={m['mark_id'] for side in ms for m in side.values() if '|'.join(key(m)) in allowed}
    prefixes={side[k]['svg_id'] for side in gs for k in hits if k in side}
    if hits:elements.add('layer-data')
    changes=diff(*cs);mapped=diff(*ms)
    issues=[problem(k,'protected cell') for k in set(changes)-allowed]
    for k in mapped:
        links=[side[k] for side in ms if k in side]
        if all('|'.join(key(m)) in allowed for m in links):continue
        if len(links)!=2 or any(m['mark_id'] not in hits for m in links) or not eq(*[{f:v for f,v in m.items() if f not in ('expected_coordinate','expected_length')} for m in links]):issues.append(problem(k,'protected mapping'))
    changed=diff(*[{k:tree(v) for k,v in side.items()} for side in (before,after)])
    for i in changed:
        if i not in elements and not any(i==p or i.startswith(p+'-') for p in prefixes):issues.append(problem(i,'protected element'))
    checked=0
    for k in sorted((gs[0].keys()&gs[1].keys())-hits):
        u,v=[side[k]['svg_id'] for side in gs]
        checked+=1
        if u not in before or v not in after or signature(before[u])!=signature(after[v]):issues.append(problem(k,'protected numeric identity'))
    return report(issues,allowed_cells=sorted(allowed),changed_cells=changes,changed_mapping_ids=mapped,affected_mark_ids=sorted(hits),changed_svg_ids=changed,unchanged_numeric_marks_checked=checked,before_sha256=sha(svgs[0]),after_sha256=sha(svgs[1]))
def png(b):
    check(b.startswith(b'\x89PNG\r\n\x1a\n'),'PNG signature')
    i=8;data=[];dpi=None;w=None
    while i<len(b):
        size,tag=struct.unpack('>I4s',b[i:i+8]);chunk=b[i+8:i+8+size]
        check(len(chunk)==size and zlib.crc32(tag+chunk)==struct.unpack('>I',b[i+8+size:i+12+size])[0],'PNG length/CRC')
        check(w is not None or tag==b'IHDR','IHDR first')
        i+=size+12
        if tag==b'IHDR':
            check(w is None and size==13,'IHDR')
            w,h,depth,kind,c,f,interlace=struct.unpack('>IIBBBBB',chunk)
            check(w and h and depth==8 and kind in (2,6) and c==f==interlace==0,'PNG encoding')
        if tag==b'pHYs':
            check(size==9 and dpi is None,'pHYs size/duplicate')
            x,y,u=struct.unpack('>IIB',chunk)
            if u==1 and min(x,y)>0:dpi=[x*.0254,y*.0254]
        if tag==b'IDAT':data.append(chunk)
        if tag==b'IEND':
            check(not size and i==len(b) and data,'IEND')
            raw=zlib.decompress(b''.join(data));stride=1+w*(3 if kind==2 else 4)
            check(len(raw)==stride*h and all(v<=4 for v in raw[::stride]),'PNG scanlines')
            return dict(width=w,height=h,dpi=dpi)
    raise ValueError('missing IEND')
def pdf(b):
    check(len(b)>=100 and re.match(rb'%PDF-\d\.\d',b) and re.search(rb'/(Root|Pages)\b',b),'PDF header/catalog')
    m=re.findall(rb'startxref\s+(\d+)\s+%%EOF',b[-2048:])
    check(m and re.match(rb'(?:xref\b|\d+\s+\d+\s+obj\b)',b[int(m[-1]):]),'PDF xref')
    boxes=re.findall(rb'/MediaBox\s*\[([^\]]+)\]',b);box=None
    if boxes:
        x,y,u,v=map(finite,boxes[-1].split())
        check(u>x and v>y and num(u-x) and num(v-y),'PDF dimensions')
        box=dict(x0=x,y0=y,width_pt=u-x,height_pt=v-y)
    return dict(media_box=box)
def formats(s):
    fs=s.split(',') if isinstance(s,str) else s
    check(type(fs)==list and fs and len(fs)==len(set(fs)) and set(fs)<={'png','pdf'},'formats')
    return [k for k in ('png','pdf') if k in fs]
def preview(k,b,root):
    if k=='png':
        a=png(b)
        check([a['width'],a['height']]==[round(v) for v in coords(root,'width height')],'PNG size/canvas')
    else:
        a=pdf(b);box=a['media_box']
        if box:
            x,y,w,h=map(finite,root.get('viewBox').replace(',',' ').split())
            check(abs(box['width_pt']/box['height_pt']-w/h)<=1e-6*max(1,abs(w/h)),'PDF aspect ratio')
    return a

def engine(name,meta):
    def call(cmd,timeout):
        info=dict(argv=cmd);meta['commands'].append(info)
        p=subprocess.run(cmd,capture_output=True,timeout=timeout)
        info.update(returncode=p.returncode,stderr=p.stderr.decode(errors='replace'))
        check(p.returncode==0,str(info))
        return p.stdout.decode(errors='replace')
    for k in (['cairosvg','vl-convert','rsvg-convert','inkscape'] if name=='auto' else [name]):
        meta['attempts'].append(k)
        if k=='cairosvg':
            try:import cairosvg
            except Exception:continue
            meta.update(name=k,version=cairosvg.__version__)
        else:
            exe=shutil.which(k)
            if not exe:continue
            meta.update(name=k,version=call([exe,'--version'],20).splitlines()[0])
        def render(v,f,out,root):
            if k=='cairosvg':
                opts=dict(url=v,write_to=out)
                if f=='png':opts.update(output_width=round(finite(root.get('width'))),output_height=round(finite(root.get('height'))))
                cmd=[sys.executable,'-c','import cairosvg,json,sys;cairosvg.svg2'+f+'(**json.loads(sys.argv[1]))',json.dumps(opts)]
            elif k=='vl-convert':cmd=[exe,'svg2'+f,'--input',v,'--output',out]
            elif k=='rsvg-convert':cmd=[exe,'-f',f,'-o',out,v]
            else:cmd=[exe,v,'--export-type='+f,'--export-filename='+out]
            call(cmd,120)
        return render
    raise ValueError('renderer unavailable')
def export(svg,fs,out,renderer,audit_path):
    v=P(svg).resolve();b=v.read_bytes();root,_=xml(b);fs=formats(fs)
    folder=P(out or v.parent).resolve();folder.mkdir(parents=True,exist_ok=True)
    paths={f:folder/(v.stem+'.'+f) for f in fs}
    check(not audit_path or P(audit_path).resolve() not in [v,*paths.values()],'audit collision')
    old=snap(paths.values());meta=dict(attempts=[],commands=[])
    r=dict(**META,svg=str(v),svg_sha256=sha(b),requested_formats=fs,renderer=meta,artifacts={},errors=[])
    try:
        render=engine(renderer,meta)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            items=[]
            for f,p in paths.items():
                target=P(tmp)/p.name
                render(str(v),f,str(target),root)
                content=target.read_bytes()
                r['artifacts'][f]=dict(path=str(p),sha256=sha(content),bytes=len(content),audit=preview(f,content,root))
                items.append((p,content))
            check(digest(v)==sha(b),'SVG changed during export')
            batch(items)
            check(digest(v)==sha(b),'SVG changed at commit')
        r.update(status='pass_with_unconfirmed_visual_review')
        if audit_path:put(audit_path,r)
    except Exception as e:
        restore(old)
        r.update(status='failed',artifacts={},errors=[problem(str(v),e,'export')],preserved_previous_artifacts={str(p):sha(x) for p,x in old.items() if x is not None and p.exists() and digest(p)==sha(x)})
        if audit_path:put(audit_path,r)
    return r
def checked(a,d,j,s):
    """Run the existing mechanical gates once. Never assert semantic or visual approval."""
    folder=P(a.out_dir).resolve()
    folder.mkdir(parents=True,exist_ok=True)
    check(not any(folder.iterdir()),'checked-row requires a fresh destination')
    a.strict=True
    def save(name,r):
        put(folder/(name+'.json'),r)
        check(r['status'].startswith('pass'),name+' failed: '+str(r.get('issues',[])[:2]))
    save('mapping_audit',validate(j,True,True))
    save('source_audit',audit(j))
    link=lookup(j,argparse.Namespace(row=a.checked_row,mark=None,cell=None))
    check(link['reverse_links'],'choose a mapped row')
    save('reverse_lookup',link)
    r=build(a,d,j,s)
    check(r['status'].startswith('pass'),'build stopped, see build_audit.json, design_audit.json and any export_checks.json')
    svg=folder/(a.stem+'.svg');script=folder/'plot_chart.py'
    with tempfile.TemporaryDirectory(dir=folder) as work:
        cmd=[sys.executable,'-B','-S',str(script),'--data',a.data,'--mapping',a.mapping,'--style',a.style,'--output',str(P(work)/'check.svg')]
        proc=subprocess.run(cmd,capture_output=True)
        check(proc.returncode==0,'standalone redraw: '+proc.stderr.decode(errors='replace')[:240])
        actual=digest(svg);independent=digest(cmd[-1]);expected=sha(draw(d,j,s))
        match=actual==independent==expected
        save('rerender_check',report([] if match else [problem(str(svg),'rerender mismatch')],command=cmd,exit=proc.returncode,actual_sha256=actual,standalone_sha256=independent,expected_sha256=expected,byte_identical=match))
    rec=r['numeric_mark_recovery']
    check(rec['svg_sha256']==actual and r['design_status']=='pass','design or version mismatch')
    save('mark_recovery',rec)
    fs=formats(a.export) if a.export else []
    args=argparse.Namespace(svg=svg,mapping=a.mapping,plot_script=script,original_svg=None,change_log=None,allow_images=False,
        expect_width=None,expect_height=None,png_size=None,expect_dpi=None,export_checks=folder/'export_checks.json' if fs else None,
        png=svg.with_suffix('.png') if 'png' in fs else None,pdf=svg.with_suffix('.pdf') if 'pdf' in fs else None)
    save('artifact_audit',artifacts(args))
    return dict(**META,status='pass_with_unconfirmed_visual_review',case_id=d['case_id'],svg_sha256=actual,
                measured_links=rec['recovered_numeric'],gaps=len(rec['gaps']),formats=fs,directory=str(folder))

def build(a,d,j,s):
    check(ident(a.stem),'stem')
    if a.export is not None:formats(a.export)
    v=draw(d,j,s);check(v==draw(d,j,s),'double draw')
    des=design(a,d,j,s,v)
    folder=P(a.out_dir).resolve();folder.mkdir(parents=True,exist_ok=True)
    V,T,D,X,B,G,F=paths=[folder/n for n in [a.stem+'.svg','plot_chart.py','design_audit.json','export_checks.json','build_audit.json',a.stem+'.png',a.stem+'.pdf']]
    old=snap(paths)
    r=dict(**META,case_id=j['case_id'],inputs={k:str(P(getattr(a,k)).resolve()) for k in ['data','mapping','style']},canonical_hashes=hashes(d,j,s),outputs={},design_status=des['status'],numeric_mark_recovery=des['numeric_mark_recovery'],deterministic_svg=True,export_status='not_requested' if not a.export else 'not_run',export_error=None,visual_review='pending',removed={})
    ex=None
    try:
        put(V,v);put(T,P(__file__).read_bytes());put(D,des)
        check(des['status']!='failed','design failed')
        artifacts=[V,T,D]
        if a.export:
            ex=export(V,a.export,folder,a.renderer,X)
            r.update(export_status=ex['status'],export_error=ex['errors'])
            check(ex['status']!='failed','export failed')
            artifacts+=[X]+[P(info['path']) for info in ex['artifacts'].values()]
        elif old[V]!=v:
            for p in [G,F,X]:
                if old[p] is not None:r['removed'][str(p)]=sha(old[p]);p.unlink()
        r.update(outputs={str(p):digest(p) for p in artifacts},status='pass_with_unconfirmed_visual_review')
        put(B,r)
    except Exception as e:
        restore(old);r.update(status='failed',issues=[problem('build',e)],outputs={},removed={})
        if old[V] is not None and old[B] is not None:
            B,D,X=[folder/(k+'_failure.json') for k in ('build','design','export')]
        put(B,r);put(D,des)
        if ex:put(X,ex)
    return r
def artifacts(a):
    b=P(a.svg).read_bytes();root,ids=xml(b);j=read(a.mapping)
    check(root.tag=='svg' and validate(j,True)['status']=='pass','svg/mapping')
    check(bool(a.original_svg)==bool(a.change_log) and (not a.allow_images or a.original_svg),'paired edit evidence')
    check(any(string(n.text) for n in root.iter('text')),'editable text')
    _,_,w,h=map(finite,root.get('viewBox').replace(',',' ').split());check(min(w,h)>0,'viewBox')
    for name in ['width','height']:
        v=getattr(a,'expect_'+name)
        if v is not None:check(root.attrib[name].strip()==v.strip(),name)
    for k in ['axes','labels','data','legend']:
        n=ids['layer-'+k];check(n.tag=='g' and n.get('data-layer')==k,k)
    for n in root.iter():
        check(n.tag not in ('script','foreignObject') and (a.allow_images or n.tag!='image'),'unsafe element '+n.tag)
        for k,v in n.attrib.items():
            if k.split('}')[-1]=='href':check(v.startswith(('#','data:')),'external href')
    if root.get('data-mapping-sha256'):check(root.get('data-mapping-sha256')==sha(dump(j)),'mapping digest')
    if a.plot_script:ast.parse(P(a.plot_script).read_text('utf8'))
    issues=[];labels_check(ids,j,issues);by=channels(j)
    for g in j['marks']:
        node=ids[g['svg_id']];check(node.tag=='g','mark group')
        for key,v in bind(g,by[g['mark_id']]).items():
            actual=node.get(key.replace('_','-'),'')
            check(set(re.split(r'[\s,]+',actual))==set(v.split()) if key.endswith('_ids') else v==actual,g['svg_id']+' '+key)
    if a.original_svg:
        log=read(a.change_log);orig=P(a.original_svg).read_bytes();old,prev=xml(orig)
        check(log['source_sha256']==sha(orig) and log['output_sha256']==sha(b) and type(log['canvas_changed'])==bool,'change hashes/flag')
        if not log['canvas_changed']:check(all(root.get(k)==old.get(k) for k in ('width','height','viewBox')),'canvas')
        changes=diff(*[{k:tree(v) for k,v in nodes.items()} for nodes in (prev,ids)])
        entries=unique(log['changes'],'element_id')
        check(sorted(entries)==changes,'change list including ancestors')
        derived=set()
        if root.get('data-data-sha256')==sha(dump({k:j[k] for k in ('case_id','sources','tables')})) and root.get('data-mapping-sha256')==sha(dump(j)):
            derived={k for k in ('data-data-sha256','data-mapping-sha256') if old.get(k)}
        def shell(n):
            attrs={k:v for k,v in n.attrib.items() if k not in derived and (not log['canvas_changed'] or k not in ('width','height','viewBox'))}
            return (n.tag,attrs,(n.text or '').strip(),[(tree(x) if not x.get('id') else x.get('id')) for x in n if x.get('id') not in entries or x.get('id') in prev and x.get('id') in ids])
        check(shell(root)==shell(old),'unnamed root content')
        for i,e in entries.items():
            check(e['operation']==('add' if i not in prev else 'remove' if i not in ids else 'update') and e['confirmation'] in ('required','not_required'),'change operation')
            loc(e,unique(j['sources'],'source_id'))
            check(eq(e['before'],tree(prev.get(i))) and eq(e['after'],tree(ids.get(i))),'subtree evidence '+i)
        if a.allow_images:check([tree(n) for n in root.iter('image')]==[tree(n) for n in old.iter('image')],'image preservation')
    files={f:P(getattr(a,f)) for f in ('png','pdf') if getattr(a,f)}
    check(a.png or (a.png_size is None and a.expect_dpi is None),'PNG required')
    measured={f:preview(f,p.read_bytes(),root) for f,p in files.items()}
    if a.png_size is not None:check(a.png_size=='{width}x{height}'.format(**measured['png']),'png-size')
    if a.expect_dpi is not None:
        dpi=measured['png']['dpi']
        check(a.expect_dpi>0 and dpi and all(abs(v-a.expect_dpi)<=.5 for v in dpi),'DPI')
    if a.export_checks:
        r=read(a.export_checks)
        check(r['status'].startswith('pass') and r['svg_sha256']==sha(b) and set(formats(r['requested_formats']))==files.keys()==r['artifacts'].keys(),'export set/hash')
        for f,p in files.items():
            item=r['artifacts'][f]
            check(p.resolve()==P(item['path']).resolve() and digest(p)==item['sha256'] and item['audit']==measured[f] and item['bytes']==p.stat().st_size,'report '+f)
    return report(issues,svg_sha256=sha(b),measured=measured)


def assemble(spec,a):
    """Tile audited SVG subtrees at native scale with globally unique IDs."""
    panels=spec['panels'];cols=spec['columns'];gap=spec.get('gap',16)
    check(type(panels)==list and type(cols)==int and 1<=cols<=len(panels) and num(gap) and gap>=0,'panel grid')
    unique(panels,'panel_id')
    shared=spec['share']
    check(type(shared)==list and len(set(shared))==len(shared) and set(shared)<={'x','y','color'},'explicit share axes')
    first=style(panels[0]['style']);w,h=first['width'],first['height']
    rows=(len(panels)+cols-1)//cols
    W,H=cols*w+(cols-1)*gap,rows*h+(rows-1)*gap
    root=E.Element('svg',dict(xmlns='http://www.w3.org/2000/svg',width=fmt(W),height=fmt(H),viewBox='0 0 '+fmt(W)+' '+fmt(H),**{'data-case-id':spec['case_id'],'data-spec-sha256':sha(dump(spec)),'data-tool-version':VERSION}))
    check(string(spec['title']),'accessible figure title')
    el(root,'title').text=spec['title']
    el(root,'rect','sheet-background',width=W,height=H,fill=first['background'])
    signatures={};styles={};manifest=[];reverse=defaultdict(list);forward={};sources={}
    a.strict=True
    for idx,p in enumerate(panels):
        pid=p['panel_id'];d=p['data'];j=p['mapping'];s=style(p['style'])
        check(d['case_id']==spec['case_id'],pid+' case mismatch')
        check((s['width'],s['height'],s['background'],s['font_size'],s['font_family'])==(w,h,first['background'],first['font_size'],first['font_family']),pid+' inconsistent panel size, background or typography')
        check(string(s['title']),pid+' supply visible panel title in style')
        check(validate(j,True)['status']=='pass',pid+' invalid mapping')
        v=draw(d,j,s);aud=design(a,d,j,s,v)
        check(aud['status']=='pass',pid+' design '+str(aud['issues'][:2]))
        for src in d['sources']:
            key=src['source_id']
            check(sources.setdefault(key,src['sha256'])==src['sha256'],pid+' conflicting source '+key)
        for axis in ('x','y','color'):
            subset=[z for z in j['scales'] if z['axis']==axis]
            if not subset and axis=='color' and axis not in shared:continue
            check(len(subset)==1,pid+' missing or ambiguous '+axis)
            z=subset[0]
            signature=[z['range']]
            if axis in shared:
                signature.extend([z['domain'],z['type'],z['unit'],z['label']])
                if axis=='color':signature.extend([s['heatmap_low'],s['heatmap_high']])
            check(eq(signatures.setdefault(axis,signature),signature),pid+' inconsistent '+axis+' scale/order')
        old,ids=xml(v)
        for se in j['series']:
            k=se['series_id'];pattern=ids.get('hatch-'+k)
            isbar=any(g['mark_type']=='bar' and g['series_id']==k for g in j['marks'])
            sig=[se['label'],ink(se)]
            if isbar:
                check(eq(styles.setdefault(('bar',k),tree(pattern)),tree(pattern)),pid+' inconsistent hatch '+k)
            check(eq(styles.setdefault(k,sig),sig),pid+' changed series identity '+k)
        prefix=pid+'__'
        ox=(idx%cols)*(w+gap);oy=(idx//cols)*(h+gap)
        group=el(root,'g','panel-'+pid,transform='translate('+fmt(ox)+' '+fmt(oy)+')',data_panel=pid,data_svg_sha256=sha(v))
        for node in old.iter():
            if node.get('id'):node.set('id',prefix+node.get('id'))
            for attr,val in list(node.attrib.items()):
                if attr in ('fill','stroke') and val.startswith('url(#'):node.set(attr,'url(#'+prefix+val[5:])
            if node.get('data-mark-id'):node.set('data-panel-id',pid)
        group.extend(list(old))
        marks=unique(j['marks'],'mark_id')
        for m in j['mappings']:
            sid=prefix+marks[m['mark_id']]['svg_id']
            cell=pid+'|'+m['table_id']+'|'+m['row_id']+'|'+m['field']
            reverse[cell].append(sid)
            forward.setdefault(sid,[]).append(dict(panel_id=pid,cell=cell,mapping_id=m['mapping_id'],channel=m['channel'],value=m['value'],unit=m['unit'],source_locators=m['source_locators']))
        manifest.append(dict(panel_id=pid,origin=[ox,oy],hashes=hashes(d,j,s),svg_sha256=sha(v),numeric=aud['numeric_mark_recovery']['recovered_numeric'],gaps=aud['numeric_mark_recovery']['gaps']))
    b=E.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n'
    _,ids=xml(b)
    check(set(forward)=={i for i,n in ids.items() if n.get('data-mark-id')},'panel mark set')
    for n in ids.values():
        for f in ('fill','stroke'):
            v=n.get(f,'')
            if v.startswith('url(#'):check(v[5:-1] in ids,'broken panel paint')
    return b,report([],panels=manifest,cell_to_svg=dict(reverse),svg_to_cells=forward,svg_sha256=sha(b),source_hashes=sources,share=shared)

def compose(a):
    spec=read(a.spec)
    b,r=assemble(spec,a)
    check(b==assemble(spec,a)[0],'panel rerender')
    folder=P(a.out_dir).resolve();folder.mkdir(parents=True,exist_ok=True)
    check(ident(a.stem),'stem')
    # Require a clean destination so a rerender never mixes files.
    check(not any(folder.iterdir()),'use an empty panel destination')
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        work=P(temp);v=work/(a.stem+'.svg');put(v,b)
        put(work/'panels.json',spec);put(work/'plot_panels.py',P(__file__).read_bytes())
        if a.export:
            ex=export(v,a.export,work,a.renderer,None)
            check(ex['status']!='failed',str(ex['errors']))
            ex['svg']=str(folder/v.name)
            for f,item in ex['artifacts'].items():item['path']=str(folder/P(item['path']).name)
            put(work/'export_checks.json',ex)
        r.update(status='pass_with_unconfirmed_visual_review',outputs={p.name:digest(p) for p in work.iterdir()},source_review='verify child sources separately')
        put(work/'panel_audit.json',r)
        batch([(folder/p.name,p.read_bytes()) for p in work.iterdir()])
    return r


def cli(mode='C'):
    p=argparse.ArgumentParser(description='Traceable charts '+mode+' | read references/data.md before use')
    def args(q,req='',opt='',flags=''):
        for k in (req+' '+opt).split():
            kw=dict(required=k in req.split())
            if k.startswith('allow-'):kw.update(action='append',default=[])
            if k in ['final-scale','min-font-size','min-stroke','expect-dpi']:kw.update(type=finite)
            if k=='renderer':kw.update(choices=['auto','cairosvg','vl-convert','rsvg-convert','inkscape'])
            q.add_argument('--'+k,**kw)
        for k in flags.split():q.add_argument('--'+k,action='store_true')
        q.add_argument('--version',action='version',version=VERSION)
        q.set_defaults(stem='figure',renderer='auto',final_scale=1,min_font_size=7,min_stroke=.5)
    if mode=='M':
        p.add_argument('mapping');args(p,flags='strict verify-source-hashes')
    elif mode=='A':
        p.add_argument('svg');args(p,'mapping','plot-script png pdf expect-width expect-height png-size expect-dpi original-svg change-log export-checks','allow-images')
    else:
        I='data mapping style '
        B='final-scale min-font-size min-stroke'
        if mode=='plot':args(p,I+'output','png pdf renderer')
        else:
            args(p)
            sub=p.add_subparsers(dest='cmd',required=True)
            def add(n,desc):return sub.add_parser(n,help=desc,description=desc)
            args(add('compose','compose checked panels. --spec embeds frozen data, mapping and style per panel'),'spec out-dir','stem export renderer '+B)
            args(add('init-result','initialize partial result before extraction'),'case output','contract-snapshot')
            args(add('audit-source','read every frozen CSV/XLSX cell'),'mapping output')
            args(add('build','double draw, audit and optionally export'),'data mapping style out-dir','stem export renderer checked-row '+B,'strict')
            args(add('export','render existing SVG'),'svg formats','out-dir renderer audit')
            args(add('verify-rerender','compare full SVG bytes'),I+'svg','output')
            args(add('recover-marks','invert SVG geometry'),I+'svg output')
            args(add('audit-design','audit final size and rerender'),I+'svg output',B,'strict')
            q=add('reverse-lookup','follow mapping IDs')
            args(q,'mapping output')
            group=q.add_mutually_exclusive_group(required=True)
            for k in ('row','cell','mark'):group.add_argument('--'+k)
            args(add('update-cell','real source, typed JSON value, two new candidate paths'),'data mapping table row field raw value unit source source-sha256 out-data out-mapping record')
            args(add('check-revision','direct dependencies only'),'before-mapping after-mapping before-svg after-svg output','allow-cell allow-element')
    a=p.parse_args()
    try:
        if mode=='M':r=validate(read(a.mapping),a.strict,a.verify_source_hashes)
        elif mode=='A':r=artifacts(a)
        elif mode=='plot':return direct(a)
        elif a.cmd=='init-result':return init(a)
        elif a.cmd=='audit-source':r=audit(read(a.mapping))
        else:r=dispatch(a)
        if r is None:return
        if getattr(a,'output',None):put(a.output,r)
        print(json.dumps(r,ensure_ascii=False))
        if r.get('status')=='failed':return 2 if getattr(a,'cmd','') in ('verify-rerender','build','export') else 1
    except Exception as e:
        r=report([problem(mode,str(e) or repr(e))])
        print(json.dumps(r,ensure_ascii=False),file=sys.stderr)
        if mode in ('M','A'):return 1
        return 2 if isinstance(e,(ValueError,KeyError,TypeError,IndexError,ArithmeticError,E.ParseError)) else 3
if __name__=='__main__':sys.exit(cli('plot' if P(__file__).name=='plot_chart.py' else 'C'))
