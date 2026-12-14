"""Allowlisted edits of simple SVG with independent candidate comparison."""
import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET
from semantics import check, issue

NS='{http://www.w3.org/2000/svg}'
ET.register_namespace('',NS[1:-1])
SHAPES={'text','rect','circle','ellipse','line','polyline','polygon','path'}
STYLE={'fill','stroke','stroke-width','font-size','font-weight','visibility','opacity'}


def parse(data):
    check(not any(x in data.lower() for x in (b'<!doctype',b'<!entity',b'<?xml-stylesheet')), 'unsupported XML')
    check(b'<!--' not in data and b'<?' not in data.replace(b'<?xml ',b''), 'comments or processing instructions require native editing')
    root=ET.fromstring(data)
    check(root.tag==NS+'svg','SVG namespace required')
    ids={}
    for x in root.iter():
        check(x.tag.startswith(NS) and (x is root or x.tag!=NS+'svg'),'foreign namespace or nested viewport')
        tag=x.tag.removeprefix(NS)
        check(tag in SHAPES|{'svg','g','title','desc','defs','marker'},'unsupported structure '+tag)
        check(not any(k.startswith('on') or k in ('style','class','filter','mask','clip-path') or k.endswith('href')
                      or ('url(' in v and not re.fullmatch(r'url\(#[\w.-]+\)',v)) for k,v in x.attrib.items()), 'complex style or linked asset')
        if 'id' in x.attrib:
            key=x.get('id')
            check(key and key not in ids,'duplicate or blank ID')
            ids[key]=x
    return root,ids


def mutate(data,ops):
    root,ids=parse(data)
    check(isinstance(ops,list) and ops,'empty operation list')
    seen=set()
    for op in ops:
        target,prop,old,new,reason=[op[k] for k in ('target_id','property','old_value','new_value','reason')]
        check(isinstance(reason,str) and reason.strip() and target in ids,'missing reason or stable ID')
        check((target,prop) not in seen and old!=new,'duplicate or empty edit')
        seen.add((target,prop))
        x=ids[target]
        parents={child:parent for parent in root.iter() for child in parent}
        cur=x
        while cur is not root:
            check(cur.tag not in (NS+'defs',NS+'marker'),'shared resource edit')
            cur=parents[cur]
        check(x.tag.removeprefix(NS) in SHAPES and not len(x),'only simple leaves are editable')
        if prop=='delete':
            check(new is None and old==sha256(ET.tostring(x)).hexdigest(),'delete needs original serialized element hash')
            parents[x].remove(x)
            del ids[target]
        elif prop=='insert_after':
            check(old is None and isinstance(new,str),'insert needs XML fragment')
            frag=ET.fromstring(new)
            check(frag.tag.removeprefix(NS) in SHAPES and frag.get('id') and not len(frag),'insert a named leaf')
            parent=parents[x]
            parent.insert(list(parent).index(x)+1,frag)
            parse(ET.tostring(root))
        else:
            check(isinstance(new,str) and new.strip(),'new value must be text')
            if prop=='text':
                check(x.tag==NS+'text' and x.text==old,'text precondition')
                x.text=new
            else:
                check(prop in STYLE and x.get(prop)==old,'unapproved attribute or stale value')
                if prop in ('fill','stroke'):
                    check(re.fullmatch(r'#[0-9a-fA-F]{6}|none',new),'use hex color or none')
                elif prop=='visibility':
                    check(new in ('visible','hidden'),'invalid visibility')
                elif prop=='font-weight':
                    check(new in ('bold','normal','400','700'),'invalid weight')
                else:
                    check(0<=float(new)<= (1 if prop=='opacity' else 1000),'invalid numeric style')
                x.set(prop,new)
    result=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    parse(result)
    return result


def audit(source,ops,actual):
    errors=[]
    try:
        expected,_=parse(mutate(source,ops))
        observed,_=parse(actual)
        def compare(x,y,path):
            key=x.get('id',path)
            for k,a,b in [('tag',x.tag,y.tag),('text',x.text,y.text),('tail',x.tail,y.tail),
                          ('child count',len(x),len(y))]+[(k,x.get(k),y.get(k)) for k in sorted(set(x.attrib)|set(y.attrib))]:
                if a!=b:
                    errors.append(issue(key,k,a,b,path))
            for i,(a,b) in enumerate(zip(x,y)):
                compare(a,b,path+'/'+str(i))
        compare(expected,observed,'svg')
    except (ValueError,TypeError,KeyError,ET.ParseError) as exc:
        errors.append(issue('svg','unsupported or invalid edit','simple authorized edit',str(exc),'document'))
    return errors


def run(source,ops,out,candidate=None):
    out.mkdir(parents=True,exist_ok=False)
    data=source.read_bytes()
    (out/'original.svg').write_bytes(data)
    report=dict(status='partial',original_sha256=sha256(data).hexdigest(),operations=ops)
    try:
        result=candidate.read_bytes() if candidate else mutate(data,ops)
        report['issues']=audit(data,ops,result)
        report['new_sha256']=sha256(result).hexdigest()
        if not report['issues']:
            (out/'edited.svg').write_bytes(result)
            report['status']='structure_verified'
    except (OSError,ValueError,TypeError,KeyError,ET.ParseError) as exc:
        report['issues']=[issue('svg','manual review','supported operation',str(exc),'document')]
    (out/'changes.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('source','operations','new_directory'):
        p.add_argument(key,type=Path)
    p.add_argument('--compare',type=Path)
    a=p.parse_args()
    r=run(a.source,json.loads(a.operations.read_text('utf-8-sig')),a.new_directory,a.compare)
    print(r['status'])
    raise SystemExit(int(bool(r['issues'])))
