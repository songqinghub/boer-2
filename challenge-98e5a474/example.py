from diagram import *
def demo():
    d=P(tempfile.mkdtemp(prefix='diagram-demo-'))
    print('Synthetic example 合成示例',d,flush=True)
    def call(*args,expected=0,error=''):
        p=subprocess.run([sys.executable,str(P(__file__).with_name('diagram.py')),*map(str,args)],cwd=d,capture_output=True,text=True,errors='replace')
        print(args[0],p.returncode,p.stdout,p.stderr,flush=True)
        check(p.returncode==expected and error in p.stderr,'unexpected '+args[0])
    note='A camera sends both luminance and hue to a joint test. If either fails, return to camera.'
    (d/'note.txt').write_text(note,'utf8')
    s='note.txt L1'
    nodes=[dict(id=k,label=k,source=s) for k in ['Camera','Luminance','Hue','Test']]
    edges=[dict(id='e'+str(i),source=s,type='flow',to=b,**{'from':a}) for i,(a,b) in enumerate([('Camera','Luminance'),('Camera','Hue'),('Luminance','Test'),('Hue','Test'),('Test','Camera')])]
    edges[-1].update(feedback=True,label='Failure')
    save(d/'plan.json',dict(nodes=nodes,edges=edges))
    call('layers','plan.json','result')
    p=read(d/'result/placed.json')
    a,b,c,e=p['nodes']
    check(a['xy'][0]<b['xy'][0]==c['xy'][0]<e['xy'][0] and b['xy'][1]>c['xy'][1],'fork')
    check(p['edges'][-1]['return_y']>max(n['xy'][1]+n['wh'][1]/2 for n in p['nodes']) and read(d/'result/evidence.json')['e4']==s,'return')
    save(d/'top.json',dict(objects=nodes,edges=edges))
    call('links','result/figure.svg','top.json','links.json')
    check('Hue-label' in index(ET.parse(d/'result/figure.svg')) and read(d/'links.json')['elements'][2]['observed']=='Hue','label')
    del edges[-1]['feedback']
    save(d/'cycle.json',dict(nodes=nodes,edges=edges))
    call('layers','cycle.json','invalid',expected=1,error='CycleError')
    svg="""<svg xmlns="http://www.w3.org/2000/svg" width="300" height="100" viewBox="0 0 300 100">
    <style>#signal{stroke:black;fill:none;marker-end:url(#tip)}</style>
    <defs><marker id="tip" refX="4" refY="2" markerWidth="4" markerHeight="4" orient="auto-start-reverse"><path d="M0 0L4 2L0 4Z"/></marker></defs>
    <g transform="translate(8 10) scale(2)"><rect id="a" x="4" y="10" width="20" height="20"/><rect id="b" x="90" y="10" width="20" height="20"/><path id="signal" d="M24 20Q55 0 90 20"/></g></svg>"""
    save(d/'expected.json',[dict(id='signal',source=s,marker='tip',tolerance=.25,to=dict(id='b',anchor=[0,.5]),**{'from':dict(id='a',anchor=[1,.5])})])
    for i,k in enumerate(['end','start']):
        (d/'curve.svg').write_text(svg.replace('marker-end','marker-'+k),'utf8')
        call('ports','curve.svg','expected.json',k+'.json',expected=i)
        row=read(d/(k+'.json'))[0]
        check(row['marker']=='tip' and row['distances']==[132*i,132*i],'curve '+k)
    print('demo OK')
    shutil.rmtree(d)
import shutil
