"""Fast typographic budget. No deletion, summarization or template-driven resizing."""
import re,math,argparse
from shared import content,read

def lines(s,f,w):
    return max(1,math.ceil(sum(1 if '\u2e80'<=c<='\u9fff' or '\uf900'<=c<='\ufaff' or '\uff00'<=c<='\uffef' else .55 for c in s)*f/(72*w)))

def budget(page,w=11.5,h=5.0,ladder=None,floor=None):
    seq=ladder or [18,16,14,12,11,10];limit=floor or 10
    items=[content(t) for t in page.get('bullets',[])]
    items.extend(content(t) for col in page.get('columns',[]) for t in col)
    last=None
    for i,f in enumerate(seq):
        if f<limit:break
        L=sum(lines(s,f,w) for s in items)+sum(lines(' '.join(map(str,row)),f,w) for row in page.get('table',{}).get('rows',[]))
        height=1.32*f*L+6*max(0,len(items)-1)
        fit=height<=72*h
        last=dict(font_pt=f,fits=fit,lines_total=L,height_needed_pt=round(height,1),height_avail_pt=round(72*h,1),
                  action=('shrunk' if i else 'ok') if fit else 'trim')
        if fit:return last
    return last or dict(font_pt=limit,fits=False,lines_total=sum(lines(s,limit,w) for s in items),
                        height_needed_pt=None,height_avail_pt=h*72,action='trim')

def notes(value,body):
    t=(value or '').strip()
    if not t:return dict(ok=False,issue='notes_missing')
    if len(t)<40:return dict(ok=False,issue='notes_too_short',len=len(t))
    if len(t)>800:return dict(ok=False,issue='notes_too_long',len=len(t))
    a,b=[''.join(s.split()) for s in (t,body)]
    if b and a.startswith(b):return dict(ok=False,issue='notes_duplicate_body')
    score=len(set(a)&set(b))/max(1,len(set(a)|set(b)))
    if b and score>.85:return dict(ok=False,issue='notes_near_duplicate',jaccard=round(score,2))
    return dict(ok=True,len=len(t))

def preflight(deck,log):
    for i,p in enumerate(deck['slides'],1):
        kind=p.get('layout','bullets')
        if kind in ('title','closing','section'):b=dict(font_pt=p.get('title_size',28),action='ok')
        elif kind=='figure':b=dict(font_pt=p.get('body_size',18),action='ok')
        else:b=budget(p,{'two-col':5.7,'bullets+figure':7.4}.get(kind,11.5),5.1)
        p.setdefault('body_size',b['font_pt'])
        if b['action']=='shrunk':p['body_size']=b['font_pt']
        if b['action']=='trim' and p.get('bullets'):
            p['body_size']=max(10,b['font_pt'])
            log['warnings'].append(dict(slide=i,issue='content_exceeds_page'))
        if lines(p.get('title',''),p.get('title_size',28),12)>2:
            p['title_size']=24
            log['warnings'].append(dict(slide=i,issue='title_too_long'))
        log['slides'].append(dict(no=i,layout=kind,body_font_pt=p['body_size'],title_font_pt=p.get('title_size'),
              notes=notes(p.get('notes'),' '.join(map(content,p.get('bullets',[])))),budget={k:b[k] for k in ('font_pt','action')}))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('deck')
    for i,row in enumerate(read(p.parse_args().deck)['slides'],1):print(i,budget(row))
