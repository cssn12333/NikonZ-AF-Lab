"""Audit the strict sign of the original six-group blue H1 tile contrasts.

No network, image output, per-location data or changes to the frozen pipeline.
A table-only audit requires only the Python standard library.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import file_digest, sha256
import io
from math import prod
import os
from pathlib import Path
import subprocess

EX = Path(__file__).resolve().parents[1] / "examples"
DATA = EX / "row-ties"
ORIGINAL = {
    "primary": "6f32729c4dc6849aa1bb9b015d0f595d9949cb9dbd3af310c9d0778e18d865d7",
    "holdout": "a19e8fbb419afb5de7eaa9dbaf4a43e0aab4d6752258e238812d86a376b1aa0f",
    "decoder_change": "92a5c1a25f825f23242ddfcc4b9716640bef5ad99bb99e5206cfbb33af80b880",
    "refs": "cc57ccd77fd811f50cdd09383c27392e955ee5aec0b3a4899405e9a35a341f2f",
    "files": "81769ea24d450170e87a430cd8e18e7fe5b52af0f7b5eda86472da1626b02fad",
    "decoders": "651e7fc283a0171a1c0ae2be2d7b22ce0ef738ddb64567ecf8ad65acaa4ae0f4",
    "checked": "d9eac7ccac7e2362cfd9b6791d37259caf835926fe937331edbd83d1aa288d11",
}
ARCHIVE = {
    "7745.NEF": "387d613e1f81e43a704bc349d7c64ef297880a8f306b001baf8be39856c532de",
    "7744.NEF": "133d8a624f2d39769dec3cb9e7b9ae81971ae8787b5e8d0675bc6ecd27ddef4b",
    "7746.NEF": "ba6c66ece60b18eaf6a3461ecfbccd346af785a1db311b3e651ae0284232a1c8",
}
TABLES = ("primary", "holdout", "decoder_change")
PHASES = (1, 3, 5, 7, 9, 11)


def read(path, digest=None):
    contents = path.read_bytes().replace(b"\r\n", b"\n")
    if digest and sha256(contents).hexdigest() != digest:
        raise ValueError("Frozen table mismatch: "+path.name)
    return list(csv.DictReader(contents.decode("utf-8").splitlines()))


def manifests():
    source = {k: read(EX/"rows"/(k+".csv"), digest) for k, digest in ORIGINAL.items()}
    hashes = ARCHIVE.copy()
    hashes.update({r["id"]+".NEF": r["archive_nef_sha256"] for r in source["refs"]})
    hashes.update({r["file"]: r["sha256"] for r in source["checked"]})
    black = {r["id"]+".NEF": int(r["black"]) for r in source["files"]}
    black.update({r["file"]: 1008 for r in source["checked"]})
    decoded = {r["file"]: r for r in source["decoders"]}
    if len(set(hashes.values())) != 11 or not hashes.keys() == black.keys() == decoded.keys():
        raise ValueError("Cohort mismatch")
    return source, hashes, black, decoded


def compare(values, phase):
    """Return -1, 0 or +1. Each v is 2*median + 1, a positive integer."""
    if len(values) != 6 or phase not in PHASES:
        raise ValueError("Expected six blue row groups and an odd phase")
    v = [int(x) for x in values]  # arbitrary precision even for NumPy integer input
    if min(v) <= 0 or any(n != original for n, original in zip(v, values)):
        raise ValueError("Need positive integral transformed medians")
    k = PHASES.index(phase)
    delta = v[k]**5 - prod(v[:k]+v[k+1:])
    return int(delta > 0)-int(delta < 0)


def groups(raw, black):
    """Yield six transformed medians from each eligible 48x48 blue tile."""
    import numpy as np
    if raw.ndim != 2 or raw.dtype != np.uint16 or raw.max() >= 16384:
        raise ValueError("Need a 14-bit integer mosaic")
    # The pinned sample offsets are all multiples of 12 rows.
    b = raw[1::2, 1::2].astype(np.int32)
    for y in range(24, len(b)-24-48+1, 48):
        for x in range(24, b.shape[1]-24-48+1, 48):
            a, center, c = (b[y:y+48, x+j:x+j+48] for j in (-1,0,1))
            low, high = np.minimum(np.minimum(a,center),c), np.maximum(np.maximum(a,center),c)
            valid = (low > black+32) & (20*high < 19*16383)
            residual = np.abs(2*center-a-c)
            values = []
            for i in range(6):
                part = residual[i::6][valid[i::6]]
                n = len(part)
                if n < 192:
                    break
                # For odd n both indices select the same observation.
                part.sort()
                values.append(int(part[(n-1)//2])+int(part[n//2])+1)
            if len(values) == 6 and sum(sorted(values)[2:4]) >= 10:
                yield tuple(values)


def gate(r, n, negative):
    if not r["passed"]:
        return ""
    change = "dnglab_pct" in r
    reduction = float(r["dnglab_pct" if change else "reduction_pct"])
    ok = (n >= 100 and r["strict_minimum"] == "True" and reduction >= 10
          and 5*negative > 3*n and float(r["tail"]) <= .01)
    return str(ok)


def identity(table, r):
    name = r["id"]+".NEF" if table == "primary" else r["file"]
    phase = int(r["phase" if table == "decoder_change" else "tested"])
    return name, phase


def summarize(table, r, n, negative, tied):
    name, phase = identity(table, r)
    old = round(n*float(r["negative_pct"])/100)
    old_pct = round(100*old/n, 6)
    if (n != int(r["n" if table == "decoder_change" else "retained"])
            or old_pct != float(r["negative_pct"]) or gate(r,n,old) != r["passed"]
            or not 0 <= negative <= old <= negative+tied <= n):
        raise ValueError("Frozen counts or sign partition mismatch: "+name)
    return dict(file=name, phase=phase, n=n, original=old, strict=negative,
                ties=tied, positive=n-negative-tied, excess=old-negative,
                original_pct=old_pct, strict_pct=round(100*negative/n,6),
                delta_pp=round(100*(negative-old)/n,6),
                original_pass=r["passed"], strict_pass=gate(r,n,negative))


def image(path, reader, exe, matrix, black):
    if reader == "rawpy":
        import rawpy
        with rawpy.imread(str(path)) as frame:
            if (frame.raw_pattern.tolist() != [[0,1],[3,2]] or frame.color_desc != b"RGBG"
                    or frame.sizes.top_margin or frame.sizes.left_margin
                    or set(frame.black_level_per_channel) != {black} or frame.white_level != 16383):
                raise ValueError("Unexpected CFA, margins or levels")
            raw = frame.raw_image.copy()
    else:
        import numpy as np
        stream = subprocess.check_output([exe,"analyze","--raw-pixel",path],
                                         env=dict(os.environ, RAYON_NUM_THREADS="1"),timeout=150)
        line, split, body = stream.partition(b"\n")
        w,h = map(int, matrix["dnglab_size"].split("x"))
        if not split or line != f"P5 {w} {h} 65535".encode():
            raise ValueError("Unexpected dnglab header")
        raw = np.frombuffer(body,dtype=">u2").reshape(h,w).astype(np.uint16)
    if (matrix[reader+"_size"] != f"{raw.shape[1]}x{raw.shape[0]}" or
            matrix[reader+"_sha256"] != sha256(raw.astype("<u2",copy=False).tobytes()).hexdigest()):
        raise ValueError("Unexpected pixel data: "+path.name)
    return raw


def csv_text(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def recalculate(dirs, exe, reviews):
    source, hashes, black, decoded = manifests()
    paths = {}
    for name,digest in hashes.items():
        if not reviews and not name[0].isdigit():
            continue
        matches = [p/name for p in dirs if (p/name).is_file()]
        if len(matches) != 1 or matches[0].is_symlink():
            raise ValueError("Need one input: "+name)
        with matches[0].open("rb") as f:
            if file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Input digest mismatch: "+name)
        paths[name] = matches[0]
    output = {}
    for table in TABLES:
        reader = "dnglab" if table == "decoder_change" else "rawpy"
        if reader == "dnglab" and not exe:
            continue
        result = []
        for row in source[table]:
            name, phase = identity(table,row)
            if name not in paths:
                continue
            raw = image(paths[name],reader,exe,decoded[name],black[name])
            signs = Counter(compare(tile,phase) for tile in groups(raw,black[name]))
            del raw
            result.append(summarize(table,row,signs.total(),signs[-1],signs[0]))
        if result:
            output[table] = csv_text(result)
    return output


def verify():
    source = manifests()[0]
    for table in TABLES:
        recorded = read(DATA/(table+".csv"))
        changed = 0
        for row,current in zip(source[table], recorded, strict=True):
            result = summarize(table,row,int(current["n"]),int(current["strict"]),int(current["ties"]))
            if current != {k:str(v) for k,v in result.items()}:
                raise ValueError("Inconsistent summary: "+table)
            changed += result["excess"] > 0
        print(table, "changed rows", changed, "/", len(recorded))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, nargs="+", help="one or more local NEF directories")
    parser.add_argument("--include-reviews", action="store_true")
    parser.add_argument("--dnglab", type=Path, help="also audit the secondary decoder")
    parser.add_argument("--out", type=Path, help="new directory for recalculated tables")
    args = parser.parse_args()
    if not any(vars(args).values()):
        return verify()
    if not args.inputs or not args.out or args.out.exists():
        parser.error("Supply input directories and a new output directory")
    tables = recalculate(args.inputs, args.dnglab.resolve() if args.dnglab else None, args.include_reviews)
    args.out.mkdir(parents=True)
    for table, contents in tables.items():
        (args.out/(table+".csv")).write_text(contents, encoding="utf-8", newline="\n")
        print(table, "rows", len(contents.splitlines())-1)


if __name__ == "__main__":
    main()
