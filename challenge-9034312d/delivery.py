"""Resolve explicit print constraints and check actual finished files."""
import argparse
import json
import math
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from semantics import check, issue


def spec(case):
    s={}
    for part in (case,case.get('output_contract'),case.get('print'),case.get('export')):
        if not isinstance(part,dict):
            continue
        for key in ('dpi','width_px','height_px','width_mm','height_mm','aspect_ratio','font','color_mode','formats','editable'):
            if key in part:
                check(s.setdefault(key,part[key])==part[key],f'contradictory {key}')
    for key,val in s.items():
        if key in ('font','color_mode'):
            check(isinstance(val,str) and val.strip(),'invalid '+key)
        elif key=='formats':
            check(isinstance(val,list) and all(isinstance(x,str) for x in val),'formats list required')
        elif key=='editable':
            check(type(val) is bool,'editable boolean required')
        else:
            check(type(val) in (int,float) and math.isfinite(val) and val>0,'invalid '+key)
            if key.endswith('_px') or key=='dpi':
                check(type(val) is int,'integer '+key)
    check(36<=s.get('dpi',240)<=1200,'unsupported density')
    return s


def viewport(svg,s):
    if not s:
        return svg
    root=ET.fromstring(svg)
    dpi=s.get('dpi',240)
    width,height=map(float,root.get('viewBox').split()[2:])
    ratio=s.get('aspect_ratio',width/height)
    w=s.get('width_px') or s.get('width_mm',0)*dpi/25.4
    h=s.get('height_px') or s.get('height_mm',0)*dpi/25.4
    w=w or (h*ratio if h else width*dpi/96)
    h=h or w/ratio
    check(w*h<=64000000 and min(w,h)>=1,'invalid or oversized canvas')
    root.set('width',str(w*96/dpi))
    root.set('height',str(h*96/dpi))
    root.set('preserveAspectRatio','xMidYMid meet')
    if 'font' in s:
        for el in root.iter():
            if el.tag.endswith('}text'):
                el.set('font-family',s['font'])
    ET.register_namespace('','http://www.w3.org/2000/svg')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def inspect_file(p,s):
    import fitz
    from PIL import Image
    check(p.is_file() and p.stat().st_size>0,'missing or empty file')
    fmt=p.suffix.lower()
    dpi=s.get('dpi',240)
    if fmt=='.svg':
        root=ET.parse(p).getroot()
        check(root.tag.endswith('svg'),'expected SVG')
        if s.get('editable'):
            check(any(x.tag.split('}')[-1] in ('text','path','rect','circle','line','polyline') for x in root.iter()),'no editable objects')
        return
    if fmt=='.png':
        with Image.open(p) as im:
            im.load()
            check(im.format=='PNG','wrong image format')
            if 'dpi' in s:
                check(len(im.info.get('dpi',()))==2 and all(abs(x-dpi)<.5 for x in im.info['dpi']),'DPI mismatch')
            if 'color_mode' in s:
                check(im.mode==s['color_mode'],'color mode mismatch: '+im.mode)
            dims=im.size
    elif fmt=='.pdf':
        with fitz.open(p) as doc:
            check(doc.is_pdf and len(doc)>0,'invalid PDF')
            page=doc[0]
            dims=(page.rect.width*dpi/72,page.rect.height*dpi/72)
            if 'font' in s:
                norm=lambda x: re.sub('[^a-z0-9]','',x.lower())
                fonts=[x[3] for x in page.get_fonts()]
                check(fonts and all(norm(s['font']) in norm(x) for x in fonts),'font substitution or outlines: '+str(fonts))
    elif fmt=='.json':
        json.loads(p.read_text('utf-8-sig'))
        return
    else:
        with p.open('rb') as f:
            check(f.read(1),'unreadable file')
        return
    for key,value in zip(('width','height'),dims):
        if key+'_px' in s:
            check(abs(value-s[key+'_px'])<(.01 if fmt=='.png' else 1.1),key+' pixels mismatch: '+str(value))
        if key+'_mm' in s:
            check(abs(value-s[key+'_mm']*dpi/25.4)<=1.1,key+' physical size mismatch')
    if 'aspect_ratio' in s:
        check(abs(dims[0]-dims[1]*s['aspect_ratio'])<=1.1,'aspect mismatch')


def check_result(case,result,root):
    errors=[]
    contract=case['output_contract']
    def fail(field,expected,actual):
        errors.append(issue('result',field,expected,actual,'result.json'))
    if result.get('case_id')!=case['case_id']:
        fail('case_id',case['case_id'],result.get('case_id'))
    if isinstance(contract,list):
        for field in contract:
            if not isinstance(field,str) or field not in result:
                fail('required',field,None)
    elif isinstance(contract,dict):
        import jsonschema
        schema=contract.get('schema',contract)
        if 'required' in schema and isinstance(schema['required'],dict):
            fields=schema['required']
            schema={'type':'object','required':list(fields),'properties':{k:({'type':v} if isinstance(v,str) else v) for k,v in fields.items()}}
        if not set(schema)&{'required','type','properties','allOf','anyOf'}:
            fail('contract','explicit JSON schema or field list','manual review')
        else:
            if '"$ref"' in json.dumps(schema):
                fail('schema','self-contained schema without references','review references')
            else:
                cls=jsonschema.validators.validator_for(schema)
                cls.check_schema(schema)
                for err in cls(schema).iter_errors(result):
                    fail(err.json_path,err.validator_value,err.message)
    else:
        fail('contract','list or schema',type(contract).__name__)
    files=set()
    def collect(obj,active=False):
        if isinstance(obj,dict):
            if any(k in obj for k in ('path','file')):
                active=False
            for key,value in obj.items():
                if key in ('sources','evidence','source','changes','uncertainty'):
                    continue
                collect(value,active or key in ('file','path','files','artifacts','exports','editable','svg','png','pdf') or key.endswith(('_path','_file')))
        elif isinstance(obj,list):
            for x in obj:
                collect(x,active)
        elif isinstance(obj,str) and (active or re.search(r'\.(svg|pdf|png|pptx|drawio|json)$',obj,re.I)):
            files.add(obj)
    collect(result)
    required=list(case.get('required_files',[]))
    if isinstance(contract,dict):
        required+=contract.get('required_files',[])
    for path in required:
        if path not in files:
            fail('unreported file',path,None)
    if not files:
        fail('artifacts','declared readable outputs',None)
    s=spec(case)
    for fmt in s.get('formats',[]):
        if not any(x.lower().endswith('.'+fmt.lower()) for x in files):
            fail('format',fmt,None)
    for name in files:
        path=(root/name).resolve()
        try:
            check(path.is_relative_to(root.resolve()),'outside output root')
            inspect_file(path,s)
        except Exception as exc:
            fail(name,'readable conforming output',str(exc))
    return errors


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case',type=Path)
    p.add_argument('result',type=Path)
    a=p.parse_args()
    try:
        problems=check_result(json.loads(a.case.read_text('utf-8-sig')),json.loads(a.result.read_text('utf-8-sig')),a.result.parent)
    except Exception as exc:
        problems=[issue('result','manual review','valid contract and files',str(exc),'result.json')]
    print(json.dumps(problems,indent=2))
    raise SystemExit(int(bool(problems)))
