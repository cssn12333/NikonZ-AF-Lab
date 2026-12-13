"""Real CC0 masks, independent one-bit patterns, and geometry controls."""

import copy
from io import BytesIO
import struct
import unittest
from unittest.mock import Mock

from aflab.z5 import audit_case, centers, decode_bitmap, label, load_cases, orient, summarize
from aflab.z5_source import read_header


def single_bit(index):
    blob = bytearray(80)
    blob[:4] = b"0402"
    blob[5] = 197
    blob[10 + index // 8] |= 1 << (index % 8)
    return blob


class MaskTests(unittest.TestCase):
    def test_all_299_indices(self):
        for i in range(299):
            self.assertEqual(decode_bitmap(single_bit(i)), [i])
        self.assertEqual(list(map(label, [0, 22, 23, 149, 168, 298])),
                         ["A1", "A23", "B1", "G12", "H8", "M23"])

    def test_empty_does_not_create_focus_location(self):
        af = single_bit(0)
        af[10] = 0
        af[74] = 1
        self.assertEqual(decode_bitmap(af), [])
        af[5] = 207
        self.assertEqual(decode_bitmap(af), [])

    def test_reject_other_layouts_and_padding(self):
        for off, val in [(3, 49), (5, 193), (7, 1), (7, 255), (47, 8)]:
            af = single_bit(0)
            af[off] = val
            with self.assertRaises(ValueError):
                decode_bitmap(af)
        with self.assertRaises(ValueError):
            decode_bitmap(single_bit(0)[:-1])

    def test_header_uses_ifds_not_first_string(self):
        # Includes a version decoy in the outer header. All offsets are synthetic.
        data = bytearray(288)
        for base in (0, 128):
            struct.pack_into("<2sHIH", data, base, b"II", 42, 8, 3)
        struct.pack_into("<HHII", data, 10, 0x110, 2, 11, 56)
        struct.pack_into("<HHII", data, 22, 0x112, 3, 1, 6)
        struct.pack_into("<HHII", data, 34, 0x8769, 4, 1, 80)
        data[50:54] = b"0402"
        data[56:67] = b"NIKON Z5_2\0"
        struct.pack_into("<HHHII", data, 80, 1, 0x927C, 7, 170, 118)
        data[118:125] = b"Nikon\0\2"
        struct.pack_into("<HHII", data, 138, 0xB7, 7, 80, 80)
        struct.pack_into("<HHII", data, 150, 0x1B, 3, 7, 52)
        struct.pack_into("<HHII", data, 162, 7, 2, 7, 68)
        data[196:203] = b"AF-A  \0"
        data[208:] = single_bit(168)
        path = Mock()
        path.open.return_value = BytesIO(data)
        sample = read_header(path)
        self.assertEqual(sample["orientation"], 6)
        self.assertEqual(sample["focus_mode"], "AF-A")
        self.assertEqual(sample["af_info2_hex"], single_bit(168).hex())
        path.open.return_value = BytesIO(data[:-1])
        with self.assertRaises(ValueError):
            read_header(path)


class GridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c["id"]: c for c in load_cases()}
        cls.frames = []
        cls.points = []
        for c in cls.cases.values():
            frame, points = audit_case(c)
            cls.frames.append(frame)
            cls.points.extend(points)

    def test_reference_counts_and_unmapped_words(self):
        self.assertEqual([f["point_count"] for f in self.frames],
                         [28, 28, 21, 17, 39, 27, 18, 23, 35, 24, 27])
        self.assertEqual(len(self.points), 287)
        self.assertEqual(len({p["index"] for p in self.points}), 65)
        self.assertTrue(all(f["word8"] == f["word76"] for f in self.frames))
        self.assertEqual([f["id"] for f in self.frames if not f["word8_in_mask"]], [7742])
        self.assertEqual({f["orientation"] for f in self.frames}, {1})

    def test_detect_reference_or_data_drift(self):
        case = copy.deepcopy(self.cases[7745])
        case["reference"]["AFPointsUsed"] = "G12"
        with self.assertRaisesRegex(ValueError, "AFPointsUsed"):
            audit_case(case)
        case["af_info2_hex"] = "00" * 80
        with self.assertRaisesRegex(ValueError, "checksum"):
            audit_case(case)

    def test_h8_on_fx_and_dx(self):
        for i, expected in [(7745, ((2000, 2304), (1984, 2302), (1471.355, 2458.839))),
                            (7737, ((968, 1620), (952, 1614), (969.226, 1619.711)))]:
            xy = centers(168, tuple(self.cases[i]["crop_hi_speed"]))
            for model, pair in zip(("fp_full", "nfview", "digikam"), expected):
                for got, target in zip(xy[model], pair):
                    self.assertAlmostEqual(got, target, places=3)

    def test_summary_and_off_image_points(self):
        summary = {s["crop"]: s for s in summarize(self.frames, self.points)}
        self.assertEqual(summary["FX"]["observations"], 64)
        self.assertEqual(summary["DX"]["observations"], 66)
        self.assertEqual(summary["1:1"]["digikam_outside"], 16)
        self.assertEqual(summary["16:9"]["frames"], 2)
        self.assertEqual({p["id"] for p in self.points if not p["digikam_inside"]}, {7740, 7744})

    def test_synthetic_exif_orientations(self):
        self.assertEqual([orient(10, 20, 120, 80, k) for k in range(1, 9)],
                         [(10, 20), (110, 20), (110, 60), (10, 60),
                          (20, 10), (60, 10), (60, 110), (20, 110)])
        with self.assertRaises(ValueError):
            orient(10, 20, 120, 80, 0)
