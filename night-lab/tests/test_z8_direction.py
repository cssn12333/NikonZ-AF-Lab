import itertools
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from afnight import z8_direction as z

DATA = Path(__file__).resolve().parents[2] / "private" / "data" / "z8"


def frame(i, **changes):
    base = dict.fromkeys(z.MATCH, "1")
    base.update(burst_id="B", frame_in_burst=str(i), shutter_count=str(100+i),
                dma_fallback_flag="0", hw_lens_enc_clean=str(15*i),
                box_tenengrad="12.34", frame_phase="STEADY_VALID", focus_result="1")
    return {**base, **changes}


class DirectionTests(unittest.TestCase):
    def test_threshold_inclusive(self):
        edges = z.edges([frame(0), frame(1, box_tenengrad="24.68"), frame(2)])
        self.assertEqual([e.direction() for e in edges], [1, -1])
        self.assertEqual(z.counts(edges)["ud"], 1)
        self.assertEqual(z.counts(edges, 3)["events"], 0)
        self.assertEqual(z.Edge("B", 0, 0, 2, 3).direction(1.5), 1)

    def test_filter_before_chaining(self):
        for field in (*z.MATCH, "focus_result", "dma_fallback_flag", "hw_lens_enc_clean",
                      "frame_phase", "box_tenengrad"):
            bad = frame(1, **{field: ""})
            rows = [frame(0), bad, frame(2), frame(3, box_tenengrad="1")]
            pairs = z.edges(rows)
            self.assertEqual([e.start for e in pairs if e.left and e.right], [2], field)
        with self.assertRaises(ValueError):
            z.edges([frame(0), frame(2)])
        with self.assertRaises(ValueError):
            z.edges([frame(0), frame(1, shutter_count="105")])

    def test_motifs_and_no_bridging(self):
        rows = [z.Edge("B", i, 10, a, b) for i, (a, b) in enumerate(
            itertools.pairwise([10, 4, 10, 11, 2, 9, 4]))]
        rows += [z.Edge("B", 7, 1, 5, 10), z.Edge("C", 8, -1, 10, 4)]
        stats = z.counts(rows)
        self.assertEqual((stats["du"], stats["du_close_endpoints"], stats["longer"]), (1, 1, 1))
        self.assertEqual((stats["du_links"], stats["ud_links"]), (2, 1))
        self.assertEqual((stats["events"], stats["clusters"], stats["event_frames"]), (7, 4, 11))

    def test_equal_burst_weights(self):
        rows = [z.Edge("B", 0, 10, 20, 10), z.Edge("B", 1, -2, 10, 11),
                z.Edge("C", 0, 0, 10, 20), z.Edge("C", 1, 10, 20, 21),
                z.Edge("C", 2, 10, 21, 22), z.Edge("D", 0, 11, 20, 50)]
        r = z.contrast(rows)
        self.assertEqual((r["comparable"], r["higher"], r["lower"]), (2, 1, 1))
        self.assertEqual(r["equal_burst_pp"], 0)
        self.assertEqual(z.contrast(rows, name="down")["equal_burst_pp"], 50)
        self.assertIsNone(z.contrast(rows[:1])["pooled_pp"])
        self.assertIsNone(z.contrast(rows[:2])["loo_min_pp"])

    def test_common_centers_and_lag_direction(self):
        segments = z.chains([z.Edge("B", i, i+10, 10, 25) for i in (0, 1, 2, 4, 5)])
        for lag, expected in ((1, 10), (0, 11), (-1, 12)):
            only, = z.align(segments, 1, lag)
            self.assertEqual((only.start, only.delta), (1, expected))
        self.assertEqual(z.align(segments, 2, 0), [])
        with self.assertRaises(ValueError):
            z.align(segments, 1, 2)

    def test_rotations_match_enumeration(self):
        steps = [[1, 0, 1], [1, 0, 0, 0], [1]]
        hits = [[1, 1, 0], [1, 0, 0, 1], [1]]
        segments = [[z.Edge(str(k), i, 10*x, 1, 1+hits[k][i]) for i, x in enumerate(s)]
                    for k, s in enumerate(steps)]
        hist = []
        for offsets in itertools.product(range(3), range(4), range(1)):
            hist.append(sum(a*b for s, g, i in zip(steps, hits, offsets)
                            for a, b in zip(s[i:]+s[:i], g)))
        r = z.rotations(segments)
        self.assertEqual(r["observed"], hist[0])
        self.assertEqual(r["variable"], 2)
        self.assertEqual(r["fraction_ge"], sum(x >= hist[0] for x in hist)/len(hist))
        self.assertEqual(int(r["count_all"]), len(hist))
        self.assertEqual(r["expected"], round(sum(hist)/len(hist), 5))

    def test_all_tied_third_choices(self):
        removed = z.top_deletions(dict(B=6, A=8, C=5, D=5, E=5, F=1))
        self.assertEqual(removed, [("A", "B", k) for k in "CDE"])

    def test_bad_hash_rejected(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "frames_cleaned.csv").write_bytes(b"x")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                z.pinned(directory)

    @unittest.skipUnless(all((DATA / k).is_file() for k in z.PINS), "缺少本地固定数据")
    def test_pinned_aggregate(self):
        summary, tables = z.compute(DATA)
        r = next(x for x in summary["thresholds"] if x["ratio"] == 2)
        self.assertEqual([r[k] for k in ("n", "down", "up", "clusters", "du", "hit_bursts")],
                         [699, 27, 28, 46, 5, 17])
        self.assertEqual(summary["signs"]["all"]["opposite_event"], 51)
        for row in summary["rotations"]:
            self.assertEqual(row["observed"], {"any": 53, "down": 26, "up": 27}[row["outcome"]])
        for row in tables["neighbors.csv"]:
            self.assertEqual(row["n"], sum(row[k] for k in ("prior_only", "later_only", "both", "neither")))
        for grid, exp in (("eligible", [4, 8, 6]), ("readable", [33, 50, 33])):
            self.assertEqual([row["high_y"] for row in tables["lags.csv"]
                              if row["grid"] == grid and row["radius"] == 1 and row["outcome"] == "any"], exp)
        ET.fromstring(z.chart(summary, tables))


if __name__ == "__main__":
    unittest.main()
