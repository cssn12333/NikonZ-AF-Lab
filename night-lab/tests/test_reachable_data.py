"""Synthetic edge cases and consistency of the anonymous release."""
import csv
from fractions import Fraction as F
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from unittest.mock import patch
from hashlib import sha256

from afnight import reachable_data as d
from afnight import reachable_data_extra as extra


class ReplayTests(unittest.TestCase):
    def test_cm_to_m_and_gates(self):
        text = "".join(f"3 {i} 90 {175-25*i} 167\n" for i in reversed(range(14)))
        v = d.parse(text.encode())[3]
        status, points = d.crop(v)
        self.assertEqual(status, "ok")
        self.assertEqual(len(points), 12)
        self.assertEqual(points[0], (0, 4))
        self.assertEqual(points[-1], (0, F("1.25")))
        self.assertEqual(d.crop(v[1:])[0], "no_entry")
        self.assertEqual(d.crop(v[:-1])[0], "no_exit")
        self.assertEqual(d.crop(v[:5]+v[6:])[0], "gap_or_duplicate")
        self.assertEqual(d.crop(v[:5]+v[4:])[0], "gap_or_duplicate")
        self.assertEqual(d.crop([(0, F(1), v[0][2])]+v[1:])[0], "jump")
        long = [v[0]] + [(i, F(".9"), F("1.5")) for i in range(1, 324)]
        long.extend((i+322, x, y) for i, x, y in v[2:])
        self.assertEqual(d.crop(long)[0], "duration")

    def test_source_hash_and_zip(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            content = b"1 1 1 1 1\n"
            with ZipFile(path/d.ARCHIVE, "w") as z:
                z.writestr("test.txt", content)
            with patch.dict(d.HASHES, {"test":sha256(content).hexdigest()}):
                self.assertEqual(d.source(path, "test"), content)
                (path/"test.txt").write_bytes(b"mixed")
                with self.assertRaises(ValueError):
                    d.source(path, "test")

    def test_fixed_selection(self):
        self.assertEqual(d.sample(reversed(range(24))), list(range(1, 24, 2)))
        with self.assertRaises(ValueError):
            d.sample(range(11))

    def test_interpolation_is_for_labels_only(self):
        p = [(0, F(4)), (1, F(3)), (2, F(2)), (3, F(1))]
        self.assertEqual(d.label(p, 2*d.STEP), p[2])
        self.assertEqual(d.label(p, d.STEP*3//5), (F(3, 5), F(17, 5)))
        self.assertEqual(d.chord(p), p)
        # At t=1/7, even though sample 2 is recorded, its 30 ms delayed read
        # is not available. Changing it affects truth but cannot change the path.
        q = p[:2]+[(2, F(5)), p[-1]]
        lag = d.HZ*30//1000
        times = [d.HZ//7, 2*d.STEP+lag]
        for ahead in (False, True):
            self.assertEqual(list(d.control(p, times, lag, ahead)),
                             list(d.control(q, times, lag, ahead)))
            self.assertNotEqual(list(d.control(p, [times[-1]+1], lag, ahead)),
                                list(d.control(q, [times[-1]+1], lag, ahead)))
        self.assertNotEqual(d.label(p, times[0]), d.label(q, times[0]))

    def test_stationary_horizontal_boundary_and_clock(self):
        p = [(F(36, 85), F(2))]*17
        for fps in (7, 8):
            self.assertEqual(d.score(p, fps, 85, "1.8", 80), dict.fromkeys(d.METRICS, fps))
            outside = [(x+F(1, 10**9), y) for x, y in p]
            self.assertEqual(d.score(outside, fps, 85, "1.8", 80)["inside_x"], 0)
        self.assertEqual([d.label(p, i*d.HZ//8) for i in range(1, 9)], p[2::2])

    def test_impossible_first_and_prefix_recovery(self):
        p = [(F(0), F(4))]+[(F(0), F(1))]*16
        self.assertEqual(d.score(p, 7, 85, "1.8", 30)["maximum"], 0)
        p[3:] = [(F(0), F(4))]*14
        row = d.score(p, 7, 85, "1.8", 30)
        self.assertEqual((row["maximum"], row["prefix"]), (6, 0))
        self.assertIsNone(extra.detail(p, 85, "1.8", 30, row)["end"])

    def test_archived_and_incomplete(self):
        self.assertEqual(d.check(d.ROOT), 1152)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("audit", "records", "segments", "summary"):
                shutil.copyfile(d.ROOT/(name+".csv"), root/(name+".csv"))
            text = (root/"records.csv").read_text("utf8")
            (root/"records.csv").write_text(text.rsplit("\n", 2)[0], encoding="utf8")
            with self.assertRaises(ValueError):
                d.check(root)

    def test_exploratory_totals(self):
        with (d.ROOT/"summary.csv").open(encoding="utf8") as stream:
            primary = [row for row in csv.DictReader(stream)
                       if row["motion"] == "measured" and row["fps"] == "7"]
        with (d.ROOT/"exploratory.csv").open(encoding="utf8") as stream:
            supplement = list(csv.DictReader(stream))
        for main, supp in zip(primary, supplement, strict=True):
            for field in ("run", "mm", "aperture", "lag_ms", "segments"):
                self.assertEqual(main[field], supp[field])
            self.assertEqual(main["shots"], supp["n"])
            self.assertEqual(main["inside_x"], supp["inside"])
            for field in ("hold", "secant"):
                self.assertLessEqual(int(supp[field]), min(int(supp["inside"]), int(main[field])))
            self.assertLessEqual(int(supp["complete"]), int(supp["nonempty"]))


if __name__ == "__main__":
    unittest.main()
