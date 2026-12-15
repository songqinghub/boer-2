"""File I/O and two deliberately different layout vocabularies."""
import json
from pathlib import Path
from xml.etree import ElementTree as ET

A='{http://schemas.openxmlformats.org/drawingml/2006/main}'
P='{http://schemas.openxmlformats.org/presentationml/2006/main}'
EMU=914400

def save(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def reason(exc):
    return type(exc).__name__+': '+str(exc)[:300]

def content(item):
    return str(item.get('text','')) if isinstance(item,dict) else str(item)

def slot_type(sh):
    ph=sh._element.find('./*/'+P+'nvPr/'+P+'ph')
    return ph.get('type','body') if ph is not None else 'body'

SUGGEST={
'title':'title slide|标题|title','section':'section|节',
'bullets':'title and content|标题和内容|title only|仅标题',
'bullets+figure':'two content|两栏|title and content','two-col':'two content|两栏',
'table':'title only|仅标题','figure':'picture|图片|title only','blank':'blank|空白'}
CREATE={
'title':'title slide|标题幻灯片|title|标题','closing':'title slide|thank|title|标题',
'section':'section header|节标题|title|标题',
'bullets':'title and content|标题和内容|1 title and content|title only|标题',
'bullets+figure':'two content|两栏内容|title and content|title only|标题',
'two-col':'two content|两栏内容|two content|title only',
'table':'title only|仅标题|title and content|blank',
'figure':'title only|仅标题|picture|title and content|blank','blank':'blank|空白'}

def first(names,words):
    for word in words.split('|'):
        for i,label in enumerate(names):
            if word in (label or '').casefold():
                return i
