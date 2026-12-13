"""Small exact tests and redacted-table checks for rates_bound."""
import csv
from fractions import Fraction as F
from itertools import product
import unittest

from afnight import rates_bound as m


def discrete(events, start, wait, speed):
    """Exhaust all integer settings. Integral endpoints here suffice for the optimum."""
    states = {start: 0}
    last = wait
    for t, low, high in events:
        now = max(wait, t)
        radius = (now-last)*speed
        expanded = {}
        for current, hits in states.items():
            for q in range(max(0, current-radius), current+radius+1):
                result = hits + (low <= q <= high)
                expanded[q] = max(expanded.get(q, -1), result)
        states, last = expanded, now
    return max(states.values())


class MovementTests(unittest.TestCase):
    def test_endpoints_and_sharp_bound(self):
        for cap, sign in product(m.CAPS, (-1, 1)):
            step = F(cap)/16
            for i, j in product(range(17), repeat=2):
                t, a = F(i, 16), F(j, 16)
                anchor = F(1, 2)
                d = sign*a*step
                direct, ramp = m.inside(anchor, d, t, step)
                self.assertEqual(direct, anchor+sign*min(a, t)*step)
                self.assertEqual(ramp, anchor+t*d)
                self.assertLessEqual(abs(direct-ramp), t*(1-t)*step)
                self.assertEqual(direct == ramp, a in (0, 1) or t in (0, 1))
                self.assertEqual(abs(direct-ramp) == step/4, i == j == 8)
            with self.assertRaises(ValueError):
                m.inside(1, 2*step, F(1, 2), step)

    def test_command_matches_direct_update_without_future_readings(self):
        depths = [400, 380, 370, 371, 310, 350, 349, 356]
        for lag, step in product((F(12, 25), F(32, 25)), (F(7, 400), F(7, 200))):
            commands = list(m.steps(depths, lag, step))
            self.assertEqual(commands[0], (F(1, 4), 0))
            x = F(1, 4)
            for i, (anchor, delta) in enumerate(commands):
                self.assertEqual(anchor, x)
                y = F(100, depths[i])
                slope = y-F(100, depths[max(0, i-1)])
                goal = max(0, y+slope*(lag+1))
                x = max(x-step, min(x+step, goal))
                self.assertEqual(anchor+delta, x)
                changed = depths[:i+1] + [170] * (len(depths)-i-1)
                self.assertEqual(commands[:i+1], list(m.steps(changed, lag, step))[:i+1])

    def test_geometry_including_closed_endpoints(self):
        for y in (100, 210, 398):
            target = m.image(y)
            a, b = m.window(target)
            self.assertEqual(m.judge(target, F(100, y)), "hit")
            self.assertEqual(m.judge(target, a), "hit")
            self.assertEqual(m.judge(target, b), "hit")
            self.assertEqual(m.judge(target, a-F(1, 10**10)), "far")
            self.assertEqual(m.judge(target, b+F(1, 10**10)), "near")

    def test_stationary_and_horizontal_mask(self):
        for fps, lag, cap, x in product((7, 8), (30, 80), m.CAPS, (0, 100)):
            scores = m.score([(x, 250)]*17, fps, lag, cap)
            m.validate(scores)
            for key in ("shots", "secant", "ramp", "stationary", "both", "maximum", "aligned_max"):
                self.assertEqual(scores[key], fps)
            self.assertEqual(scores["visible"], 0 if x else fps)


class BoundTests(unittest.TestCase):
    def test_frontier_against_exhaustive_discrete_paths(self):
        intervals = [(0, 0), (1, 2), (4, 4), (0, 4)]
        for windows in product(intervals, repeat=4):
            events = [(t, a, b) for t, (a, b) in enumerate(windows, 1)]
            for wait in (0, 1, 2):
                expected = discrete(events, 1, wait, 1)
                self.assertEqual(m.upper(events, 1, wait, 1), expected)

    def test_held_initial_setting_and_exact_fractional_windows(self):
        events = [(F(1, 2), F(1, 4), F(1, 4)), (F(3, 2), F(1, 2), F(1, 2))]
        self.assertEqual(m.upper(events, F(1, 4), 0, F(1, 4)), 2)
        self.assertEqual(m.upper(events, F(1, 4), 1, F(1, 4)), 1)


class PublishedCounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = m.check_examples()
        cls.records = list(csv.DictReader(out["records.csv"].splitlines()))
        cls.summary = {(r["split"], r["fps"], r["lag"], r["cap"]): r
                       for r in csv.DictReader(out["summary.csv"].splitlines())}
        cls.contrasts = list(csv.DictReader(out["contrasts.csv"].splitlines()))

    def test_pairing_by_rank_across_splits(self):
        for n in (66, 220, 159):
            pairs = m.sample_pairs(range(n))
            self.assertEqual(len(set(x for p in pairs for x in p)), 24)
            self.assertTrue(all(abs(a-b) == 1 for a, b in pairs))
        self.assertEqual(len(self.records), 576)
        self.assertEqual(len(self.summary), 16)
        self.assertEqual(len(self.contrasts), 8)

    def test_main_gain_loss_and_start_effect(self):
        slow, fast = [self.summary["additional", "7", "30", cap] for cap in m.CAPS]
        keys = "shots secant ramp both neither gain loss maximum aligned_max".split()
        self.assertEqual([int(slow[k]) for k in keys], [942, 654, 725, 641, 204, 84, 13, 795, 794])
        self.assertEqual([int(fast[k]) for k in keys], [942, 588, 781, 532, 105, 249, 56, 899, 899])
        self.assertEqual(self.summary["reference", "7", "30", "0.28"]["shots"], "940")
        row = {name: int(self.records[0][name]) for name in m.COUNTS}
        with self.assertRaises(ValueError):
            m.validate(dict(row, gain_near=row["gain_near"]+1))

    def test_first_shot_reversal_and_net_contrast(self):
        for r in self.contrasts:
            cross = int(r["cross_margin"])
            self.assertEqual(cross, int(r["both_direct_margin"])+int(r["slow_gain"]))
            self.assertEqual(cross, int(r["both_ramp_margin"])+int(r["fast_gain"]))
        for cap in m.CAPS:
            r = self.summary["additional", "8", "30", cap]
            self.assertGreater(int(r["ramp"]), int(r["secant"]))
            self.assertLess(int(r["ramp_first"]), int(r["secant_first"]))
            self.assertEqual(int(self.summary["additional", "7", "80", cap]["start_cost"]), 34)


if __name__ == "__main__":
    unittest.main()
