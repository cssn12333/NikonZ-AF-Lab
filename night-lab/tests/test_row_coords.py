import csv
from hashlib import sha256
import unittest

from afnight import row_coords as rc


class RowCoordinatesTests(unittest.TestCase):
    def test_stable_cycle_and_ambiguous_cut(self):
        self.assertEqual([rc.line_weight(y) for y in range(48, 60)],
                         [.2, 0, 0, 0, .2, .5, .8, 1, 1, 1, .8, .5])
        for offset in (32, 33, 34):
            self.assertEqual(rc.line_weight(57, offset), 1)
        self.assertEqual([rc.line_weight(55, o) for o in (32, 33, 34)], [1, .8, .5])
        with self.assertRaises(ValueError):
            rc.line_weight(-1)

    def test_top_is_not_a_circular_extension(self):
        self.assertEqual([rc.line_weight(y) for y in (8, 9, 20, 21, 32, 33)],
                         [1, 0, 1, 0, 1, 1])
        centers, visits = rc.marker_rows(100)
        self.assertEqual(min(centers), 32)
        self.assertEqual(min(visits), 31)
        self.assertNotIn(20, visits)

    def test_boundaries_of_marker_scan(self):
        self.assertEqual(rc.marker_rows(33), (set(), set()))
        self.assertEqual(rc.marker_rows(34), ({32}, {31, 32}))
        self.assertEqual(rc.marker_rows(35), ({32}, {31, 32, 33}))
        for h, n in ((2672, 220), (4040, 334)):
            centers, visits = rc.marker_rows(h)
            self.assertEqual((len(centers), len(visits)), (n, 3*n))
            self.assertEqual({y % 12 for y in visits}, {7, 8, 9})
            self.assertTrue(all(0 < y < h-1 for y in visits))

    def test_probe_and_published_table(self):
        lines = list(rc.probe_lines())
        self.assertEqual(len(lines), 6712)
        self.assertEqual(sha256("".join(lines).encode()).hexdigest(), rc.CPP_DIGEST)
        self.assertEqual(rc.table_text(), rc.TABLE.read_text(encoding="utf-8"))
        for h in rc.HEIGHTS:
            table = list(rc.summarize(h))
            self.assertEqual(sum(r["rows"] for r in table), h)
            self.assertEqual(table[9]["rows"]-table[9]["full32"], 2)

    def test_measured_phase_against_row_enumeration(self):
        with rc.TABLE.with_name("phases.csv").open(encoding="utf-8", newline="") as f:
            results = list(csv.DictReader(f))
        for key in ("7745", "7744", "7746"):
            blue = [r for r in results if r["id"] == key and r["metric"] == "h1" and r["cfa"] == "B"]
            self.assertEqual(sorted(int(r["phase"]) for r in blue), [1, 3, 5, 7, 9, 11])
            best = min(blue, key=lambda r: float(r["log_contrast"]))
            self.assertEqual(int(best["phase"]), 9)
            self.assertEqual(rc.line_weight(48+int(best["phase"])), 1)

    def test_direct_blue_ratio(self):
        with rc.TABLE.with_name("phases.csv").open(encoding="utf-8", newline="") as f:
            records = list(csv.DictReader(f))
        values = {key: round(value, 2) for key, value in rc.compare_blue(records)}
        self.assertEqual(values, {"7745": 26.98, "7744": 26.74, "7746": 27.02, "3582": 20.97})
        with self.assertRaises(ValueError):
            list(rc.compare_blue([r for r in records if r["phase"] != "9"]))

    def test_blue_plane_and_nominal_crop_coordinates(self):
        for origin, inset, expected in [(0, 4, 5), (684, 8, 1)]:
            for k in range(28, 280, 6):
                y = 2*k+1
                self.assertEqual((origin+y) % 12, 9)
                self.assertEqual((y-inset) % 12, expected)


if __name__ == "__main__":
    unittest.main()
