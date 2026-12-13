import csv
from dataclasses import replace
import importlib.util
import json
import math
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

if any(importlib.util.find_spec(name) is None for name in ("numpy", "scipy")):
    raise unittest.SkipTest("Z8 预测检查需要 NumPy 和 SciPy")

import numpy as np

from afnight import z8_prediction as main, z8_prediction_data as data, z8_prediction_fit as fit
from afnight.z8_prediction_audit import rebuild
from afnight.z8_prediction_checks import macro_rank
from afnight.z8_prediction_plot import chart

SOURCE = Path(__file__).resolve().parents[2]/"private"/"data"/"z8"
EXAMPLE = data.PLAN.parent


def row(i, **changes):
    frame = dict(burst_id="B06", group_id="L2", frame_in_burst=str(i), shutter_count=str(1000+i),
                 epoch_s=f"{50*i/1000:.2f}", af_seq=str(i*5), frame_phase="STEADY_VALID",
                 focus_result="1", dma_fallback_flag="0", has_e7at="3", hw_lens_enc=str(10*i),
                 hw_lens_enc_clean=str(10*i), box_tenengrad="10.00", pdaf_final_def="-3",
                 pdaf_rel_span="1", pdaf_contrast_span="4", lens_pos_at_drive="-4",
                 drive_age_ms="34", drive_target_pos="")
    return {**dict.fromkeys(data.MATCH, "1"), **frame, **changes}


class PrefixTests(unittest.TestCase):
    def test_outcomes_inclusive_and_original_order(self):
        edges, counts = data.samples([row(0), row(1, box_tenengrad="5.00"), row(2)])
        self.assertEqual(counts["scorable"], 2)
        self.assertTrue(edges[0].event("move10"))
        self.assertTrue(edges[0].event("drop20"))
        self.assertFalse(edges[1].event("drop20"))
        self.assertFalse(replace(edges[0], after=501).event("drop20"))
        self.assertTrue(replace(edges[0], before=750).event("drop15"))
        self.assertTrue(replace(edges[0], before=1500, step=-20).event("move20"))
        self.assertTrue(replace(edges[0], before=1500).event("drop30"))
        for field in ("frame_in_burst", "shutter_count", "burst_id"):
            with self.assertRaises(ValueError):
                data.samples([row(0), row(1, **{field: "99"})])

    def test_future_and_retrospective_filters_never_change_earlier_features(self):
        original = [row(i) for i in range(7)]
        edges, _ = data.samples(original)
        changed = original[:5]+[row(5, hw_lens_enc="41", af_x="7", epoch_s=".26", af_seq="28",
                                     pdaf_final_def="12", box_tenengrad="3", focus_result="0",
                                     drive_age_ms="65535", drive_target_pos="0"), row(6)]
        actual, _ = data.samples(changed)
        self.assertEqual([e.x for e in edges[:5]], [e.x for e in actual[:5]])
        self.assertTrue(edges[4].same and not actual[4].same)
        self.assertTrue(actual[4].event("drop20") and not actual[4].event("move10"))
        # Changing retrospectively assigned and excluded fields at t also leaves predictors intact.
        current = dict(original[4], hw_lens_enc_clean="9999", focus_result="0", frame_phase="other",
                       travel_since_drive="300", actual_fps="99", pdaf_defocus_q8="90", servo_cmd_step="31")
        self.assertEqual(data.prefix_features(original[:4]+[current]), edges[4].x)
        self.assertEqual(data.prefix_features([row(0, hw_lens_enc="200")]+original[1:5]), edges[4].x)

    def test_missing_label_and_reset(self):
        gap = row(2, has_e7at="0", hw_lens_enc="", box_tenengrad="")
        edges, audit = data.samples([row(0), row(1), gap, row(3), row(4), row(5)])
        self.assertEqual([e.index for e in edges], [0, 3, 4])
        self.assertEqual(dict(audit), dict(all_edges=5, scorable=3, missing_t=1, missing_next=1))
        self.assertIsNone(edges[1].previous)
        self.assertEqual(edges[1].x[0], 1)
        x, *_ = data.arrays([edges[2]], "move10", delay=True)
        np.testing.assert_array_equal(x[0], edges[1].x)
        with self.assertRaises(ValueError):
            data.samples([row(0), row(1, hw_lens_enc="")])

    def test_drive_target_zero_differs_from_absence(self):
        blank = data.prefix_features([row(0)])
        zero = data.prefix_features([row(0, drive_target_pos="0", drive_age_ms="65535")])
        self.assertEqual(blank[-3], 0)
        self.assertEqual(zero[-3:], (1, math.log1p(200), 1))
        self.assertEqual(zero[-5:-3], (0, 0))
        with self.assertRaises(ValueError):
            data.score(row(0, box_tenengrad="1.001"))


class ValidationTests(unittest.TestCase):
    def test_splits_and_train_only_transform(self):
        b = np.array(["B06", "B07", "B08", "B19", "B20", "B21"])
        g = np.array(["L2", "L2", "L4a", "L4d", "L6a-Off", "L6b-60fps"])
        for how, n in (("burst", 6), ("group", 5), ("family", 3), ("forward", 1)):
            parts = list(fit.folds(b, g, how))
            self.assertEqual(len(parts), n)
            for tr, te in parts:
                self.assertFalse(set(b[tr]).intersection(b[te]))
                if how == "family":
                    self.assertFalse({s[:2] for s in g[tr]}.intersection(s[:2] for s in g[te]))
                if how == "forward":
                    self.assertLess(max(b[tr]), min(b[te]))
        train, test = fit.transform(np.array([[1., 2.], [3., 2.]]), np.array([[500., -10.]]))
        np.testing.assert_array_equal(train, [[-1., 0.], [1., 0.]])
        np.testing.assert_array_equal(test, [[4., 0.]])

    def test_heldout_labels_cannot_change_own_predictions_or_thresholds(self):
        x = np.random.default_rng(21).normal(size=(36, len(data.FEATURES)))
        b = np.repeat(["B06", "B07", "B08", "B09", "B10", "B11"], 6)
        g = np.repeat(["L2", "L3", "L4"], 12)
        y = (np.arange(len(b)) % 3 == 0).astype(float)
        before = fit.predict(x, y, b, g)
        y[:12] = 1-y[:12]
        after = fit.predict(x, y, b, g)
        for name in fit.MODELS:
            np.testing.assert_array_equal(before[name].p[:12], after[name].p[:12])
            if name != "rate":
                np.testing.assert_array_equal(before[name].flag[:12], after[name].flag[:12])

    def test_rotation_stays_in_run_with_joint_components(self):
        x = np.arange(8*len(data.FEATURES)).reshape((8, -1))
        b = np.repeat(["A", "B"], 4)
        z = fit.shifted(x, b, np.random.default_rng(684321))
        n = data.N_HISTORY
        np.testing.assert_array_equal(z[:, :n], x[:, :n])
        for key in ("A", "B"):
            np.testing.assert_equal(any(np.array_equal(z[b == key, n:], np.roll(x[b == key, n:], k, 0))
                                        for k in (1, 2, 3)), True)

    def test_ties_rare_events_and_no_positives(self):
        y, p = np.array([1, 0, 0, 0]), np.repeat(.7, 4)
        self.assertEqual(fit.ranking(y, p), (.25, .5))
        self.assertEqual(fit.ranking(y[1:], p[1:]), (None, None))
        self.assertEqual(fit.ranking(1-y[1:], p[1:]), (1., None))
        self.assertEqual(macro_rank(y, p, np.array(["A","A","B","B"])),
                         dict(mixed_runs=1, run_ap=.5, run_auc=.5))
        cal = list(main.calibration(y, {"history": fit.Prediction(np.array([0., .05, .1, 1.]), None)}))
        self.assertEqual([r["n"] for r in cal], [1, 1, 1, 0, 0, 0, 1])

    def test_criterion_requires_strict_majority_and_beyond_shift_cut(self):
        gains = [dict(outcome="drop20", left="history", right="full", split=key, gain=.1,
                      burst_gain=.1, burst_wins=2, bursts=4) for key in ("group", "burst", "forward")]
        for wins, cut, expected in ((2, .05, False), (3, .1, False), (3, .09, True)):
            gains[0]["burst_wins"] = wins
            answer = main.assess(dict(gains=gains), "drop20", dict(observed=.1, p95=cut))
            self.assertEqual(answer["consistent"], expected)


class ReplicationTests(unittest.TestCase):
    def test_example_negative_controls_and_chart(self):
        plan = data.frozen()
        summary = json.loads((EXAMPLE/"summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["plan_sha256"], data.PLAN_SHA)
        with (EXAMPLE/"shifts.csv").open(encoding="utf-8-sig") as stream:
            shifts = list(csv.DictReader(stream))
        for outcome in ("move10", "drop20"):
            d = [float(r["gain"]) for r in shifts if r["outcome"] == outcome]
            self.assertEqual(len(d), plan["shifts"])
            self.assertAlmostEqual(np.quantile(d, .95), summary[outcome]["shift"]["p95"], places=8)
            self.assertGreater(summary[outcome]["shift"]["observed"], max(d))
        with (EXAMPLE/"units.csv").open(encoding="utf-8-sig") as stream:
            svg = chart(csv.DictReader(stream))
        self.assertEqual(svg, (EXAMPLE/"groups.svg").read_text(encoding="utf-8"))
        self.assertEqual(len(ET.fromstring(svg).findall(".//{*}title")), 76)

    @unittest.skipUnless(all((SOURCE/k).is_file() for k in data.PINS), "缺少本地固定数据")
    def test_rebuild_all_features_and_both_targets(self):
        edges, audit = data.read(SOURCE)
        rebuilt, other = rebuild(SOURCE/"frames_cleaned.csv")
        self.assertEqual(audit["counts"], dict(all_edges=1272, missing_t=6, missing_next=0, scorable=1266))
        self.assertEqual(sum(r.same for r in edges), 699)
        self.assertEqual(other["clock_by_fps"]["60"]["repeat_phase_triple"], 81)
        self.assertEqual(len(set(r.group for r in edges)), 12)
        self.assertEqual([r[:3] for r in rebuilt], [(r.burst, r.index, r.group) for r in edges])
        np.testing.assert_allclose([r[3] for r in rebuilt], [r.x for r in edges], rtol=0, atol=1e-12)
        for i, (task, events) in enumerate((("move10", 331), ("drop20", 78)), 4):
            x, y, b, g = data.arrays(edges, task)
            np.testing.assert_array_equal(y, [r[i] for r in rebuilt])
            self.assertEqual(y.sum(), events)
            result = fit.predict(x, y, b, g)
            gain = fit.gains(y, result["history"].p, result["full"].p, b, g)
            self.assertAlmostEqual(gain["gain"], (.003789584, .002320289)[i-4], places=8)
            self.assertEqual(gain["burst_wins"], (15, 13)[i-4])


if __name__ == "__main__":
    unittest.main()
