"""Read fixed public-study headers locally and reconcile carriers across manifests.

With no arguments, verify and re-count the redacted tables only. No network,
ExifTool, original photograph or third-party Python package is needed for that.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import io
import json
from pathlib import Path
from struct import unpack_from

from . import gallery
from .burst56 import decode
from .lens_extract import EXAMPLES, index, tiff_and_version

BASE = EXAMPLES / "cohort"
GROUPS = ("gallery", "shift", "lens")
Z5 = b"NIKON Z5_2"
COLUMNS = "collection file partner is_z5ii mode branch".split()
DETAIL = ("collection file lens mm f_number orientation area detection result branch "
          "frame_width frame_height x y width height bits word8 word76 candidate "
          "candidate_set within_3 continuous byte12 packed_start ordinal").split()


def rational(tiff, pos, tag):
    """One unsigned TIFF rational, little endian, in this ExifIFD only."""
    if pos < 8 or pos + 2 > len(tiff):
        raise ValueError("ExifIFD offset")
    n = unpack_from("<H", tiff, pos)[0]
    if pos + 6 + 12*n > len(tiff):
        raise ValueError("Truncated ExifIFD")
    fields = [unpack_from("<HHII", tiff, pos+2+12*i) for i in range(n)]
    found = [(typ, count, addr) for key, typ, count, addr in fields if key == tag]
    if len(found) != 1 or found[0][:2] != (5, 1) or found[0][2]+8 > len(tiff):
        raise ValueError("Expected one unsigned rational")
    a, b = unpack_from("<II", tiff, found[0][2])
    if not a or not b:
        raise ValueError("Invalid focal length or f-number")
    return Fraction(a, b)


@dataclass(frozen=True, repr=False)
class Focus:
    af: bytes
    burst: bytes
    mode: str
    shooting: int
    orientation: int
    lens: str
    mm: Fraction
    aperture: Fraction

    @property
    def branch(self):
        return "direct" if self.af[7] else "bitmap"


def read_header(data, jpeg):
    """Return a transient match key and the comparison fields. Never log the key."""
    tiff, _ = tiff_and_version(data, jpeg)
    root = gallery.ifd0(tiff)

    def field(pos, tag, kind, count=None):
        return gallery.read_ifd(tiff, pos, tag, kind, count)

    model = field(root, 0x110, 2).rstrip(b" \0")
    pos = int.from_bytes(field(root, 0x8769, 4, 1), "little")
    note = field(pos, 0x927c, 7)[10:]
    count = gallery.read_ifd(note, gallery.ifd0(note), 0xa7, 4, 1)
    stamp = field(pos, 0x9003, 2).strip(b" \0")
    sub = field(pos, 0x9291, 2).strip(b" \0")
    if not (model and stamp and sub.isdigit() and any(count)):
        raise ValueError("Incomplete match key")
    key = model, count, stamp, sub
    if model != Z5:
        return key, None
    af, burst, mode, shooting = gallery.parse(tiff)
    orientation = int.from_bytes(field(root, 0x112, 3, 1), "little")
    lens = field(pos, 0xa434, 2).rstrip(b" \0").decode("ascii")
    focus = Focus(af, burst, mode, shooting, orientation, lens,
                  rational(tiff, pos, 0x920a), rational(tiff, pos, 0x829d))
    return key, focus


def verified_prefix(path, entry):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file from the study manifest")
    size = int(entry["bytes"])
    with path.open("rb") as stream:
        prefix = stream.read(size)
    if len(prefix) != size or sha256(prefix).hexdigest() != entry["prefix_sha256"]:
        raise ValueError("Header prefix hash mismatch")
    return prefix


def carriers():
    """Use the LF-normalized SHA-256 pinned by lens_extract.index for each manifest."""
    for group in GROUPS:
        for name, entry in index(group).items():
            yield (group, name), entry


def expected_pairs():
    pairs = {}
    for (group, name), _ in carriers():
        if group == "gallery" and name.endswith(".jpg"):
            partner = gallery.pair_name(name)
            if partner:
                pairs[group, name] = (group, partner)
    return pairs


def reconcile(groups, expected):
    """Match by metadata first. Reject all surprises, including singleton mates."""
    observed = {}
    for members in groups.values():
        if len(members) == 1:
            continue
        if len(members) != 2:
            raise ValueError("Ambiguous exposure collision")
        a, b = members
        if expected.get(b) == a:
            a, b = b, a
        if expected.get(a) != b:
            raise ValueError("Unexpected match across carriers")
        observed[a] = b
    if observed != expected:
        raise ValueError("Expected pair not matched independently")
    return observed


def afc_row(group, name, focus):
    af = focus.af
    burst = decode(focus.burst)
    geom = unpack_from("<6H", af, 62)
    mask = int.from_bytes(af[10:48], "little")
    first, last = (int.from_bytes(af[i:i+2], "little") for i in (8, 76))
    candidate = member = fits = ""
    if focus.branch == "direct":
        if mask or not all(geom):
            raise ValueError("Unexpected direct layout in this subset")
    else:
        if (af[5] != 197 or any(geom) or not mask or mask >> 299
                or first != last or first >= 299):
            raise ValueError("Unexpected bitmap layout in this subset")
        geom = ("",)*6
        row, col = divmod(first, 23)
        candidate = chr(65 + row) + str(col+1)
        member = (mask >> first) & 1
        fits = int(all(max(abs(i//23-row), abs(i%23-col)) <= 3
                       for i in range(299) if mask & (1 << i)))
    values = [group, name, focus.lens, f"{float(focus.mm):g}", f"{float(focus.aperture):g}",
              focus.orientation, af[5], af[4], af[74], focus.branch, *geom, mask.bit_count(),
              first, last, candidate, member, fits, focus.shooting & 1, focus.burst[12],
              int(burst is not None), burst.shot if burst else ""]
    return dict(zip(DETAIL, map(str, values), strict=True))


def rebuild(directories):
    groups = defaultdict(list)
    fields = {}
    for token, entry in carriers():
        group, name = token
        data = verified_prefix(directories[group] / name, entry)
        key, fields[token] = read_header(data, name.endswith(".jpg"))
        groups[key].append(token)
    pairs = reconcile(groups, expected_pairs())
    for a, b in pairs.items():
        if fields[a] is None or fields[a] != fields[b]:
            raise ValueError("Paired AF, burst, lens or exposure fields differ")
    exposures, afc = [], []
    skip = set(pairs.values())
    for token, focus in fields.items():
        if token in skip:
            continue
        group, name = token
        partner = pairs[token][1] if token in pairs else ""
        exposures.append(dict(collection=group, file=name, partner=partner,
                              is_z5ii=str(int(focus is not None)), mode=focus.mode if focus else "",
                              branch=focus.branch if focus else ""))
        if focus and focus.mode == "AF-C":
            afc.append(afc_row(group, name, focus))
    return exposures, afc


def summarize(rows, afc):
    """Check the public partition and re-count it, without needing the private keys."""
    tokens = [(r["collection"], r["file"]) for r in rows]
    mates = [(r["collection"], r["partner"]) for r in rows if r["partner"]]
    if Counter(tokens+mates) != Counter(token for token, _ in carriers()):
        raise ValueError("Missing or duplicate carrier")
    if {(r["collection"], r["file"]): (r["collection"], r["partner"])
            for r in rows if r["partner"]} != expected_pairs():
        raise ValueError("Unexpected JPEG/NEF partition")
    for r in rows:
        valid = (r["mode"] in ("AF-A", "AF-S", "AF-C", "MANUAL")
                 and r["branch"] in ("direct", "bitmap"))
        if not ((r["is_z5ii"] == "1" and valid) or
                (r["is_z5ii"] == "0" and not r["mode"] and not r["branch"])):
            raise ValueError("Inconsistent Z5II scope")
    identifiers = lambda seq: Counter((r["collection"], r["file"], r["branch"]) for r in seq)
    if identifiers(afc) != identifiers(r for r in rows if r["mode"] == "AF-C"):
        raise ValueError("AF-C subset mismatch")

    def counts(seq):
        sub = [r for r in seq if r["is_z5ii"] == "1"]
        pairs = sum(bool(r["partner"]) for r in seq)
        return dict(carriers=len(seq)+pairs, pairs=pairs, exposures=len(seq), z5ii=len(sub),
                    z5ii_modes=dict(Counter(r["mode"] for r in sub)),
                    z5ii_branches=dict(Counter(r["branch"] for r in sub)))

    return dict(total=counts(rows),
                collections={g: counts([r for r in rows if r["collection"] == g]) for g in GROUPS},
                z5ii_afc={field: dict(Counter(r[field] for r in afc))
                          for field in ("lens", "branch", "area", "result", "packed_start")})


def render(rows, afc):
    report = summarize(rows, afc)
    output = {}
    for filename, columns, data in (("exposures.csv", COLUMNS, rows), ("afc.csv", DETAIL, afc)):
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
        output[filename] = stream.getvalue()
    report["table_sha256_lf"] = {k: sha256(v.encode()).hexdigest() for k, v in output.items()}
    output["summary.json"] = json.dumps(report, sort_keys=True, indent=2)+"\n"
    return output


def check_examples():
    def read(name):
        with (BASE / name).open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    output = render(read("exposures.csv"), read("afc.csv"))
    if any((BASE / name).read_text("utf-8") != data for name, data in output.items()):
        raise ValueError("Redacted reference tables and summary disagree")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for group in GROUPS:
        parser.add_argument("--"+group+"-dir", type=Path)
    parser.add_argument("--out", type=Path, help="new directory for a full offline replay")
    args = parser.parse_args()
    folders = {g: getattr(args, g+"_dir") for g in GROUPS}
    if args.out or any(folders.values()):
        if not args.out or not all(folders.values()) or args.out.exists():
            parser.error("Provide all three header directories and a new output directory")
        output = render(*rebuild(folders))
        args.out.mkdir(parents=True)
        for name, data in output.items():
            (args.out / name).write_text(data, encoding="utf-8", newline="\n")
        print("Rebuilt from verified local prefixes.")
    else:
        output = check_examples()
        print("Recounted redacted tables only. No headers read.")
    print(output["summary.json"], end="")


if __name__ == "__main__":
    main()
