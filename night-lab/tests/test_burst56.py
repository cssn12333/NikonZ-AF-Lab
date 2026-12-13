from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from afnight.burst56 import Descriptor, FIELDS, decode, fixtures, compare
from afnight import gallery


class DescriptorTests(unittest.TestCase):
    def test_literals(self):
        # Synthetic 0100 examples including a zero first byte.
        self.assertEqual(decode(bytes.fromhex("30313030002220030100000001000000")),
                         Descriptor(1,100,272,0,1))
        self.assertEqual(decode(bytes.fromhex("30313030004d20030500000001000000")),
                         Descriptor(1,100,616,0,5))
        self.assertIsNone(decode(b"0100"+bytes(12)))

    def test_every_start(self):
        for n in range(1,10000):
            for kind in (0,2):
                d=Descriptor(1+n%2,100+n%900,n,kind,n+10)
                block=d.block(n%2)
                self.assertEqual(decode(block),d)
                self.assertEqual(block[4]==0, n%8==0 and kind==0)

    def test_errors(self):
        for d in [b"",b"0200"+bytes(12),b"0100"+bytes(4)+b"\x01"+bytes(7),
                  b"0100"+bytes(3)+b"\x80"+bytes(8)]:
            with self.assertRaises(ValueError):
                decode(d)
        for args in [(0,100,1,0,1),(2,99,4,2,7),(1,101,0,0,1),(1,100,1,0,0)]:
            with self.assertRaises(ValueError):
                Descriptor(*args).block()

    def test_fake_reader(self):
        with TemporaryDirectory() as temp:
            cases=fixtures(Path(temp)/"set")
            self.assertEqual(len(cases),273)
            decoded={}
            for key,d in cases.items():
                row={"ExifToolVersion":0}
                if d and d.block()[4]:
                    row.update(zip(FIELDS,d.values()))
                decoded[key]=row
            stats,rows=compare(cases,decoded)
            self.assertEqual(stats["counts"]["JPEG_8m_missing"],22)
            self.assertEqual(stats["counts"]["NEF_8m_match"],22)
            self.assertEqual(sum(r["outcome"]=="missing" for r in rows),22)
            decoded.pop("empty.jpg")
            with self.assertRaises(ValueError):
                compare(cases,decoded)

    def test_bad_shot_is_not_match(self):
        d=Descriptor(2,102,300,2,3)
        row=dict(zip(FIELDS,d.values()))
        row.update(BurstShotNumber=2,ExifToolVersion=1)
        _,rows=compare({"x":d},{"x":row})
        self.assertEqual(rows[0]["outcome"],"mismatch")


class HeaderTests(unittest.TestCase):
    def test_pairs(self):
        index=gallery.load_index()
        jpg=[f for f in index if f.endswith(".jpg")]
        partners={gallery.pair_name(f) for f in jpg}-{None}
        self.assertEqual(len(jpg),119)
        self.assertEqual(len(partners),35)
        self.assertEqual(set(index)-set(jpg),partners)
        self.assertIsNone(gallery.pair_name("DK-04.jpg"))
        self.assertEqual(gallery.pair_name("DKP-04.jpg"),"DK-04.nef")

    def test_corrupt_ifd(self):
        for blob in [b"",b"\xff\xd8\xff\xe1\xff\xabExif\0\0",b"MM\0*"+bytes(127),
                     b"II*\0\x08\0\0\0\xff\x01\x00\x00"]:
            with self.assertRaises(ValueError):
                gallery.parse(blob)

    def test_synthetic_af(self):
        af=bytearray(80)
        af[:8]=b"0402\x02\xc4\x00\x01"
        af[74]=1
        rect=[6048,4032,2991,2256,266,266]
        af[62:74]=b"".join(v.to_bytes(2,"little") for v in rect)
        meta={"FocusMode":"AF-C  ","AFInfo2Version":"0402","AFDetectionMethod":2,"FocusResult":1,
              "AFAreaMode":196,"AFCoordinatesAvailable":1,"ShootingMode":33,"PixelShiftActive":1,
              **dict(zip(gallery.RECT,rect))}
        desc=Descriptor(1,103,3261,0,1)
        blocks=(af,desc.block(1),"AF-C",33)
        self.assertEqual(gallery.verify(meta,blocks),desc.values())
        meta["AFAreaXPosition"]+=1
        with self.assertRaises(ValueError):
            gallery.verify(meta,blocks)
