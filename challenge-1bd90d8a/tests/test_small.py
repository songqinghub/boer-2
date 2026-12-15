import unittest,sys
from pathlib import Path
K=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(K/'scripts'))
import chart_tool as t

class Demo(unittest.TestCase):
    def setUp(self):
        self.d,self.j,self.s=(t.read(K/'examples'/('demo-'+k+'.json')) for k in ('data','map','style'))
    def test_synthetic(self):
        self.assertEqual(t.audit(self.j)['tables'][0]['status'],'synthetic_skip')
        with self.assertRaises(ValueError):t.validate(self.j,True,True)
    def test_chart(self):
        svg=t.draw(self.d,self.j,self.s)
        self.assertEqual(svg,t.draw(self.d,self.j,self.s))
        self.assertEqual(t.recover(self.d,self.j,self.s,svg)['recovered_numeric'],4)
        ids=t.xml(svg)[1]
        self.assertEqual(ids['galphaR1'].get('data-raw'),'1.20')
        self.assertEqual(ids['galphaR1-stem'].get('y1'),ids['galphaR1-stem'].get('y2'))
    def test_order(self):
        self.j['mark_to_cells']['alphaR1'].reverse()
        with self.assertRaises(ValueError):t.validate(self.j,True)
    def test_json(self):
        for x in ['1e999','NaN','{"a":1,"a":2}']:
            with self.assertRaises(ValueError):t.parse(x)
    def test_log(self):
        sc=dict(type='log',domain=[1,100],range=[300,0])
        self.assertAlmostEqual(t.pos(sc,10),150)
        self.assertAlmostEqual(t.inv(sc,150),10)
