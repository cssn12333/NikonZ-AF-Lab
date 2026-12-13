"""Checks independent of the pre-registered holdout outcomes."""

import csv
import json
import unittest

from afnight import adaptive as ad

CFG = ad.sim.Config(sigma=0.0004, measure_ms=19, command_ms=8)
BRAKE = ad.Policy("brake", "brake", 2)
SHORT = ad.Policy("short", "short", 2)
ONCE = ad.Policy("once", "brake", 2, 1)
LINE = [(20 * i, .26 + .002 * i) for i in range(10)]


class CausalTest(unittest.TestCase):
    def test_no_lookahead_before_each_yield(self):
        items = LINE[:5] + [(100, .261), (120, None), (140, .41)]
        for p in (BRAKE, SHORT, ONCE):
            seen = []

            def stream():
                for item in items:
                    seen.append(item)
                    yield item

            it = ad.commands(stream(), CFG, p)
            for i in range(len(items)):
                cmd = next(it)
                self.assertEqual(len(seen), i + 1)
                self.assertEqual(cmd, list(ad.commands(items[:i+1], CFG, p))[-1])
                self.assertEqual(cmd.ready_ms, cmd.sample_ms + 19)
                self.assertEqual(cmd.arrival_ms, cmd.sample_ms + 27)
                self.assertLessEqual(cmd.observed_ms, cmd.sample_ms)

    def test_no_possible_motion_until_first_changed_command_plus_one(self):
        ref = LINE[:5] + [(t, .268) for t, _ in LINE[5:]]
        for p in (SHORT, BRAKE):
            a, b = (ad.trace(tape, CFG, p) for tape in (LINE, ref))
            self.assertEqual(a[:128], b[:128])
            self.assertNotEqual(a[128:175], b[128:175])

    def test_uniform_and_static_motion_exact_cv5(self):
        for items in (LINE, [(t, .27) for t, _ in LINE]):
            cv = list(ad.sim.commands(items, CFG, "cv5"))
            for p in (SHORT, BRAKE, ONCE):
                self.assertEqual(list(ad.commands(items, CFG, p)), cv)

    def test_dropouts_do_not_differentiate_across_gap(self):
        items = LINE[:5] + [(100, .26), (120, None), (140, .4)]
        for p in (BRAKE, SHORT):
            cmd = list(ad.commands(items, CFG, p))
            self.assertEqual(cmd[-2:], list(ad.sim.commands(items, CFG, "cv5"))[-2:])
            self.assertEqual(cmd[-1].target, .4)

    def test_directional_gate_and_reduced_window(self):
        self.assertTrue(ad.slowing(LINE[:5], .265, CFG.sigma, 2))
        self.assertFalse(ad.slowing(LINE[:5], .275, CFG.sigma, 2))
        self.assertFalse(ad.slowing([(t, .27) for t,_ in LINE[:5]], .25, CFG.sigma, 2))
        samples = LINE[:5] + [(100, .266), (120, .264), (140, .262), (160, .26)]
        brake = list(ad.commands(samples, CFG, BRAKE))
        short = list(ad.commands(samples, CFG, SHORT))
        for i in range(5, 8):
            self.assertEqual(brake[i].target, samples[i][1])
            self.assertAlmostEqual(short[i].target, samples[i][1] - .002 * CFG.lead_ms/20)

    def test_perfect_negative_slope_symmetry(self):
        mirror = [(t, .7-x) for t,x in LINE[:5]]
        self.assertTrue(ad.slowing(mirror, .7-.265, CFG.sigma, 2))
        self.assertFalse(ad.slowing(mirror, .7-.275, CFG.sigma, 2))

    def test_baseline_matches_original_stop(self):
        case = ad.Case("stop", 1, 1000, CFG)
        samples = list(case.readings(800, 0))
        self.assertEqual(samples, list(ad.sim.observations("stop", CFG, 800)))
        for name in ("cv5", "hold"):
            trace = ad.trace(samples, CFG, ad.Policy(name))
            for rec in ad.sim.simulate("stop", CFG, name, 800, phases=(17,)):
                self.assertEqual(trace[rec["t_ms"]], rec["lens_q"])

    def test_equal_truth_sample_at_turn_is_uninformative(self):
        case = ad.Case("reverse", 1, 1000, CFG)
        samples = list(case.readings(7, 0))
        self.assertIn("too_early", case.windows(samples, [1047, 1190, 1333]))
        self.assertIn("can_respond", case.windows(samples, [1048, 1191, 1334]))

    def test_no_shared_grid_levels(self):
        plan = json.loads((ad.EXAMPLES / "protocol.json").read_text(encoding="utf-8"))
        train, test = plan["train"], plan["test"]
        for key in ("speed_m_s", "sigma", "event_ms", "shutter_ms"):
            self.assertTrue(set(train[key]).isdisjoint(test[key]))
        for key in ("delays_ms", "seed_af_ms"):
            for a,b in zip(zip(*train[key]), zip(*test[key])):
                self.assertTrue(set(a).isdisjoint(b))

    def test_paired_counts(self):
        cnt = ad.Counts()
        for err, ref in ((.002, False), (.003, True), (-.005, True), (.008, False)):
            cnt.add(err, ref, .004)
        row = cnt.row()
        self.assertEqual((row["hit_pct"], row["delta_pp"]), (50, 0))
        self.assertEqual((row["near_miss"], row["far_miss"]), (1, 1))
        self.assertEqual((row["wins_vs_cv5"], row["losses_vs_cv5"]), (1, 1))



class PublishedDataTest(unittest.TestCase):
    def test_fingerprints(self):
        p = ad.EXAMPLES
        lock = json.loads((p / "frozen.json").read_text(encoding="utf-8"))
        for k, path in (("protocol_sha256", p / "protocol.json"), ("model_lf_sha256", ad.sim.__file__),
                        ("code_lf_sha256", ad.__file__), ("train_sha256", p / "train.csv")):
            self.assertEqual(ad.fingerprint(path), lock[k])

    def test_summary_matches_cells_and_pairing(self):
        def read(name):
            with (ad.EXAMPLES / name).open(encoding="utf-8", newline="") as f:
                return list(csv.DictReader(f))
        summary = read("summary.csv")
        cells = read("cells.csv")
        counts = ("n", "hits", "near_miss", "far_miss", "wins_vs_cv5", "losses_vs_cv5")
        self.assertEqual(len(cells), 441 * 5)
        baseline = {(r["scene"], r["window"]): int(r["hits"]) for r in summary if r["policy"] == "cv5"}
        for row in summary:
            scene, policy, window = row["scene"], row["policy"], row["window"]
            n, hits, near, far, wins, losses = (int(row[k]) for k in counts)
            self.assertEqual(n, hits + near + far)
            self.assertEqual(hits - baseline[scene, window], wins - losses)
            self.assertAlmostEqual(float(row["delta_pp"]), 100 * (wins - losses) / n, places=5)
            if window == "primary":
                group = [r for r in cells if r["policy"] == policy and r["scene"] == scene]
                for k in counts:
                    self.assertEqual(sum(int(r[k]) for r in group), int(row[k]))


if __name__ == "__main__":
    unittest.main()
