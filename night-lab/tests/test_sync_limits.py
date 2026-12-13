"""Synthetic checks only. No device or recorded files required."""
import csv
from dataclasses import replace
from itertools import product
import unittest

from afnight import sync_limits as s


class LimitsTests(unittest.TestCase):
    def test_exact_mixed_edge(self):
        slot = s.schedule(s.BASE, 44)
        self.assertEqual(s.direct(slot, s.MS, s.MS), 0)
        self.assertIsNone(s.direct(slot, s.MS-1, s.MS))
        self.assertEqual(s.direct(slot, 49*s.MS, s.MS), 0)
        self.assertIsNone(s.direct(slot, 49*s.MS+1, s.MS))
        self.assertEqual(s.direct(slot, 51*s.MS, s.MS), 1)

    def test_panel_quantization_and_skips(self):
        c = replace(s.BASE, hz=75)
        widths = [s.schedule(c, i).duration for i in range(4)]
        self.assertEqual(sum(widths), 200*s.MS)
        self.assertEqual(set(widths), {3*s.times(75), 4*s.times(75)})
        late = replace(s.BASE, browser="late")
        self.assertEqual(s.schedule(late, 40).duration, 4*s.times(60))
        skipped = replace(s.BASE, browser="skip")
        slot = s.schedule(skipped, 40)
        self.assertEqual(slot.duration, 100*s.MS)
        self.assertEqual(s.direct(slot, 103*s.MS, s.MS), 2)
        self.assertEqual(s.witnesses(slot, skipped, 3*s.MS)[2], "neighbour")

    def test_unknowns_never_join_the_guards(self):
        slot = s.schedule(s.BASE, 40)
        # Direct time zero is a mixed code. Discarding the mixed frame is unsafe.
        first, group, why = s.witnesses(slot, s.BASE, 0)
        self.assertTrue(first)
        self.assertFalse(group)
        self.assertEqual(why, "neighbour")
        self.assertEqual(s.witnesses(slot, s.BASE, 5*s.MS)[2], "")

    def test_recorded_loss_and_unflagged_loss(self):
        slot = s.schedule(s.BASE, 40)
        seen = s.witnesses(slot, replace(s.BASE, drop="flagged"), 3*s.MS)
        hidden = s.witnesses(slot, replace(s.BASE, drop="hidden"), 3*s.MS)
        self.assertEqual(seen[2], "loss")
        self.assertEqual(seen[0], hidden[0])
        self.assertEqual(hidden[2], "")
        self.assertEqual(hidden[1][1]-hidden[1][0], 2*s.times(s.BASE.phone))

    def test_all_guard_strings(self):
        for n in range(3, 9):
            for labels in product("GRU", repeat=n):
                got = s.classify(labels)
                expect = labels[0] if set(labels) in ({"G"}, {"R"}) else None
                self.assertEqual(got if got in ("G","R") else None, expect)

    def test_camera_integration_differs_from_center(self):
        e = ("R", 1, 5)
        self.assertEqual(s.state(e, 0, 0), "G")
        self.assertEqual(s.state(e, 0, 1), "G")
        self.assertEqual(s.state(e, 0, 2), "U")
        self.assertEqual(s.state(e, 3, 2), "R")
        self.assertEqual(s.state(e, 5, 0), "G")
        self.assertEqual(s.state(("U", 1, 5), 3, 1), "U")

    def test_hand_placed_witnesses(self):
        rows = {r["case"]: r for r in s.examples()}
        change = rows["first_only"]
        self.assertEqual((change["first"],change["guard"],change["midpoint"]), ("G","change","R"))
        for k in ("invisible_red", "invisible_black", "skew_change", "window_edge"):
            self.assertEqual(rows[k]["guard"], "G")
            self.assertNotEqual(rows[k]["whole"], "G")
        self.assertEqual(rows["invisible_red"]["lcd_relative_ms"], "-60 -20 20 60")
        self.assertEqual(rows["invisible_red"]["midpoint"], "R")
        self.assertEqual(rows["invisible_black"]["midpoint"], "U")
        self.assertEqual(rows["window_edge"]["midpoint"], "G")

    def test_bracket_and_single_sample_bounds(self):
        slot = s.schedule(s.BASE, 40)
        self.assertEqual(s.theoretical(slot,s.BASE), (47*s.MS, s.SEC//120))
        self.assertEqual(s.theoretical(slot,s.SKEW), (61*s.MS, 11*s.MS))
        # Touch both ends with perfectly clean code, getting equality for first.
        first, group, reason = s.witnesses(slot, s.BASE, s.MS)
        self.assertFalse(reason)
        self.assertEqual(48*s.MS-first[0], 47*s.MS)
        self.assertLessEqual(min(abs(t-48*s.MS) for t in group), s.SEC//120)

    def test_baseline_by_area(self):
        first, guard = s.simulate(s.BASE)
        self.assertEqual(first["n"], 5000)
        self.assertEqual(first["G"], 4600)  # 4 ms out of 50 fail.
        self.assertEqual(guard["G"], 4048)  # lose another 2 ms out of 16 2/3.
        self.assertEqual(guard["G_window_error"], 0)
        self.assertEqual(guard["green_refused"], guard["refused"])

    def test_small_grid_changes(self):
        # The geometry passes single transitions if scan offsets match.
        aligned = s.simulate(replace(s.FALL, grid=10))
        self.assertGreater(aligned[0]["G_mid_error"], 0)
        self.assertEqual(aligned[1]["G_window_error"], 0)
        self.assertGreater(s.simulate(replace(s.SKEW, grid=10))[1]["G_mid_error"], 0)
        self.assertGreater(s.simulate(replace(s.GAP, phone=30, grid=10))[1]["G_mid_error"], 0)

    def test_interval_union_against_half_unit_grid(self):
        from afnight.sync_limits_interval import uncovered
        for centers in product((-9, -3, 0, 2, 7), repeat=3):
            for half in (1, 2, 6):
                count = sum(all(abs(t+0.5-c) > half for c in centers) for t in range(-5,5))
                self.assertEqual(uncovered(5, half, centers), count)

    def test_interval_filter_and_conditioning(self):
        from afnight.sync_limits_interval import integrate
        first, guard = integrate(replace(s.GAP, phone=30), 50)
        self.assertLess(guard["G_mid_error_pct_all"], first["G_mid_error_pct_all"])
        self.assertGreater(guard["mid_pct_of_G"], first["mid_pct_of_G"])
        self.assertEqual(list(integrate(s.GAP, 50))[1]["window_pct_of_G"], 0)

    def test_optional_board_consistency(self):
        import json
        from pathlib import Path
        import shutil
        import subprocess
        node = shutil.which("node")
        board = s.OUT.parent/"sync"/"board.js"
        if not node or not board.is_file():
            self.skipTest("Optional comparison requires Node.js and the companion board")
        # Check the user-facing parser as well as the guarded rule, with unused
        # U marks on the outside of both neighbouring slots.
        script = r"""
const a=require(process.argv[1]);
const lines=JSON.parse(require("fs").readFileSync(0, "utf8"));
const num=n=>a.number("01",n);
const run=(s,after=41,ok=true)=>a.analyze(
  num(39)+" U"+s[0]+"\n"+num(40)+" "+s.slice(1,-1)+"\n"+num(after)+" "+s.at(-1)+"U",
  "PHOTO "+num(40)+" U", ok).rows[0].match;
console.log(JSON.stringify([...lines.map(s=>run(s)),run("GGG",42),run("GGG",41,false)]));
"""
        labels = ["".join(v) for n in range(3,9) for v in product("GRU",repeat=n)]
        expected = [s.classify(l) if s.classify(l) in ("G","R") else "U" for l in labels]
        task = subprocess.run([node, "-e", script, str(Path(board).resolve())],
                              input=json.dumps(labels), capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(task.stdout), expected+["U","U"])

    def test_published_partition_and_subset(self):
        with (s.OUT/"results.csv").open(encoding="utf8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 2*len(s.CASES))
        for c, first, guard in zip(s.CASES, rows[::2], rows[1::2]):
            for rule, r in (("first", first), ("guard", guard)):
                self.assertEqual((r["case"],r["rule"]), (c.id,rule))
                unknown = sum(int(r[k]) for k in ("photo","missing","neighbour","loss","obscured","change"))
                self.assertEqual(unknown, int(r["refused"]))
                self.assertEqual(unknown+int(r["G"])+int(r["R"]), int(r["n"]))
                self.assertLessEqual(int(r["G_mid_error"]), int(r["G_window_error"]))
                self.assertLessEqual(int(r["G_window_error"]), int(r["G"]))
                if r["bound_ms"]:
                    self.assertLessEqual(float(r["max_nearest_ms"]), float(r["bound_ms"]))
            for key in ("G", "R", "G_mid_error", "G_window_error"):
                self.assertLessEqual(int(guard[key]), int(first[key]))


if __name__ == "__main__":
    unittest.main()
