"""Independent arithmetic controls for Sift v0.15.2, Z5II and orientation 1 only."""
from collections import Counter
import csv
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "examples/sift/cases.csv"
FIXTURE = ROOT.parent / "af-lab/examples/z5/fixtures.json"


def grid(label):
    row, col = ord(label[0])-65, int(label[1:])-1
    if not (0 <= col < 23 and 0 <= row < 13):
        raise ValueError(label)
    return 3024+(col-11)*260, 2016+(row-6)*290, 208, 208


def project(rect, width, height, centered=False):
    """Pixel edges before clamp and visible edges, not a prediction of NX Studio."""
    x, y, w, h = rect
    if centered or 16 <= width < 6048*.98:
        cx, cy = x-F(6048-width, 2), y-F(4032-height, 2)
    else:
        cx, cy = F(x*width, 6048), F(y*height, 4032)
        w, h = F(w*width, 6048), F(h*height, 4032)
    edges = (cx-w/2, cy-h/2, cx+w/2, cy+h/2)
    l, t, r, b = edges
    visible = (max(l, 0), max(t, 0), min(width, r), min(height, b))
    return (cx, cy), edges, visible if visible[2] > visible[0] and visible[3] > visible[1] else None


def examples():
    for case, label, width, height, rect in (
        ("7736+7741", "J12", 6048, 3400, grid("J12")),
        ("7740", "M12", 4032, 4032, grid("M12")),
        ("synthetic_height_only", "M12", 6048, 3400, grid("M12")),
        ("OP-01", "Single", 6048, 4032, (2762, 2016, 293, 316)),
        ("OP-41", "Single", 6048, 4032, (2762, 1448, 293, 316)),
        ("synthetic_height_only", "Single", 6048, 3400, (2762, 1448, 293, 316)),
    ):
        for alt in (False, True):
            center, edges, clipped = project(rect, width, height, alt)
            yield [case, label, width, height, "center_crop" if alt else "sift_0.15.2",
                   *(round(float(v), 5) for v in (*center, *edges, *clipped))]


def export(path):
    with Path(path).open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["source", "point", "width", "height", "formula", "cx", "cy",
                         "left", "top", "right", "bottom", "visible_left", "visible_top",
                         "visible_right", "visible_bottom"])
        writer.writerows(examples())


class TestSift(unittest.TestCase):
    @unittest.skipUnless(FIXTURE.is_file(), "Needs sibling af-lab CC0 fixtures")
    def test_which_points_are_real(self):
        photos = {}
        with (ROOT/"examples/geometry/photos.csv").open(encoding="utf-8") as f:
            for p in csv.DictReader(f):
                photos[int(p["id"])] = (int(p["w"]), int(p["h"]))
        m12, wide, counts = [], [], Counter()
        for case in json.loads(FIXTURE.read_text("utf-8"))["cases"]:
            key = case["id"]
            af = bytes.fromhex(case["af_info2_hex"])
            self.assertEqual(sha256(af).hexdigest(), case["af_info2_sha256"])
            self.assertEqual((af[:4], af[7], af[62:74], case["orientation"]),
                             (b"0402", 0, bytes(12), 1))
            bits = int.from_bytes(af[10:48], "little")
            if bits & (1 << (12*23+11)):
                m12.append(key)
            if photos[key] == (6048, 3400):
                wide.append(key)
                self.assertTrue(bits & (1 << (9*23+11)))
                counts.update(i//23 for i in range(299) if bits & (1 << i))
        self.assertEqual(m12, [7740])
        self.assertEqual(photos[7740], (4032, 4032))
        self.assertEqual(sorted(wide), [7736, 7741])
        self.assertEqual(counts, {6: 13, 7: 14, 8: 14, 9: 14})

    def test_height_only_j12(self):
        p, box, visible = project(grid("J12"), 6048, 3400)
        self.assertAlmostEqual(float(p[1]), 2433.63095, places=5)
        self.assertEqual(box, visible)
        self.assertEqual(project(grid("J12"), 6048, 3400, True)[0], (3024, 2570))

    def test_real_square_and_hypothetical_wide_m12(self):
        p, rect, visible = project(grid("M12"), 4032, 4032)
        self.assertEqual(p, (2016, 3756))
        self.assertEqual(rect, (1912, 3652, 2120, 3860))
        self.assertEqual(visible, rect)
        p, rect, visible = project(grid("M12"), 6048, 3400, True)
        self.assertEqual(p, (3024, 3440))
        self.assertEqual(visible, (2920, 3336, 3128, 3400))
        self.assertLess(project(grid("M12"), 6048, 3400)[1][3], 3400)

    def test_single_preserves_direct_coordinates(self):
        self.assertEqual(project((2762, 2016, 293, 316), 6048, 4032)[1],
                         (2615.5, 1858, 2908.5, 2174))
        self.assertEqual(project((2762, 1448, 293, 316), 6048, 3400, True)[0], (2762, 1132))

    def test_table(self):
        with CASES.open(encoding="utf-8") as f:
            catalog = list(csv.reader(f))[1:]
        self.assertEqual(catalog, [list(map(str, line)) for line in examples()])


if __name__ == "__main__":
    unittest.main()
