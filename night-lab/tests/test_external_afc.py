from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from afnight import external_afc as e

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "external-afc"


class TestOutdoor(unittest.TestCase):
    def compare(self, text):
        with TemporaryDirectory() as temp:
            csv = Path(temp) / "input.csv"
            csv.write_text(",".join(e.FIELDS)+"\n"+text, encoding="utf-8")
            return e.evaluate(csv, 1000, 2)

    def test_synthetic_direction_and_streak(self):
        s, t = e.evaluate(EXAMPLE / "synthetic.csv", 1200, 6)
        self.assertEqual(s, json.loads((EXAMPLE / "summary.json").read_text("utf-8")))
        self.assertGreater(s["pooled_pp"], 12)
        self.assertLess(s["mean_pair_pp"], -5)
        self.assertEqual(s["mean_best_pp"], 0)
        b2, b3 = [x for x in t["run.csv"] if x["arm"] == "B" and x["pair"] != "1"]
        self.assertEqual(b2["strict_all"], b3["strict_all"])
        self.assertEqual((b2["longest_non_strict"], b3["longest_non_strict"]), (4, 1))

    def test_first_tie_and_boundary(self):
        # A better grade later in the bin must not affect frame selection.
        stats = e.run([(1, 200, "F"), (2, 300, "S"), (3, 500, "S")], 1000, 2)
        self.assertEqual(stats["empty"], 0)
        self.assertEqual(stats["strict_all"], Fraction(2, 3))
        self.assertEqual(stats["yield_low"], Fraction(1, 2))
        with self.assertRaises(ValueError):
            e.run([(1, 1000, "S")], 1000, 2)

    def test_unknown_is_a_break(self):
        stats = e.run([(1, 1, "U"), (2, 300, "?"), (3, 850, "F")], 1000, 4)
        self.assertEqual(stats["longest_non_strict"], 1)
        self.assertEqual(stats["yield_high"], Fraction(1, 4))
        self.assertEqual(stats["usable_all"], Fraction(1, 3))

    def test_conservative_limits(self):
        s, _ = self.compare("P,1,A,1,100,?\nP,1,B,1,600,?\n")
        self.assertEqual((s["mean_worst_pp"], s["mean_best_pp"]), (-50, 50))

    def test_zero_capture_is_not_missing_run(self):
        s, _ = self.compare("P,1,A,,,NONE\nP,1,B,1,600,S\n")
        self.assertIsNone(s["pooled_pp"])
        self.assertEqual(s["comparable_frame_pairs"], 0)
        self.assertEqual(s["mean_yield_pp"], -50)
        with self.assertRaises(ValueError):
            self.compare("P,1,A,,,NONE\n")

    def test_bad_inputs(self):
        for content in ("P,1,A,1,12,S\nQ,1,B,1,30,S",
                        "P,1,A,1,10,S\nP,1,A,,,NONE\nP,1,B,,,NONE",
                        "P,1,A,1,20,S\nP,1,A,3,22,F\nP,1,B,,,NONE",
                        "P,1,A,1,20,S\nP,1,A,2,10,U\nP,1,B,,,NONE",
                        "P,1,A,1,10,X\nP,1,B,,,NONE"):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.compare(content)
        with self.assertRaises(ValueError):
            e.run([], 1000, 0)


if __name__ == "__main__":
    unittest.main()
