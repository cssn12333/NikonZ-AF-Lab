"""Word-level controls. No gallery media, network, or ExifTool required."""
from itertools import permutations
from statistics import mean, pvariance
import unittest

from afnight import word as w
from afnight.word_other import inspect


def frame(n=149, bits=1 << 149, key="synthetic", source="A", value76=None):
    data = bytearray(80)
    data[:4] = b"0402"
    data[5] = 197
    data[8:10] = n.to_bytes(2, "little")
    data[76:78] = (n if value76 is None else value76).to_bytes(2, "little")
    data[10:48] = bits.to_bytes(38, "little")
    return w.Frame(key, source, bytes(data), "AF-S", 1)


class TestWord(unittest.TestCase):
    def test_independent_offsets_endian_and_bounds(self):
        r = frame(1, value76=298)
        self.assertEqual(w.PRIMARY.predict(r), (1, 0))
        self.assertEqual(w.Transform(76).predict(r), (22, 12))
        self.assertEqual(w.Transform(order="big").predict(r), (3, 11))
        self.assertIsNone(w.Transform(base=1).predict(frame(0)))
        self.assertIsNone(w.PRIMARY.predict(frame(299)))
        self.assertEqual(w.Transform(base=1).predict(frame(299)), (22, 12))
        with self.assertRaises(ValueError):
            r.word(6)

    def test_bijective_traversals_and_flips(self):
        self.assertEqual(len(w.RULES), 64)
        for rule in w.RULES:
            if rule.order == "big":
                continue
            grid = {rule.predict(frame(i+rule.base)) for i in range(w.N)}
            self.assertEqual(len(grid), w.N)
            self.assertNotIn(None, grid)
        self.assertEqual(w.Transform(traversal="column").predict(frame(13)), (1, 0))
        self.assertEqual(w.Transform(flip_x=True).predict(frame(0)), (22, 0))
        self.assertEqual(w.Transform(flip_y=True).predict(frame(0)), (0, 12))

    def test_padding_and_empty_not_points(self):
        for bits in (0, 1 << 299, (1 << 303)+1):
            with self.assertRaises(ValueError):
                frame(bits=bits)
        with self.assertRaises(ValueError):
            w.Frame("", "", bytes(80), "", 1)

    def test_hole_and_boundary(self):
        bits = sum(1 << (y*23+x) for y in range(5) for x in range(5))
        g = w.Region(bits)
        self.assertEqual(g.distances((2, 2)), (0., 0., 2., 2))
        g = w.Region(bits ^ (1 << 48))
        self.assertEqual(g.distances((2, 2)), (0., 1., 1., 2))
        self.assertEqual(g.distances((6, 2))[-1], -2)
        self.assertIn((0, 0), g.boundary)
        self.assertEqual(len(g.possible_centers()), 9)

    def test_unique_center_and_invalid_window(self):
        reg = w.Region(1 | (1 << (6*23+6)))
        self.assertEqual(reg.possible_centers(), {(3, 3)})
        self.assertTrue(reg.fits((3, 3)))
        self.assertFalse(reg.fits(None))
        self.assertFalse(reg.fits((4, 3)))
        self.assertFalse(w.Region(1 | 128).possible_centers())

    def test_permutation_moments_match_enumeration(self):
        matrix = [[1., .5, 0., 0.], [1., 0., 1., 1.], [0., 1., 1., .5], [1., 0., 1., 0.]]
        values = []
        other = []
        for perm in permutations(range(4)):
            score = sum(matrix[i][j] for i, j in enumerate(perm))
            values.append(score)
            if all(i != j for i, j in enumerate(perm)):
                other.append(score)
        avg, var, mismatch = w.permutation(matrix)
        self.assertAlmostEqual(avg, mean(values))
        self.assertAlmostEqual(var, pvariance(values))
        self.assertAlmostEqual(mismatch, mean(other))
        self.assertEqual(w.permutation([[1]]), (1., 0., None))
        with self.assertRaises(ValueError):
            w.permutation([[1, 2]])

    def test_mask_disagreement_and_no_between_source_shuffle(self):
        rows = [frame(key="a"), frame(148, key="b"), frame(4, 16, key="c", source="B")]
        b = w.baseline("all", rows, "member", collapse=True)
        self.assertEqual((b["n"], b["observed"], b["shuffled"]), (2, 1.5, 1.5))
        self.assertEqual(b["different_n"], 0)
        self.assertIsNone(b["different"])

    def test_invalid_prediction_stays_in_denominator(self):
        result = w.describe([w.Region(1), w.Region(1)], [(0, 0), None])
        self.assertEqual((result["n"], result["valid"], result["hits"]), (2, 1, 1))

    def test_transfer_reports_all_ties(self):
        rows = [frame(149, (1 << w.N)-1), frame(23, 1 << 23, source="B")]
        result = w.crosses(rows)
        held = next(r for r in result if r["source"] == "B" and r["offset"] == 8)
        self.assertEqual((held["tied"], held["test_min"], held["test_max"]), (16, 0, 1))

    def test_empty_other_camera_and_405_point_grid(self):
        b = bytearray(80)
        b[:4] = b"0400"
        b[5] = 197
        empty = inspect("NIKON Z 8", b)
        self.assertNotIn("member", empty)
        b[8:10] = (404).to_bytes(2, "little")
        b[10:61] = (1 << 404).to_bytes(51, "little")
        z8 = inspect("NIKON Z 8", b)
        self.assertTrue(z8["member"])
        self.assertFalse(z8["words_equal"])
        with self.assertRaises(ValueError):
            inspect("NIKON Z50_2", b)

    @unittest.skipUnless(w.FIXTURE.is_file(), "Needs sibling af-lab CC0 fixtures")
    def test_cc0_counterexample_survives_all_transforms(self):
        summary, tables = w.assess(w.load_cc())
        self.assertEqual(summary["bitmap"], 11)
        ex, = summary["exceptions"]
        self.assertEqual((ex["id"], ex["point"], ex["nearest"]), ("7742", "G12", 2.))
        self.assertEqual(ex["possible_hits"], [])
        self.assertEqual(len(ex["possible_points"]), 5)
        self.assertEqual(tables["groups"][0]["hits"], 10)
        self.assertEqual(tables["groups"][0]["fit7"], 11)
        self.assertEqual(tables["baseline"][0]["shuffled"], 7.)


if __name__ == "__main__":
    unittest.main()
