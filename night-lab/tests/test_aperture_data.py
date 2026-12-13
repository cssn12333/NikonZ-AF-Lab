"""Public aperture audit tests. No original files, Perl or network needed."""
from collections import Counter
import csv
import json
import math
import struct
import unittest

from afnight import aperture_data as audit


class ConversionTests(unittest.TestCase):
    def test_codes_numeric_and_printed_forms(self):
        self.assertEqual(audit.check_value((math.sqrt(32), "5.7", 1344)), 1344)
        self.assertAlmostEqual(audit.f_value(1412), 6.3956160574204)
        self.assertAlmostEqual(audit.f_value(1152), 4)
        self.assertAlmostEqual(audit.code_for(8) - audit.code_for(math.sqrt(32)), 192)
        for item in ((5.6, "5.7", 1344), (math.sqrt(32), "5.6", 1344),
                     (0, "0", -1), (1, "1.0", 65536)):
            with self.assertRaises(ValueError):
                audit.check_value(item)

    def test_id_and_source_must_both_match(self):
        entries = [[g, k, str(tag_id), 1, "", 1] for (g, k), tag_id in audit.TAGS.items()]
        data = audit.fields(entries, True, True)
        self.assertIn(("Nikon", "FNumber"), data)
        self.assertIn(("ExifIFD", "FNumber"), data)
        without = [row for row in entries if row[:2] != ["Nikon", "FNumber"]]
        for incorrect in ([], [["Nikon", "FNumber", "33437", 1, "", 1]],
                          [["Nikon", "AFAperture", "5", 1, "", 1]]):
            with self.assertRaises(ValueError):
                audit.fields(without+incorrect, True, True)
        with self.assertRaises(ValueError):
            audit.fields(entries+entries[:1], True, True)

    def test_byte_observer_crosschecks_tag_reading(self):
        direct = dict(mm=24, f_number=4, spec_wide=4, spec_tele=4, program=3, exposure_mode=0)
        tags = {key: (1, "1", 1) for key in audit.TAGS}
        tags.update({("ExifIFD", "FNumber"): (4, "4.0", 4),
                     ("ExifIFD", "FocalLength"): (24, "24 mm", 24),
                     ("ExifIFD", "ExposureProgram"): (3, "A", 3),
                     ("ExifIFD", "ExposureMode"): (0, "Auto", 0),
                     ("Nikon", "FocusMode"): ("AF-S ", "AF-S", "AF-S "),
                     ("Nikon", "FocusDistance"): (1, "1.00 m", 80),
                     ("Nikon", "LensDataVersion"): ("0802", "0802", "0802"),
                     ("Nikon", "MaxAperture"): (4, "4.0", 1152),
                     ("Nikon", "FNumber"): (4, "4.0", 1152)})
        basic = {k: v for k, v in tags.items() if k not in audit.lens.UNKNOWN}
        observed = ["0802", 1152, 1152, 20480, 1, 1]
        record = audit.decode(direct, "0802", basic, tags, observed)
        self.assertEqual(record["delta_code"], "0.000000")
        with self.assertRaises(ValueError):
            audit.decode(dict(direct, f_number=8), "0802", basic, tags, observed)
        observed[2] = 1344
        with self.assertRaises(ValueError):
            audit.decode(direct, "0802", basic, tags, observed)

    def test_range_checks_and_absent_apex(self):
        pos = 8
        tiff = bytearray(96)
        struct.pack_into("<HHHII", tiff, pos, 1, 0xa432, 5, 4, 40)
        struct.pack_into("<8I", tiff, 40, 24, 1, 120, 1, 40, 10, 40, 10)
        self.assertEqual(audit.specification(tiff, pos, 0xa432), (24, 120, 4, 4))
        struct.pack_into("<H", tiff, pos, 2)
        for tag in (0x9202, 0x9205, 0xa432):
            struct.pack_into("<HHII", tiff, pos+14, tag, 5, 4, 40)
            with self.assertRaises(ValueError):
                audit.specification(tiff, pos, 0xa432, (0x9202, 0x9205))

    def test_tolerance_and_maximum_floor(self):
        rows = [dict(q36=960, q38=1152+d, f_number=4) for d in (-32, -16, 16, 17, 33)]
        c = audit.counts(rows)
        self.assertEqual((c["near16"], c["low16"], c["high16"], c["near32"]), (2, 1, 2, 4))
        c = audit.counts([dict(q36=1408, q38=1408, f_number=11)])
        self.assertEqual((c["near16"], c["cap1344_16"], c["same_max"]), (0, 1, 1))


class PublicStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = audit.check_examples()
        cls.rows = list(csv.DictReader(files["records.csv"].splitlines()))
        cls.z = [r for r in cls.rows if r["model"] == audit.Z5II]
        cls.by_name = {r["file"]: r for r in cls.z}
        cls.summary = json.loads(files["summary.json"])

    def test_frozen_partition_and_controls(self):
        self.assertEqual((len(self.rows), len(self.z)), (196, 138))
        self.assertEqual(len(self.by_name), 138)
        self.assertNotIn("DK-05.nef", self.by_name)
        self.assertIn("DKP-05.jpg", self.by_name)
        self.assertEqual(sum(bool(r["seconds"]) for r in self.rows), 11)
        self.assertTrue(all(not any(r[k] for k in audit.CONTROL) for r in self.rows
                            if r["collection"] != "shift" or r["model"] != audit.Z5II))
        for bad in (self.rows[:-1], [dict(self.rows[0], file="wrong")]+self.rows[1:],
                    [dict(self.rows[0], delta_code="0")]+self.rows[1:]):
            with self.assertRaises(ValueError):
                audit.render(bad)

    def test_z5ii_distribution(self):
        near = [r for r in self.z if float(r["f_number"]) <= 5.6]
        high = [r for r in self.z if float(r["f_number"]) > 5.6]
        self.assertEqual((len(near), len(high)), (96, 42))
        self.assertTrue(all(abs(float(r["delta_code"])) < 6 for r in near))
        self.assertEqual(Counter(int(r["q38"]) for r in high),
                         Counter({1344: 30, 1248: 2, 1264: 1, 1280: 1, 1296: 1,
                                  1472: 4, 1488: 2, 1840: 1}))
        self.assertEqual(audit.counts(self.z)["same_max"], 32)
        self.assertEqual(audit.counts(self.rows)["exact1412"], 0)
        for r in self.rows:
            self.assertGreaterEqual(int(r["q38"]), int(r["q36"]))
        c = audit.counts(high)
        self.assertEqual((c["near16"], c["near32"], c["cap1344_16"], c["cap1412_16"]),
                         (5, 7, 30, 0))

    def test_same_settings_different_codes(self):
        group = [self.by_name[f"{i}.NEF"] for i in (7736, 7738, 7745)]
        shared = [*audit.SETTING, "q36", "seconds", "iso_tag", "distance_code", "steps", "position"]
        self.assertEqual(len(audit.group_rows(group, shared)), 1)
        self.assertEqual([group[0][k] for k in ("seconds", "iso_tag", "distance_code", "steps", "position")],
                         ["1/400", "100", "30685", "1", "16"])
        self.assertEqual([r["q38"] for r in group], ["1248", "1488", "1296"])
        self.assertEqual([(r["crop_code"], r["compression_code"]) for r in group],
                         [("6", "13"), ("11", "13"), ("11", "3")])
        self.assertEqual(self.summary["z5ii_multiple_codes"], 1)
        self.assertEqual(self.summary["z5ii_repeated_settings"], 18)
        self.assertEqual(self.summary["z5ii_gt56_settings_all1344"], 14)
        self.assertEqual(self.summary["z5ii_gt56_settings"], 16)

    def test_cross_mode_overlap(self):
        fixed = [k for k in audit.SETTING if k != "mode"]
        mixed = [sub for _, sub in audit.group_rows(self.z, fixed) if len({r["mode"] for r in sub}) > 1]
        self.assertEqual(len(mixed), 1)
        self.assertEqual({r["file"] for r in mixed[0]}, {"LF2-01.jpg", "LF2-02.jpg", "LF2-04.jpg"})
        self.assertTrue(all(r["q38"] == r["q36"] == "1152" for r in mixed[0]))
        self.assertEqual(self.summary["z5ii_settings_without_mode"], 48)
        self.assertEqual(sum(r["mode"] == "AF-C" and r["q36"] == r["q38"] for r in self.z), 6)

    def test_zoom_samples_are_scoped(self):
        zoom = [r for r in self.rows if r["lens_id"] == "31"]
        self.assertEqual(len(zoom), 32)
        self.assertEqual(Counter(r["f_number"] for r in zoom if r["model"] == audit.Z5II),
                         {"4": 7, "5": 1})
        other_high = [r for r in zoom if r["model"] != audit.Z5II and float(r["f_number"]) > 5.6]
        self.assertEqual(Counter(r["q38"] for r in other_high), {"1344": 6, "1356": 1})
        self.assertEqual([r["file"] for r in other_high if r["q38"] == "1356"], ["LPB-06.jpg"])


if __name__ == "__main__":
    unittest.main()
