"""No downloads, participant data or camera files. Synthetic and aggregate checks."""
import copy
import json
import unittest
from decimal import Decimal as D

import numpy as np

from afnight import transfer_site as s


def crossing(offset=0):
    return [(j, D(offset), D(160-10*j)) for j in range(32)]


class Site(unittest.TestCase):
    def test_even_rank_selection(self):
        for n in (0, 7, 80, 81, 916, 926, 952):
            ranks = s.select(n)
            self.assertEqual(len(ranks), min(80, n))
            self.assertEqual(ranks, sorted(set(ranks)))
            self.assertTrue(all(0 <= r < n for r in ranks))
        self.assertEqual(s.select(7), list(range(7)))
        self.assertEqual(s.select(160), list(range(1, 160, 2)))

    def test_either_direction_and_units(self):
        header = b"# framerate: 16 fps\n# id frame x/m y/m z/m\n"
        for direction in (1, -1):
            rows = [f"1 {j} {-direction*g/100} 2.5 1.5" for j, _, g in crossing()]
            raw = header+"\n".join(reversed(rows)).encode()
            got = s.parse(raw, direction)
            self.assertEqual(got, [crossing()])
            self.assertEqual(s.crop(got[0])[0], "ok")
            self.assertEqual(s.crop(s.parse(raw, -direction)[0])[0], "no_entry")
            with self.assertRaises(ValueError):
                s.parse(raw.replace(b"16 fps", b"25 fps"), direction)
            with self.assertRaises(ValueError):
                s.parse(raw.replace(b"x/m", b"x/cm"), direction)

    def test_geometry_gates(self):
        a = crossing(-100)
        b = crossing(100)
        reverse = [(t, x, -y) for t, x, y in a]
        # Reversed data stop exactly on a gate. Ensure full crossing for this audit.
        rev = [(t, x, y-10) for t, x, y in reverse]+[(32, D(0), D(170))]
        self.assertFalse(s.geometry([a, b])["verified"])
        aa = a+[(32, D(-100), D(-160))]
        bb = b+[(32, D(100), D(-160))]
        self.assertTrue(s.geometry([aa, bb, aa, bb, rev])["verified"])
        self.assertFalse(s.geometry([aa, bb, aa, rev])["verified"])
        self.assertFalse(s.geometry([aa, aa])["verified"])
        self.assertFalse(s.geometry([aa, crossing(300)])["verified"])

    def test_gate_edges_and_span_only_controls(self):
        rows = crossing()
        why, xy = s.crop(rows)
        self.assertEqual(why, "ok")
        self.assertEqual((len(xy), xy[0][1], xy[-1][1]), (30, 400, 110))
        self.assertEqual(s.crop(rows[:-1])[0], "no_exit")
        self.assertEqual(s.crop(rows[1:])[0], "no_entry")
        self.assertEqual(s.crop(rows[:4]+rows[5:])[0], "gap_or_duplicate")
        self.assertEqual(s.crop(rows[:4]+rows[3:])[0], "gap_or_duplicate")
        self.assertEqual(s.crop(rows[:-1]+[(31, D(24), D(-150))])[0], "jump")
        self.assertEqual(s.crop([(0, D(0), D(176))]+rows[1:])[0], "jump")
        self.assertEqual(s.crop([(0, D(0), D(175))]+rows[1:]), (why, xy))
        slow = [(i, D(0), D(160)-D(i)*D(".5")) for i in range(621)]
        self.assertEqual(s.crop(slow)[0], "duration")

    def test_no_future_or_post_entry_effect(self):
        _, xy = s.crop(crossing())
        z = s.observations(xy, 5, 2)
        self.assertTrue(np.array_equal(z[:2, :64], z[:2, 64:]))
        self.assertFalse(np.array_equal(z[2, :64], z[2, 64:]))
        self.assertTrue(np.all(z[0] == .25))
        ref = s.positions(z)
        for i in range(1, len(ref)+1):
            # Last arrived sample <= i/7 - 30ms. Invalidate everything later.
            index = (4000*i-840)//1750 + 1
            replaced = z.copy()
            replaced[index:] = 1.8
            self.assertTrue(np.array_equal(s.positions(replaced)[:i], ref[:i]))
        self.assertTrue(np.array_equal(ref[0, :, :64], ref[0, :, 64:]))
        self.assertLess(np.max(abs(ref-s.p.positions(z))), 1e-12)

    def test_full_controller_and_visibility(self):
        _, xy = s.crop(crossing())
        a, va, n = s.evaluate(xy, 4, 1, verify=True, original=True)
        b, vb, m = s.evaluate([(D(90), y) for _, y in xy], 4, 1)
        self.assertEqual(n, m)
        self.assertEqual(va.tolist(), [1, 3, n])
        self.assertTrue(np.all(vb == 0))
        self.assertTrue(np.array_equal(a[:, :4], b[:, :4]))
        self.assertTrue(np.all(b[:, 4:] == 0))
        boundary = [(D(18), D(85))]*9
        self.assertTrue(np.all(s.p.labels(boundary)[1]))

    def test_archived_results_and_denominators(self):
        s.check_plan()
        info, data = s.read(s.ROOT)
        self.assertEqual(sum(r["chosen"] for r in info), 400)
        self.assertEqual(sum(r["no_entry"] for r in info), 15)
        self.assertEqual(sum(r["jump"] for r in info), 1)
        result = s.summarize(info, data)
        self.assertEqual(result, json.loads((s.ROOT/"summary.json").read_text("utf8")))
        q = result["counts"]["all"]["iid"]
        self.assertEqual((q["segments"], q["shots"], q["visible"]), (384, 13363, 3382))
        self.assertEqual((q["wins"], q["ties"], q["losses"]), (308, 0, 76))
        self.assertAlmostEqual(q["cross_pp"], 100*(436708-389703)/855232)
        self.assertAlmostEqual(q["same_pp"], 100*(436708-459329)/855232)
        self.assertAlmostEqual(result["counts"]["all"]["ar85"]["cross_pp"], 100*(431738-442498)/855232)
        self.assertAlmostEqual(result["counts"]["first"]["iid"]["cross_pp"], 100*(12173-15886)/24576)
        self.assertEqual(result["counts"]["all"]["ar85"]["visible_positive_runs"], 1)
        self.assertTrue(all(result["tested"].values()))

    def test_reject_corrupt_and_missing_rows(self):
        info, rows = s.read(s.ROOT)
        for bad in [rows[:-1], rows+rows[:1], list(reversed(rows))]:
            with self.assertRaises(ValueError):
                s.audit(info, bad)
        for field in ("shots", "segments", "lead28", "wins"):
            bad = copy.deepcopy(rows)
            bad[0][field] += 1
            with self.assertRaises(ValueError):
                s.audit(info, bad)
        with self.assertRaises(ValueError):
            s.audit([dict(info[0], direction=-1), *info[1:]], rows)

    def test_inadequate_geometry_cannot_pass(self):
        info, rows = s.read(s.ROOT)
        info[0].update(geometry=80, ok=0, verified=0, lateral_span_m="1.8")
        empty = list(s.by_run(3, []))
        result = s.summarize(info, empty+rows[len(empty):])
        self.assertFalse(result["tested"]["eligible"])
        self.assertIsNone(result["tested"]["conditional_reversal"])


if __name__ == "__main__":
    unittest.main()
