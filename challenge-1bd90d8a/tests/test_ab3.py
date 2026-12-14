import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import sampling as s

class Slots(unittest.TestCase):
    def test_schedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve()/"p.csv"
            p.write_text("G,T\nA,0\nA,24\nA,48\nB,0\nB,48\n")
            plan=dict(source=str(p),group="G",x="T",x_unit="h",connect=True)
            spec=dict(sampling_plan=plan,x_unit="d",kind="line",source="x",y="Y")
            def row(g,t):
                return dict(row_id=g+str(t),source_row=str(t),cells=dict(group=dict(raw=g),
                    x=dict(raw=str(t)),y=dict(value=0 if t==1 else 1,raw="0.00" if t==1 else "1")))
            rows=[row(g,t) for g in "AB" for t in (0,2)]
            def run():return s.resolve(spec,rows,[])[1]
            self.assertEqual([e["allowed"] for e in run()["edges"]],[False,True])
            self.assertEqual([o["observation_status"] for o in run()["observations"]][1::3],["MISSING","NOT_SCHEDULED"])
            rows.append(row("A",1))
            self.assertTrue(all(e["allowed"] for e in run()["edges"]))
            self.assertEqual(run()["observations"][1]["raw_value"],"0.00")
            rows.append(row("A",1))
            with self.assertRaises(ValueError):run()
            rows.pop()
            plan["x_unit"]="month"
            with self.assertRaises(ValueError):run()
            plan["x_unit"]="h"
            with p.open("a") as f:f.write("A,24\n")
            with self.assertRaises(ValueError):run()
            del spec["sampling_plan"]
            self.assertTrue(run()["uncertainty"])
            self.assertEqual(len(run()["observations"]),5)

    def test_lines(self):
        import series_chart as a,chart_tool as c
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve()
            (p/'plan.csv').write_text("G,T\nA,0\nA,1\nA,2\nB,0\nB,2\n")
            spec=dict(case_id="demo",source=str(p/"d.csv"),x="T",y="Y",group="G",kind="line",unit="V",x_unit="d",
                      sampling_plan=dict(source=str(p/"plan.csv"),x="T",group="G",x_unit="d",connect=True))
            for extra,num in [("",1),("A,1,0.00\n",3),("A,1,?\n",1),("A,1,\n",1)]:
                (p/"d.csv").write_text("G,T,Y\nA,2,4\nB,0,1\nA,0,3\nB,2,3\n"+extra)
                docs=a.make(spec)
                args=[docs[k] for k in ("chart_data","mapping","style")]
                svg=c.render_svg(*args)
                self.assertEqual(svg.count(b'-segment"'),num)
                self.assertEqual(c.recover_svg(*args,svg)["issues"],[])
                import xml.etree.ElementTree as ET
                root=ET.fromstring(svg)
                line=next(x for x in root.iter() if x.get("id")=="mark-MR2-segment")
                line.set("x2","123")
                self.assertEqual(c.recover_svg(*args,ET.tostring(root))["status"],"fail")
                bad=svg
                bad=bad.replace(b'id="mark-MR2-segment"',b'id="wrong-segment"')
                self.assertEqual(c.recover_svg(*args,bad)["status"],"fail")
            del spec["sampling_plan"]
            (p/"d.csv").write_text("G,T,Y\nA,0,4\nA,2,5\n")
            self.assertTrue(a.make(spec)["mapping"]["sampling_review"])

class Audit(unittest.TestCase):
    def test_edit(self):
        import audit as u
        raw=b'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="160"><g id="g"><text id="a" x="40" y="40" fill="#223344" font-size="14">old</text></g><text x="40" y="90">protected</text></svg>'
        for k,x,y in [("text","old","new"),("fill","#223344","#114477"),("font-size","14","16")]:
            req=dict(source_sha256=u.c.sha256_bytes(raw),edits=[dict(id="a",field=k,before=x,after=y,reason="request",source="brief")])
            result,_=u.edit.patch(raw,req)
            self.assertEqual(len(u.diff(raw,result)),1)
            self.assertEqual(u.report(raw,result.replace(b"protected",b"hack"),result,[],"test")["status"],"fail")
        ref=raw.replace(b'</svg>',b'<use href="#g" id="copy"/></svg>')
        req["source_sha256"]=u.c.sha256_bytes(ref)
        with self.assertRaises(ValueError):u.edit.patch(ref,req)
        self.assertIn("copy",u.diff(ref,ref.replace(b"old",b"new"))[0]["affected_objects"])
        self.assertEqual(u.diff(raw,ref)[0]["operation"],"add")
        self.assertEqual(u.diff(ref,raw)[0]["operation"],"delete")
        self.assertEqual(u.diff(ref,ref.replace(b"#g",b"#a"))[0]["change_type"],"STRUCTURE")

    def test_revisions(self):
        import audit as u
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve()
            source=p/'table.csv'
            source.write_text("G,T,V,SE\nA,1,3.00,1\nA,2,5,0.5\n")
            old=dict(case_id="edit",kind="line",group="G",x="T",y="V",unit="V",
                     source=str(source),error=dict(field="SE",kind="SEM"))
            with self.assertRaises(ValueError):u.charts.make(dict(old,domains={"y":[2.5,6]}))
            if not u.c.discover_renderer()["name"]:
                self.skipTest("real export backend required")
            def build(obj,name):
                u.c.atomic_json(p/(name+".json"),obj)
                u.charts.run(p/(name+".json"),p/name)
            build(old,"first")
            scope=dict(before_hash=u.c.sha256_file(p/"first/figure.svg"),source="brief",reason="rescale")
            new=dict(domains={"y":[0,8]},colors={"A":"#336699"},font_size=14)
            build(dict(old,**new),"second")
            with self.assertRaises(ValueError):u.revision(p/"first",dict(old,**new),p/"second",scope)
            log=u.revision(p/"first",dict(old,**new),p/"second",dict(scope,fields=new))
            self.assertIn("SCALE",[r["change_type"] for r in log["changes"]])
            table=p/"updated.csv"
            table.write_text(source.read_text().replace("3.00","3.50"))
            config=dict(old,source=str(table))
            build(config,"third")
            log=u.revision(p/"first",config,p/"third",dict(scope,fields=dict(source=str(table)),cells={"R1.y":"3.50"}))
            self.assertEqual(log["status"],"pass")
            for name in ["figure.png","figure.pdf"]:
                target=p/"third"/name
                original=target.read_bytes()
                target.write_bytes((p/"first"/name).read_bytes())
                with self.assertRaises(ValueError):u.charts.check(config,p/"third")
                target.write_bytes(original)
            svg=p/"third/figure.svg"
            svg.write_bytes(svg.read_bytes().replace(b'legend-S0',b'lost'))
            with self.assertRaises(ValueError):u.charts.check(config,p/"third")
