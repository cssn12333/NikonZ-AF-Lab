"""Offline Z50II AFInfo2 0402 check against pinned inputs. Python 3.10+.

Only reads the specified JPEGs or their 65,538-byte prefixes. No network calls.
An optional ExifTool 13.68 executable can independently decode each EXIF TIFF.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import struct
import subprocess
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREFIX = 65538
FIELDS = (
    "AFImageWidth", "AFImageHeight", "AFAreaXPosition", "AFAreaYPosition",
    "AFAreaWidth", "AFAreaHeight",
)
CODES = ("AFDetectionMethod", "AFAreaMode", "AFCoordinatesAvailable", "FocusResult")


def require(cond, detail):
    if not cond:
        raise ValueError(detail)


def entry(tiff, tag, ifd=None):
    """Read one IFD pointer or UNDEFINED data block in this sample format."""
    require(tiff[:2] in {b"II", b"MM"}, "TIFF byte order")
    order = "<" if tiff[:2] == b"II" else ">"
    magic, start = struct.unpack_from(order + "HI", tiff, 2)
    require(magic == 42, "not classic TIFF")
    offset = start if ifd is None else ifd
    n, = struct.unpack_from(order + "H", tiff, offset)
    require(offset + 2 + 12*n <= len(tiff), "incomplete IFD")
    for i in range(n):
        code, kind, count, pos = struct.unpack_from(
            order + "HHII", tiff, offset + 2 + 12*i)
        if code == tag:
            if tag == 0x8769:
                require(kind == 4 and count == 1, "invalid Exif IFD pointer")
                return pos
            require(kind == 7 and count > 4 and pos + count <= len(tiff), "invalid tag data")
            return tiff[pos:pos+count]
    raise ValueError(f"missing TIFF tag {tag:#06x}")


def decode(head):
    require(head[:4] == b"\xff\xd8\xff\xe1" and head[6:12] == b"Exif\0\0",
            "expected JPEG with first segment EXIF APP1")
    end = 4 + int.from_bytes(head[4:6], "big")
    require(12 < end <= len(head), "truncated APP1")
    tiff = head[12:end]
    maker = entry(tiff, 0x927C, entry(tiff, 0x8769))
    require(maker.startswith(b"Nikon\0\x02"), "Nikon type 2 MakerNote required")
    af = entry(maker[10:], 0x00B7)
    require(len(af) == 80 and af[:4] == b"0402", "expected 80-byte 0402 record")
    require(af[4] == 2 and af[74] == 1, "method/result differ from this cohort")
    mask = int.from_bytes(af[10:39], "little")
    require(mask >> 231 == 0, "unexpected padding bit")
    points = [f"{chr(65+i//21)}{i%21+1}" for i in range(231) if mask & (1 << i)]
    geom = struct.unpack_from("<6H", af, 62)
    if af[7] == 0:
        require(points and not any(geom), "inconsistent bitmap")
    else:
        require(af[7] == 1 and not points and min(geom[:2]+geom[4:]) > 0,
                "inconsistent direct rectangle")
    return tiff, af, points, geom


def compare(tool, tiff, af, points, geom):
    flags = ["-config", "", "-j", "-Model", "-ExifToolVersion", "-AFInfo2Version",
             "-AFPointsUsed", *["-" + k + "#" for k in CODES + FIELDS], "-"]
    result = subprocess.run(tool + flags, input=tiff, check=True, timeout=40, capture_output=True)
    d, = json.loads(result.stdout)
    require(d.get("Model") == "NIKON Z50_2" and d.get("AFInfo2Version") == "0402",
            "ExifTool model or version mismatch")
    require(str(d.get("ExifToolVersion")) == "13.68", "comparison requires ExifTool 13.68")
    require([d.get(k) for k in CODES] == [af[i] for i in (4, 5, 7, 74)], "tag mismatch")
    require(d.get("AFPointsUsed", "") in (["", "(none)"] if not points else [",".join(points)]),
            "point label mismatch")
    require(tuple(d.get(k) or 0 for k in FIELDS) == geom, "geometry mismatch")


def manifest():
    with (HERE / "manifest.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    index = {r["prefix_sha256"]: r for r in rows}
    require(len(index) == len(rows) == len({r["id"] for r in rows}) == 24, "manifest size")
    require(sum(bool(r["full_sha256"]) for r in rows) == 7, "full cohort size")
    return index


def inputs(paths):
    for path in paths:
        if path.is_dir():
            for item in sorted(path.iterdir()):
                if item.suffix.lower() in {".jpg", ".jpeg"} and item.is_file() and not item.is_symlink():
                    yield item
        else:
            yield path


def check(paths, tool, scope):
    known = manifest()
    seen, verified = set(), set()
    counts = Counter()
    hits = Counter()
    for path in inputs(paths):
        with path.open("rb") as handle:
            head = handle.read(PREFIX)
            row = known.get(hashlib.sha256(head).hexdigest())
            require(row is not None, "input outside manifest or prefix has changed")
            name = row["id"]
            extra = handle.read(1)
            if extra and row["full_sha256"]:
                digest = hashlib.sha256(head + extra)
                for block in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(block)
                require(digest.hexdigest() == row["full_sha256"], f"{name} full SHA-256 mismatch")
                verified.add(name)
        if name in seen:
            continue
        seen.add(name)
        tiff, af, points, geom = decode(head)
        if tool:
            compare(tool, tiff, af, points, geom)
        layout = "bitmap" if points else "direct"
        require((af[5], layout, len(points)) ==
                (int(row["area"]), row["layout"], int(row["points"])), f"{name} count mismatch")
        group = (row["source"], af[5], layout)
        counts[group] += 1
        hits[group] += len(points)
    require(seen, "no matching files")
    if scope in {"full", "all"}:
        require(len(verified) == 7, "expected seven verified full JPEGs")
    if scope == "all":
        require(len(seen) == 24, "expected all 24 prefixes")
    print(f"unique_prefixes={len(seen)} verified_full={len(verified)} exiftool={bool(tool)}")
    print("source,area,layout,files,points")
    for key in sorted(counts):
        print(*key, counts[key], hits[key], sep=",")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="+", type=Path, help="JPEG paths or a flat folder of JPEGs")
    ap.add_argument("--scope", choices=("subset", "full", "all"), default="subset",
                    help="require matching inputs, seven full files, or all prefixes plus seven full files")
    ap.add_argument("--exiftool", type=Path, help="optional trusted ExifTool 13.68 executable or Perl script")
    ap.add_argument("--perl", action="store_true", help="run the supplied ExifTool script using perl")
    opt = ap.parse_args()
    if opt.perl and not opt.exiftool:
        ap.error("--perl needs --exiftool")
    try:
        tool = None
        if opt.exiftool:
            tool = (["perl"] if opt.perl else []) + [str(opt.exiftool.resolve(strict=True))]
        check(opt.input, tool, opt.scope)
    except (OSError, ValueError, struct.error, subprocess.SubprocessError) as error:
        ap.exit(1, f"check failed: {error}\n")


if __name__ == "__main__":
    main()
