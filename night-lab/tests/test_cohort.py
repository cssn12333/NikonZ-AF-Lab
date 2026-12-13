"""Local regression tests for the three-manifest study. No private data needed."""
import csv
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
import io
import json
from pathlib import Path
from struct import pack, pack_into
import unittest
from unittest.mock import Mock, patch

from afnight import cohort as c


def focus():
    af = bytearray(80)
    af[:8] = b"0402"+bytes((2, 197, 11, 0))
    af[10:48] = ((1 << 149) | (1 << 150)).to_bytes(38, "little")
    af[74] = 1
    for off in (8, 76):
        pack_into("<H", af, off, 149)
    return c.Focus(bytes(af), b"0100"+bytes(12), "AF-C", 0, 1, "test", Fraction(50), Fraction(4))


class CohortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = c.check_examples()
        cls.counts = json.loads(files["summary.json"])
        cls.rows = list(csv.DictReader(files["exposures.csv"].splitlines()))
        cls.afc = list(csv.DictReader(files["afc.csv"].splitlines()))

    def test_three_disjoint_lists_and_public_schema(self):
        totals = self.counts["total"]
        self.assertEqual([totals[k] for k in ("carriers", "pairs", "exposures", "z5ii")],
                         [231, 35, 196, 138])
        self.assertEqual(totals["z5ii_modes"], {"AF-C": 6, "AF-S": 108, "AF-A": 11, "MANUAL": 13})
        self.assertEqual(totals["z5ii_branches"], {"direct": 94, "bitmap": 44})
        self.assertEqual([self.counts["collections"][g]["z5ii"] for g in c.GROUPS], [119, 11, 8])
        self.assertEqual(set(self.rows[0]), {"collection", "file", "partner", "is_z5ii", "mode", "branch"})
        for r in self.rows:
            if r["is_z5ii"] == "0":
                self.assertEqual((r["mode"], r["branch"]), ("", ""))
            for k in ("file", "partner"):
                if r[k]:
                    self.assertRegex(r[k], r"^(?:[A-Z0-9]+-\d\d|\d+)\.(?:nef|NEF|jpg)$")

    def test_afc_counterexample_and_apertures(self):
        self.assertEqual(len(self.afc), 6)
        by_id = {r["file"]: r for r in self.afc}
        self.assertEqual(set(by_id), {f"OP-{n}.jpg" for n in (34, 35, 36)}
                         | {"LF2-04.jpg", "LF2-14.jpg", "LF2-23.jpg"})
        for name, r in by_id.items():
            self.assertEqual((r["detection"], r["result"]), ("2", "1"))
            if name.startswith("OP"):
                self.assertEqual((r["mm"], r["f_number"], r["area"]), ("180", "2.8", "196"))
            else:
                self.assertEqual((r["f_number"], r["area"]), ("4", "197"))
        self.assertEqual([by_id[f"LF2-{i}.jpg"]["mm"] for i in ("04", "14", "23")],
                         ["120", "81", "37"])
        self.assertEqual(by_id["LF2-14.jpg"]["orientation"], "8")
        d = by_id["LF2-04.jpg"]
        self.assertEqual([d[k] for k in ("bits", "candidate", "within_3", "packed_start", "ordinal", "x")],
                         ["27", "G9", "1", "0", "", ""])
        self.assertEqual(sum(r["branch"] == "direct" for r in self.afc), 5)

    def test_wrong_dkamera_pair_or_double_count(self):
        rows = {r["file"]: dict(r) for r in self.rows}
        rows["DK-04.jpg"]["partner"], rows["DKP-04.jpg"]["partner"] = "DK-04.nef", ""
        with self.assertRaisesRegex(ValueError, "partition"):
            c.summarize(list(rows.values()), self.afc)
        for variant in [self.rows[:-1], [*self.rows, self.rows[0]]]:
            with self.assertRaisesRegex(ValueError, "carrier"):
                c.summarize(variant, self.afc)
        with self.assertRaisesRegex(ValueError, "AF-C"):
            c.summarize(self.rows, self.afc[:-1])

    def test_unexpected_collisions_and_missing_mate(self):
        a, b, other = ("gallery", "a"), ("gallery", "b"), ("lens", "c")
        expected = {a: b}
        self.assertEqual(c.reconcile({0: [b, a], 1: [other]}, expected), expected)
        for groups in ({0: [a], 1: [b]}, {0: [a, b, other]}, {0: [a, other], 1: [b]}):
            with self.assertRaises(ValueError):
                c.reconcile(groups, expected)

    def test_independent_key_match_still_requires_field_equality(self):
        carriers = [(("gallery", n), {}) for n in ("DKP-01.jpg", "DK-01.nef")]
        one = focus()
        two = replace(one, aperture=Fraction(8))
        with patch.object(c, "carriers", return_value=carriers), \
                patch.object(c, "verified_prefix", return_value=b""), \
                patch.object(c, "read_header", side_effect=[(1, one), (1, two)]):
            with self.assertRaisesRegex(ValueError, "Paired AF"):
                c.rebuild({"gallery": Path(".")})

    def test_prefix_integrity_read_limit_and_missing_file(self):
        entry = {"bytes": "3", "prefix_sha256": sha256(b"abc").hexdigest()}
        path = Mock()
        path.is_file.return_value = True
        path.is_symlink.return_value = False
        path.open.return_value = io.BytesIO(b"abcdef")
        self.assertEqual(c.verified_prefix(path, entry), b"abc")
        for data in (b"ab", b"bad"):
            path.open.return_value = io.BytesIO(data)
            with self.assertRaisesRegex(ValueError, "hash"):
                c.verified_prefix(path, entry)
        path.is_file.return_value = False
        with self.assertRaisesRegex(ValueError, "regular"):
            c.verified_prefix(path, entry)

    def test_f_number_layout(self):
        tiff = bytes(8)+pack("<HHHIIIII", 1, 0x829d, 5, 1, 26, 0, 28, 10)
        self.assertEqual(c.rational(tiff, 8, 0x829d), Fraction(14, 5))
        for broken in (tiff[:10], tiff[:-1], tiff[:-4]+bytes(4), tiff[:12]+b"\x04"+tiff[13:]):
            with self.assertRaises(ValueError):
                c.rational(broken, 8, 0x829d)

    def test_branch_specific_blanks_and_mismatched_words(self):
        f = focus()
        r = c.afc_row("lens", "example", f)
        self.assertEqual((r["candidate"], r["candidate_set"], r["within_3"]), ("G12", "1", "1"))
        self.assertEqual((r["ordinal"], r["x"], r["width"]), ("", "", ""))
        af = bytearray(f.af)
        af[76] = 148
        with self.assertRaisesRegex(ValueError, "bitmap"):
            c.afc_row("lens", "example", replace(f, af=bytes(af)))
        af[7] = 1
        with self.assertRaisesRegex(ValueError, "direct"):
            c.afc_row("lens", "example", replace(f, af=bytes(af)))


if __name__ == "__main__":
    unittest.main()
