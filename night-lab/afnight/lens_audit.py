"""Offline pair checks for the fixed NIKKOR Z 24–120 mm metadata sample."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from .lens_plot import far_plot
from .lens_extract import EXAMPLES, LENS, NIKON_PM, index, read_collection

BASE = EXAMPLES / "lens"
NUMERIC = ("lens_id", "mount", "nikon_mm", "distance_code", "steps", "width",
           "position", "subject_range")
SCOPES = ("fixed", "other_zoom", "other_body", "other_body_fw", "other_lens_fw", "mixed")
LABELS = ("ordered", "reversed", "shared_distance", "shared_position", "both_equal")
RECORDS_SHA256 = "4f92cbc3f3dc1d631f42a9d1db4548a0ecb4d455b5ee7cddad6814c2bd571781"
PLAN = "864ac4b705061c0984367113f4bd85c7fe4d966818fc0e98ac7b47599fa93ddc"


def load_records():
    data = (BASE / "records.csv").read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != RECORDS_SHA256:
        raise ValueError("Unexpected reference records")
    rows = list(csv.DictReader(data.decode("utf-8").splitlines()))
    for r in rows:
        for field in NUMERIC:
            r[field] = int(r[field])
    return rows


def validate(rows):
    names = list(index("lens"))
    if [r["file"] for r in rows] != names:
        raise ValueError("Files do not match the fixed manifest in order")
    for r in rows:
        if (r["lens"], r["lens_id"], r["mount"]) != (LENS, 31, 0):
            raise ValueError("Lens identity mismatch")
        if not 24 <= float(r["exif_mm"]) <= 120 or not 24 <= r["nikon_mm"] <= 120:
            raise ValueError("Invalid focal length")
        if not (0 <= r["distance_code"] < 65536 and -2**31 <= r["position"] < 2**31
                and 0 <= r["steps"] < 256 and 0 <= r["width"] < 256):
            raise ValueError("Invalid field range")
        if (r["steps"] == 0) != (r["distance_display"] == "Inf"):
            raise ValueError("Inconsistent infinity label")


def finite(r):
    return r["mode"] in ("AF-S", "AF-C", "AF-A") and r["steps"] > 0 and r["position"] > 0


def scope(a, b):
    # Keep both reported focal values. Do not snap 33.5 or 34 to 35.
    same_zoom = (a["exif_mm"], a["nikon_mm"]) == (b["exif_mm"], b["nikon_mm"])
    same_model = a["model"] == b["model"]
    same_body = same_model and (a["body_fw"], a["layout"]) == (b["body_fw"], b["layout"])
    if a["lens_fw"] != b["lens_fw"]:
        return "other_lens_fw" if same_body and same_zoom else "mixed"
    if same_body:
        return "fixed" if same_zoom else "other_zoom"
    if not same_zoom:
        return "mixed"
    return "other_body_fw" if same_model else "other_body"


def classification(dx, dy):
    """dx is the delta of 0x4e, dy the delta of 0x5a. Both are signed differences."""
    if dx == 0:
        return "shared_distance" if dy else "both_equal"
    if dy == 0:
        return "shared_position"
    return "ordered" if dx * dy < 0 else "reversed"


def check_pairs(rows, policy):
    if policy not in ("main", "same_mode", "omit_drive_inf"):
        raise ValueError("Unknown policy")
    keep = [r for r in rows if finite(r) and not
            (policy == "omit_drive_inf" and r["drive"] == "Inf")]
    counts = {s: Counter() for s in SCOPES}
    exceptions = []
    for a, b in combinations(keep, 2):
        if policy == "same_mode" and a["mode"] != b["mode"]:
            continue
        group = scope(a, b)
        delta_d = b["distance_code"] - a["distance_code"]
        delta_p = b["position"] - a["position"]
        label = classification(delta_d, delta_p)
        counts[group][label] += 1
        if group != "mixed" and label != "ordered":
            exceptions.append(dict(scope=group, outcome=label, first=a["file"], second=b["file"],
                                   same_mode=int(a["mode"] == b["mode"]),
                                   first_code=a["distance_code"], second_code=b["distance_code"],
                                   first_position=a["position"], second_position=b["position"],
                                   second_minus_first=delta_p))
    stats = [dict(policy=policy, eligible_files=len(keep), scope=s, pairs=c.total(),
                  **{k: c[k] for k in LABELS}) for s, c in counts.items()]
    return stats, exceptions


def by_model(rows):
    """How many pairs at the same reported focal values can actually test equality?"""
    pairs = {}
    for a, b in combinations(filter(finite, rows), 2):
        if scope(a, b) != "other_body":
            continue
        bodies = tuple(sorted((a["model"], b["model"])))
        counts = pairs.setdefault(bodies, Counter())
        counts["pairs"] += 1
        counts["same_code"] += a["distance_code"] == b["distance_code"]
        counts["same_position"] += a["position"] == b["position"]
        counts["same_mode"] += a["mode"] == b["mode"]
        counts["same_code_and_mode"] += (a["distance_code"], a["mode"]) == (b["distance_code"], b["mode"])
    return [dict(first_body=a, second_body=b, **counts) for (a, b), counts in sorted(pairs.items())]


def analysis(rows):
    validate(rows)
    stats, exceptions = check_pairs(rows, "main")
    for policy in ("same_mode", "omit_drive_inf"):
        stats.extend(check_pairs(rows, policy)[0])
    finite_rows = [r for r in rows if finite(r)]
    flags = Counter(f"steps0_{int(r['steps'] == 0)}_driveInf_{int(r['drive'] == 'Inf')}"
                    for r in rows)
    manifest = index("lens")
    report = dict(
        plan_sha256=PLAN, files=len(rows), finite=len(finite_rows), end_flags=dict(flags),
        bodies=dict(Counter(r["model"] for r in rows)),
        lens_firmware=dict(Counter(r["lens_fw"] for r in rows)),
        modes=dict(Counter(r["mode"] for r in rows)),
        positive_positions_at_printed_inf=sum(r["position"] > 0 and r["steps"] == 0 for r in rows),
        focal_disagreement=[r["file"] for r in rows if
                            float(r["exif_mm"]) != r["nikon_mm"] or
                            float(r["exif_mm"]) != float(manifest[r["file"]]["listed_mm"])],
        exact_35_or_85=[r["file"] for r in rows if float(r["exif_mm"]) in (35, 85)],
        finite_distance_codes=len({r["distance_code"] for r in finite_rows}),
        finite_steps=len({r["steps"] for r in finite_rows}),
        finite_code_step_combinations=len({(r["distance_code"], r["steps"]) for r in finite_rows}),
    )
    return report, stats, exceptions


def write_csv(out, name, rows):
    with (out / name).open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(out, name, data):
    (out / name).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("source-dir", "gallery-dir", "shift-dir", "exiftool", "out"):
        p.add_argument("--" + arg, type=Path, required=arg == "out")
    args = p.parse_args()
    if args.out.exists():
        p.error("Use a new output directory")
    if (bool(args.source_dir) != bool(args.exiftool)
            or (any((args.gallery_dir, args.shift_dir)) and not args.source_dir)):
        p.error("Reading headers requires both --source-dir and --exiftool")
    provenance = {}
    if args.source_dir:
        rows, provenance["lens"] = read_collection("lens", args.source_dir, args.exiftool)
        for group, folder in (("gallery", args.gallery_dir), ("shift", args.shift_dir)):
            if folder:
                _, provenance[group] = read_collection(group, folder, args.exiftool)
    else:
        rows = load_records()
    report, stats, exceptions = analysis(rows)
    args.out.mkdir(parents=True)
    if provenance:
        write_json(args.out, "extraction.json",
                   dict(exiftool="13.68", nikon_pm_sha256=NIKON_PM, collections=provenance))
        write_csv(args.out, "records.csv", rows)
    write_json(args.out, "summary.json", report)
    write_csv(args.out, "counts.csv", stats)
    write_csv(args.out, "exceptions.csv", exceptions)
    write_csv(args.out, "cross_body.csv", by_model(rows))
    (args.out / "far.svg").write_text(far_plot(rows), encoding="utf-8", newline="\n")
    print("Checked", report["files"], "target records,", report["finite"], "eligible for pairing")


if __name__ == "__main__":
    main()

