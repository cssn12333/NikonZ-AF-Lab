"""Reproduce a Nikon 0x0056 burst-field omission with generated 16x16 JPEGs.

No original photograph or network connection required. Only Pillow is non-stdlib.
Do not use these artificial MakerNotes to infer camera behaviour.
"""
import argparse
from collections import Counter
import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from struct import pack, unpack
import subprocess
from tempfile import TemporaryDirectory

FIELDS = ("BurstStartSlotNumber", "BurstStartFolderNumber", "BurstStartImageNumber",
          "BurstStartImageType", "BurstShotNumber")


@dataclass(frozen=True)
class Descriptor:
    slot: int
    folder: int
    start: int
    kind: int
    shot: int

    def values(self):
        return tuple(asdict(self).values())

    def block(self, byte12=0):
        if (self.slot not in (1, 2) or not 100 <= self.folder <= 999
                or not 1 <= self.start <= 9999 or not 0 <= self.kind < 32
                or not 1 <= self.shot < 2**32 or byte12 not in (0, 1)):
            raise ValueError(self)
        bits = ((self.slot-1) << 29) | (self.folder << 19) | (self.start << 5) | self.kind
        return pack("<4sIII", b"0100", bits, self.shot, byte12)


def decode(block):
    """Return packed start and ordinal, or None for an empty series entry."""
    if len(block) != 16 or block[:4] != b"0100":
        raise ValueError("Expected a 16-byte Nikon 0100 descriptor")
    _, bits, shot, _ = unpack("<4sIII", block)
    if not bits:
        if shot:
            raise ValueError("Ordinal without a packed start")
        return None
    if bits >> 30 or not shot:
        raise ValueError("Unknown flags or invalid ordinal")
    d = Descriptor(((bits >> 29) & 1)+1, (bits >> 19) & 1023, (bits >> 5) & 16383, bits & 31, shot)
    d.block()
    return d


def make_jpeg(path, descriptor):
    """A little-endian embedded Nikon TIFF containing one 0x0056 entry."""
    from PIL import Image
    block = descriptor.block() if descriptor else b"0100"+bytes(12)
    ifd = pack("<IH", 8, 1) + pack("<HHIII", 0x56, 7, len(block), 26, 0)
    maker = b"Nikon\0\2\x11\0\0II*\0"+ifd+block
    exif = Image.Exif()
    exif[0x10F] = "NIKON CORPORATION"
    exif[0x110] = "NIKON Z5_2"
    exif[0x8769] = {0x927C: maker}
    Image.new("RGB", (16,16), (64,64,64)).save(path, exif=exif)


def fixtures(folder):
    folder.mkdir(parents=True, exist_ok=False)
    cases = {"empty.jpg": None}
    for kind in (0, 2):
        for slot in (1, 2):
            for n in [*range(1,65), 272, 616, 9992, 9999]:
                cases[f"kind{kind}-slot{slot}-{n:04}.jpg"] = Descriptor(slot, 100, n, kind, 5)
    for name, d in cases.items():
        make_jpeg(folder / name, d)
    return cases


def command(executable):
    p = Path(executable).resolve(strict=True)
    return [str(p)] if p.suffix.lower() == ".exe" else ["perl", str(p)]


def read_tags(executable, folder, fields, *, allow_header_warning=False):
    """Read only from immediate .jpg/.nef files, pass one directory as cwd."""
    proc = subprocess.run(
        [*command(executable), "-config", "", "-j", "-n", "-ext", "jpg", "-ext", "nef",
         "-FileName", "-ExifToolVersion", "-Warning", "-Error", *("-"+k for k in fields), "."],
        cwd=folder, capture_output=True, check=True, timeout=180)
    result = {}
    for row in json.loads(proc.stdout):
        name = row.pop("FileName")
        row.pop("SourceFile")
        if name in result or "Error" in row:
            raise ValueError(f"Duplicate or failed file: {name}")
        warning = row.pop("Warning", None)
        if warning and not (allow_header_warning and name.lower().endswith(".nef")
                            and warning.startswith("Error reading binary data from file")):
            raise ValueError(f"{name}: {warning}")
        result[name] = row
    return result


def compare(cases, read):
    if cases.keys() != read.keys():
        raise ValueError("ExifTool and generated inputs differ")
    versions = {r["ExifToolVersion"] for r in read.values()}
    if len(versions) != 1:
        raise ValueError("Mixed tool versions")
    stats = Counter()
    rows = []
    for name, expected in cases.items():
        observed = tuple(read[name].get(f) for f in FIELDS)
        blank = (None,) * len(FIELDS)
        truth = expected.values() if expected else blank
        cls = "empty" if not expected else ("JPEG" if not expected.kind else "NEF")
        case = "empty" if not expected else ("8m" if expected.start % 8 == 0 else "other")
        outcome = ("match" if truth == observed else "missing" if observed == blank else "mismatch")
        stats[cls + "_" + case + "_" + outcome] += 1
        rows.append({"case":name, "start_kind":cls, "expected":truth[2],
                     "low_byte":expected.block()[4] if expected else 0,
                     "observed":observed[2], "outcome":outcome})
    return {"version":versions.pop(), "total":len(rows), "counts":dict(sorted(stats.items()))}, rows


def run(folder, cases, exe, out, title):
    summary, rows = compare(cases, read_tags(exe, folder, FIELDS))
    with (out / (title+".csv")).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--exiftool", type=Path, required=True, help="ExifTool .exe or Perl entry script")
    p.add_argument("--compare", type=Path, help="Optional second, separate ExifTool installation")
    p.add_argument("--keep", action="store_true", help="Keep generated files in OUT/fixtures")
    a = p.parse_args()
    out = a.out.resolve()
    out.mkdir(exist_ok=False, parents=True)
    with TemporaryDirectory(dir=out) as d:
        folder = (out if a.keep else Path(d)) / "fixtures"
        cases = fixtures(folder)
        results = {"synthetic":True, "original": run(folder,cases,a.exiftool,out,"original")}
        if a.compare:
            results["alternative"] = run(folder,cases,a.compare,out,"alternative")
        text = json.dumps(results,indent=2,sort_keys=True)+"\n"
        (out/"summary.json").write_text(text,encoding="utf-8",newline="\n")
        print(text,end="")


if __name__ == "__main__":
    main()
