"""Constructed controls for the metadata screens, never authentic captures."""
from struct import pack
import unittest

from afnight.shift_positive import Header, read, stages, trial


def fake(mode, position, *, tail=1, start=0x3200022, place=None, model="NIKON Z5_2"):
    block54 = pack("<4siIiI", b"0100", -1, 256, 17, 256)
    block56 = pack("<4sIII", b"0100", start, position, tail)
    block5e = b"0100"+bytes((mode, position if place is None else place))+bytes(22)
    return Header(model, block54, block56, block5e)


def synthetic_nef(fields):
    # Minimal little-endian TIFF: IFD0 -> Exif -> Nikon. No raw image.
    def header():
        return b"II*\0"+pack("<I", 8)
    offset = 8+6+12*len(fields)
    nikon = pack("<H", len(fields))
    payload = b""
    for tag, data in fields:
        nikon += pack("<HHII", tag, 7, len(data), offset+len(payload))
        payload += data
    maker = b"Nikon\0\x02\x11\0\0"+header()+nikon+bytes(4)+payload
    model = b"NIKON Z5_2\0"
    ifd = pack("<H", 2)+pack("<HHII", 0x110, 2, len(model), 56)
    ifd += pack("<HHII", 0x8769, 4, 1, 38)+bytes(4)
    exif = pack("<H", 1)+pack("<HHII", 0x927C, 7, len(maker), 56+len(model))+bytes(4)
    return header()+ifd+exif+model+maker


class TestShiftPositive(unittest.TestCase):
    def test_header_with_signed_pair(self):
        o = fake(1, 2)
        nef = synthetic_nef([(0x54, o.shift54), (0x56, o.burst56), (0x5E, o.mode5e)])
        self.assertEqual(read(nef), o)
        self.assertEqual(o.fractions, (-1, 256, 17, 256))
        self.assertTrue(o.joint)
        jpeg = b"\xff\xd8\xff\xe1"+pack(">H", len(nef)+8)+b"Exif\0\0"+nef
        self.assertEqual(read(jpeg), o)
        with self.assertRaises(ValueError):
            read(jpeg[:-12])

    def test_invalid_version_size_duplicates_merged(self):
        field = fake(1, 2).mode5e
        for case in ([(0x5E, field[:-1])], [(0x5E, b"0200"+field[4:])],
                     [(0x5E, field)]*2, [(0xE2D, field)]):
            with self.assertRaises(ValueError):
                read(synthetic_nef(case))

    def test_missing_differs_from_mode_zero_and_tail(self):
        none = read(synthetic_nef([]))
        self.assertIsNone(none.joint)
        self.assertFalse(fake(0, 3).joint)
        self.assertFalse(fake(1, 3, tail=0).joint)
        self.assertFalse(fake(5, 3).joint)
        counts = stages([none, fake(0, 2), fake(3, 2)])
        self.assertEqual((counts["indeterminate"], counts["mode_zero"], counts["joint"]),
                         (1, 1, 1))
        self.assertEqual(trial([none])["status"], "not_comparable")

    def test_expected_counts_and_8_shot_place(self):
        for mode in range(1, 5):
            n = 2 << mode
            data = [fake(mode, i, place=i+12 if mode == 2 and i > 4 else i)
                    for i in range(1, n+1)]
            result = trial(data[::-1])
            self.assertEqual(result["status"], "complete_indices_only")
            self.assertTrue(result["place_split_pass"])
            self.assertEqual(result["place_linear"], mode != 2)
        linear = trial([fake(2, i) for i in range(1, 9)])
        self.assertFalse(linear["place_split_pass"])
        self.assertTrue(linear["place_linear"])

    def test_mixed_duplicate_and_missing(self):
        a, b, c, d = [fake(1, i) for i in range(1, 5)]
        for rows in ([a, b, c], [a, b, c, c], [a, b, c, d, d],
                     [a, b, c, fake(1, 4, model="NIKON Z 8")],
                     [a, b, c, fake(1, 4, start=1)], [a, b, c, fake(2, 4)],
                     [a, b, c, fake(0, 4)]):
            self.assertNotEqual(trial(rows)["status"], "complete_indices_only")

    def test_tail_byte_and_word_are_distinct(self):
        result = trial([fake(1, i, tail=257) for i in range(1, 5)])
        self.assertEqual(result["summary"]["joint"], 4)
        self.assertFalse(result["full_tail_one"])


if __name__ == "__main__":
    unittest.main()
