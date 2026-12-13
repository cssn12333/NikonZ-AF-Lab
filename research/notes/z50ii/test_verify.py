"""Small in-memory fixtures for the offline checker. No third-party files."""
import io
import struct
import unittest
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from unittest.mock import patch

import verify


def sample(indices=(), direct=False):
    """Construct a JPEG-like APP1 segment, no image payload."""
    af = bytearray(80)
    af[:8] = b"0402\x02\xc5\0" + bytes([int(direct)])
    af[74] = 1
    for i in indices:
        af[10+i//8] |= 1 << (i%8)
    if direct:
        struct.pack_into("<6H", af, 62, 400, 300, 200, 150, 20, 20)

    def directory(tag, kind, n, value):
        return struct.pack("<HHHIII", 1, tag, kind, n, value, 0)

    header = b"II*\0\x08\0\0\0"
    maker = b"Nikon\0\x02\0\0\0" + header + directory(0xB7, 7, 80, 26) + af
    tiff = header + directory(0x8769, 4, 1, 26) + directory(0x927C, 7, len(maker), 44) + maker
    exif = b"Exif\0\0" + tiff
    return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif


class InMemoryInput:
    def __init__(self, data):
        self.data = data

    def open(self, mode):
        return io.BytesIO(self.data)

    def is_dir(self):
        return False


class CheckTests(unittest.TestCase):
    def test_bit_order_and_rows(self):
        pts = verify.decode(sample([0, 7, 8, 20, 21, 54, 230]))[2]
        self.assertEqual(pts, ["A1", "A8", "A9", "A21", "B1", "C13", "K21"])

    def test_rectangle(self):
        _, _, points, geometry = verify.decode(sample(direct=True))
        self.assertEqual(points, [])
        self.assertEqual(geometry, (400, 300, 200, 150, 20, 20))

    def test_invalid(self):
        for data in [sample([231]), sample([0], direct=True), sample(), sample([2])[:-1]]:
            with self.assertRaises(ValueError):
                verify.decode(data)

    def test_duplicate_and_digest(self):
        head = sample([7]).ljust(verify.PREFIX, b"\0")
        full = head + b"synthetic"
        item = dict(id="example", area="197", source="fixture", layout="bitmap", points="1",
                    full_sha256=sha256(full).hexdigest())
        with patch.object(verify, "manifest", return_value={sha256(head).hexdigest(): item}):
            stream = io.StringIO()
            with redirect_stdout(stream):
                verify.check([InMemoryInput(head), InMemoryInput(full)], None, "subset")
            self.assertIn("unique_prefixes=1 verified_full=1", stream.getvalue())
            with self.assertRaisesRegex(ValueError, "full SHA-256"):
                verify.check([InMemoryInput(full + b"!")], None, "subset")
            with self.assertRaisesRegex(ValueError, "outside manifest"):
                verify.check([InMemoryInput(head[:-1])], None, "subset")

    def test_public_counts(self):
        rows = list(verify.manifest().values())
        self.assertEqual(Counter(r["layout"] for r in rows), {"direct": 15, "bitmap": 9})
        self.assertEqual(sum(int(r["points"]) for r in rows), 382)
        self.assertEqual(sum(int(r["points"]) for r in rows if r["full_sha256"]), 244)


if __name__ == "__main__":
    unittest.main()
