import csv
from hashlib import sha256
import math
import os
import subprocess
from collections import Counter
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

from afnight import lens_audit as audit
from afnight import lens_extract as extract
from afnight.lens_plot import far_plot


class LensAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = audit.load_records()
        cls.named = {row["file"]: row for row in cls.rows}

    def test_metadata_envelope_errors(self):
        for data in (b"", b"\xff\xd8\xff\xe1\xff\xffExif\0\0II*\0"):
            with self.assertRaises(ValueError):
                extract.tiff_and_version(data, True)

    def test_distinguish_distance_ids(self):
        fields = [[g, k, str(i), 0, "", 0] for (g, k), i in extract.TAGS.items()]
        self.assertEqual(len(extract.split_tags(fields, False, Counter())), len(fields))
        for extra in (["Nikon", "FocusDistance", "11", 1, "1m", 1],
                      ["ExifIFD", "SubjectDistance", "37382", 1, "1m", 1],
                      ["Nikon", "ManualFocusDistance", "133", 1, "1m", 1], fields[0]):
            with self.assertRaises(ValueError):
                extract.split_tags([*fields, extra], False, Counter())
        wrong = [list(field) for field in fields]
        next(row for row in wrong if row[1] == "FocusDistance")[2] = "11"
        with self.assertRaises(ValueError):
            extract.split_tags(wrong, False, Counter())
        with self.assertRaises(ValueError):
            extract.split_tags(fields[1:], False, Counter())

    def test_code_requires_exact_fixed_point(self):
        self.assertEqual(extract.distance_code(80, 1), 20480)
        self.assertEqual(extract.distance_code(30073 / 256, 8.71029363168362), 30073)
        for raw, numeric in ((80.001, 1), (-1, 1), (256, 1), (30073 / 256, 8.71)):
            with self.assertRaises(ValueError):
                extract.distance_code(raw, numeric)

    def test_same_code_different_display(self):
        a, b = [self.named[n] for n in ("LF2-01.jpg", "LF2-02.jpg")]
        self.assertEqual(audit.scope(a, b), "fixed")
        self.assertEqual(a["distance_code"], b["distance_code"])
        self.assertEqual((a["steps"], b["steps"]), (1, 0))
        self.assertEqual((a["distance_display"], b["distance_display"]), ("17.4 m", "Inf"))
        self.assertEqual((a["default_display"], b["default_display"]), ("17.4 m", "17.4 m"))
        self.assertTrue(audit.finite(a))
        self.assertFalse(audit.finite(b))
        for replacement in (dict(position=0), dict(position=-5), dict(mode="MANUAL")):
            self.assertFalse(audit.finite(dict(a, **replacement)))

    def test_display_change_cannot_hide_numeric_drift(self):
        key = "Nikon", "FocusDistance"
        expanded = {key: (17.412727688615, "Inf", 33143 / 256)}
        basic = {key: (17.412727688615, "17.4 m", 33143 / 256)}
        self.assertEqual(extract.compare_modes(expanded, basic), "17.4 m")
        with self.assertRaises(ValueError):
            extract.compare_modes(expanded, {key: (17.4, "17.4 m", 33143 / 256)})

    def test_strata(self):
        a = self.rows[0]
        for changes, expected in (({}, "fixed"), ({"mode": "AF-C"}, "fixed"),
                                  ({"body_fw": "other"}, "other_body_fw"),
                                  ({"lens_fw": "other"}, "other_lens_fw"),
                                  ({"layout": "0801"}, "other_body_fw"),
                                  ({"model": "other"}, "other_body"),
                                  ({"exif_mm": "119.5"}, "other_zoom"),
                                  ({"nikon_mm": 119}, "other_zoom"),
                                  ({"model": "other", "nikon_mm": 119}, "mixed")):
            self.assertEqual(audit.scope(a, dict(a, **changes)), expected)

    def test_ties_both_directions_and_reversal(self):
        for delta, label in (((1, -2), "ordered"), ((2, 3), "reversed"),
                             ((0, 3), "shared_distance"), ((2, 0), "shared_position"),
                             ((0, 0), "both_equal")):
            self.assertEqual(audit.classification(*delta), label)
            self.assertEqual(audit.classification(*(-n for n in delta)), label)

    def test_validation(self):
        for changes in ({"mount": 1}, {"lens_id": 1}, {"position": 2**31},
                        {"steps": 0}, {"lens": "other"}, {"file": "test.jpg"}):
            bad = [dict(self.rows[0], **changes), *self.rows[1:]]
            with self.assertRaises(ValueError):
                audit.validate(bad)

    def test_summary_and_aliases(self):
        report, counts, exceptions = audit.analysis(self.rows)
        self.assertEqual((report["files"], report["finite"]), (32, 25))
        self.assertEqual(report, json.loads((audit.BASE / "summary.json").read_text(encoding="utf8")))
        self.assertEqual(report["exact_35_or_85"], [])
        main = {r["scope"]: r for r in counts if r["policy"] == "main"}
        self.assertEqual(sum(r["pairs"] for r in main.values()), 25 * 24 // 2)
        for key, expected in (("fixed", (6, 4, 2)), ("other_zoom", (73, 67, 6)),
                              ("other_body", (38, 35, 3))):
            self.assertEqual(tuple(main[key][c] for c in ("pairs", "ordered", "shared_distance")), expected)
        self.assertEqual(len(exceptions), 11)
        with (audit.BASE / "exceptions.csv").open(encoding="utf8", newline="") as f:
            self.assertEqual(list(csv.DictReader(f)), [{k: str(v) for k, v in row.items()} for row in exceptions])

    def test_cross_model_coverage(self):
        bodies = audit.by_model(self.rows)
        z5ii = [r for r in bodies if "NIKON Z5_2" in (r["first_body"], r["second_body"])]
        self.assertEqual(sum(r["pairs"] for r in z5ii), 21)
        self.assertEqual(sum(r["same_code"] for r in z5ii), 0)
        self.assertEqual(sum(r["same_code_and_mode"] for r in bodies), 3)

    def test_plot_matches_records(self):
        svg = far_plot(self.rows)
        root = ElementTree.fromstring(svg)
        self.assertEqual(len(root.findall(".//{*}circle")), 10)
        self.assertEqual(svg, (audit.BASE / "far.svg").read_text(encoding="utf8"))

    def test_jpeg_cli_if_available(self):
        private = Path(__file__).resolve().parents[2] / "private"
        tool = private / "tools/Image-ExifTool-13.68/exiftool"
        folder = private / "night/lens-audit/check"
        sample = folder / "LF2-02.jpg"
        if not (sample.exists() and tool.exists()):
            self.skipTest("Optional longer JPEG prefix or ExifTool not present")
        with sample.open("rb") as stream:
            data = stream.read(131072)
        self.assertEqual(sha256(data).hexdigest(),
                         "7f4ee60e779eddc38988dcf665b2ed2f1e26d0ceb79bf1ea0b0ee84b8e71c7df")
        self.assertEqual(sha256(data[:65538]).hexdigest(), extract.index("lens")[sample.name]["prefix_sha256"])

        self.check_cli(tool, data, 446, "17.4 m", 17.412727688615)

    def test_cc0_full_nef_cli_if_available(self):
        private = Path(__file__).resolve().parents[2] / "private"
        tool = private / "tools/Image-ExifTool-13.68/exiftool"
        sample = private / "night/shift/full/6885.NEF"
        if not (sample.exists() and tool.exists()):
            self.skipTest("Optional complete CC0 NEF or ExifTool not present")
        self.assertEqual(sample.stat().st_size, 31109991)
        data = sample.read_bytes()
        record = extract.index("shift")[sample.name]
        self.assertEqual(sha256(data).hexdigest(), record["archive_nef_sha256"])
        self.assertEqual(sha256(data[:int(record["bytes"])]).hexdigest(), record["prefix_sha256"])
        self.check_cli(tool, data, 18, "26002 m", 26002.1112170994)

    def check_cli(self, tool, data, position, default, numeric):
        def run(*flags):
            cmd = ["perl", "exiftool", "-config", "", "-j", "-D", "-G1", "-a", *flags,
                   "-Warning", "-Error", "-FocusDistance", "-LensPositionAbsolute", "-"]
            result = subprocess.run(cmd, cwd=tool.parent, env={**os.environ, "LC_ALL": "C"},
                                    input=data, capture_output=True, check=True, timeout=60)
            output, = json.loads(result.stdout)
            self.assertNotIn("ExifTool:Warning", output)
            self.assertNotIn("ExifTool:Error", output)
            self.assertEqual(output["Nikon:LensPositionAbsolute"]["val"], position)
            self.assertEqual(output["Nikon:FocusDistance"]["id"], 78)
            return output["Nikon:FocusDistance"]["val"]

        self.assertEqual(run(), default)
        self.assertEqual(run("-u"), "Inf")
        self.assertTrue(math.isclose(run("-u", "-n"), numeric, rel_tol=1e-12))

    def test_local_reextraction_if_available(self):
        private = Path(__file__).resolve().parents[2] / "private"
        tool = private / "tools/Image-ExifTool-13.68/exiftool"
        if not tool.exists() or not (private / "night/lens-audit/heads").is_dir():
            self.skipTest("Private JPEG prefixes or ExifTool not present")
        recorded = json.loads((audit.BASE / "extraction.json").read_text(encoding="utf8"))
        for group, subdir in (("lens", "lens-audit/heads"), ("shift", "shift/headers"),
                              ("gallery", "gallery/long")):
            folder = private / "night" / subdir
            if not folder.is_dir():
                continue
            with self.subTest(group=group):
                rows, counts = extract.read_collection(group, folder, tool)
                self.assertEqual(counts, recorded["collections"][group])
                if group == "lens":
                    self.assertEqual(rows, self.rows)


if __name__ == "__main__":
    unittest.main()

