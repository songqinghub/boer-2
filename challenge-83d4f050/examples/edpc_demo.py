"""Synthetic demo. In a fresh directory run python -B <skill>/examples/edpc_demo.py."""
from pathlib import Path
import sys,json,subprocess
scripts=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(scripts))
from bio_canvas import Canvas
ip=Path('input')
ip.mkdir()
w=Path('work')
w.mkdir()
case={'case_id':'synthetic','output_contract':['case_id','status','editable_source','export_artifact','edit_record','uncertainty','sources','exceptions']}
(ip/'case.json').write_text(json.dumps(case))
(ip/'task.md').write_text('Draw the measured A to B activation in the wet condition.')
(ip/'paper.txt').write_text('Synthetic wet condition. A directly activates B.')
scope={'condition':'wet'}
q=dict(type='relation',src='A',dst='B',predicate='activation',scope=scope,origin='task.md#L1',status='confirmed',priority='required')
ev=dict(id='v',src='A',dst='B',predicate='activation',scope=scope,status='verified',level='supported_direct',source=dict(file='paper.txt',line=1))
r=dict(id='e',src='A',dst='B',predicate='activation',directness='direct',scope=scope,evidence_ids=['v'])
p=dict(case_id=case['case_id'],requirements=[q],entities=[dict(id='A'),dict(id='B')],relations=[r],evidence=[ev])
(w/'edpc.json').write_text(json.dumps(p))
c=Canvas(900,420,case_id=case['case_id'],default_source_ref='paper.txt#L1')
c.add_node('A','A',170,120)
c.add_node('B','B',730,120)
c.add_edge('A','B','activation',eid='e',**scope)
c.add_auto_legend()
c.save('work/fig.svg','work/manifest.json')
subprocess.run([sys.executable,'-B',str(scripts/'audit_export.py'),'--case-json','input/case.json','--svg','work/fig.svg','--manifest','work/manifest.json','--out-dir','output','--mode','checkpoint'],check=True)
