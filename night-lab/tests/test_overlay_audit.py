"""Synthetic display tests and independent replay against the CC0 fixtures."""
import json
import math
import re
import unittest
from unittest.mock import Mock

from afnight import overlay_audit as m


class OverlayTests(unittest.TestCase):
    def test_stage_from_safe_insets(self):
        width, height = 1600, 1172
        available = (width-2*12, height-76-88)
        factor = min(x/4032 for x in available)
        self.assertEqual(factor, .25)
        self.assertEqual((width-4032*factor)/2, 296)
        self.assertEqual(76 + (available[1]-4032*factor)/2, 76)
        # Column 10, row M, before any rounding or stroke width.
        expected = (296+(3024-2.5*260)/6, 76+(2016+5.5*286)/4,
                    296+(3024-1.5*260)/6, 76+(2016+6.5*286)/4)
        for a, b in zip(m.screen("M10"), expected, strict=True):
            self.assertAlmostEqual(a, b)
        self.assertEqual([m.side(m.screen(f"M{j}"), 800) for j in (10, 11, 12, 13)],
                         ["A", "A", "cross", "B"])

    def test_box_and_clip_guards(self):
        for size, expected in [((6048, 4032), (1984, 2302)), ((3984, 2656), (952, 1614))]:
            l, t, r, b = m.box("H8", size)
            self.assertAlmostEqual((l+r)*size[0]/2, expected[0])
            self.assertAlmostEqual((t+b)*size[1]/2, expected[1])
        with self.assertRaises(ValueError):
            m.box("A1", (3984, 2656))
        with self.assertRaises(ValueError):
            m.box("H8", (1600, 1067))
        self.assertEqual(m.side((0, 0, 10, 1), 10), "A")
        self.assertEqual(m.side((10, 0, 20, 1), 10), "B")

    def test_unverified_source_rejected_before_parsing(self):
        path = Mock()
        path.read_bytes.return_value = b"invalid source syntax!"
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            m.pinned_decoder(path)

    def test_swipe_table_against_page_points(self):
        # Runs even without the sibling project. The page carries the two lists.
        html = (m.BASE/"swipe.html").read_text("utf8")
        payload = json.loads(re.search(r'id="fixture">(.*?)</script>', html)[1])
        records = [m.Shot(i, b"", (4032, 4032), tuple(payload[str(i)].split())) for i in (7744, 7740)]
        a, b = records
        self.assertEqual([len(a.points), len(b.points), len(set(a.points)&set(b.points))], [35, 39, 32])
        self.assertEqual(m.table(list(m.layers(a, b))), (m.BASE/"layers.csv").read_text("utf8"))
        row = m.swipe(a, b, 50)
        self.assertEqual((row["over_A"], row["crossing"], row["over_B"]), (12, 6, 21))
        self.assertEqual(row["B_only_over_A"], "M10 M11")
        self.assertEqual(row["A_only_on_left"], "G10 G11")
        self.assertEqual(m.swipe(b, a, 50)["B_only_over_A"], row["A_only_on_left"])
        self.assertEqual(m.swipe(a, b, 97)["B_only_over_A"], "K16 L15 L16 M10 M11 M12 M13")
        self.assertEqual(m.swipe(a, b, 3)["over_A"], 0)
        for p in range(3, 98):
            for ref, cur in ((a, a), (b, b), (a, b), (b, a)):
                s = m.swipe(ref, cur, p)
                self.assertEqual(s["over_A"]+s["crossing"]+s["over_B"], len(cur.points))
                if ref is cur:
                    self.assertFalse(s["B_only_over_A"] or s["A_only_on_left"])

    def test_square_ambiguity_and_non_square_control(self):
        square, fx = (m.Shot(7740, b"", (4032, 4032), ("M12",)),
                      m.Shot(7745, b"", (6048, 4032), ("H8",)))
        rows = list(m.turns({7740: square, 7745: fx}))
        self.assertEqual(len(rows), 6)
        self.assertEqual([i for i, row in enumerate(rows) if float(row["distance"])], [1])
        self.assertEqual((rows[1]["x"], rows[1]["y"]), (300, 2016))
        self.assertAlmostEqual(float(rows[1]["distance"]), 1716*math.sqrt(2), places=6)
        self.assertEqual((rows[-1]["x"], rows[-1]["y"]), (1730, 1984))

    @unittest.skipUnless(m.CASES.is_file(), "needs the sibling af-lab Z5II fixtures")
    def test_all_public_inputs_and_outputs(self):
        shots = m.fixtures()
        verified = json.loads((m.BASE/"verified.json").read_text("utf8"))
        self.assertEqual(verified["metadata_sha256"], m.METADATA)
        self.assertEqual(verified["metadata_commit"], m.COMMIT)
        self.assertEqual(sum(len(s.points) for s in shots.values()), 287)
        self.assertEqual(verified["real_rectangles"], 287)
        for name, text in m.render(shots).items():
            self.assertEqual(text, (m.BASE/name).read_text("utf8"))
        # A decoder returning the right number but wrong coordinates must fail.
        def wrong(path, size, meta):
            count = int.from_bytes(meta["af_info2"][10:48], "little").bit_count()
            return [(0., 0., 1., 1.)]*count, None
        with self.assertRaisesRegex(ValueError, "Box mismatch"):
            m.check_upstream(shots, wrong)


if __name__ == "__main__":
    unittest.main()
