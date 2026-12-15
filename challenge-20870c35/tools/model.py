"""Read an authored plan without reordering, choosing evidence or changing it."""
import re
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from support import number,space,text

CORE='problem gap method result limitation conclusion'.split()
COMMON=set('abstract|introduction|background|method|methods|materials and methods|results|experiments|discussion|conclusion|conclusions|summary|overview'.split('|'))
EXTRA={'outline','related work','analysis','experiment','literature review'}
GROUPS='action_titles audience_goal_fit evidence_coverage non_paper_section_order inclusion_exclusion qa_backup_answerability'.split()
CHECKS='固定页数时间 主张式标题 听众目标 证据覆盖 图片定位 关键数 双向覆盖 非章节叙事 取舍 问答备份'.split()
VIS='evidence_id source_id locator use pointer path'.split()
def loc(x):
    return text(x.get('source_id')),space(x.get('locator'))
def title(s):
    return s.get('action_title',s.get('claim') if s.get('claim') is not None else s.get('title'))
def admin(s):return s.get('kind')=='administrative'
def body(s,records):
    b=s.get('bullets',s.get('bullet_points',[]))
    if isinstance(b,str):return [b]
    if b:return b
    return [s.get('subtitle',s['audience_reason'])] if admin(s) else [e['proposition'] for e in records]
def arr(a):return a if isinstance(a,list) else []
def ids(a):return isinstance(a,list) and all(text(i) for i in a) and len(set(a))==len(a)

class Review:
    def __init__(self,plan,book,qa,final=False):
        self.plan,self.qa,self.final=plan,qa,final
        self.problems=[];self.warnings=[];self.groups={k:[] for k in GROUPS}
        self.entries={};self.numbers={};self.index={};self.used=set()
        self.check_data(book)
        self.check_pages()
        if qa is not None:self.check_qa()
        self.decisions()

    def bad(self,msg,g=None):
        self.problems.append(msg)
        if g is not None:self.groups[GROUPS[g]].append(msg)

    def require(self,x,names,label,n=1,g=None):
        for k in names.split():
            if len(text(x.get(k)))<n:self.bad(f'{label}.{k} requires {n} characters',g)

    def check_data(self,book):
        if not isinstance(book.get('evidence'),list):self.bad('ledger.evidence array required')
        for i,row in enumerate(arr(book.get('evidence'))):
            if not isinstance(row,dict):self.bad(f'evidence {i} must be object');continue
            key=row.get('evidence_id')
            self.require(row,'evidence_id source_id locator excerpt proposition kind uncertainty',str(key or i))
            if not text(key):continue
            if key in self.entries:self.bad(f'duplicate evidence {key}')
            self.entries[key]=row
            nums=row.get('key_numbers',[])
            if not isinstance(nums,list):self.bad(f'{key}.key_numbers array required')
            for j,item in enumerate(arr(nums)):
                if not isinstance(item,dict):self.bad(f'{key} number {j} object required');continue
                entry=dict(item,evidence_id=key,source_id=row.get('source_id'))
                entry.setdefault('locator',row.get('locator'))
                k=entry.get('number_id')
                self.require(entry,'number_id display conditions locator',f'{key} number {j}')
                if not text(k):continue
                if k in self.numbers:self.bad(f'duplicate number_id {k}')
                if not isinstance(entry.get('unit'),str):self.bad(f'{k}.unit string required')
                try:number(entry.get('value'))
                except Exception:self.bad(f'{k}.value must be finite')
                self.numbers[k]=entry
    def resolve(self,a,force=False):
        if not isinstance(a,dict) or not all(loc(a)):return []
        matches=[k for k,r in self.entries.items() if loc(r)==loc(a)]
        k=a.get('evidence_id')
        if k is None:return matches
        if k in matches:return [k]
        return [] if force else matches

    def check_pages(self):
        p=self.plan;c=p.get('constraints')
        if not isinstance(c,dict):self.bad('constraints object required');c={}
        self.require(c,'audience goal','constraints',1 if self.final else 3)
        count=c.get('slide_count');pages=arr(p.get('slides'))
        if type(count)!=int or count<=0 or len(pages)!=count:self.bad('slide_count must be positive int matching slides')
        roles=defaultdict(list);dur=defaultdict(Decimal);missing=[];chain=[];explained=set()
        total=Fraction(0);generic=0;has_admin=False
        for i,s in enumerate(pages,1):
            label=f'slide {i}'
            if not isinstance(s,dict):self.bad(label+' object required');continue
            if type(s.get('slide'))!=int or s['slide']!=i:self.bad(label+' order')
            try:
                sec=number(s.get('planned_seconds'))
                if sec<=0:raise ValueError()
                total+=Fraction(sec)
            except Exception:self.bad(label+' invalid seconds');sec=Decimal(0)
            pure=admin(s);role=s.get('story_role')
            self.require(s,'transition',label,1 if self.final else 8)
            self.require(s,'audience_reason',label,1 if pure and self.final else 8,1 if not pure else None)
            chain.append(dict(slide=i,story_role=role,claim=s.get('claim')))
            refs=s.get('evidence_ids')
            if not ids(refs):self.bad(label+' invalid evidence_ids');refs=[]
            for k in refs:
                if k not in self.entries:self.bad(f'{label} unknown evidence {k}')
            self.used.update(refs)
            raw=text(title(s));head=space(raw)
            if pure:
                has_admin=True
                if not text(s.get('title')) or not head or 'claim' not in s or s.get('claim') is not None or refs or s.get('evidence_strength')!='not_applicable':
                    self.bad(label+' administrative requires title, null claim, no evidence, not_applicable')
            else:
                if not refs:self.bad(label+' missing evidence',2)
                if not text(s.get('claim')) or s.get('evidence_strength') not in ('direct','supported','inferred','speculative'):self.bad(label+' missing claim or invalid strength')
                tag=head.lower().strip(' :.-') in (COMMON if self.final else COMMON|EXTRA)
                short=len(raw if self.final else head)<8
                if tag or short:self.bad(label+' needs a specific action title',0)
                generic+=int(tag or (short and not self.final))
                if role is None:missing.append(i)
                elif role not in CORE+['context','interpretation','other']:self.bad(label+' invalid story_role')
                else:roles[role].append(i);dur[role]+=sec
            content=s.get('bullets',s.get('bullet_points',[]))
            if not isinstance(content,str) and not (isinstance(content,list) and all(isinstance(x,str) for x in content)):
                self.bad(label+' bullets invalid');continue
            src=[self.entries[k] for k in refs if k in self.entries]
            lines=body(dict({'audience_reason':''},**s),src) if all('proposition' in x for x in src) else []
            vis=s.get('visual') or {}
            if not isinstance(vis,dict):self.bad(label+' invalid visual');vis={}
            if any(vis.get(k) is not None for k in VIS[:3]) or (vis.get('path') and not pure):
                if not set(self.resolve(vis,True)).intersection(refs):self.bad(label+' visual must bind to this page')
            wanted=sorted(k for k,x in self.numbers.items() if x['evidence_id'] in refs)
            keys=s.get('number_ids',wanted)
            if not ids(keys) or set(keys)!=set(wanted):self.bad(f'{label} number_ids expected {wanted}');keys=wanted
            visible='\n'.join([head]+list(map(str,lines)))
            for k in keys:
                if text(self.numbers[k].get('display')) and self.numbers[k]['display'] not in visible:self.bad(f'{label} display missing {k}')
            self.index[i]=(src,lines,[self.numbers[k] for k in keys],{k:vis[k] for k in VIS if k in vis} or None)
        try:
            expected=number(c.get('total_seconds'))
            if expected<=0 or total!=expected:raise ValueError()
        except Exception:self.bad(f'total_seconds {c.get("total_seconds")} != valid sum {total}')
        if generic>=3:self.bad('three or more non-argument titles',3)
        if not has_admin and not self.final:self.warnings.append('No administrative opening; check orientation')
        if missing:self.warnings.append(f'Unlabelled substantive slides {missing}')
        if not isinstance(p.get('story_gaps',[]),list):self.bad('story_gaps array')
        for gap in arr(p.get('story_gaps')):
            if not isinstance(gap,dict) or gap.get('role') not in CORE or not text(gap.get('reason')):self.bad('invalid story gap')
            elif gap['role'] in roles:self.bad('role already used '+gap['role'])
            else:explained.add(gap['role'])
        gaps=[k for k in CORE if k not in roles and k not in explained]
        if gaps:self.warnings.append('Unexplained roles '+', '.join(gaps))
        self.narrative=dict(chain=chain,role_slides=dict(roles),role_seconds={k:str(v) for k,v in dur.items()},
            unlabelled_substantive_slides=missing,unexplained_missing_core_roles=gaps,scope='Role labels and time only')

    def check_qa(self):
        backups={}
        for group in ('backup_slides','questions'):
            rows=arr(self.qa.get(group));isq=group=='questions';seen=set()
            if not rows:self.bad(group+' cannot be empty')
            for i,x in enumerate(rows):
                tag=f'{group}[{i}]'
                if not isinstance(x,dict):self.bad(tag+' object required');continue
                self.require(x,'id uncertainty '+('question challenge_type' if isq else 'claim speaker_notes'),tag)
                k=text(x.get('id'))
                if k in seen:self.bad(tag+' duplicate '+k)
                seen.add(k)
                refs=arr(x.get('sources'));linked=set()
                if not refs:self.bad(tag+' sources required')
                for ref in refs:
                    if not self.resolve(ref,isq or self.final):self.bad(tag+' invalid source '+str(ref))
                    if isinstance(ref,dict):linked.add(loc(ref))
                    self.used.update(self.resolve(ref))
                if not isq:backups[k]=linked;continue
                points=arr(x.get('answer_points'));mode=x.get('answerability')
                if not points or not all(text(y) for y in points):self.bad(tag+' answer_points invalid')
                if mode not in ('answerable','partially_answerable','not_answerable'):self.bad(tag+' invalid answerability')
                if mode=='not_answerable' and not re.search('not (reported|supplied|available|answerable)|absent|cannot|unknown|未提供|无法|不确定',' '.join(map(text,points))+text(x.get('uncertainty')),re.I):
                    self.bad(tag+' state missing evidence',5)
                dest=text(x.get('backup_slide'))
                if dest not in backups:self.bad(tag+' unknown backup '+dest)
                elif not backups[dest]&linked:self.bad(tag+' backup lacks common locator',5)

    def decisions(self):
        both={'included':set(),'excluded':set()};seen=set()
        for i,row in enumerate(arr(self.plan.get('decisions'))):
            tag=f'decision {i}'
            if not isinstance(row,dict) or row.get('decision') not in ('included','excluded'):self.bad(tag+' invalid');continue
            self.require(row,'candidate disposition',tag,5)
            self.require(row,'rationale',tag,5,1)
            key=row['decision'];seen.add(key)
            refs=row.get('evidence_ids',[])
            if not ids(refs):self.bad(tag+' evidence_ids invalid');continue
            if set(refs)-self.entries.keys():self.bad(tag+' unknown evidence IDs')
            both[key].update(refs)
        if len(seen)!=2:self.bad('missing decision mode',4)
        if both['included']!=self.used:self.bad('inclusion mismatch '+str(sorted(both['included']^self.used)),4)
        excluded=set(self.entries)-self.used
        if excluded!=both['excluded']:self.bad('exclusion mismatch '+str(sorted(excluded^both['excluded'])),4)

        if not self.problems:
            from stage import rehearsal
            try:
                rows=rehearsal(self.plan)
                self.narrative['rehearsal']=rows
                self.narrative['scope']='Role timing and optional speaking estimates, not measured delivery'
                for r in rows:
                    if r['overrun']:
                        self.warnings.append(f"Slide {r['slide']}: rehearse {r['estimated_seconds']}s estimate including transition and pause")
            except (ValueError,ArithmeticError,TypeError) as exc:
                self.bad('Invalid rehearsal input: '+str(exc))

    def report(self):
        return dict(status='fail' if self.problems else 'pass',errors=sorted(set(self.problems)),warnings=sorted(set(self.warnings)),narrative_audit=self.narrative,checks=CHECKS)

    def coverage(self):
        result={}
        for k,e in self.entries.items():
            r={f:e.get(f) for f in ['source_id','locator','excerpt']}
            r['main_slides']=[i for i,(src,*_) in self.index.items() if e in src]
            r['editorial_dispositions']=[dict(decision=x['decision'],disposition=x['disposition']) for x in self.plan['decisions'] if k in x.get('evidence_ids',[])]
            for group,field in [('questions','qa_questions'),('backup_slides','backup_slides')]:
                r[field]=[]
                for item in (self.qa or {}).get(group,[]):
                    hits=[ref for ref in item['sources'] if (ref.get('evidence_id')==k if ref.get('evidence_id') in self.entries else loc(ref)==loc(e))]
                    r[field].extend([item['id']]*(int(bool(hits)) if self.final else len(hits)))
            result[k]=r
        return result
