"""Check the Nikon 0x0056 offset-12 interpretation on 45 fixed CC0 NEF headers."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256, file_digest
from http.client import HTTPSConnection, HTTPException
import json
from pathlib import Path
import re
import struct
import subprocess
import time

from .burst56 import FIELDS, command, decode
from .gallery import ifd0, read_ifd

ROOT = Path(__file__).resolve().parents[2]
CATALOG = Path(__file__).resolve().parents[1] / "examples/shift/catalog.csv"
DEFAULT_ET = ROOT / "private/tools/Image-ExifTool-13.68/exiftool"
CASES = (3582, 4136, 4160, 4213, *range(5146, 5149), *range(6616, 6619), *range(6885, 6888),
         *range(7735, 7739), *range(7740, 7747), *range(7762, 7771), *range(7808, 7820))
RECHECK = (5147, 6885)
HOST = "raw.pixls.us"
TAGS = ("ExifToolVersion FirmwareVersion Model FirmwareVersion56 PixelShiftActive ShootingMode "
        "FocusMode ShutterMode VibrationReduction FileNumber PixelShiftShooting FocusShiftShooting "
        "Error Warning").split() + list(FIELDS)
BLANK = (None,) * len(FIELDS)


def catalog():
    with CATALOG.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if tuple(int(r["archive_id"]) for r in rows) != CASES:
        raise ValueError("Unexpected archive ID set")
    for r in rows:
        key = int(r["archive_id"])
        path = r["url"].removeprefix(f"https://{HOST}")
        if (not re.fullmatch(fr"/getfile\.php/{key}/nice/Nikon%20-%20Z[0-9A-Za-z_%.-]+\.NEF", path)
                or r["url"] != f"https://{HOST}{path}" or not 100_000 <= int(r["bytes"]) <= 524_288
                or any(not re.fullmatch("[a-f0-9]{64}", r[k])
                       for k in ("prefix_sha256", "archive_nef_sha256"))):
            raise ValueError(f"{key} invalid archive record")
    return {int(r["archive_id"]): r for r in rows}


def verify(data, item):
    if len(data) != int(item["bytes"]) or sha256(data).hexdigest() != item["prefix_sha256"]:
        raise ValueError(f"{item['archive_id']} header checksum mismatch")


def fetch_header(item):
    """Read a bounded, pinned HTTPS prefix. No redirect or full-image fallback."""
    path = item["url"].removeprefix(f"https://{HOST}")
    length = int(item["bytes"])
    connection = HTTPSConnection(HOST, timeout=30)
    try:
        connection.request("GET", path, headers={"User-Agent": "Nikon-metadata-validation/1.0",
                                                 "Range": f"bytes=0-{length-1}"})
        response = connection.getresponse()
        if response.status not in (200, 206):
            raise ValueError(f"Failure HTTP {response.status}")
        if response.status == 206 and not response.getheader("Content-Range", "").startswith("bytes 0-"):
            raise ValueError("Unexpected range")
        data = response.read(length)
        verify(data, item)
        return data
    finally:
        connection.close()


def local_headers(folder, index, fetch):
    if fetch and folder.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep NEF headers outside the public project")
    for i, item in index.items():
        path = folder / f"{i}.NEF"
        if not path.exists() and fetch:
            time.sleep(2)
            data = fetch_header(item)
            folder.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(data)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular file {i}.NEF")
        with path.open("rb") as f:
            data = f.read(int(item["bytes"]))
        verify(data, item)
        yield i, data


def read_raw(data):
    """No marker scans. Distinguish absent tags from descriptors filled with zeroes."""
    start = ifd0(data)
    model = read_ifd(data, start, 0x110, 2).rstrip(b"\0 ").decode("ascii")
    pos = int.from_bytes(read_ifd(data, start, 0x8769, 4, 1), "little")
    maker = read_ifd(data, pos, 0x927C, 7)
    if not maker.startswith(b"Nikon\0\2"):
        raise ValueError("Expected Nikon Type 3 MakerNote")
    nikon = maker[10:]
    base = ifd0(nikon)
    mode = read_ifd(nikon, base, 7, 2).rstrip(b"\0 ").decode("ascii")
    shooting = int.from_bytes(read_ifd(nikon, base, 0x89, 3, 1), "little")
    shutter = int.from_bytes(read_ifd(nikon, base, 0x34, 3, 1), "little")
    vr = read_ifd(nikon, base, 0x1f, 7)
    if vr[:4] != b"0200" or len(vr) < 5:
        raise ValueError("Unexpected VR block")
    checks = {"Model": model, "FocusMode": mode, "ShootingMode": shooting,
              "ShutterMode": shutter, "VibrationReduction": vr[4]}
    count = struct.unpack_from("<H", nikon, base)[0]
    tags = [struct.unpack_from("<H", nikon, base+2+j*12)[0] for j in range(count)]
    block = read_ifd(nikon, base, 0x56, 7, 16) if 0x56 in tags else None
    return block, checks


def metadata(folder, ids, tool):
    proc = subprocess.run([*command(tool), "-config", "", "-q", "-n", "-j",
                           *("-"+t for t in TAGS), *(f"{i}.NEF" for i in ids)],
                          cwd=folder, check=True, capture_output=True, timeout=90)
    rows = json.loads(proc.stdout)
    result = {int(Path(row.pop("SourceFile")).stem): row for row in rows}
    if set(ids) != result.keys() or len(result) != len(rows):
        raise ValueError("Missing or duplicate ExifTool record")
    for i, row in result.items():
        if row.get("ExifToolVersion") != 13.68 or "Error" in row:
            raise ValueError(f"{i}: ExifTool 13.68 required, read without errors")
        if row.get("Warning") not in (None, "Bad SubIFD directory",
                                      "[minor] Data too short for AutoCaptureOffset"):
            raise ValueError(f"{i}: unexpected warning {row['Warning']}")
        row["FocusMode"] = row.get("FocusMode", "").strip()
    return result


def assess(i, block, raw, ref):
    for key, value in raw.items():
        if ref.get(key) != value:
            raise ValueError(f"{i}: mismatch in {key}")
    val = None if block is None else block[12]
    version = None if block is None else "01.00"
    if val != ref.get("PixelShiftActive") or version != ref.get("FirmwareVersion56"):
        raise ValueError(f"{i}: block presence/version or offset-12 discrepancy")
    d = decode(block) if block is not None else None
    burst = tuple(ref.get(k) for k in FIELDS)
    if burst == (d.values() if d else BLANK):
        outcome = "match" if d else "empty"
    elif d and burst == BLANK:
        outcome = "missing"
    else:
        raise ValueError(f"{i}: unexpected burst tuple")
    current = ref.get("FileNumber")
    if d and d.start + d.shot - 1 != current:
        raise ValueError(f"{i}: ordinal inconsistent with file number in this corpus")
    return {
        "id": i, "model": raw["Model"], "firmware": ref["FirmwareVersion"],
        "shooting": raw["ShootingMode"], "shutter": raw["ShutterMode"],
        "focus": raw["FocusMode"], "vr": raw["VibrationReduction"],
        "pixel_menu": ref.get("PixelShiftShooting"), "byte12": val,
        "packed": int(bool(d)) if block else None,
        "ordinal": d.shot if d else None, "kind": d.kind if d else None,
        "low_byte": block[4] if block else None, "outcome": outcome,
        "current": current, "block": block.hex(" ") if block else None,
        "start": d.start if d else None,
    }


def aggregate(rows):
    available = [r for r in rows if r["byte12"] is not None]
    desc = [r for r in available if r["packed"]]
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["model"]].append(row)
    stats = []
    for model, group in grouped.items():
        counts = Counter(r["byte12"] for r in group)
        stats.append({
            "model": model, "n": len(group), "absent": counts[None], "byte12_0": counts[0],
            "byte12_1": counts[1], "packed_nonzero": sum(bool(r["packed"]) for r in group),
            "shooting_bit0": sum(r["shooting"] & 1 for r in group),
            "menu_off": sum(r["pixel_menu"] == 0 for r in group),
            "burst_missing": sum(r["outcome"] == "missing" for r in group),
        })
    summary = {
        "headers": len(rows), "with_tag": len(available), "without_tag": len(rows)-len(available),
        "byte12": dict(sorted(Counter(r["byte12"] for r in available).items())),
        "mismatch_packed_nonzero": sum(r["byte12"] != r["packed"] for r in available),
        "mismatch_shooting_bit0": sum(r["byte12"] != (r["shooting"] & 1) for r in available),
        "models_with_both_values": sum(bool(g["byte12_0"] and g["byte12_1"]) for g in stats),
        "pixel_menu_present": sum(r["pixel_menu"] is not None for r in available),
        "burst_descriptors": len(desc),
        "burst_first_ordinal": sum(r["ordinal"] == 1 for r in desc),
        "burst_missing": [r["id"] for r in desc if r["outcome"] == "missing"],
        "burst_low_byte_zero": [r["id"] for r in desc if r["low_byte"] == 0],
        "kind_0": sum(r["kind"] == 0 for r in desc),
        "kind_2": sum(r["kind"] == 2 for r in desc),
    }
    return summary, stats


def audit(folder, tool, fetch=False, full=None):
    index = catalog()
    raw = {i: read_raw(data) for i, data in local_headers(folder, index, fetch)}
    refs = metadata(folder, CASES, tool)
    results = []
    for i in CASES:
        if raw[i][1]["Model"] != "NIKON " + index[i]["model"]:
            raise ValueError(f"{i} wrong model")
        results.append(assess(i, *raw[i], refs[i]))
    summary, groups = aggregate(results)
    summary["header_warnings"] = dict(Counter(r.get("Warning", "none") for r in refs.values()))
    summary["whole_files_checked"] = []
    summary["whole_file_warnings"] = {}
    if full is not None:
        for i in RECHECK:
            path = full / f"{i}.NEF"
            with path.open("rb") as f:
                if file_digest(f, "sha256").hexdigest() != index[i]["archive_nef_sha256"]:
                    raise ValueError(f"{i} full NEF hash mismatch")
            with path.open("rb") as f:
                verify(f.read(int(index[i]["bytes"])), index[i])
        complete = metadata(full, RECHECK, tool)
        def comparable(r):
            return {k: v for k, v in r.items() if k != "Warning"}

        for i in RECHECK:
            if comparable(complete[i]) != comparable(refs[i]):
                raise ValueError(f"{i} full NEF differs from prefix")
            summary["whole_files_checked"].append(i)
            if "Warning" in complete[i]:
                summary["whole_file_warnings"][i] = complete[i]["Warning"]
    return summary, groups, [row for row in results if row["id"] in RECHECK]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path, help="45 fixed CC0 NEF headers, named by ID")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--exiftool", type=Path, default=DEFAULT_ET, help="Unmodified ExifTool 13.68")
    parser.add_argument("--fetch", action="store_true", help="Opt in to fetching only missing header prefixes")
    parser.add_argument("--full-dir", type=Path, help="Optionally compare full CC0 5147.NEF and 6885.NEF")
    args = parser.parse_args(argv)
    try:
        summary, groups, examples = audit(args.source_dir, args.exiftool, args.fetch, args.full_dir)
        args.out.mkdir(exist_ok=True, parents=True)
        for name, table in (("models", groups), ("counterexamples", examples)):
            with (args.out / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=table[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(table)
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2)+"\n", "utf-8", newline="\n")
    except (HTTPException, OSError, struct.error, KeyError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
