from pathlib import Path
import csv, json, tempfile, unittest

from afnight import afcompat as ac

EX=Path(__file__).resolve().parents[1]/"examples/afcompat"


class Compatibility(unittest.TestCase):
    def test_body_matters(self):
        data=ac.bitmap("Z5_2",22,207)
        self.assertEqual(data,ac.bitmap("Z50_2",22,207))
        self.assertEqual(ac.parse("Z5_2",data)["AFPointsUsed"],"A23")
        self.assertEqual(ac.parse("Z50_2",data)["AFPointsUsed"],"B2")

    def test_edges_and_byte_order(self):
        for model,n,first,nextrow,last in [("Z5_2",299,23,"B1","M23"),("Z50_2",231,21,"B1","K21")]:
            self.assertEqual(ac.bitmap(model,7)[10:12],b"\x80\0")
            self.assertEqual(ac.bitmap(model,8)[10:12],b"\0\1")
            for i,want in [(0,"A1"),(first,nextrow),(n-1,last)]:
                self.assertEqual(ac.parse(model,ac.bitmap(model,i))["AFPointsUsed"],want)
            for bad in [-1,n]:
                with self.assertRaises(ValueError):ac.bitmap(model,bad)

    def test_reject_other_combinations(self):
        base=ac.bitmap("Z5_2",140)
        with self.assertRaises(ValueError):ac.parse("Z 8",base)
        with self.assertRaises(ValueError):ac.parse("Z5_2",base[:-1])
        for off,value in [(0,0),(5,193),(7,1),(7,2),(47,128),(62,1),(74,99)]:
            data=bytearray(base)
            data[off]=value
            with self.assertRaises(ValueError):ac.parse("Z5_2",data)
        data=bytearray(ac.rectangle("Z5_2",1,197))
        for idx in [10,11]:
            data[idx]=1
            with self.assertRaises(ValueError):ac.parse("Z5_2",data)

    def test_geometry_can_coexist_with_both_results(self):
        for name in ac.SHAPE:
            for mode in (193,197,207):
                rect=[ac.parse(name,ac.rectangle(name,r,mode)) for r in (0,1)]
                self.assertEqual([v.pop("FocusResult") for v in rect],[0,1])
                self.assertEqual(rect[0],rect[1])
                self.assertNotEqual(rect[0]["AFAreaXPosition"],rect[0]["AFAreaYPosition"])

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            for case in [("Z5_2",ac.bitmap("Z5_2",298)),("Z50_2",ac.rectangle("Z50_2",0,207))]:
                p=Path(tmp)/(case[0]+".jpg")
                ac.jpeg(p,*case)
                self.assertEqual(ac.original_block(p),case[1])
                p.write_bytes(p.read_bytes()[:100])
                with self.assertRaises(ValueError):ac.original_block(p)

    def test_synthetic_record(self):
        with (EX/"synthetic.csv").open(encoding="utf8",newline="") as f:
            observed=list(csv.DictReader(f))
        self.assertEqual(len(observed),545)
        self.assertEqual(len({r["name"] for r in observed}),545)
        for row,(name,model,block) in zip(observed,ac.toy_cases(),strict=True):
            self.assertEqual((row["name"],row["model"]),(name,model))
            if model=="D750":
                self.assertEqual(row["exiv2_named"],"13")
                continue
            self.assertEqual((row["exiv2_named"],row["exiv2_exact_block"]),("0","1"))
            for k,v in ac.parse(model,block).items():
                self.assertEqual(row[k],str(v) if v is not None else "")

    def test_data_and_counts(self):
        with (EX/"real.csv").open(encoding="utf8",newline="") as f:rows=list(csv.DictReader(f))
        with (EX/"sources.csv").open(encoding="utf8",newline="") as f:info=list(csv.DictReader(f))
        self.assertEqual([r["name"] for r in info],[r["name"] for r in rows])
        summary=json.loads((EX/"summary.json").read_text("utf8"))
        got=ac.Counter(r["model"]+"/"+r["branch"] for r in rows)
        self.assertEqual(got,summary["real"])
        self.assertEqual(got["Z5_2/bitmap"],13)
        self.assertEqual(got["Z5_2/direct"],4)
        self.assertEqual(got["D750/control"],1)
        self.assertEqual(got["Z50_2/direct"],9)
        for row in rows:
            if row["branch"]=="control":continue
            self.assertEqual(row["layout"],"0402")
            self.assertEqual((row["exiv2_named"],row["exiv2_exact_block"]),("0","1"))
            self.assertEqual(row["FocusResult"],"1")
