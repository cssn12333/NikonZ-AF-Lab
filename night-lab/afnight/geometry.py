"""Geometric falsification checks for 11 CC0 Z5II previews. No NX or focus truth."""

from __future__ import annotations

import argparse
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys

import numpy as np
from PIL import Image, __version__ as PIL_VERSION

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "af-lab"))
from aflab import burst, z5, z5_fetch, z5_source  # noqa: E402

MODELS = ("fp_full", "nfview", "digikam", "fp_output")
ORDER = ("FX", "DX", "1:1", "16:9")
STEP = 4
TOL = 12.0  # Native JPEG pixels, three at the feature extraction scale.
RATIO = .75


@lru_cache
def backend():
    try:
        import cv2
    except ModuleNotFoundError:
        local = ROOT / "private/night/geometry/deps"
        if not local.is_dir():
            raise
        sys.path.insert(0, str(local))
        import cv2
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    return cv2


def crop_area(path):
    """Read tag 0x0045 independently from the original Type-3 MakerNote."""
    with path.open("rb") as f:
        data = f.read(z5_source.MAX_HEADER)
    field = z5_source._field
    offset = int.from_bytes(field(data, 0x8769, 4, 4), "little")
    maker = field(data, 0x927C, 7, ifd=offset)
    if not maker.startswith(b"Nikon\0\2"):
        raise ValueError("Expected Nikon Type 3")
    return struct.unpack("<4H", field(maker[10:], 0x0045, 3, 8))


def nominal_offset(crop, area, full):
    """Offset in the nominal *uncorrected* FX output window, not a registration."""
    _, fw, fh, rw, rh, x, y = crop
    a, b, w, h = area
    if min(a, b, x, y) < 0 or min(w, h) <= 0 or a+w > rw or b+h > rh or x+rw > fw or y+rh > fh:
        raise ValueError("Invalid crop geometry")
    return x + a - full[0], y + b - full[1]


def dk_rect(index, width, height):
    """Normalized LTRB before clipping. See digiKam 9.2.0 Nikon extractor 119–144."""
    z5.label(index)
    r, c = divmod(index, z5.COLS)
    x, y = c / 15.5 - 1 / 4.8, r / 9.3 - 1 / 7
    dx, dy = .5 / 15.5 - 15 / width, .5 / 9.3 - 15 / height
    if min(dx, dy) <= 0:
        raise ValueError("Invalid extraction size")
    return x - dx, y - dy, x + dx, y + dy


def intersects(rect):
    l, t, r, b = rect
    return min(1, r) > max(0, l) and min(1, b) > max(0, t)


def grids():
    """Enumerate possible grid centers, including the unobserved labels."""
    results = []
    for crop, (mode, w, h) in z5.CROPS.items():
        xy = [z5.centers(i, crop) for i in range(z5.COLS * z5.ROWS)]
        for model in MODELS:
            valid = [i for i, p in enumerate(xy) if 0 <= p[model][0] < w and 0 <= p[model][1] < h]
            results.append({
                "mode": mode, "model": model, "centers_in": len(valid),
                "first": z5.label(valid[0]), "last": z5.label(valid[-1]),
                "pitch_x": round(xy[1][model][0] - xy[0][model][0], 5),
                "pitch_y": round(xy[z5.COLS][model][1] - xy[0][model][1], 5),
                "dk_rect_intersects": sum(intersects(dk_rect(i, w, h)) for i in range(len(xy)))
                if model == "digikam" else None,
            })
    return results


def rectangle_checks(case, area):
    """Compare the EXIF SubIFD1 and JpgFromRaw choices for extractor dimensions."""
    _, points = z5.audit_case(case)
    rows = []
    for point in points:
        i = point["index"]
        if point["digikam_inside"]:
            continue
        w, h = area[2:]
        raw = dk_rect(i, *case["crop_hi_speed"][3:5])
        jpg = dk_rect(i, w, h)
        rows.append({"id": case["id"], "point": point["point"],
                     "center_y_px": point["digikam_y"],
                     "top_raw_size_px": round(raw[1] * h, 4),
                     "top_jpeg_size_px": round(jpg[1] * h, 4),
                     "raw_intersection": int(intersects(raw)),
                     "jpeg_intersection": int(intersects(jpg)),
                     "top_lower_bound_px": round((i // z5.COLS / 9.3 - 1/7 - .5/9.3) * h, 4)})
    return rows


def features(image):
    cv = backend()
    w, h = image.size
    if w % STEP or h % STEP:
        raise ValueError("Nonintegral preview decimation")
    small = image.convert("L").resize((w//STEP, h//STEP), Image.Resampling.LANCZOS)
    keys, desc = cv.SIFT_create(nfeatures=2000, contrastThreshold=.02).detectAndCompute(
        np.asarray(small), None)
    if desc is None or len(desc) < 2:
        raise ValueError("Not enough keypoints")
    # Keypoint coordinates are zero-based pixel centers. Convert to native edge coordinates.
    xy = (np.asarray([k.pt for k in keys], dtype=np.float64) + .5) * STEP
    return xy, desc


def matched(a, b):
    """Two nearest neighbors, ratio test in BOTH directions, deduplicate locations."""
    cv = backend()
    matcher = cv.BFMatcher_create(cv.NORM_L2)

    def candidates(u, v):
        pairs = matcher.knnMatch(u, v, k=2)
        return {p.queryIdx: p.trainIdx for p, q in pairs if p.distance < RATIO * q.distance}

    f = candidates(a[1], b[1])
    g = candidates(b[1], a[1])
    kept, seen_a, seen_b = [], set(), set()
    for i, j in f.items():
        if g.get(j) != i:
            continue
        left, right = tuple(np.rint(a[0][i] / STEP)), tuple(np.rint(b[0][j] / STEP))
        if left not in seen_a and right not in seen_b:
            kept.append((i, j))
            seen_a.add(left)
            seen_b.add(right)
    i, j = np.array(kept, dtype=int).reshape(-1, 2).T
    return a[0][i], b[0][j]


def project(matrix, pts):
    q = pts @ matrix[:2, :2].T + matrix[:2, 2]
    scale = pts @ matrix[2, :2] + matrix[2, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        return q / scale[:, None]


def local_scale(matrix, pts):
    """Norms of the columns of the projective map's Jacobian, in native pixels."""
    at = project(matrix, pts)
    denom = pts @ matrix[2, :2] + matrix[2, 2]
    jac = matrix[:2, :2] - at[:, :, None] * matrix[2, :2]
    return np.linalg.norm(jac / denom[:, None, None], axis=1)


def direct_scales(src, dst):
    """Baseline control from held-out matches, without fitting or filtering by H."""
    idx, jdx = np.triu_indices(len(src), k=1)
    da, db = src[idx]-src[jdx], dst[idx]-dst[jdx]
    length = np.linalg.norm(da, axis=1)
    result = {}
    for axis, name in enumerate("xy"):
        sel = (length >= 500) & (np.abs(da[:, 1-axis]) <= length * np.sin(np.pi/12))
        result["lines_" + name] = int(sel.sum())
        result["direct_" + name] = (round(float(np.median(np.linalg.norm(db[sel], axis=1) /
                                                           length[sel])), 6)
                                    if sel.any() else None)
    return result


def registration(src, dst, wh_source, wh_target):
    """No AF labels or model predictions are inputs to the homography estimation."""
    cv = backend()
    cells = np.floor(src / 256).astype(int)
    hold = (cells[:, 0] + 2 * cells[:, 1]) % 5 == 0
    result = {"matches": len(src), "fit_inliers": 0, "held": int(sum(hold)), "held_inliers": 0,
              "hold_med_px": None, "hold_p90_px": None, "src_span_x": None, "src_span_y": None,
              "accepted": 0, "crop_only_med_px": None, "sx": None, "sy": None}
    result.update(direct_scales(src[hold], dst[hold]))
    if sum(~hold) < 4 or sum(hold) == 0:
        return result
    cv.setRNGSeed(511622)
    H, mask = cv.findHomography(src[~hold], dst[~hold], cv.RANSAC, TOL,
                                maxIters=5000, confidence=.999)
    if H is None:
        return result
    a, b = src[hold], dst[hold]
    err = np.linalg.norm(project(H, a) - b, axis=1)
    good = np.isfinite(err) & (err <= TOL)
    result.update(fit_inliers=int(mask.sum()), held_inliers=int(good.sum()))
    if not np.all(np.isfinite(err)):
        return result
    result.update(hold_med_px=round(float(np.median(err)), 3),
                  hold_p90_px=round(float(np.percentile(err, 90)), 3))
    if not good.any():
        return result
    a, b = a[good], b[good]
    spread = np.ptp(a, axis=0) / wh_source
    result.update(src_span_x=round(float(spread[0]), 4), src_span_y=round(float(spread[1]), 4))
    if mask.sum() < 50 or good.sum() < 20 or good.mean() < .6 or spread.min() < .2:
        return result
    offset = (np.asarray(wh_source) - np.asarray(wh_target)) / 2
    residual = np.linalg.norm(a - offset - b, axis=1)
    sx, sy = np.median(local_scale(H, a), axis=0)
    result.update(accepted=1, crop_only_med_px=round(float(np.median(residual)), 3),
                  sx=round(float(sx), 6), sy=round(float(sy), 6))
    return result


def analyze(folder, et):
    if not et:
        raise ValueError("Need ExifTool 13.68")
    cases = sorted(z5.load_cases(), key=lambda c: ORDER.index(z5.CROPS[tuple(c["crop_hi_speed"])][0]))
    paths = [folder / f"{c['id']}.NEF" for c in cases]
    for c, path in zip(cases, paths):
        z5_fetch.check_one(path, c, fetch=False)
    z5.verify_headers(cases, folder, Path(et[-1]))
    tags = ["-j", "-CropArea#", "-SubIFD1:ImageWidth#", "-SubIFD1:ImageHeight#",
            "-DistortionCorrection", "-VibrationReduction"]
    checks = {int(Path(m["SourceFile"]).stem): m
              for m in json.loads(burst.exif_call(et, tags, paths))}
    photos, local, boxes = [], {}, []
    full = crop_area(paths[0])
    for c, path in zip(cases, paths):
        key = c["id"]
        extra = checks[key]
        area = crop_area(path)
        crop = tuple(c["crop_hi_speed"])
        mode, w, h = z5.CROPS[crop]
        ox, oy = nominal_offset(crop, area, full)
        if (tuple(map(int, extra["CropArea"].split())) != area or
                (extra["ImageWidth"], extra["ImageHeight"]) != crop[3:5] or
                area[2:] != (w, h) or (ox, oy) != ((full[2]-w)/2, (full[3]-h)/2)):
            raise ValueError(f"{key}: inconsistent dimensions")
        image, origin = burst.read_image(path, et, c["reference"])
        with image:
            if origin != "JpgFromRaw" or image.size != (w, h):
                raise ValueError(f"{key}: unexpected preview")
            local[key] = features(image)
        boxes.extend(rectangle_checks(c, area))
        photos.append({"id": key, "mode": mode, "sensor_x": crop[5], "sensor_y": crop[6],
                       "left": area[0], "top": area[1], "w": w, "h": h, "fx_dx": ox, "fx_dy": oy,
                       "distortion": extra["DistortionCorrection"], "vr": extra["VibrationReduction"],
                       "features": len(local[key][0])})
    pairs = []
    for left, right in combinations(photos, 2):
        i, j = left["id"], right["id"]
        src, dst = matched(local[i], local[j])
        dims = [(d["w"], d["h"]) for d in (left, right)]
        fitted = registration(src, dst, *dims)
        # Same coordinates, broken correspondence. A negative control, not an inferential test.
        perm = np.random.default_rng(i * 10000 + j).permutation(len(dst))
        neg = registration(src, dst[perm], *dims)
        pairs.append({"src": i, "dst": j, "from_mode": left["mode"], "to_mode": right["mode"],
                      **fitted, "permuted_accepted": neg["accepted"]})
    return photos, pairs, boxes


def compare(pairs, grid):
    rows = []
    pitch = {(g["mode"], g["model"]): np.array([g["pitch_x"], g["pitch_y"]]) for g in grid}
    for mode in ORDER:
        group = [p for p in pairs if p["from_mode"] == "FX" and p["to_mode"] == mode]
        valid = [p for p in group if p["accepted"]]
        for m in MODELS:
            x, y = pitch[mode, m] / pitch["FX", m]
            row = {"to_mode": mode, "model": m, "pairs": len(group), "accepted": len(valid),
                   "pitch_ratio_x": round(float(x), 5), "pitch_ratio_y": round(float(y), 5),
                   "median_sx": None, "median_sy": None,
                   "direct_x": None, "direct_y": None,
                   "median_abs_gap_x": None, "median_abs_gap_y": None}
            if valid:
                for axis, pred in zip("xy", (x, y)):
                    observed = [v["s" + axis] for v in valid]
                    direct = [v["direct_"+axis] for v in valid if v["direct_"+axis] is not None]
                    if direct:
                        row["direct_"+axis] = round(median(direct), 5)
                    row["median_s"+axis] = round(median(observed), 5)
                    row["median_abs_gap_"+axis] = round(median(abs(o-float(pred)) for o in observed), 5)
            rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True, help="Directory with all 11 full NEFs")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--exiftool", type=Path, help="ExifTool 13.68 script or executable")
    args = parser.parse_args(argv)
    try:
        photos, pairs, boxes = analyze(args.source_dir, burst.find_et(args.exiftool))
        grid = grids()
        tables = {"photos": photos, "grid": grid, "offscreen": boxes, "pairs": pairs,
                  "pitch": compare(pairs, grid)}
        summary = {"opencv": backend().__version__, "numpy": np.__version__, "pillow": PIL_VERSION,
                   "verified_nefs": len(photos), "pairs": len(pairs),
                   "registered": sum(r["accepted"] for r in pairs),
                   "permuted_accepted": sum(r["permuted_accepted"] for r in pairs),
                   "offscreen_centers": len(boxes),
                   "wholly_outside": sum(not r["raw_intersection"] for r in boxes)}
        args.out.mkdir(parents=True, exist_ok=True)
        for name, table in tables.items():
            z5.write_table(args.out / (name + ".csv"), table)
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    except (OSError, ValueError, KeyError, ImportError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
