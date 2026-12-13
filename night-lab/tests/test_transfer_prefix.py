import hashlib
import unittest
from decimal import Decimal as D

import numpy as np

from afnight import transfer_prefix as t


class PrefixTest(unittest.TestCase):
    def test_gates_and_exclusions(self):
        # Exactly 25 cm per step passes. The lower gate itself is excluded.
        track = [(i, D(90), D(175-25*i)) for i in range(14)]
        status, points = t.crop(track, D(90))
        self.assertEqual(status, "ok")
        self.assertEqual((len(points), points[0], points[-1]), (12, (0, 400), (0, 125)))
        self.assertEqual(t.crop(track[1:], D(90))[0], "no_entry")
        self.assertEqual(t.crop(track[:-1], D(90))[0], "no_exit")
        duplicate = track + [track[4]]
        self.assertEqual(t.crop(duplicate, D(90))[0], "gap_or_duplicate")
        # Gate brackets count for gap and jump checks.
        jump = [(0, D(91), D(175)), *track[1:]]
        self.assertEqual(t.crop(jump, D(90))[0], "jump")
        long = [(i, D(90), D(151-i)/2 + D(75)) for i in range(603)]
        self.assertEqual(t.crop(long, D(90))[0], "duration")

    def test_field_edge_and_sampling(self):
        xy = [(D(36), D(170))]*t.RAW_LIMIT
        depth, inside = t.labels(xy)
        self.assertEqual(len(depth), 12)
        self.assertTrue(inside.all())
        self.assertFalse(t.labels([(D("36.01"), D(170))]*29)[1].any())
        a = t.observations(xy, 2, 0)
        self.assertTrue((a[0] == float(D(10)/17)).all())
        self.assertFalse(np.array_equal(a, t.observations(xy, 2, 1)))
        np.testing.assert_array_equal(a[:15], t.observations(xy[:15], 2, 0))

    def test_initialization_and_timing(self):
        z = np.full((29, 2), .25)
        expected = t.positions(z)
        np.testing.assert_allclose(expected, .25, rtol=0, atol=1e-14)
        z[2:] += .1
        actual = t.positions(z)
        # Reading index 2 arrives at 155 ms, after exposure 1 at 1/7 s.
        np.testing.assert_array_equal(actual[0], expected[0])
        self.assertFalse(np.array_equal(actual[1], expected[1]))
        z[0, 0] = .3
        with self.assertRaises(ValueError):
            t.positions(z)

    def test_forecasts_and_response(self):
        for count in (2, 3, 4):
            z = .4 + .12*np.arange(1-count, 1)/16
            self.assertAlmostEqual(float(t.regression(count) @ z), .4 + .12*.12375)
        raw = (.25 + .2*np.arange(29)/16)[:, None]
        v, duration = t.velocities(raw)
        self.assertTrue((np.abs(v) <= t.CAP + 1e-14).all())
        self.assertTrue((duration <= t.H + 1e-14).all())
        self.assertFalse(v[0].any())
        s = 1/7 - 1/16 - .030
        # Slow lead4 is clipped on the first active pulse.
        expected = .25 + .28*(s - t.TAU*(1-np.exp(-s/t.TAU)))
        self.assertAlmostEqual(t.positions(raw)[0, 1, 0], expected)
        np.testing.assert_array_equal(t.positions(raw[:17]), t.positions(raw)[:7])

    def test_short_segments(self):
        short = t.score([(D(0), D(400))]*16, 2, 0)
        long = t.score([(D(0), D(400))]*29, 2, 1)
        rows = list(t.by_run("test", np.stack([short, long])))
        self.assertEqual((rows[11]["segments"], rows[11]["shots"], rows[11]["appearing"]), (2, 18, 1))
        self.assertEqual((rows[-1]["segments"], rows[-1]["shots"], rows[-1]["appearing"]), (1, 12, 1))
        self.assertEqual(rows[11]["visible"], 18)

    def test_archived_summary(self):
        t.check_plan()
        by_run = t.archived(t.EXAMPLE)
        result = t.summarize(by_run)
        self.assertEqual((len(by_run), len(result)), (600, 24))
        self.assertEqual((result[0]["gap"], result[1]["gap"], result[2]["gap"]), (-78305, -9851, 3456))
        self.assertEqual((result[2]["gap_in"], result[2]["runs_up"]), (-80, 9))
        self.assertEqual([result[i]["runs_up"] for i in range(4, 8)], [17, 25, 25, 24])
        self.assertTrue(all(r["same_pp"] < 0 for r in result))
        self.assertEqual([r["segments"] for r in result[12:]], [4861]*12)
        csv_file = t.EXAMPLE/"prefix.csv"
        self.assertEqual([{k: str(v) for k, v in row.items()} for row in result], t.read_csv(csv_file))
        self.assertEqual(hashlib.sha256(csv_file.read_text("utf8").encode()).hexdigest(),
                         "1156edcb9a99f5bff19b65481fe425c948765edbb87cb147b01d5630530b89b1")

    def test_inconsistent_counts_and_fingerprint(self):
        rows = t.archived(t.EXAMPLE)
        with self.assertRaises(ValueError):
            t.validate(rows[:-1] + rows[:1])
        with self.assertRaises(ValueError):
            t.validate([dict(rows[0], slow=rows[0]["slow"]+1), *rows[1:]])
        with self.assertRaises(ValueError):
            t.validate([dict(rows[0], slow_in=rows[0]["slow"]+1), *rows[1:]])
        with self.assertRaises(ValueError):
            t.checked(t.EXAMPLE/"plan.md", t.META_HASH)


if __name__ == "__main__":
    unittest.main()

