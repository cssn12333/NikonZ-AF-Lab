"""Independent checks for the blue H1 strict-sign correction."""
import math
from statistics import median
import unittest

from afnight import row_ties as rt

try:
    import numpy as np
except ImportError:
    np = None


class SignTests(unittest.TestCase):
    def test_uniform_groups_are_always_ties(self):
        for value in (1, 5, 6, 187, 65533):
            for phase in rt.PHASES:
                self.assertEqual(rt.compare([value]*6, phase), 0)

    def test_nonuniform_geometric_tie(self):
        values = [4, 16, 8, 8, 8, 8]
        self.assertEqual(rt.compare(values, 9), 0)
        self.assertEqual(rt.compare(values, 1), -1)
        self.assertEqual(rt.compare(values, 3), 1)

    def test_invalid_groups(self):
        for values, phase in (([0]*6, 9), ([3.5]*6, 9), ([7]*5, 9), ([1]*6, 8)):
            with self.assertRaises(ValueError):
                rt.compare(values, phase)

    def test_strict_sixty_percent_gate(self):
        row = dict(passed="True", strict_minimum="True", reduction_pct="10.0", tail="0.01")
        self.assertEqual(rt.gate(row, 100, 60), "False")
        self.assertEqual(rt.gate(row, 100, 61), "True")
        self.assertEqual(rt.gate(dict(row,passed=""), 100, 61), "")

    def test_incompatible_legacy_count(self):
        row = dict(id="9999", tested="9", retained="100", negative_pct="61.0", passed="")
        with self.assertRaises(ValueError):
            rt.summarize("primary", row, 100, 60, 0)

    def test_frozen_counts_and_four_review_decisions(self):
        rt.verify()
        expected = {"primary": (7,1), "holdout": (4,2), "decoder_change": (11,3)}
        for table, (n,k) in expected.items():
            rows = rt.read(rt.DATA/(table+".csv"))
            self.assertEqual(len(rows), n)
            self.assertEqual(sum(int(r["excess"]) > 0 for r in rows), k)
            for r in rows:
                self.assertEqual(r["original_pass"],r["strict_pass"])
                self.assertEqual(sum(int(r[i]) for i in ("strict","ties","positive")),int(r["n"]))
            if table == "holdout":
                self.assertEqual([r["file"] for r in rows if r["strict_pass"] == "False"],["PB-01.nef"])

    def test_alternative_log_sanity_away_from_ties(self):
        for i in range(10, 65):
            v = [i, i+1, 2*i+1, 3*i, 1, i//2]
            for k, phase in enumerate(rt.PHASES):
                ref = math.log(v[k]/2)-sum(math.log(x/2) for j,x in enumerate(v) if j != k)/5
                self.assertGreater(abs(ref),1e-5)
                self.assertEqual(rt.compare(v,phase), -1 if ref < 0 else 1)


@unittest.skipUnless(np is not None, "Synthetic mosaics need NumPy")
class MedianTests(unittest.TestCase):
    def test_arbitrary_precision(self):
        v = np.array([52000]*6, dtype=np.int64)
        self.assertGreater(int(v[0])**5, 2**63)
        self.assertEqual(rt.compare(v,9),0)
        v[4] += 1
        self.assertEqual(rt.compare(v,9),1)

    def test_scalar_reference_with_odd_and_even_support(self):
        raw = np.random.default_rng(1147).integers(1400, 1450, (192,192), dtype=np.uint16)
        plane = raw[1::2,1::2]
        plane[24,32] = 1040
        plane[31,33] = 15564
        expected = []
        for row_class in range(6):
            values = []
            for y in range(24+row_class,72,6):
                for x in range(24,72):
                    a,b,c = map(int,plane[y,x-1:x+2])
                    if min(a,b,c)>1040 and max(a,b,c)<16383*.95:
                        values.append(abs(2*b-a-c))
            expected.append(int(2*median(values)+1))
        self.assertEqual(list(rt.groups(raw,1008)),[tuple(expected)])

    def test_minimum_support_and_low_signal_rejection(self):
        raw = np.random.default_rng(44).integers(1300, 1450, (192,192), dtype=np.uint16)
        plane = raw[1::2,1::2]
        plane[24:48:6,:] = 1040  # 192 of 384 residuals retained
        self.assertEqual(len(list(rt.groups(raw,1008))),1)
        plane[48,24] = 1040
        self.assertEqual(list(rt.groups(raw,1008)),[])
        plane[:] = 1400
        self.assertEqual(list(rt.groups(raw,1008)),[])


if __name__ == "__main__":
    unittest.main()
