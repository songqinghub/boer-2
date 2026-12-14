import unittest,sys,tempfile,json,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import deliver,chart_tool as c

class Canvas(unittest.TestCase):
    def test_combination(self):
        if not c.discover_renderer()["name"]:
            self.skipTest("SVG export unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            job=Path(__file__).resolve().parents[1]/"examples"/"panels.json"
            deliver.run(job,out)
            deliver.run(job,out,True)
            svg=out/"figure.svg"
            data=svg.read_bytes()
            for key in ("days__legend-S0","hours__legend-S0","Time (d)","Time (h)"):
                self.assertIn(key.encode(),data)
            for change in (
                lambda s:s.replace(b"hours__axis-x",b"days__axis-x"),
                lambda s:s.replace(b"Time (h)",b"Time"),
                lambda s:s.replace(b"translate(784 0)",b"translate(900 0)"),
                lambda s:s.replace(b"days__legend-S0",b"temp").replace(b"hours__legend-S0",b"days__legend-S0").replace(b"temp",b"hours__legend-S0"),
                lambda s:s.replace(b"#006D55",b"#2166AC")):
                bad=change(data)
                self.assertNotEqual(bad,data)
                svg.write_bytes(bad)
                with self.assertRaises((ValueError,KeyError)):deliver.run(job,out,True)
            svg.write_bytes(data)
            deliver.run(job,out,True)
