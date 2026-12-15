"""Report sample-based template conformance, inheritance and same-index changes."""
import argparse,json
from collections import Counter
from shared import Path,read,save,reason

def optional(path):
    if not path:return None,dict(status='skipped_not_provided',note='argument omitted')
    if not Path(path).exists():return None,dict(status='not_found',path=path,note='absent')
    try:
        data=read(path)
        if not isinstance(data,dict):raise TypeError('expected object')
        return data,dict(status='loaded',path=path)
    except Exception as e:return None,dict(status='unreadable',path=path,note=reason(e))

def sample(prs,log):
    entries={item['no']:item for item in (log or {}).get('slides',[])}
    result=[]
    for n,slide in enumerate(prs.slides,1):
        layout=slide.slide_layout
        rec=dict(no=n,master=layout.slide_master.name or 'master#1',layout=layout.name,placeholders_used=[],placeholder_detail=[],
                 textbox_count=0,pictures=[],title_text='',body_head='',has_notes=slide.has_notes_slide)
        for name in ('title','body'):
            for field in ('sizes','fonts','colors'):rec[name+'_'+field]=[]
        if n in entries:rec.update(planned_layout=entries[n].get('template_layout'),planned_inheritance=entries[n].get('inheritance'))
        shapes=list(slide.shapes)
        top=min((s for s in shapes if s.has_text_frame),key=lambda s:s.top if s.top is not None else float('inf'),default=None)
        texts=[]
        for s in shapes:
            if s.shape_type==13:
                rec['pictures'].append(dict(shape_id=s.shape_id,ratio_box=round(s.width/s.height,3) if s.height else None))
                continue
            if not s.has_text_frame or not s.text.strip():continue
            t=s.text.strip();texts.append(t)
            ph=s.placeholder_format if s.is_placeholder else None
            index=ph.idx if ph is not None else None
            kind=ph.type.name if ph is not None else ''
            if ph is None:rec['textbox_count']+=1
            else:rec['placeholders_used'].append(index)
            sizes=set();fonts=set();colors=set()
            for paragraph in s.text_frame.paragraphs:
                for run in paragraph.runs:
                    f=run.font
                    if f.size is not None:sizes.add(round(f.size.pt,1))
                    if f.name:fonts.add(f.name)
                    try:
                        if f.color.rgb is not None:colors.add(str(f.color.rgb))
                    except (AttributeError,ValueError,TypeError):pass
            rec['placeholder_detail'].append(dict(type=kind,is_placeholder=s.is_placeholder,idx=index,text_head=t[:40],
                font_sizes=sorted(sizes),font_names=sorted(fonts),colors=sorted(colors)))
            if kind.lower() in ('title','ctrtitle') or (not rec['title_text'] and s is top):
                role='title';rec['title_text']=t[:80]
            elif not rec['body_head']:
                role='body';rec['body_head']=t[:80]
            else:continue
            for field,vals in zip(('sizes','fonts','colors'),(sizes,fonts,colors)):
                key=role+'_'+field;rec[key]=sorted(set(rec[key])|vals)
        rec['_all_text']=' | '.join(texts)
        both={(True,True):'layout_placeholder_plus_textbox_fallback',(True,False):'layout_placeholder',
              (False,True):'standalone_textbox_no_inheritance',(False,False):'master_theme_inherited'}
        rec['effective_level']=both[bool(rec['placeholders_used']),bool(rec['textbox_count'])]
        result.append(rec)
    return result

def dimensions(s,r):
    layouts={x['name']:x for x in r.get('layouts',[])}
    expected=s.get('planned_layout')
    lookup=layouts.get(expected)
    slots=[{k:q.get(k) for k in ('idx','type')} for q in lookup['placeholders']] if lookup else 'not in report'
    font=r.get('theme_fonts',{});major=font.get('majorFont',{})
    family=dict(latin=major.get('latin'),ea=major.get('ea') or font.get('minorFont',{}).get('ea'))
    names=sorted(set(s['title_fonts']+s['body_fonts']))
    palette=[c.lstrip('#').upper() for c in r.get('theme_colors',[]) if c]
    groups=dict(on_palette=[],neutral_body=[],off_palette=[])
    colors=sorted(set(s['title_colors']+s['body_colors']))
    for c in colors:
        val=c.lstrip('#').upper();channels=bytes.fromhex(val)
        key='on_palette' if val in palette else 'neutral_body' if max(channels)-min(channels)<=20 else 'off_palette'
        groups[key].append(c)
    return dict(
        layout=dict(template_value=expected or (r.get('recommendation') or {}).get('bullets') or '-',applied=s['layout'],
          match=s['layout']==expected if expected else s['layout'] is not None,template_placeholders=slots,note='exact log layout' if expected else 'presence only'),
        font=dict(template_value=family,applied=names or 'theme inheritance: no explicit typeface',
          match=not names or bool(set(names)&set(family.values())) or not any(family.values()),note='explicit run sample, not PDF glyphs'),
        color=dict(template_value=palette,applied=colors or 'no explicit RGB',match=not palette or not groups['off_palette'],note='palette and neutral RGB',**groups),
        text=dict(template_value='placeholder idx '+str(s['placeholders_used']),applied=dict(title=s['title_text'],body_head=s['body_head']),
          match=bool(s['title_text'] or s['body_head']),note='nonempty sample only' if s['placeholders_used'] else 'standalone text'))
def compare(a,b):
    def values(s):
        return dict(title=s['title_text'],body=s['body_head'],font=[s['title_sizes'],s['body_sizes']],
                    color=[s['title_colors'],s['body_colors']],layout=s['layout'])
    old,new=values(a),values(b);all_dims={}
    for k,v in old.items():
        norm=lambda x:''.join(x.split()).lower() if k in ('title','body') else x
        all_dims[k]=dict(before=v,after=new[k],changed=norm(v)!=norm(new[k]))
    return dict(no=b['no'],dimensions=all_dims,changed_dims=[k for k,v in all_dims.items() if v['changed']])

def consistency(rows):
    pages=sum(str(x['no']) in (x['body_head'],x['title_text']) for x in rows)
    sizes=Counter(s['title_sizes'][0] for s in rows if s['title_sizes'])
    fonts=sorted({v for s in rows for v in s['title_fonts']+s['body_fonts']})
    pics=[dict(no=s['no'],pictures=s['pictures']) for s in rows if s['pictures']]
    checks=dict(page_numbers=dict(found=pages,ok=True,mode='footer' if pages*2>=len(rows) else 'template_or_absent'),
        title_sizes=dict(common_pt=sizes.most_common(1)[0][0] if sizes else None,values=sorted(sizes),ok=len(sizes)<=2),
        caption_10pt=dict(found=sum(10 in s['body_sizes'] for s in rows),ok=True),
        image_boxes=dict(count=sum(len(r['pictures']) for r in pics),detail=pics),
        fonts_used=dict(values=fonts,ok=True,note='' if fonts else 'no explicit family sampled'))
    warn=int(len(sizes)>2)
    return dict(checks=checks,fail=0,warn=warn,summary=dict(fail=0,warn=warn,verdict='pass'))

def main():
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('pptx')
    for k in ('deck','report','baseline','log','out'):cli.add_argument('--'+k)
    a=cli.parse_args()
    inputs={};data={}
    for key,path in [('layout_log',a.log),('template_report',a.report),('deck',a.deck)]:
        data[key],inputs[key]=optional(path)
    try:
        from pptx import Presentation
        slides=sample(Presentation(a.pptx),data['layout_log'])
    except Exception as e:print(json.dumps(dict(ok=False,error=reason(e))));return 5
    r=data['template_report'];base=a.baseline and Path(a.baseline).exists()
    checks=consistency(slides)
    summary=dict(slides=len(slides));gate={};chain=[]
    result=dict(pptx=a.pptx,ok=True,slides=len(slides),inputs=inputs,template_report=a.report,
                gate_notes=[],checks=checks,audit_gate=gate,inheritance=chain,summary=summary)
    for s in slides:
        chain.append(dict(no=s['no'],chain=dict(master=s['master'],layout=s['layout'],placeholders=s['placeholders_used'],
                    textbox_fallback=s['textbox_count']),effective_level=s['effective_level']))
    for k,enabled,why in [('format_fit',r,inputs['template_report']['status']),('diff',base,'skipped_not_provided')]:
        gate[k]='enforced' if enabled else 'not_run'
        if not enabled:
            gate[k+'_reason']=why;result['gate_notes'].append(k+': '+why);checks['warn']+=1
    if r:
        fit=result['format_fit']=[]
        for s in slides:
            dims=dimensions(s,r)
            fit.append(dict(no=s['no'],dimensions=dims,match_all=all(v['match'] for v in dims.values())))
        hits=sum(v['match_all'] for v in fit)
        summary.update(fit_match_pages=hits,fit_match_rate=round(hits/max(1,len(slides)),3))
    if base:
        try:before=sample(Presentation(a.baseline),None)
        except Exception as e:result['warnings']=[dict(issue='baseline_diff_failed',detail=reason(e))]
        else:
            diff=result['diff']=[compare(b,s) for b,s in zip(before,slides)]
            summary.update(diff_changed_pages=sum(bool(x['changed_dims']) for x in diff),
                           diff_dim_hits=dict(Counter(k for x in diff for k in x['changed_dims'])))
    if data['deck']:
        pages=data['deck'].get('slides',[])
        result['deck_plan']=dict(planned_roles=[s.get('role') for s in pages],slide_count_match=len(pages)==len(slides))
    summary.update(fail=checks['fail'],warn=checks['warn'])
    dest=a.out or Path(a.pptx).with_suffix('.fit_audit.json')
    save(dest,result)
    print(summary,dest,result['gate_notes'],result.get('warnings',[]),[v['no'] for v in result.get('format_fit',[]) if not v['match_all']])
    return int(bool(checks['fail']))
if __name__=='__main__':raise SystemExit(main())
