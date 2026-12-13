"""Integrity and interpretation checks using CC0 fields or synthetic metadata."""

from hashlib import sha256
import io
from unittest import TestCase
from unittest.mock import patch

from afnight import shift as s
from afnight.burst56 import Descriptor


def record(descriptor=None, *, shift=1, absent=False):
    block = (descriptor or Descriptor(1, 100, 16, 0, 3)).block(shift)
    raw = {"Model": "NIKON Z 9", "FocusMode": "AF-S", "ShutterMode": 16,
           "VibrationReduction": 1, "ShootingMode": 33}
    fields = {**raw, "FirmwareVersion": "01.00.k0", "FileNumber": 18}
    if not absent:
        fields.update(PixelShiftActive=shift, FirmwareVersion56="01.00")
    return (None if absent else block), raw, fields


class ShiftTests(TestCase):
    def test_catalog_and_full_file_checksums(self):
        cases = s.catalog()
        self.assertEqual(len(cases), 45)
        self.assertEqual(cases[5147]["archive_nef_sha256"],
                         "e113deb305d84153b26251ce259d1f839be1f36b048cbe83a4548cbda806c0f5")
        self.assertEqual(cases[6885]["archive_nef_sha256"],
                         "83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15")

    @patch.object(s, "HTTPSConnection")
    def test_bounded_read_no_redirect_and_invalid_digest(self, connection):
        item = {"archive_id": 1, "url": "https://raw.pixls.us/getfile.php/1/nice/example.NEF",
                "bytes": 3, "prefix_sha256": sha256(b"abc").hexdigest()}
        response = connection.return_value.getresponse.return_value
        response.status = 200
        data = io.BytesIO(b"abcXYZ")
        response.read.side_effect = data.read
        self.assertEqual(s.fetch_header(item), b"abc")
        self.assertEqual(data.tell(), 3)
        with self.assertRaises(ValueError):
            s.fetch_header(item)
        response.status = 302
        with self.assertRaises(ValueError):
            s.fetch_header(item)
        response.status = 206
        response.getheader.return_value = "bytes 10-12/20"
        with self.assertRaises(ValueError):
            s.fetch_header(item)

    def test_absent_is_not_off(self):
        missing = s.assess(1, *record(absent=True))
        self.assertIsNone(missing["byte12"])
        block, raw, ref = record(shift=0)
        with self.assertRaises(ValueError):
            s.assess(2, None, raw, ref)
        present = s.assess(3, block[:4]+bytes(12), raw, ref)
        self.assertEqual(present["byte12"], 0)
        summary, _ = s.aggregate([missing, present])
        self.assertEqual((summary["with_tag"], summary["without_tag"]), (1, 1))

    def test_real_world_counterexample_5147(self):
        b, raw, et = record()
        self.assertEqual(b.hex(), "30313030000220030300000001000000")
        row = s.assess(5147, b, raw, et)
        self.assertEqual((row["start"], row["ordinal"], row["outcome"]), (16, 3, "missing"))
        self.assertEqual(row["byte12"], 1)
        with self.assertRaises(ValueError):
            s.assess(5147, b, raw, et | {"PixelShiftActive": 0})
        with self.assertRaises(ValueError):
            s.assess(5147, b, raw, et | {"FileNumber": 19})

    def test_nonzero_kind_for_multiple_of_eight(self):
        desc = Descriptor(1, 100, 16, 2, 3)
        block, raw, ref = record(desc)
        ref.update(zip(s.FIELDS, desc.values()))
        row = s.assess(1, block, raw, ref)
        self.assertEqual((row["low_byte"], row["outcome"]), (2, "match"))

    def test_report_disagreement_do_not_assume_semantics(self):
        a = s.assess(1, *record(shift=0))
        b = s.assess(2, *record())
        result, _ = s.aggregate([a, b])
        self.assertEqual(result["mismatch_shooting_bit0"], 1)
        self.assertEqual(result["mismatch_packed_nonzero"], 1)
        self.assertEqual(result["models_with_both_values"], 1)

    def test_full_corpus_if_local(self):
        root = s.ROOT / "private/night/shift"
        if not (s.DEFAULT_ET.exists() and all((root/"headers"/f"{i}.NEF").is_file() for i in s.CASES)
                and all((root/"full"/f"{i}.NEF").is_file() for i in s.RECHECK)):
            self.skipTest("External CC0 files or pinned ExifTool not available")
        result, groups, cases = s.audit(root/"headers", s.DEFAULT_ET, full=root/"full")
        self.assertEqual((len(groups), len(cases)), (10, 2))
        self.assertEqual(result["byte12"], {0: 26, 1: 15})
        self.assertEqual(result["burst_missing"], list(s.RECHECK))
        self.assertEqual(result["whole_files_checked"], list(s.RECHECK))
