"""No third-party files needed. Construct local AFInfo2 test vectors only."""

import json
import struct
from unittest import TestCase
from unittest.mock import patch
import xml.etree.ElementTree as ET

from afnight import lattice as lat


def segment(marker, raw):
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(raw)+2) + raw


def synthetic(x=3023, y=2016):
    data = bytearray(80)
    data[:8] = b"0402\x02\xc1\0\1"
    struct.pack_into("<6H", data, 62, 6048, 4032, x, y, 293, 316)
    data[74] = 1
    ref = {"SourceFile": "OP-01.jpg", "Model": "NIKON Z5_2", "ExifToolVersion": 13.68,
           "FirmwareVersion": "01.00.d1", "Orientation": 1, "AFInfo2Version": "0402",
           "CropHiSpeed": "11 6064 4040 6064 4040 0 0", "FocusMode": "AF-S", "FocusResult": 1,
           "AFDetectionMethod": 2, "AFAreaMode": 193, "AFCoordinatesAvailable": 1,
           "AFImageWidth": 6048, "AFImageHeight": 4032, "AFAreaXPosition": x, "AFAreaYPosition": y,
           "AFAreaWidth": 293, "AFAreaHeight": 316, "ShutterCount": 42}
    return (data, lat.FX, "AF-S"), ref


class LatticeTests(TestCase):
    def test_jpeg_segment_boundary_and_tiff(self):
        block = b"II*\0" + b"sample"
        decoy = segment(0xe0, b"Exif\0\0bad") + segment(0xe1, b"XMP")
        good = segment(0xe1, b"Exif\0\0"+block)
        self.assertEqual(lat.tiff(block), block)
        self.assertEqual(lat.tiff(b"\xff\xd8"+decoy+good), block)
        for broken in [b"\xff\xd8"+good[:-1], b"\xff\xd8\xff\xda"+good, b"bad"]:
            with self.assertRaises(ValueError):
                lat.tiff(broken)

    def test_direct_and_bad_reference(self):
        fields, ref = synthetic(2762)
        row = lat.decode("test", fields, ref)
        self.assertEqual((row["x"], row["bw"]), (2762, 293))
        self.assertNotIn("ShutterCount", row)
        self.assertNotIn("SourceFile", row)
        for bad in ({"AFAreaXPosition": 2763}, {"AFDetectionMethod": 1}, {"Orientation": 6}):
            with self.assertRaises(ValueError):
                lat.decode("test", fields, ref | bad)

    def test_pairing_by_catalog_instead_of_same_basename(self):
        files = ["DK-01.jpg"] + [f"DKP-{i:02}.jpg" for i in range(1, 7)]
        files += [f"DK-{i:02}.nef" for i in range(1, 7)]
        fields, ref = synthetic()
        records = [ref | {"SourceFile": n} for n in files]
        records[0]["ShutterCount"] = 21
        with patch.object(lat, "FILES", files), patch.object(lat, "raw_fields", return_value=fields), \
                patch.object(lat.burst, "exif_call") as metadata:
            metadata.return_value = json.dumps(records)
            self.assertEqual(len(lat.read_cases(lat.Path("."), ["perl"])), 7)
            records[-1]["ShutterCount"] = 1
            metadata.return_value = json.dumps(records)
            with self.assertRaises(ValueError):
                lat.read_cases(lat.Path("."), ["perl"])

    def test_maximal_integral_step_not_unique(self):
        self.assertEqual(lat.axis([3023, 1979, 3284, 3023], 3024), (3023, 261))
        self.assertEqual(lat.axis([2016, 1164, 2584], 2016), (2016, 284))
        self.assertEqual(lat.axis([2016, 2584], 2016), (2016, 568))
        with self.assertRaises(ValueError):
            lat.axis([2016, 2016], 2016)

    def test_controls_not_included_in_fit(self):
        rows = []
        for name, x, y in [("OP-01.jpg", 3023, 2016), ("OP-02.jpg", 2762, 2300),
                           ("DK-01.jpg", 3284, 2016)]:
            rows.append(lat.decode(name, *synthetic(x, y)))
        rows.append(rows[0] | {"focus": "AF-C", "area": "Wide-L", "x": 2991})
        result, tables = lat.summarize(rows)
        self.assertEqual((result["training_images"], result["held_on_lattice"]), (2, 1))
        self.assertEqual(tables["controls"][0]["dx"], -32)
        self.assertEqual(tables["positions"][1]["index_21x13_if_row_major"], 136)
        self.assertEqual(tables["positions"][1]["label_23x13_if_shared"], "G12")
        ET.fromstring(lat.diagram(tables["positions"]))

    def test_same_mask_different_optional_words(self):
        rows = [{"name": "demo", "area": "Auto", "mask": [148, 149, 150],
                 "word8": i, "word76": i} for i in (148, 149)]
        a, b = lat.auto_cases(rows)
        self.assertEqual(a["mask_group"], b["mask_group"])
        self.assertNotEqual(a["as_grid_id"], b["as_grid_id"])
        self.assertNotEqual(a["mean_index"], a["word8"])
