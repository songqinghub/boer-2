import unittest,sys,copy,os
from pathlib import Path
K=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(K/'scripts'))
import chart_tool as t
import prepare
class Extensions(unittest.TestCase):
    def setUp(self):
        old=os.getcwd()
        self.addCleanup(os.chdir,old)
        os.chdir(K/'examples')
        self.d=prepare.freeze(t.read('selection.json'))
        self.j,self.s=prepare.encode(self.d,t.read('encoding.json'))
    def test_gaps(self):
        gaps,blocked=t.continuity(self.j)
        self.assertEqual([g['kind'] for g in gaps],['absent_row','missing_cell','absent_row'])
        self.assertEqual(blocked,{('A','r2'),('A','r3'),('B','r2')})
        nodes=t.xml(t.draw(self.d,self.j,self.s))[1]
        self.assertNotIn('plot_m1_A_r2-segment',nodes)
        self.assertIn('plot_m1_B_r3-segment',nodes)
        self.assertEqual(t.visible(nodes['legend_A-text']),self.j['series'][0]['label'])
    def test_identity(self):
        for k in ('legend_entries','series'):self.j[k][0]['label']='Channel B'
        with self.assertRaisesRegex(ValueError,'subject'):t.validate(self.j,True,True)
    def test_unsupported_time(self):
        self.j['series'][1]['sampling']['row_ids'].pop()
        with self.assertRaisesRegex(ValueError,'outside plan'):t.validate(self.j,True,True)
    def test_moved_segment(self):
        b=t.draw(self.d,self.j,self.s)
        root,ids=t.xml(b)
        ids['plot_m1_B_r3-segment'].set('x2','360')
        r=t.recover(self.d,self.j,self.s,t.E.tostring(root))
        self.assertEqual(r['status'],'failed')
        self.assertTrue(any('segment' in p['reason'] for p in r['issues']))
    def test_different_origin(self):
        self.j['series'][0]['identity']['line']=3
        self.assertEqual(t.audit(self.j)['status'],'failed')
