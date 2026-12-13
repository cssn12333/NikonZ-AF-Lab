"""Preview geometry, full-file integrity and privacy controls without camera files."""

import base64
import hashlib
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from PIL import Image

from aflab import z5, z5_overlay as overlay


class OverlayTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c["id"]: c for c in z5.load_cases()}

    def test_reject_truncated_or_modified_nef(self):
        blob = b"fixture header plus pixels"
        expected = hashlib.sha256(blob).hexdigest()
        path = Mock()
        path.open.side_effect = [BytesIO(blob), BytesIO(blob[:10]), BytesIO(blob + b"x")]
        overlay.verify_archive(path, expected)
        for _ in range(2):
            with self.assertRaises(ValueError):
                overlay.verify_archive(path, expected)

    def test_reject_small_preview_or_changed_output(self):
        case = self.cases[7740]
        with self.assertRaises(ValueError):
            overlay.photo(case, Mock(size=(4032, 4032)), "PreviewImage")
        with self.assertRaises(ValueError):
            overlay.photo(case, Mock(size=(6048, 4032)), "JpgFromRaw")

    @patch.object(overlay, "thumbnail", return_value="stub")
    def test_all_projected_centers_and_gutters(self, _thumb):
        photos = {}
        for key, case in self.cases.items():
            _, w, h = z5.CROPS[tuple(case["crop_hi_speed"])]
            record = overlay.photo(case, Mock(size=(w, h)), "JpgFromRaw")
            photos[key] = record
            self.assertIn(record["preferred"], record["positions"])
            self.assertEqual((h * overlay.WIDTH) % w, 0)
            self.assertEqual(record["bottom"] > h, key in (7740, 7744))
            centers = list(record["positions"].values())
            self.assertTrue(all(0 <= x < w and 0 <= y < record["bottom"]
                                for triplet in centers for x, y in triplet))
            self.assertEqual(sum(y >= h for triplet in centers for x, y in triplet),
                             {7740: 11, 7744: 5}.get(key, 0))
        self.assertEqual(sum(len(r["positions"]) for r in photos.values()), 287)
        self.assertEqual(photos[7740]["positions"]["M12"][0], [2016, 3744])
        self.assertAlmostEqual(photos[7740]["positions"]["M12"][2][1], 4626.58, places=2)
        self.assertEqual(photos[7737]["positions"]["H8"][0][0], 968)
        self.assertEqual(photos[7745]["positions"]["H8"][0][0], 2000)

    def test_export_keeps_aspect_and_drops_original_metadata(self):
        image = Image.new("RGB", (3024, 1700))
        image.getexif()[0x110] = "private"
        image.info.update(comment=b"private", icc_profile=b"private")
        jpeg = base64.b64decode(overlay.thumbnail(image))
        with Image.open(BytesIO(jpeg)) as decoded:
            self.assertEqual(decoded.size, (1512, 850))
            self.assertEqual(decoded.format, "JPEG")
            self.assertFalse(decoded.getexif())
        self.assertNotIn(b"private", jpeg)
        with self.assertRaises(ValueError):
            overlay.thumbnail(Image.new("RGB", (11, 7)))

    def test_html_has_local_data_only_and_no_injected_script(self):
        page = overlay.render([{"note": "</script><script>unexpected()"}])
        self.assertNotIn("@@DATA@@", page)
        self.assertNotIn("<script>unexpected()", page)
        self.assertIn("default-src 'none';img-src data:", page)
        self.assertNotIn("https://", page)

    def test_private_destination_and_tool_required(self):
        with self.assertRaises(ValueError):
            overlay.destination(Path(__file__).resolve().parents[1] / "examples/z5")
        with self.assertRaises(ValueError):
            overlay.collect(Path("."), None)
