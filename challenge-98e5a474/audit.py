from diagram import *
from functools import lru_cache
from decimal import Decimal,ROUND_HALF_UP,localcontext,DecimalException
import unicodedata
load_json=lru_cache(32)(read)
load_table=lru_cache(32)(rows)
number=re.compile(r'[+＋−-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:[Ee][+−-]?[0-9]+)?|[+−-]?\.[0-9]+(?:[Ee][+-]?[0-9]+)?')
def norm(x):return ' '.join(unicodedata.normalize('NFC',str(x)).split())
def match(text,q):
    text,q=norm(text),norm(q)
    if not q:return False
    blocked={i for m in number.finditer(text) for i in range(m.start()+1,m.end())}
    at=text.find(q)
    while at>=0:
        if at not in blocked and at+len(q) not in blocked:return True
        at=text.find(q,at+1)
    return False
def pointer(p,key):
    obj=load_json(p)
    if key!='':
        check(key.startswith('/'),'pointer')
        for a in key[1:].split('/'):
            k=a.replace('~1','/').replace('~0','~')
            if isinstance(obj,list):
                check(re.fullmatch('0|[1-9][0-9]*',k),'index '+k);k=int(k)
            check(isinstance(obj,(list,dict)),'scalar traversal')
            obj=obj[k]
    return obj
def record(p,n):
    check(type(n)==int and n>0,'record');return load_table(p)[n-1]
@lru_cache(64)
def full(p,page):
    if p.suffix.lower()=='.pdf':
        check(isinstance(page,int) and page>0,'page')
        return subprocess.check_output(['pdftotext','-enc','UTF-8','-f',str(page),'-l',str(page),str(p),'-']).decode()
    return p.read_text('utf-8-sig')
def source(p,s):
    if 'pointer' in s:
        x=pointer(p,s['pointer']);return x if isinstance(x,str) else json.dumps(x,ensure_ascii=False)
    if 'record' in s:return record(p,s['record'])[s['column']]
    return full(p,s.get('page'))
def operand(root,s):
    p=inside(root,s['file'])
    if 'pointer' in s:
        x=pointer(p,s['pointer'])
        if 'unit_pointer' in s:check(pointer(p,s['unit_pointer'])==s['unit'],'unit_pointer')
    else:
        row=record(p,s['record']);x=row[s['column']]
        for k,v in s.get('where',{}).items():check(norm(row[k])==norm(v),'where '+k)
        if 'unit_column' in s:check(row[s['unit_column']]==s['unit'],'unit_column')
    v=Decimal(norm(x).replace('−','-'));check(v.is_finite(),'nonfinite')
    return v
def calculation(root,c,text):
    a,b=c['value'],c['reference'];unit=a['unit']
    check(unit.strip() and unit==b['unit'],'units')
    x,y=operand(root,a),operand(root,b);op=c['operation'];n=c['places'];fmt=c['label_template']
    check(type(n)==int and 0<=n<=12,'places')
    check(fmt.count('{value}')==1 and fmt.replace('{value}','').strip(),'template')
    with localcontext() as ctx:
        ctx.prec=max(50,sum(len(v.as_tuple().digits)+abs(v.as_tuple().exponent) for v in [x,y])+24)
        if op=='difference':check(unit!='%','use percentage_points');z=x-y
        elif op=='percentage_points':check(unit=='%','need %');unit='pp';z=x-y
        elif op=='ratio':unit='ratio';z=x/y
        elif op=='relative_percent':unit='%';z=100*(x-y)/y
        elif op=='relative_decrease_percent':unit='%';z=100*(y-x)/y
        else:raise ValueError(op)
        if unit=='%':check('%' in fmt,'missing %')
        if unit=='pp':check(re.search('pp|百分点|percentage point',fmt,re.I),'missing pp')
        rounded=z.quantize(Decimal(1).scaleb(-n),rounding=ROUND_HALF_UP)
        display=fmt.replace('{value}',format(abs(rounded) if not rounded else rounded,f'.{n}f'))
    return dict(operation=op,value=str(x),reference=str(y),unit=unit,unrounded=str(z),display=display,display_found=match(text.replace('−','-'),display.replace('−','-')))

def texts(shapes):
    for sh in shapes:
        if sh.has_text_frame:yield sh.text
        if sh.has_table:
            for cell in sh.table.iter_cells():yield cell.text
        if sh.has_chart:
            for series in sh.chart.series:
                yield str(series.name);yield from map(str,series.values)
        if hasattr(sh,'shapes'):yield from texts(sh.shapes)

def claims(root,plan,artifact,out):
    entries=read(plan);p=P(artifact)
    check(entries and len({e['id'] for e in entries})==len(entries),'empty/duplicate claims')
    if p.suffix.lower()=='.svg':
        ids=index(ET.parse(p))
        def target(t):return ' '.join(ids[t['id']].itertext())
    else:
        from pptx import Presentation
        slides=Presentation(str(p)).slides
        def target(t):
            n=t['page'];check(type(n)==int and 1<=n<=len(slides),'slide')
            shapes=slides[n-1].shapes
            if 'shape_id' in t:
                shapes=[s for s in shapes if s.shape_id==t['shape_id']];check(shapes,'shape')
            return ' '.join(texts(shapes))
    review=[]
    for e in entries:
        s,t=e['source'],e['target'];path=inside(root,s['file']);issues=[];visible=''
        errors=(OSError,LookupError,TypeError,ValueError,AttributeError,csv.Error)
        try:check(match(source(path,s),s['quote']),'quote')
        except errors as ex:issues.append('source '+str(ex))
        try:
            visible=target(t)
            if t.get('text'):check(match(visible,t['text']),'text')
        except errors as ex:issues.append('target '+str(ex))
        if 'calculation' in e:
            try:
                e['recomputed']=calculation(root,e['calculation'],visible)
                check(e['recomputed']['display_found'],'display')
            except errors + (DecimalException,) as ex:issues.append('calculation '+str(ex))
        if issues:review.append(e['id'])
        e.update(issues=issues,locator_check='review' if issues else 'located')
    save(out,dict(artifact=p.name,artifact_sha256=sha(p),claims=entries,review_ids=review))
    return int(bool(review))

