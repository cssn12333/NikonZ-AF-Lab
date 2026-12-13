"""All tests are offline, image-free and require only NumPy and the standard library."""
import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from afnight import spectral as s


class TestSpectral(unittest.TestCase):
    def test_archive_and_unchanged_core(self):
        self.assertGreaterEqual(s.verify_bundle(), 40)
        lock=s.read(s.FROZEN/"replication-codefreeze.json")
        s.verify(Path(s.__file__),lock["public_adaptation"])
        s.verify(s.FROZEN/"z5-replay.json",lock["z5_replay"])
        for name,n in (("z5-replay.json",18),("controls-run.json",16)):
            run=s.read(s.FROZEN/name)
            self.assertEqual(len(run["files"]),n)
            for path,digest in run["files"].items():
                s.verify(s.DATA/path,digest)
        for p in s.DATA.rglob("*"):
            self.assertNotIn(p.suffix.lower(),{".nef",".jpg",".png",".npy",".npz"})

    def test_input_binding_and_ambiguity(self):
        cases={898:{"archive_nef_sha256":hashlib.sha256(b"fixture").hexdigest()}}
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            f=d/"898.nef"
            with self.assertRaises(ValueError):
                s.inputs(cases,[d])
            f.write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                s.inputs(cases,[d])
            f.write_bytes(b"fixture")
            self.assertEqual(s.inputs(cases,[d]),{898:f.resolve()})
            (d/"dup").mkdir()
            (d/"dup/898.NEF").write_bytes(f.read_bytes())
            with self.assertRaises(ValueError):
                s.inputs(cases,[d,d/"dup"])

    def test_analytic_phase_from_visible_origin_and_strip_floor(self):
        # Horizontal differences are constructed so log1p(|D|) is a known wave.
        n=96
        y,x=np.ogrid[:8*n+16,:3*n+16]
        wave=np.expm1(3+.2*np.cos(2*np.pi*y/6-np.pi/2))
        plane=2400+wave*(x%2)
        def run():
            return s.stats({"01":plane},{"01":1008},16383,n,{"row":0,"column":0},True)[1]
        index=run()
        row=index["row","01","log",16]
        self.assertEqual(row["K"],8)
        self.assertAlmostEqual(row["period_px"],12)
        self.assertAlmostEqual(row["phase_visible_deg"],-90,delta=.1)
        self.assertAlmostEqual(row["amplitude"],.2,delta=.001)
        self.assertAlmostEqual(row["R"],1)
        self.assertNotIn("T",index["row","01","first",16])
        plane[8:8+n,8:8+n]=0
        reduced=run()["row","01","log",16]
        self.assertEqual(reduced["K"],7)
        self.assertNotIn("T",reduced)

    def test_angular_distance_boundaries_and_no_rescue(self):
        row={"phase_visible_deg":-175,"p_max":.01,"K":8}
        self.assertEqual(s.decision(row,"G",170),(15,"match"))
        self.assertEqual(s.decision(row,"G",169),(16,"phase_mismatch"))
        self.assertEqual(s.decision(row,"R",170)[1],"unassessable")
        self.assertEqual(s.decision({**row,"K":7},"G",170)[1],"unassessable")
        self.assertEqual(s.decision({**row,"p_max":.01001},"G",170)[1],"below_evidence_threshold")
        with self.assertRaises(ValueError):
            s.transfer_summary([])

    def test_reference_decisions_agree_with_frozen_scan(self):
        bundle=s.read(s.DATA/"replication/summary.json")
        self.assertEqual(bundle["matches"],2)
        self.assertFalse(bundle["all_match"])
        self.assertEqual([r["id"] for r in bundle["cases"] if r["outcome"]=="match"],[3582,6885])
        for case in bundle["cases"]:
            with (s.DATA/f"replication/{case['id']}_96.csv").open(encoding="utf8",newline="") as f:
                log=[r for r in csv.DictReader(f) if r["method"]=="log"]
            self.assertEqual(len(log),368)
            selected=[r for r in log if (r["axis"],r["parity"],r["m"])==("row","01","16")]
            self.assertEqual(len(selected),1)
            for field in ("K","R","T","phase_visible_deg","p_max"):
                self.assertEqual(float(selected[0][field]),case["target"][field])
            self.assertEqual(selected[0]["phase_crop_deg"],"")

    def test_synthetic_threshold_and_shared_cells(self):
        negative,positive=s.read(s.DATA/"first/controls.json")
        self.assertGreater(negative["best"]["p_max"],.01)
        self.assertEqual(positive["target"],positive["best"])
        self.assertLessEqual(positive["best"]["p_max"],.01)
        sets=[]
        for i in s.CASES:
            d=s.read(s.DATA/f"first/{i}.json")["96"]
            sets.append({(r["axis"],r["parity"],r["m"]) for r in d["passed"]})
        self.assertEqual(set.intersection(*sets),{("row","01",16),("row","01",32),
                                                 ("row","11",16),("row","11",15)})


if __name__=="__main__":
    unittest.main()

