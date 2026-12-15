"""Editable minimal PresentationML writer, independent of python-pptx."""
import struct,tempfile,zipfile,os,argparse
from shared import A,P,ET,EMU,Path,read,content
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
PK='{http://schemas.openxmlformats.org/package/2006/relationships}'
CT='{http://schemas.openxmlformats.org/package/2006/content-types}'
for key,ns in zip('apr',(A,P,R)):ET.register_namespace(key,ns[1:-1])
def child(parent,node,**kw):
    return ET.SubElement(parent,node,{k:str(v) for k,v in kw.items()})
def serialize(x):
    if x.tag in (CT+'Types',PK+'Relationships'):
        ET.register_namespace('',x.tag[1:].split('}')[0])
    return ET.tostring(x,encoding='utf-8',xml_declaration=True)
def origin(root):
    g=child(child(root,P+'cSld'),P+'spTree')
    nv=child(g,P+'nvGrpSpPr');child(nv,P+'cNvPr',id=1,name='')
    child(nv,P+'cNvGrpSpPr');child(nv,P+'nvPr');child(g,P+'grpSpPr')
    return g

def nonvisual(g,kind,label):
    x=child(g,P+kind)
    key=kind[0].upper()+kind[1:]
    nv=child(x,P+'nv'+key+'Pr')
    child(nv,P+'cNvPr',id=len(g),name=label)
    child(nv,P+'cNv'+key+'Pr',**({'txBox':1} if kind=='sp' else {}))
    child(nv,P+'nvPr')
    return x

def move(x,b):
    t=child(x,P+'xfrm') if x.tag==P+'graphicFrame' else child(child(x,P+'spPr'),A+'xfrm')
    l,y,w,h=[round(v*EMU) for v in b]
    child(t,A+'off',x=l,y=y);child(t,A+'ext',cx=w,cy=h)
    if x.tag!=P+'graphicFrame':
        sp=x.find(P+'spPr')
        child(child(sp,A+'prstGeom',prst='rect'),A+'avLst')
        if x.tag==P+'sp':child(sp,A+'noFill')

def paragraph(body,v,size,bold=False,color='1A1A1A',align='l',space=6,bullet=False,italic=False,fonts=None):
    p=child(body,A+'p');pr=child(p,A+'pPr',algn=align)
    child(child(pr,A+'spcAft'),A+'spcPts',val=space*100)
    if bullet:child(pr,A+'buChar',char='•')
    else:child(pr,A+'buNone')
    r=child(p,A+'r');style=child(r,A+'rPr',sz=round(size*100),lang='zh-CN',altLang='en-US',b=int(bold),i=int(italic))
    child(child(style,A+'solidFill'),A+'srgbClr',val=color.lstrip('#'))
    if fonts:
        child(style,A+'latin',typeface=fonts[0]);child(style,A+'ea',typeface=fonts[1])
    child(r,A+'t').text=str(v)

def dimensions(data):
    if data.startswith(b'\x89PNG') and len(data)>=24:return struct.unpack('>II',data[16:24])
    if data[:2]==b'\xff\xd8':
        j=2
        while j+9<len(data):
            if 192<=data[j+1]<=195:
                h,w=struct.unpack('>HH',data[j+5:j+9]);return w,h
            j+=2+int.from_bytes(data[j+2:j+4],'big')
    return 1600,1200

def palette():
    x=ET.Element(A+'theme',name='Research')
    group=child(x,A+'themeElements')
    colors=child(group,A+'clrScheme',name='Research')
    names=['dk1','lt1','dk2','lt2']+['accent'+str(i) for i in range(1,7)]+['hlink','folHlink']
    for n,v in zip(names,'1A1A1A FFFFFF 2B3A55 F2F5F9 2B5BA8 3E7CB1 6AA1C4 8FB8D8 B3CFE5 D7E6F2 2B5BA8 6AA1C4'.split()):
        child(child(colors,A+n),A+'srgbClr',val=v)
    font=child(group,A+'fontScheme',name='Research')
    for k in ('majorFont','minorFont'):
        g=child(font,A+k)
        for n,v in zip(['latin','ea','cs'],['Arial','Noto Sans CJK SC','Arial']):child(g,A+n,typeface=v)
    fmt=child(group,A+'fmtScheme',name='Research')
    for n in ['fillStyleLst','lnStyleLst','effectStyleLst','bgFillStyleLst']:
        q=child(fmt,A+n)
        for i in range(3):
            if n=='effectStyleLst':child(child(q,A+'effectStyle'),A+'effectLst')
            else:
                parent=child(q,A+'ln',w=12700*(i+1)) if n=='lnStyleLst' else q
                child(child(parent,A+'solidFill'),A+'schemeClr',val='phClr')
    return x

def build(deck,out):
    files={};ct=ET.Element(CT+'Types')
    for ext,kind in [('rels','application/vnd.openxmlformats-package.relationships+xml'),('xml','application/xml'),('jpg','image/jpeg'),('png','image/png')]:
        child(ct,CT+'Default',Extension=ext,ContentType=kind)
    def part(path,node,kind):
        suffix='theme' if kind=='theme' else 'presentationml.'+kind
        child(ct,CT+'Override',PartName='/ppt/'+path,ContentType='application/vnd.openxmlformats-officedocument.'+suffix+'+xml')
        files['ppt/'+path]=serialize(node)
    def links(key,rows):
        rel=ET.Element(PK+'Relationships')
        for i,(typ,path) in enumerate(rows,1):
            child(rel,PK+'Relationship',Id='rId'+str(i),Type=R[1:-1]+'/'+typ,Target=path)
        files[key]=serialize(rel)
    def ref(parent,name,number,**kw):
        child(parent,P+name,**kw).set(R+'id','rId'+str(number))
    links('_rels/.rels',[('officeDocument','ppt/presentation.xml')])
    main=ET.Element(P+'presentation')
    ref(child(main,P+'sldMasterIdLst'),'sldMasterId',1,id=2147483648)
    ids=child(main,P+'sldIdLst')
    child(main,P+'sldSz',cx=12192000,cy=6858000);child(main,P+'notesSz',cx=6858000,cy=9144000)
    top=[('slideMaster','slideMasters/slideMaster1.xml')]
    m=ET.Element(P+'sldMaster');origin(m)
    child(m,P+'clrMap',bg1='lt1',tx1='dk1',bg2='lt2',tx2='dk2',accent1='hlink',accent2='folHlink',accent3='accent1',accent4='accent2',accent5='accent3',accent6='accent4',hlink='accent5',folHlink='accent6')
    ref(child(m,P+'sldLayoutIdLst'),'sldLayoutId',1,id=2147483649)
    part('slideMasters/slideMaster1.xml',m,'slideMaster')
    links('ppt/slideMasters/_rels/slideMaster1.xml.rels',[('slideLayout','../slideLayouts/slideLayout1.xml'),('theme','../theme/theme1.xml')])
    layout=ET.Element(P+'sldLayout',type='blank',preserve='1');origin(layout)
    layout.find(P+'cSld').set('name','Blank')
    child(child(layout,P+'clrMapOvr'),A+'masterClrMapping')
    part('slideLayouts/slideLayout1.xml',layout,'slideLayout')
    links('ppt/slideLayouts/_rels/slideLayout1.xml.rels',[('slideMaster','../slideMasters/slideMaster1.xml')])
    part('theme/theme1.xml',palette(),'theme')
    meta=deck.get('deck_meta',{})
    fonts=(meta.get('font_latin','Arial'),meta.get('font_ea','Noto Sans CJK SC'))
    for n,p in enumerate(deck['slides'],1):
        root=ET.Element(P+'sld');g=origin(root)
        rels=[('slideLayout','../slideLayouts/slideLayout1.xml')]
        def box(name,b,strings,pt,center=False,wrap=True,items=False,**style):
            s=nonvisual(g,'sp',name);move(s,b)
            body=child(s,P+'txBody')
            attr=child(body,A+'bodyPr',wrap='square' if wrap else 'none',anchor='ctr' if center else 't',lIns=36000,rIns=36000,tIns=18000,bIns=18000)
            child(attr,A+'noAutofit');child(body,A+'lstStyle')
            for word in strings or ['']:
                params=dict(style);size=pt
                if items:
                    opts=word if isinstance(word,dict) else {}
                    size=opts.get('size',pt)
                    params.update(bullet=opts.get('bullet',True),bold=opts.get('bold',False),color=opts.get('color','1A1A1A'))
                    word=content(word)
                paragraph(body,word,size,fonts=fonts,**params)
        box('Number',(12.45,7.05,.6,.35),[n],10,wrap=False,align='r',color='808080',space=0)
        k=p.get('layout','bullets');title=[p.get('title','')];f=p.get('title_size',28);sz=p.get('body_size',18)
        if k in ('title','closing'):
            box('Heading',(1,2.7,11.33,1.3),title,f+8,True,bold=True,color='2B3A55',align='ctr',space=10)
            sub=p.get('subtitle')
            if sub:box('Subtitle',(1,4,11.33,1.4),[sub] if isinstance(sub,str) else sub,16,color='444444',align='ctr',space=4)
        elif k=='section':box('Section',(1,3,11.33,1.5),title,34,True,bold=True,color='2B5BA8',align='ctr',space=0)
        elif k in ('bullets','bullets+figure','two-col','table','figure'):
            box('Title',(.6,.35,12.13,.9),title,f,bold=True,color='2B3A55',space=0)
            fig=p.get('figure') or {}
            if k in ('figure','bullets+figure') and fig.get('path'):
                data=Path(fig['path']).read_bytes();w,h=dimensions(data)
                media='media/p%d.'%n+('jpg' if data.startswith(b'\xff\xd8') else 'png')
                files['ppt/'+media]=data;rels.append(('image','../'+media))
                pic=nonvisual(g,'pic','Figure');fill=child(pic,P+'blipFill')
                child(fill,A+'blip').set(R+'embed','rId'+str(len(rels)))
                child(child(fill,A+'stretch'),A+'fillRect')
                big=k=='figure'
                x,y,u,v=(1.2,1.35,10.9,5.1) if big else (8.35,1.45,4.35,4.6)
                if min(w,h)<=0:w,h=u,v
                ratio=min(u/w,v/h);w*=ratio;h*=ratio
                move(pic,(x+(u-w)/2,y+((v-h)/2 if big else 0),w,h))
                if fig.get('caption'):
                    box('Caption',(1.2,6.5,10.9,.5) if big else (8.35,6.13,4.35,.75),[fig['caption']],11 if big else 10,italic=True,color='555555',space=0,align='ctr' if big else 'l')
            if k=='table':
                rows=p.get('table',{}).get('rows',p.get('rows',[['']]))
                if not rows or not max(map(len,rows)):raise ValueError('empty table')
                cols=max(map(len,rows));t=nonvisual(g,'graphicFrame','Table')
                move(t,(.7,1.5,11.9,4.8))
                data=child(child(t,A+'graphic'),A+'graphicData',uri='http://schemas.openxmlformats.org/drawingml/2006/table')
                tb=child(data,A+'tbl');child(tb,A+'tblPr',firstRow=1)
                grid=child(tb,A+'tblGrid')
                for j in range(cols):child(grid,A+'gridCol',w=round(11.9*EMU/cols))
                for i,row in enumerate(rows):
                    tr=child(tb,A+'tr',h=380000)
                    for j in range(cols):
                        tc=child(tr,A+'tc');tf=child(tc,A+'txBody');child(tf,A+'bodyPr');child(tf,A+'lstStyle')
                        paragraph(tf,row[j] if j<len(row) else '',p.get('body_size',13),bold=not i)
                        child(tc,A+'tcPr')
            elif k=='two-col':
                for j,col in enumerate(p.get('columns',[[],[]])[:2]):box('Column',(.6+6.2*j,1.45,5.85,5.3),col,sz,bullet=True)
            elif k!='figure':box('Body',(.6,1.45,7.5 if k=='bullets+figure' else 12.13,5.3),p.get('bullets',[]),sz,items=True)
        if p.get('notes'):
            notes=ET.Element(P+'notes');tree=origin(notes);sp=nonvisual(tree,'sp','Notes')
            child(sp.find(P+'nvSpPr/'+P+'nvPr'),P+'ph',type='body',idx=1);child(sp,P+'spPr')
            body=child(sp,P+'txBody');child(body,A+'bodyPr');child(body,A+'lstStyle')
            paragraph(body,p['notes'],12,fonts=fonts)
            part(f'notesSlides/notesSlide{n}.xml',notes,'notesSlide')
            links(f'ppt/notesSlides/_rels/notesSlide{n}.xml.rels',[('slide',f'../slides/slide{n}.xml')])
            rels.append(('notesSlide',f'../notesSlides/notesSlide{n}.xml'))
        part(f'slides/slide{n}.xml',root,'slide')
        links(f'ppt/slides/_rels/slide{n}.xml.rels',rels)
        top.append(('slide',f'slides/slide{n}.xml'))
        ref(ids,'sldId',n+1,id=255+n)
    part('presentation.xml',main,'presentation.main')
    links('ppt/_rels/presentation.xml.rels',top)
    files['[Content_Types].xml']=serialize(ct)
    dest=Path(out)
    with tempfile.TemporaryDirectory(dir=str(dest.parent)) as folder:
        tmp=Path(folder)/'new.pptx'
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            for name,data in files.items():z.writestr(name,data)
        os.replace(tmp,dest)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('deck');cli.add_argument('out')
    args=cli.parse_args();build(read(args.deck),args.out);print(args.out)
