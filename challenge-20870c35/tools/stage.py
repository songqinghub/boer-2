"""Presenter cues derived from authored content. No ranking or automatic rewriting."""
import math,re
from decimal import Decimal
from support import number,text,space
from model import title

def clock(t):
    m,s=divmod(t,60)
    left,_,right=format(s,'f').partition('.')
    right=right.rstrip('0')
    return f'{int(m):02}:{int(left):02}'+('.'+right if right else '')

def rehearsal(plan):
    """A rate is optional and must come from the speaker, not the checker."""
    pace=plan.get('rehearsal',{})
    if not isinstance(pace,dict):raise ValueError('rehearsal must be an object')
    rates={}
    for k in ('han_per_min','words_per_min'):
        if k in pace:
            rates[k]=number(pace[k])
            if rates[k]<=0:raise ValueError('positive '+k+' required')
    start=Decimal(0)
    rows=[]
    for page in plan['slides']:
        slot=number(page['planned_seconds'])
        notes=text(page.get('speaker_notes',page.get('notes')))
        spoken=notes+' '+text(page['transition'])
        han=len(re.findall(r'[\u3400-\u9fff]',spoken))
        words=len(re.findall(r"[A-Za-z]+(?:['-][A-Za-z]+)*|\d+(?:[.,]\d+)*%?",spoken))
        units={'han_per_min':han,'words_per_min':words}
        missing=[k for k,v in units.items() if v and k not in rates]
        pause=number(page.get('pause_seconds',0))
        if pause<0:raise ValueError('pause_seconds must be nonnegative')
        estimate=None
        if notes and han+words and not missing:
            estimate=math.ceil(pause+sum(Decimal(v)*60/rates[k] for k,v in units.items() if v))
        row=dict(slide=page['slide'],start=clock(start),end=clock(start+slot),han=han,words_or_numbers=words,
                 pause_seconds=str(pause),estimated_seconds=estimate,missing_rates=missing,
                 overrun=estimate>slot if estimate is not None else None)
        rows.append(row)
        start+=slot
    return rows

def guidance(check):
    slots=rehearsal(check.plan)
    slides=check.plan['slides']
    page_refs={k:[] for k in check.entries}
    index={s['slide']:[] for s in slides}
    for s in slides:
        for k in s['evidence_ids']:page_refs[k].append(s['slide'])
    routes={}
    for q in (check.qa or {}).get('questions',[]):
        targets=[]
        for ref in q['sources']:
            matches=check.resolve(ref,True)
            if len(matches)!=1:
                targets.append(dict(id=None,source=ref,pages=[],state='ambiguous'))
                continue
            k=matches[0]
            if any(t['id']==k for t in targets):continue
            pages=page_refs[k]
            targets.append(dict(id=k,source=ref,pages=pages,state='linked' if pages else 'off_deck'))
            for n in pages:
                if q['id'] not in index[n]:index[n].append(q['id'])
        routes[q['id']]=dict(backup=q['backup_slide'],targets=targets)
    return dict(slots=slots,questions=index,routes=routes)

def cue(g,i):
    row=g['slots'][i-1]
    line=row['start']+' – '+row['end']
    if g['questions'][i]:line+='   ·   Q&A  '+', '.join(g['questions'][i])
    return line

def routes_md(check,g,key):
    zh=bool(re.search(r'[\u3400-\u9fff]',check.plan['constraints']['audience']+''.join(title(s) for s in check.plan['slides'])))
    def label(c,e):return c if zh else e
    blocks=[]
    for x in check.qa[key]:
        if key=='questions':
            dest=g['routes'][x['id']]
            lines=['## '+x['id']+' · '+x['question'],x['answerability']+' · '+x['challenge_type'],
                   '\n'.join('- '+pt for pt in x['answer_points']),x['uncertainty']]
            for t in dest['targets']:
                ref=t['source']
                prefix='- '+(t['id'] or '?')+' · '+ref['source_id']+' '+ref['locator']+' → '
                if t['state']=='ambiguous':
                    link=label('同定位多条证据，须核对 ID','Ambiguous locator, check ID')
                elif not t['pages']:
                    link=label('仅备答，主稿无对应页','Off deck')
                else:
                    link=' / '.join('P'+str(n)+' '+space(title(check.plan['slides'][n-1])) for n in t['pages'])
                lines.append(prefix+link)
            lines.append(label('备答','Backup')+' '+dest['backup'])
        else:
            ids=[qid for qid,r in g['routes'].items() if r['backup']==x['id']]
            lines=['## '+x['id']+' · '+x['claim'],x['speaker_notes'],
                   ' | '.join(r['source_id']+' '+r['locator'] for r in x['sources']),x['uncertainty']]
            if ids:lines.append('Q&A  '+', '.join(ids))
        blocks.append('\n\n'.join(lines))
    return '\n\n'.join(blocks)+'\n'

def script_md(mapped,g):
    sections=[]
    for m,r in zip(mapped,g['slots']):
        line='## '+str(m['slide'])+' · '+m['action_title']
        if r['estimated_seconds'] is not None:
            line+='   ·   ≈'+str(r['estimated_seconds'])+' s'+(' (!)' if r['overrun'] else '')
        sections.append(line+'\n\n'+m['speaker_notes'])
    return '\n\n'.join(sections)+'\n'

def verify_guidance(check,out,mapped,pages,errors):
    g=guidance(check)
    for i,(s,m,(_,actual)) in enumerate(zip(check.plan['slides'],mapped,pages),1):
        spoken=space(s.get('speaker_notes',s.get('notes')))
        for value in (cue(g,i),spoken,'Transition: '+space(s['transition'])):
            if space(value) not in space(actual) or space(value) not in space(m['speaker_notes']):
                errors.append('slide '+str(i)+' rehearsal cue or spoken text differs')
    for f,expected in [('speaker_notes',script_md(mapped,g)),('qa',routes_md(check,g,'questions')),
                       ('backup_slides',routes_md(check,g,'backup_slides'))]:
        p=out/(f+'.md')
        if p.exists():
            actual=space(p.read_text('utf-8-sig'))
            cursor=0
            for line in expected.splitlines():
                if not line.strip():continue
                pos=actual.find(space(line),cursor)
                if pos<0:
                    errors.append(f+'.md missing or reordered presenter content: '+space(line)[:70])
                    break
                cursor=pos+len(space(line))
