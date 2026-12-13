"""Synthetic data only. No camera, ExifTool, Tk window or network required."""
import base64
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from aflab import burst


class BurstTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for group in ("MF", "A01", "B01"):
            d = self.root / group
            d.mkdir()
            for f in ([1] if group == "MF" else [10, 2, 1]):
                im = Image.fromarray((np.indices((64, 96))[0]*f % 255).astype("uint8"))
                im.save(d / f"照片{f}.png")

    def test_orientation_and_sizes(self):
        jpg = self.root / "turn.jpg"
        im = Image.new("RGB", (50, 80))
        exif = Image.Exif()
        exif[274] = 6
        exif[315] = "Private author"
        im.save(jpg, exif=exif)
        read, fmt = burst.read_image(jpg, None, {})
        self.assertEqual((read.size, fmt), ((80, 50), "JPEG"))
        with Image.open(BytesIO(base64.b64decode(burst.encode(read)))) as out:
            self.assertFalse(out.getexif())
            self.assertEqual(out.info, {})
        self.assertEqual(burst.roi_box((80,50)), (15,0,65,50))
        for rect in ((3,1,31,32), (0,1,32,50), (-5,0,60,42), (0,0,1025,33)):
            with self.assertRaises(ValueError):
                burst.roi_box((80,50), rect)

    def test_raw_preview_fallback(self):
        raw = self.root / "file.NEF"
        with self.assertRaises(ValueError):
            burst.read_image(raw, None, {})
        with patch.object(burst, "exif_call", side_effect=[b"", (self.root/"MF/照片1.png").read_bytes()]):
            im, tag = burst.read_image(raw, ["fake"], {"Orientation": 8})
        self.assertEqual((im.size, tag), ((64,96), "PreviewImage"))

    def test_shuffle_and_privacy(self):
        data = burst.build(self.root, seed=17)
        self.assertFalse(data["demo"])
        self.assertEqual(data, burst.build(self.root, seed=17))
        self.assertNotEqual(data["session"], burst.build(self.root, seed=12)["session"])
        ordered = sorted((r for r in data["records"] if r["run"]=="A01"), key=lambda r:r["frame"])
        self.assertEqual([r["file"] for r in ordered], ["照片1.png","照片2.png","照片10.png"])
        self.assertTrue(all(r["pairVerified"] and not r["meta"] for r in data["records"]))
        self.assertNotIn(str(self.root), str(data))
        (self.root/".aflab-synthetic").touch()
        self.assertTrue(burst.build(self.root)["demo"])

    def test_write_safely(self):
        data = burst.build(self.root)
        attack = "</script><script>throw 1</script>"
        data["records"][0]["file"] = attack
        out = self.root/"out"
        path = burst.write_review(data, out)
        page = path.read_text("utf-8")
        self.assertNotIn(attack, page)
        self.assertNotIn("@@PAYLOAD@@", page)
        self.assertIn("default-src 'none'", page)
        manifest = json.loads((out/"manifest.json").read_text("utf-8"))
        self.assertNotIn("img", manifest["records"][0])
        self.assertNotIn("img", manifest["refs"][0])
        self.assertEqual(manifest["records"][0]["file"], attack)
        with self.assertRaises(FileExistsError):
            burst.write_review(data, out)

    def test_bad_groups(self):
        for folder in ("A1","A02"):
            (self.root/folder).mkdir()
            with self.assertRaises(ValueError):
                burst.runs(self.root)
            (self.root/folder).rmdir()
        (self.root/"A01").rename(self.root/"A03")
        with self.assertRaises(ValueError):
            burst.runs(self.root)

    def test_image_origin(self):
        for size, name in [((97,64),"照片2.png"),((96,64),"照片3.jpg")]:
            f = self.root / "B01" / name
            Image.new("RGB",size).save(f)
            with self.assertRaisesRegex(ValueError,"尺寸或图像来源"):
                burst.build(self.root)
            f.unlink()

    def test_no_unverified_raw_transfer(self):
        raw = self.root / "A01/照片2.NEF"
        raw.touch()
        def meta(et, files):
            return [{"ShutterCount": 5, "FocusResult": 1} if f == raw else {} for f in files]
        with patch.object(burst, "get_metadata", side_effect=meta):
            rows = burst.build(self.root, et=["fake"])["records"]
        row, = [r for r in rows if not r["pairVerified"]]
        self.assertFalse(row["meta"])
        self.assertTrue(row["metadataSource"].endswith(".png"))
        self.assertEqual(len(rows), 6)

    def test_pair_conflicts(self):
        first = {"Model":"ABC", "ShutterCount":36, "SubSecDateTimeOriginal":"2026:01:01 10:15:00.21+03:00"}
        second = {"Model":"ABC", "SubSecDateTimeOriginal":"2026:01:01 10:15:00.21"}
        self.assertTrue(burst.pair_status(first, second))
        self.assertFalse(burst.pair_status(first, {"Model":"ABC"}))
        self.assertTrue(burst.pair_status(first, {"ShutterCount":36,"Model":"ABC"}))
        for conflict in [{"ShutterCount":35}, {"Model":"DEF"}, {"SubSecDateTimeOriginal":"2026:01:01 10:15:00.22"}]:
            with self.assertRaises(ValueError):
                burst.pair_status(first, conflict)

    def test_shutter_order_and_gaps(self):
        def meta(et, files):
            return [{"Model":"body","ShutterCount":int(p.stem[2:]),"FocusMode":"AF-C"} for p in files]
        with patch.object(burst, "get_metadata", side_effect=meta):
            data = burst.build(self.root, et=["fake"])
        self.assertEqual([r["file"] for r in data["records"] if r["breakBefore"]], ["照片10.png"]*2)
        self.assertIn("重复", " ".join(data["warnings"]))
        self.assertIn("非手动", " ".join(data["warnings"]))

    def test_gradient(self):
        self.assertEqual(burst.tenengrad(np.full((4,5),220)), 0.)
        self.assertEqual(burst.tenengrad(np.tile([4,3,2,1], (5,1)).astype("uint8")), 64.)
        with self.assertRaises(ValueError):
            burst.tenengrad(np.zeros((1,8)))

    def test_scaled_box(self):
        try:
            from aflab.window import scaled_rect
        except ImportError as exc:
            self.skipTest(str(exc))
        self.assertEqual(scaled_rect((55,35), (5,10), (600,300),(60,30),(10,10)),(0,0,450,250))
