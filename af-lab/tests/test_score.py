"""Offline checks for the independent manifest and labels audit."""
from itertools import product
import json
from unittest import TestCase

from aflab.score import _unique, check_csv, score


def session(**runs):
    manifest = {"schema": 1, "demo": True, "session": "demo", "records": []}
    labels = {"schema": 1, "session": "demo", "finished": True, "marks": {}}
    for name, marks in runs.items():
        for frame, mark in enumerate(marks, 1):
            key = f"F{len(labels['marks'])+1:04d}"
            labels["marks"][key] = mark
            manifest["records"].append({"run": name, "frame": frame, "id": key,
                                        "meta": {}, "breakBefore": False, "pairVerified": True})
    return manifest, labels


class ScoreTests(TestCase):
    def test_single_frame_all_label_combinations(self):
        for a, b in product(range(4), repeat=2):
            with self.subTest(a=a, b=b):
                summary, runs, pairs, _ = score(*session(A01=[a], B01=[b]))
                d = 100 * (int(a == 0) - int(b == 0))
                valid = 3 not in (a, b)
                self.assertEqual(pairs[0]["delta_all_pp"], d)
                self.assertEqual(pairs[0]["delta_judgeable_pp"], d if valid else None)
                self.assertEqual(summary["pairs"]["valid"], int(valid))
                self.assertEqual(summary["pairs"]["tie"], int(valid and not d))
                self.assertEqual(runs[0]["strict_judgeable"], None if a == 3 else int(a == 0))
                self.assertNotIn("sign_test", summary)

    def test_equal_rates_with_different_counts_and_missing_pair(self):
        m, l = session(A10=[0, 1], B10=[0, 0, 1, 2, 3], A02=[3, 3], B02=[1])
        s, _, p, _ = score(m, l, sign_test=True)
        self.assertEqual([r["direction"] for r in p], ["excluded", "tie"])
        self.assertEqual(p[1]["delta_all_pp"], 10)
        self.assertEqual(s["pairs"]["median_delta_judgeable_pp"], 0)
        self.assertEqual(s["pairs"]["valid"], 1)
        self.assertIsNone(s["sign_test"]["p_two_sided"])

    def test_all_unknown_and_no_zero_filled_rates(self):
        s, _, p, _ = score(*session(A01=[3], B01=[3]))
        self.assertEqual(s["pairs"]["valid"], 0)
        self.assertIsNone(s["pairs"]["median_delta_judgeable_pp"])
        self.assertIsNone(s["A_status"]["coverage_judgeable"])
        self.assertIsNone(s["A_status"]["mismatch_rate"])
        self.assertIsNone(p[0]["delta_judgeable_pp"])

    def test_pair_weighted_median_and_sign_test(self):
        # A−B in pp = +100, +100, +50, -100, 0, undefined.
        s, *_ = score(*session(A01=[0]*19, B01=[1], A02=[0], B02=[1],
                               A03=[0, 1], B03=[2], A04=[2], B04=[0],
                               A05=[1], B05=[1], A06=[3], B06=[0]), sign_test=True)
        self.assertEqual(s["pairs"]["median_delta_judgeable_pp"], 50)
        self.assertEqual(s["sign_test"]["n_non_ties"], 4)
        self.assertEqual(s["sign_test"]["p_two_sided"], 10 / 16)

    def test_even_median(self):
        s, *_ = score(*session(A01=[0], B01=[0, 1, 2], A02=[2], B02=[0, 1]))
        self.assertAlmostEqual(s["pairs"]["median_delta_judgeable_pp"], 100 / 12)

    def test_streak_resets_on_gap_unknown_and_sharp_after_sorting(self):
        m, l = session(A01=[1, 2, 2, 1, 3, 1, 0, 2, 2], B01=[1])
        m["records"][2]["breakBefore"] = True
        m["records"].reverse()
        _, runs, _, frames = score(m, l)
        self.assertEqual([f["streak"] for f in frames], [1, 2, 1, 2, 0, 1, 0, 1, 2, 1])
        self.assertEqual(runs[0]["longest_not_sharp"], 2)

    def test_status_denominators_are_distinct_from_manual_scoring(self):
        m, l = session(A01=[0, 1, 2, 3, 2, 2, 2, 1, 1, 0], B01=[2])
        rows = m["records"]
        for r in rows:
            r["meta"] = {"FocusMode": "AF-C", "FocusResult": 1}
        rows[2]["meta"]["FocusResult"] = 0
        rows[4]["pairVerified"] = False
        rows[5]["meta"]["FocusMode"] = "AF-A"
        rows[6]["meta"]["FocusResult"] = True
        rows[7]["meta"]["FocusResult"] = "1"
        rows[8]["meta"].pop("FocusResult")
        rows[9]["meta"].pop("FocusMode")
        s, runs, _, frames = score(m, l)
        c = s["A_status"]
        self.assertEqual((c["covered"], c["total"], c["judgeable"]), (3, 10, 9))
        self.assertEqual((c["coverage_all"], c["coverage_judgeable"]), (0.3, 1/3))
        self.assertEqual((c["mismatch_n"], c["mismatch_d"], c["mismatch_rate"]), (1, 2, 0.5))
        self.assertEqual(c["buckets"]["missing_or_invalid_result"], 3)
        self.assertEqual(sum(c["buckets"].values()), 10)
        self.assertEqual(runs[0]["strict_judgeable"], 2/9)
        self.assertEqual(frames[-1]["status"], "not_A")

    def test_legacy_manifest(self):
        m, l = session(A01=[2], B01=[0])
        row = m["records"][0]
        del row["breakBefore"], row["pairVerified"]
        row["meta"] = {"FocusMode": "AF-C", "FocusResult": 1}
        s, _, _, frames = score(m, l)
        self.assertEqual(s["A_status"]["mismatch_rate"], 1)
        self.assertEqual(len(s["warnings"]), 2)
        self.assertIsNone(frames[0]["pairVerified"])

    def test_reject_inconsistent_sessions_and_duplicate_keys(self):
        for change in ({"session": "other"}, {"finished": False}, {"marks": {}},
                       {"marks": {"F0001": 0, "F0002": True}},
                       {"marks": {"F0001": 0, "F0002": 4}},
                       {"marks": {"F0001": 0, "F0002": 1, "F0003": 3}}):
            m, l = session(A01=[0], B01=[0])
            with self.subTest(change=change), self.assertRaises(ValueError):
                score(m, {**l, **change})
        with self.assertRaises(ValueError):
            json.loads('{"F0001":0,"F0001":1}', object_pairs_hook=_unique)

    def test_reject_duplicate_indices_unpaired_groups_and_bad_flags(self):
        for change in ({"id": "F0001"}, {"frame": 1}, {"frame": 5}, {"run": "B02"},
                       {"pairVerified": "false"}, {"breakBefore": 0}):
            m, l = session(A01=[0, 2], B01=[1])
            m["records"][1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                score(m, l)

    def test_browser_csv_checks_by_id_and_rejects_swaps_or_duplicates(self):
        s, _, _, frames = score(*session(A01=[1], B01=[3]))
        header = '\ufeff"session","demo","id","run","frame","label","extra"\r\n'
        for f in frames:
            f["pairVerified"] = f["breakBefore"] = None
        a, b = "demo,true,F0001,A01,1,轻微发软,x\r\n", "demo,true,F0002,B01,1,无法判断,y\r\n"
        check_csv((header + b + a).encode(), s, frames)
        for rows in (a, a+a, a+b+b, a+b.replace("无法判断", "严格清晰"),
                     a.replace("A01", "A02")+b, a+b.replace("true", "false")):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                check_csv((header + rows).encode(), s, frames)

    def test_browser_flags(self):
        s, _, _, frames = score(*session(A01=[1], B01=[1]))
        raw = ("session,demo,id,run,frame,label,pairVerified,breakBefore\n"
               "demo,true,F0001,A01,1,轻微发软,true,false\n"
               "demo,true,F0002,B01,1,轻微发软,true,false\n").encode()
        check_csv(raw, s, frames)
        frames[0]["breakBefore"] = True
        with self.assertRaises(ValueError):
            check_csv(raw, s, frames)
