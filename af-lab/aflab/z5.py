"""Offline comparison of Z5II AFInfo2 v0402 bitmaps and published grid formulas."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from math import dist
from pathlib import Path
from statistics import median
from struct import unpack_from
import subprocess

from .z5_chart import render
from .z5_source import IDS, verify_headers

FIXTURE = Path(__file__).resolve().parents[1] / "examples/z5/fixtures.json"
# mode, full RAW size, cropped RAW size, crop offset -> label, large output pixels.
# Sizes are two different coordinate spaces; the second is a comparison assumption.
CROPS = {
    (11, 6064, 4040, 6064, 4040, 0, 0): ("FX", 6048, 4032),
    (2, 6064, 4040, 4000, 2672, 1032, 684): ("DX", 3984, 2656),
    (17, 6064, 4040, 4048, 4040, 1008, 0): ("1:1", 4032, 4032),
    (6, 6064, 4040, 6064, 3416, 0, 312): ("16:9", 6048, 3400),
}
COLS, ROWS = 23, 13


def label(index: int) -> str:
    if not 0 <= index < COLS * ROWS:
        raise ValueError(f"Not a Z5II grid index: {index}")
    row, col = divmod(index, COLS)
    return f"{chr(65 + row)}{col + 1}"


def decode_bitmap(af: bytes) -> list[int]:
    """Restrict the decoder to the known grid variant. Never invent a center."""
    if len(af) != 80 or af[:4] != b"0402":
        raise ValueError("Expected 80 bytes of AFInfo2 v0402")
    if af[7] != 0 or af[5] not in (197, 207):
        raise ValueError("Not an Auto/3D bitmap record")
    mask = int.from_bytes(af[10:48], "little")
    if mask >> (COLS * ROWS):
        raise ValueError("Unexpected nonzero padding above the 299th bit")
    return [i for i in range(COLS * ROWS) if mask & (1 << i)]


def orient(x: float, y: float, w: int, h: int, orientation: int) -> tuple[float, float]:
    """EXIF orientation of continuous centers, with (0,0) at the upper-left edge."""
    if not 1 <= orientation <= 8:
        raise ValueError(f"Unknown orientation {orientation}")
    if orientation >= 5:
        x, y, w, h = y, x, h, w
    if orientation in (2, 3, 6, 7):
        x = w - x
    if orientation in (3, 4, 7, 8):
        y = h - y
    return x, y


def centers(index: int, crop: tuple[int, ...], orientation: int = 1) -> dict:
    """Models in docs/z5-metadata.md. Coordinates before clipping, no UI claims."""
    label(index)
    _, w, h = CROPS[crop]
    r, c = divmod(index, COLS)
    x = 208 + 256 * c
    y = 288 + 288 * r
    # Two Lightroom input dimension hypotheses. Subtract half the RAW size delta.
    dx, dy = (crop[1] - crop[3]) / 2, (crop[2] - crop[4]) / 2
    nx, ny = 3024 + 260 * (c - 11), 2016 + 286 * (r - 6)
    # NFView detects DX by preview dimensions. Only DX passes at these L sizes.
    if 0.55 <= w / 6048 <= 0.85 and 0.55 <= h / 4032 <= 0.85:
        nf = (nx - (6048 - w) / 2, ny - (4032 - h) / 2)
    else:
        nf = (nx * w / 6048, ny * h / 4032)
    hypotheses = {
        "fp_full": (x - dx, y - dy),
        "fp_output": (x * w / 6048 - dx, y * h / 4032 - dy),
        "nfview": nf,
        "digikam": (w * (c / 15.5 - 1 / 4.8), h * (r / 9.3 - 1 / 7)),
    }
    return {k: orient(a, b, w, h, orientation) for k, (a, b) in hypotheses.items()}


def load_cases() -> list[dict]:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if fixture["schema"] != "nikon-z5ii-afinfo2-v1":
        raise ValueError("Unknown fixture schema")
    cases = fixture["cases"]
    if tuple(case["id"] for case in cases) != IDS:
        raise ValueError("Missing, reordered or duplicate samples")
    return cases


def audit_case(case: dict) -> tuple[dict, list[dict]]:
    i = case["id"]
    af = bytes.fromhex(case["af_info2_hex"])
    if sha256(af).hexdigest() != case["af_info2_sha256"]:
        raise ValueError(f"{i}: AFInfo2 checksum mismatch")
    indices = decode_bitmap(af)
    crop, orientation = tuple(case["crop_hi_speed"]), case["orientation"]
    if crop not in CROPS:
        raise ValueError(f"{i}: unrecognized CropHiSpeed")
    mode, width, height = CROPS[crop]
    ref = case["reference"]
    expected = {
        "Model": "NIKON Z5_2", "AFInfo2Version": af[:4].decode(),
        "AFDetectionMethod": af[4], "AFAreaMode": af[5],
        "AFCoordinatesAvailable": af[7], "FocusResult": af[74],
        "AFPointsUsed": ",".join(map(label, indices)) or "(none)",
        "CropHiSpeed": " ".join(map(str, crop)), "Orientation": orientation,
        "FocusMode": case["focus_mode"],
    }
    for key, value in expected.items():
        if ref[key] != value:
            raise ValueError(f"{i}: {key} disagrees with ExifTool reference")
    if not indices:
        raise ValueError(f"{i}: no active points in this fixture")
    a, b = (unpack_from("<H", af, off)[0] for off in (8, 76))
    frame = {
        "id": i, "crop": mode, "orientation": orientation,
        "compression": ref["NEFCompression"], "point_count": len(indices),
        "focus_result": af[74], "focus_distance_m": ref["FocusDistance"],
        "lens_position": ref["LensPositionAbsolute"],
        "word8": a, "word76": b, "word8_in_mask": int(a in indices),
    }
    if orientation >= 5:
        width, height = height, width
    points = []
    for idx in indices:
        xy = centers(idx, crop, orientation)
        record = {"id": i, "crop": mode, "index": idx, "point": label(idx),
                  "orientation": orientation, "width": width, "height": height}
        for model, (x, y) in xy.items():
            record[f"{model}_x"] = round(x, 4)
            record[f"{model}_y"] = round(y, 4)
            record[f"{model}_inside"] = int(0 <= x < width and 0 <= y < height)
            if model != "fp_full":
                record[f"{model}_vs_fp_full_px"] = round(dist((x, y), xy["fp_full"]), 4)
        points.append(record)
    return frame, points


def summarize(frames: list[dict], points: list[dict]) -> list[dict]:
    rows = []
    for mode, _, _ in CROPS.values():
        group = [p for p in points if p["crop"] == mode]
        if not group:
            continue
        row = {
            "crop": mode, "frames": sum(f["crop"] == mode for f in frames),
            "observations": len(group), "distinct_points": len({p["index"] for p in group}),
        }
        for model in ("fp_full", "fp_output", "nfview", "digikam"):
            row[f"{model}_outside"] = sum(1 - p[f"{model}_inside"] for p in group)
            if model != "fp_full":
                distances = [p[f"{model}_vs_fp_full_px"] for p in group]
                row[f"{model}_median_px"] = round(median(distances), 3)
                row[f"{model}_max_px"] = round(max(distances), 3)
        rows.append(row)
    return rows


def write_table(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Destination for CSVs and offline map.html")
    parser.add_argument("--source-dir", type=Path, help="Recheck 11 local NEF headers named by archive ID")
    parser.add_argument("--exiftool", type=Path, help="Optional local ExifTool 13.68 Perl script or .exe for exact reference check")
    args = parser.parse_args()
    if args.exiftool and not args.source_dir:
        parser.error("--exiftool requires --source-dir")
    try:
        cases = load_cases()
        if args.source_dir:
            verify_headers(cases, args.source_dir, args.exiftool)
        frames, points = [], []
        for case in cases:
            frame, observations = audit_case(case)
            frames.append(frame)
            points.extend(observations)
        args.out.mkdir(parents=True, exist_ok=True)
        write_table(args.out / "frames.csv", frames)
        write_table(args.out / "points.csv", points)
        write_table(args.out / "summary.csv", summarize(frames, points))
        (args.out / "map.html").write_text(render(points), encoding="utf-8", newline="\n")
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    checked = "fixtures"
    if args.source_dir:
        checked += " + headers"
    if args.exiftool:
        checked += " + live ExifTool"
    print(f"Z5II {checked}: {len(frames)} records, {len(points)} active-point observations. "
          "Grid formulas only; no image sharpness or AF-C scores.")


if __name__ == "__main__":
    main()
