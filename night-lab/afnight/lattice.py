"""Decode Z5II direct coordinates from fixed, truncated review headers. No pixel data exported."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from math import dist, gcd
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "af-lab"))
from aflab import burst, z5, z5_source  # noqa: E402

FX = (11, 6064, 4040, 6064, 4040, 0, 0)
MODES = {193: "Single", 195: "Wide-S", 196: "Wide-L", 197: "Auto"}
FILES = [f"{prefix}-{i:02}.{ext}" for prefix, ext, n in
         (("OP", "jpg", 66), ("DK", "jpg", 18), ("DKP", "jpg", 6), ("DK", "nef", 6))
         for i in range(1, n+1)]
TAGS = ("ExifToolVersion ShutterCount Model FirmwareVersion Orientation# CropHiSpeed# "
        "FocusMode AFInfo2Version AFCoordinatesAvailable# AFDetectionMethod# AFAreaMode# "
        "AFImageWidth AFImageHeight AFAreaXPosition AFAreaYPosition AFAreaWidth AFAreaHeight "
        "AFPointsUsed FocusPositionHorizontal# FocusPositionVertical# FocusResult#").split()


def tiff(data):
    """Find EXIF APP1 by marker boundaries. Stop at the first compressed scan."""
    if data.startswith(b"II*\0"):
        return data
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("Expected little-endian TIFF or JPEG")
    pos = 2
    while pos + 4 <= len(data) and data[pos] == 0xff:
        marker = data[pos+1]
        if marker == 0xff:
            pos += 1
            continue
        if marker in (0xda, 0xd9):
            break
        n = int.from_bytes(data[pos+2:pos+4], "big")
        if n < 2 or pos + 2 + n > len(data):
            raise ValueError("Incomplete JPEG segment")
        payload = data[pos+4:pos+2+n]
        if marker == 0xe1 and payload.startswith(b"Exif\0\0"):
            return payload[6:]
        pos += 2 + n
    raise ValueError("No EXIF APP1 in header")


def raw_fields(path):
    with path.open("rb") as stream:
        data = tiff(stream.read(288 * 1024))
    field = z5_source._field
    if field(data, 0x110, 2).rstrip(b" \0") != b"NIKON Z5_2":
        raise ValueError("Unexpected camera")
    offset = int.from_bytes(field(data, 0x8769, 4, 4), "little")
    maker = field(data, 0x927C, 7, ifd=offset)
    if not maker.startswith(b"Nikon\0\2"):
        raise ValueError("Unexpected MakerNote")
    nikon = maker[10:]
    af = field(nikon, 0x00b7, 7, 80)
    crop = struct.unpack("<7H", field(nikon, 0x1b, 3, 14))
    focus = field(nikon, 7, 2).rstrip(b" \0").decode("ascii")
    return af, crop, "Manual" if focus == "MANUAL" else focus


def decode(name, fields, ref):
    af, crop, focus = fields
    if (crop != FX or len(af) != 80 or af[:4] != b"0402" or af[5] not in MODES
            or af[7] not in (0, 1) or (af[5] == 197) != (af[7] == 0)):
        raise ValueError(f"{name}: unexpected camera settings")
    expected = {"ExifToolVersion": 13.68, "Model": "NIKON Z5_2", "FirmwareVersion": "01.00.d1",
                "Orientation": 1, "AFInfo2Version": "0402", "CropHiSpeed": " ".join(map(str, crop)),
                "FocusMode": focus, "AFDetectionMethod": af[4], "AFAreaMode": af[5],
                "AFCoordinatesAvailable": af[7], "FocusResult": af[74]}
    w, h, x, y, bw, bh = struct.unpack_from("<6H", af, 62)
    word8, word76 = [struct.unpack_from("<H", af, off)[0] for off in (8, 76)]
    mask = []
    if af[7]:
        if (w, h) != (6048, 4032) or not (0 <= x < w and 0 <= y < h and bw > 0 and bh > 0):
            raise ValueError("Unexpected direct coordinates")
        expected.update(AFImageWidth=w, AFImageHeight=h, AFAreaXPosition=x, AFAreaYPosition=y,
                        AFAreaWidth=bw, AFAreaHeight=bh)
    else:
        if any((w, h, x, y, bw, bh)):
            raise ValueError("Unexpected coordinates in an Auto bitmap")
        mask = z5.decode_bitmap(af)
        expected["AFPointsUsed"] = ",".join(map(z5.label, mask)) or "(none)"
    for k, value in expected.items():
        if ref.get(k) != value:
            raise ValueError(f"{name}: {k} differs from ExifTool or expected setting")
    return {"name": name, "focus": focus, "area": MODES[af[5]], "method": af[4],
            "x": x, "y": y, "bw": bw, "bh": bh, "word8": word8, "word76": word76,
            "mask": mask, "empty_bitmap": not any(af[10:48]),
            "bins": (ref.get("FocusPositionHorizontal"), ref.get("FocusPositionVertical"))}


def read_cases(folder, et):
    if not et:
        raise ValueError("Need ExifTool 13.68")
    paths = [folder / name for name in FILES]
    raw = {path.name: raw_fields(path) for path in paths}
    rows = json.loads(burst.exif_call(et, ["-j", *("-"+t for t in TAGS)], paths))
    data = {Path(r["SourceFile"]).name: r for r in rows}
    if len(rows) != len(FILES) or data.keys() != raw.keys():
        raise ValueError("Incomplete ExifTool result")
    cleaned = {name: decode(name, raw[name], data[name]) for name in FILES}
    # These are explicitly named review-site pairs, not DK-xx.jpg + DK-xx.nef.
    # Shutter counts are used only in memory to reject mismatches. Never write them.
    for i in range(1, 7):
        jpg, nef = f"DKP-{i:02}.jpg", f"DK-{i:02}.nef"
        if (raw[jpg] != raw[nef] or type(data[jpg].get("ShutterCount")) is not int
                or data[jpg]["ShutterCount"] != data[nef].get("ShutterCount")):
            raise ValueError(f"Cannot establish pair {jpg} / {nef}")
    return [cleaned[name] for name in FILES if name.endswith(".jpg")]


def axis(values, center):
    """Largest integral spacing consistent with the observed coordinate differences."""
    coords = sorted(set(values))
    if len(coords) < 2:
        raise ValueError("At least two distinct positions are required")
    anchor = min(coords, key=lambda v: abs(v - center))
    step = gcd(*(v - anchor for v in coords))
    return anchor, step


def offset(row, lattice, shift=0):
    x0, sx, y0, sy = lattice
    dx, dy = row["x"] - x0 - shift, row["y"] - y0
    i, j = round(dx/sx), round(dy/sy)
    return i, j, dx - i*sx, dy - j*sy


def positions(main, lattice):
    groups = defaultdict(list)
    for r in main:
        groups[r["x"], r["y"]].append(r)
    result = []
    for (x, y), rows in sorted(groups.items()):
        i, j, ex, ey = offset(rows[0], lattice)
        result.append({"x": x, "y": y, "i": i, "j": j, "residual_x": ex, "residual_y": ey,
                       "n": len(rows), "op": sum(t["name"].startswith("OP-") for t in rows),
                       "code_1": sum(t["method"] == 1 for t in rows),
                       "code_2": sum(t["method"] == 2 for t in rows),
                       "one_example": rows[0]["name"],
                       "index_21x13_if_row_major": 136 + i + 21*j,
                       "label_23x13_if_shared": z5.label(149 + i + 23*j),
                       "et_bins_match": int(all(t["bins"] == (11+i, 7+j) for t in rows))})
    return result


def transfer(main, lattice):
    """Counterfactual only. Direct-coordinate records have no active bitmap index."""
    output = []
    x0, sx, y0, sy = lattice
    observed = {(p["i"], p["j"]) for p in main}
    extrapolated = [(i, j) for i in range(-10, 11) for j in range(-6, 7)]
    for subset, coords in (("observed_offsets", sorted(observed)), ("extrapolated", extrapolated)):
        for model in ("fp_full", "nfview", "digikam"):
            d = [dist(z5.centers(149+i+23*j, FX)[model], (x0+i*sx, y0+j*sy)) for i, j in coords]
            output.append({"subset": subset, "model": model, "n": len(d),
                           "median_px": round(median(d), 4), "max_px": round(max(d), 4)})
    return output


def controls(rows, lattice):
    grouped = Counter()
    for r in rows:
        if r["area"] == "Auto" or (r["focus"], r["area"]) == ("AF-S", "Single"):
            continue
        i, j, ex, ey = offset(r, lattice)
        grouped[r["focus"], r["area"], r["x"], r["y"], r["bw"], r["bh"], i, j, ex, ey] += 1
    keys = ("focus", "area", "x", "y", "bw", "bh", "nearest_i", "nearest_j", "dx", "dy")
    return [dict(zip(keys, group)) | {"n": n} for group, n in sorted(grouped.items())]


def auto_cases(rows):
    masks = {}
    output = []
    for t in rows:
        if t["area"] != "Auto":
            continue
        mask = tuple(t["mask"])
        word = t["word8"]
        output.append({"name": t["name"], "mask_group": masks.setdefault(mask, len(masks)+1),
                       "count": len(mask), "first": z5.label(min(mask)), "last": z5.label(max(mask)),
                       "word8": word, "word76": t["word76"], "as_grid_id": z5.label(word),
                       "in_mask": int(word in mask), "mean_index": round(sum(mask)/len(mask), 4)})
    return output


def diagram(table):
    """Observed offsets and counts. Blank locations are not camera exclusions."""
    data = {(p["i"], p["j"]): p for p in table}
    left, top, dx, dy = 113, 171, 261*.255, 284*.255
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 660" role="img">',
           '<title>Z5II 单点坐标样本的相对格号和照片计数</title>',
           '<style>text{font:16px "Segoe UI","Microsoft YaHei",sans-serif;fill:#213c40}'
           '.title{font-size:27px;font-weight:bold}.label{font-size:14px;fill:#45676d}'
           '.ink{font-size:18px;font-weight:bold}.num{font-weight:bold;fill:white}</style>',
           '<rect width="1100" height="660" fill="#f1f6f4"/>',
           '<rect x="26" y="98" width="675" height="501" fill="white" rx="10"/>',
           '<rect x="720" y="98" width="354" height="501" fill="white" rx="10"/>',
           '<text x="32" y="47" class="title">Z5II　单点坐标与相邻间距</text>',
           '<text x="34" y="78" class="label">FX　/　AF-S　/　Single　　　　'
           f'{sum(p["n"] for p in table)} 张　·　{len(table)} 个位置　·　圆内为样本数</text>']
    for i in range(-4, 5):
        x = left + (4+i)*dx
        svg.append(f'<path d="M{x} 157V552" stroke="#dce6e5"/>'
                   f'<text x="{x}" y="136" text-anchor="middle">{i}</text>')
    for j in range(-3, 3):
        y = top + (3+j)*dy
        svg.append(f'<path d="M95 {y}H664" stroke="#dce6e5"/>'
                   f'<text x="65" y="{y+5}" text-anchor="middle">{j}</text>')
    for (i, j), row in data.items():
        x, y = left + (i+4)*dx, top + (j+3)*dy
        fill = "#9d4f1f" if not row["op"] else "#08685f"
        if (i, j) == (0, 0):
            svg.append(f'<circle cx="{x}" cy="{y}" r="27" fill="none" stroke="#177b77" stroke-width="2"/>')
        svg.append(f'<circle cx="{x}" cy="{y}" r="21" fill="{fill}">'
                   f'<title>x={row["x"]}, y={row["y"]}</title></circle>'
                   f'<text x="{x}" y="{y+6}" text-anchor="middle" class="num">{row["n"]}</text>')
    svg += [
        '<text x="56" y="581" class="label">列 i 向右，行 j 向下。仅显示实测覆盖的行列范围，空白表示未采到。</text>',
        '<text x="744" y="140" class="ink">以最近画面中心的记录为原点</text>',
        '<text x="744" y="186">x = 3023 + 261 i</text><text x="744" y="223">y = 2016 + 284 j</text>',
        '<text x="744" y="263" class="label">坐标单位为 6048 × 4032 画幅像素。</text>',
        '<path d="M744 290H1042M744 455H1042" stroke="#dce6e5"/>',
        '<text x="744" y="331" class="ink">来源之间的交叉检查</text>',
        '<circle cx="753" cy="370" r="8" fill="#08685f"/><text x="771" y="376">Optyczne 已出现的位置</text>',
        '<circle cx="753" cy="406" r="8" fill="#9d4f1f"/><text x="771" y="412">仅在 dkamera 出现的位置</text>',
        '<text x="744" y="497" class="ink">两种模式分开看</text>',
        '<text x="744" y="534" class="label">这里用的是文件直接记录的单点坐标。</text>',
        '<text x="744" y="561" class="label">自动区域的 299 格仍需独立校准。</text>',
        '<text x="31" y="637" class="label">公开样本的 AFInfo2 0402 几何统计　·　不含照片　·　不衡量合焦率</text>',
        '</svg>']
    return "\n".join(svg) + "\n"


def summarize(rows):
    direct = [r for r in rows if r["area"] != "Auto"]
    main = [r for r in direct if (r["focus"], r["area"]) == ("AF-S", "Single")]
    training = [r for r in main if r["name"].startswith("OP-")]
    held = [r for r in main if r not in training]
    lattice = (*axis((r["x"] for r in training), 3024), *axis((r["y"] for r in training), 2016))
    unique = positions(main, lattice)
    groups = Counter((r["focus"], r["area"], r["method"], r["bw"], r["bh"]) for r in rows)
    grouped = [{"focus": f, "area": a, "code": c, "box_w": w or None, "box_h": h or None, "n": n}
               for (f, a, c, w, h), n in sorted(groups.items())]
    def counts(seq):
        return len({(r["x"], r["y"]) for r in seq})

    summary = {
        "headers": len(FILES), "paired_nefs": 6, "retained": len(rows), "direct": len(direct),
        "direct_zero_words_and_mask": sum(not r["word8"] and not r["word76"] and r["empty_bitmap"]
                                          for r in direct),
        "single_afs": len(main), "single_positions": len(unique),
        "training_images": len(training), "training_positions": counts(training),
        "held_images": len(held), "held_positions": counts(held),
        "held_on_lattice": sum(offset(r, lattice)[2:] == (0, 0) for r in held),
        "center_x": lattice[0], "step_x": lattice[1], "center_y": lattice[2], "step_y": lattice[3],
        "both_method_codes_at": sum(bool(p["code_1"] and p["code_2"]) for p in unique),
        "et_position_bins_match": sum(p["n"] for p in unique if p["et_bins_match"]),
    }
    return summary, {"positions": unique, "groups": grouped, "controls": controls(rows, lattice),
                     "auto": auto_cases(rows), "transfer": transfer(unique, lattice)}


def main(argv=None):
    p = argparse.ArgumentParser(description="独立复核 Z5II 公开样本的 AF-S 单点坐标格距")
    p.add_argument("--source-dir", type=Path, required=True, help="固定的 OP、DK、DKP 样本头目录")
    p.add_argument("--out", type=Path, required=True, help="只保存几何统计和去重摘要")
    p.add_argument("--exiftool", type=Path, help="ExifTool 13.68 可执行文件或 Perl 脚本")
    args = p.parse_args(argv)
    try:
        rows = read_cases(args.source_dir, burst.find_et(args.exiftool))
        result, tables = summarize(rows)
        args.out.mkdir(parents=True, exist_ok=True)
        for name, table in tables.items():
            z5.write_table(args.out / (name + ".csv"), table)
        (args.out / "lattice.svg").write_text(diagram(tables["positions"]), "utf-8", newline="\n")
        (args.out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        p.error(str(exc))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
