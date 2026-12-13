"""Sampling, attribution of failures and paired-count checks for Bath USAF."""

import csv
import json
import unittest

import numpy as np

from afnight import reblur_bath as bath


ARCHIVE = bath.HERE.parents[2] / "private/night/focusstack/USAF.zip"


def read_csv(name):
    with (bath.HERE / (name+".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class BathGrid(unittest.TestCase):
    def test_frozen_levels_exclude_reference(self):
        plan = bath.checked_plan()
        labels = [level for g in plan["groups"].values() for level in g]
        self.assertEqual(sorted(labels), [i for i in range(1, 21) if i != 15])
        self.assertEqual(plan["groups"]["near"], [14, 16])
        self.assertEqual(plan["groups"]["far"], [10, 11, 19, 20])
        self.assertEqual(bath.source.STAGES[13:16], (1784, 1834, 1884))

    def test_grid_has_common_nominal_centers(self):
        grid = bath.checked_plan()["grid"]
        base = bath.centers((616, 820), grid)
        self.assertEqual(len(set(base)), 391)
        self.assertEqual((base[0], base[195], base[-1]), ((34, 34), (410, 308), (786, 582)))
        for factor in (2, 4):
            self.assertEqual(bath.centers((616*factor, 820*factor), grid),
                             [(x*factor, y*factor) for x, y in base])
        sd = bath.centers((624, 832), grid)
        for (x, y), (u, v) in zip(base, sd, strict=True):
            self.assertLessEqual(abs(x*832/820-u), .5)
            self.assertLessEqual(abs(y*624/616-v), .5)
        image = np.zeros((624, 832), np.uint8)
        self.assertTrue(all(bath.patch(image, xy).shape == (68, 68) for xy in sd))

    def test_block_means_round_once(self):
        x = np.arange(64, dtype=np.uint8).reshape(8, 8)
        x[0, 0] += 1
        for m in (1, 2, 4):
            target = [[round(x[i:i+m, j:j+m].mean()) for j in range(0, 8, m)]
                      for i in range(0, 8, m)]
            out = bath.reduce_blocks(x, m)
            np.testing.assert_array_equal(out, target)
            self.assertEqual(out.dtype, np.uint8)
        with self.assertRaises(ValueError):
            bath.reduce_blocks(x, 3)

    def test_unknowns_retained_and_ties_fail(self):
        self.assertIsNone(bath.half_drop(0, 0))
        self.assertEqual(bath.half_drop(12, 6), 1)
        self.assertEqual(bath.half_drop(12, 6.01), 0)
        row = dict(shape="unknown", reason="texture", dx=None, dy=None, t_drop=None)
        count = bath.counts([row, dict(row, shape="line", reason="ok", t_drop=1)])
        self.assertEqual((count["n"], count["unknown"], count["t_unknown"]), (2, 1, 1))
        a = dict(n=10, round=1, none=6)
        self.assertEqual(bath.direction(a, dict(n=20, round=2, none=6)), "fail")
        self.assertEqual(bath.direction(a, dict(n=20, round=3, none=6)), "pass")
        self.assertEqual(bath.direction(a, dict(n=20, round=3, none=12)), "fail")
        self.assertEqual(bath.direction(a, dict(n=0)), "unevaluable")
        with self.assertRaises(ValueError):
            bath.summarize([], bath.checked_plan())


class BathResults(unittest.TestCase):
    def test_denominators_and_transitions(self):
        plan = bath.checked_plan()
        groups = read_csv("summary")
        levels = read_csv("levels")
        cross = read_csv("transitions")
        self.assertEqual((len(groups), len(levels), len(cross)), (32, 152, 32))
        self.assertFalse(any(r["level"] == "15" for r in levels))
        for g in groups:
            pairs = [r for r in levels if all(r[k] == g[k] for k in ("cohort", "scale", "group"))]
            self.assertEqual([int(r["level"]) for r in pairs], plan["groups"][g["group"]])
            n = (391 if g["cohort"] == "all" else 29) * len(pairs)
            self.assertEqual(int(g["n"]), n)
            self.assertEqual(sum(int(g[k]) for k in bath.SHAPES), n)
            self.assertEqual(sum(int(g["u_"+k]) for k in bath.REASONS), int(g["unknown"]))
            for key in (*bath.SHAPES, "t_drop", "t_unknown", "shift_n"):
                self.assertEqual(sum(int(r[key]) for r in pairs), int(g[key]))
            matrix = [r for r in cross if r["cohort"] == g["cohort"] and r["group"] == g["group"]]
            for s in bath.SHAPES:
                if g["scale"] == "HD":
                    row = next(r for r in matrix if r["hd"] == s)
                    self.assertEqual(sum(int(row["hd4_"+k]) for k in bath.SHAPES), int(g[s]))
                if g["scale"] == "HD4":
                    self.assertEqual(sum(int(r["hd4_"+s]) for r in matrix), int(g[s]))

    @unittest.skipUnless(ARCHIVE.is_file(), "本地未提供 USAF.zip")
    def test_real_archive_replay(self):
        bath.reblur.cv2.setNumThreads(1)
        plan = bath.checked_plan()
        with bath.source.archive(ARCHIVE) as z:
            rows = list(bath.measure(z, plan))
        tables, check = bath.summarize(rows, plan)
        self.assertEqual(check, json.loads((bath.HERE / "check.json").read_text("utf-8")))
        for name, data in tables.items():
            as_csv = [{k: str(v) for k, v in r.items()} for r in data]
            self.assertEqual(as_csv, read_csv(name))


if __name__ == "__main__":
    unittest.main()
