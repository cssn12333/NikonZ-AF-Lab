"""Prepare a local, blinded, fixed-ROI review of stationary A/B bursts."""
from __future__ import annotations

import argparse
import base64
from collections import defaultdict
import hashlib
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
FIELDS = ("Model FirmwareVersion LensModel LensFirmwareVersion FocalLength FNumber "
          "ExposureTime ISO Orientation DateTimeOriginal SubSecDateTimeOriginal ShutterCount "
          "ExifToolVersion CropHiSpeed AFDetectionMethod FocusMode AFAreaMode "
          "AFInfo2Version AFCoordinatesAvailable AFImageWidth AFImageHeight AFAreaXPosition "
          "AFAreaYPosition AFAreaWidth AFAreaHeight AFPointsUsed FocusResult "
          "LensPositionAbsolute FocusDistance").split()
TAG_MAP = {1: None, 2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180,
           4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE,
           6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE, 8: Image.Transpose.ROTATE_90}


def find_et(value=None):
    candidate = value or os.getenv("AFLAB_EXIFTOOL") or shutil.which("exiftool")
    if not candidate:
        candidate = BASE / "private/tools/Image-ExifTool-13.68/exiftool"
    path = Path(candidate).resolve()
    if not path.is_file():
        if value:
            raise ValueError("找不到指定的 ExifTool")
        return None
    if path.suffix.lower() == ".exe":
        return [str(path)]
    if shutil.which("perl"):
        return ["perl", str(path)]
    if os.name != "nt" and os.access(path, os.X_OK):
        return [str(path)]
    return None


def exif_call(et, params, files):
    # Newline-separated absolute paths avoid Windows command length and Unicode bugs.
    paths = [str(p.resolve()) for p in files]
    if any("\n" in p or "\r" in p for p in paths):
        raise ValueError("路径含换行符")
    proc = subprocess.run([*et, "-config", "", "-charset", "filename=UTF8", *params, "-@", "-"],
                          input=("\n".join(paths) + "\n").encode(), capture_output=True,
                          timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode:
        raise ValueError("ExifTool 读取失败，首项 " + files[0].name + "。"
                         + proc.stderr.decode("utf-8", "replace")[:220])
    return proc.stdout


def get_metadata(et, files):
    if not et:
        return [{} for _ in files]
    numeric = {"FocusResult", "AFCoordinatesAvailable", "FocusDistance", "Orientation",
               "ExposureTime", "FocalLength", "LensPositionAbsolute", "CropHiSpeed"}
    tags = ["-" + f + ("#" if f in numeric else "") for f in FIELDS]
    raw = exif_call(et, ["-j", *tags], files)
    by_name = {os.path.normcase(os.path.abspath(row["SourceFile"])): row
               for row in json.loads(raw)}
    result = []
    for path in files:
        row = by_name.get(os.path.normcase(str(path.resolve())))
        if row is None:
            raise ValueError("ExifTool 未返回记录：" + path.name)
        result.append({f: (row[f].strip() if isinstance(row[f], str) else row[f])
                       for f in FIELDS if f in row})
    return result


def pair_status(raw, jpg):
    """A matching basename is insufficient to transfer a camera AF tag."""
    for k in ("Model", "ShutterCount", "DateTimeOriginal", "Orientation", "FocalLength", "LensModel"):
        if k in raw and k in jpg and raw[k] != jpg[k]:
            raise ValueError(f"同名照片的 {k} 冲突，请核查 JPEG 与 NEF 是否同一张。")
    a, b = raw.get("SubSecDateTimeOriginal", ""), jpg.get("SubSecDateTimeOriginal", "")
    if a and b:
        # Timezone may only exist in one file. Check common subsecond resolution.
        a, b = map(lambda s: re.split(r"[+-]", s, maxsplit=1)[0], (a, b))
        if a[:min(len(a),len(b))] != b[:min(len(a),len(b))]:
            raise ValueError("同名照片的拍摄时刻冲突，请核查 JPEG 和 NEF。")
    return (bool(raw.get("Model")) and raw.get("Model") == jpg.get("Model") and
            ((isinstance(raw.get("ShutterCount"), int) and
              raw["ShutterCount"] == jpg.get("ShutterCount")) or
             (bool(a) and "." in a and a == b)))


def read_image(path, et, meta):
    if path.suffix.lower() != ".nef":
        with Image.open(path) as source:
            return ImageOps.exif_transpose(source).convert("RGB"), source.format
    if not et:
        raise ValueError("仅有 NEF 需要 ExifTool。也可提供相机直出 JPEG。")
    for key in ("JpgFromRaw", "PreviewImage"):
        preview = exif_call(et, ["-b", "-" + key], [path])
        if not preview:
            continue
        with Image.open(io.BytesIO(preview)) as image:
            result = image.convert("RGB")
        turn = TAG_MAP.get(meta.get("Orientation", 1))
        if turn is not None:
            result = result.transpose(turn)
        return result, key
    raise ValueError("未找到嵌入预览，请提供同名 JPEG：" + path.name)


def natural(s):
    return tuple((0, int(k)) if k.isdigit() else (1, k.lower())
                 for k in re.split(r"(\d+)", s))


def runs(root):
    """Require one explicit directory per independent burst. Never cross pair boundaries."""
    groups = {}
    for folder in root.iterdir():
        if not folder.is_dir() or not re.fullmatch(r"(?:MF|[AB]\d+)", folder.name, re.I):
            continue
        name = folder.name.upper()
        if name != "MF":
            name = f"{name[0]}{int(name[1:]):02d}"
        if name in groups:
            raise ValueError(f"重复组别 {name}")
        stems = defaultdict(dict)
        for f in folder.iterdir():
            ext = f.suffix.lower()
            if f.is_file() and ext in (".jpg", ".jpeg", ".nef", ".png"):
                kind = "raw" if ext == ".nef" else "raster"
                row = stems[f.stem.casefold()]
                if kind in row:
                    raise ValueError(f"同名图像冲突 {f.name}")
                row[kind] = f
        if not stems:
            raise ValueError(f"组别 {name} 为空。请移走未拍的空组，保留完整的 A/B 对。")
        groups[name] = [(row.get("raster") or row["raw"], row.get("raw") or row["raster"])
                        for row in (stems[k] for k in sorted(stems, key=natural))]
    a, b = ({k[1:] for k in groups if k.startswith(letter)} for letter in "AB")
    if "MF" not in groups or not a or a != b:
        raise ValueError("每组实验须有 MF 参考和成对的 A01、B01 等子文件夹。")
    return {k: groups[k] for k in sorted(groups, key=natural)}


def roi_box(shape, rect=None):
    w, h = shape
    if rect is None:
        side = min(w, h, 320)
        rect = ((w-side)//2, (h-side)//2, side, side)
    x, y, rw, rh = rect
    if min(x, y) < 0 or min(rw, rh) < 32 or max(rw, rh) > 1024 or x+rw > w or y+rh > h:
        raise ValueError("请在画面内选择宽高各为 32 至 1024 像素的区域。")
    return (x, y, x+rw, y+rh)


def tenengrad(gray):
    """Mean squared 3x3 Sobel gradient. Exclude boundary and use float arithmetic."""
    y = np.asarray(gray, dtype=np.float64)
    if y.ndim != 2 or min(y.shape) < 3:
        raise ValueError("需要二维灰度图")
    dx = y[:, 2:] - y[:, :-2]
    dy = y[2:, :] - y[:-2, :]
    x = dx[:-2] + 2*dx[1:-1] + dx[2:]
    y = dy[:, :-2] + 2*dy[:, 1:-1] + dy[:, 2:]
    return float((x*x + y*y).mean())


def encode(crop):
    # Discard all EXIF/ICC data, not just the original file path.
    out = io.BytesIO()
    Image.fromarray(np.asarray(crop)).save(out, format="PNG", compress_level=3)
    return base64.b64encode(out.getvalue()).decode("ascii")


def build(root, et=None, rect=None, seed=812, demo=False, progress=None):
    files = runs(root)
    demo = demo or (root / ".aflab-synthetic").is_file()
    seen = set()
    refs, records, warnings = [], [], []
    size = source = None
    settings = defaultdict(set)
    for group, pairs in files.items():
        both = [p for p in pairs if p[0] != p[1]]
        jpeg_meta = dict(zip([p[0] for p in both], get_metadata(et, [p[0] for p in both]))) if both else {}
        entries = get_metadata(et, [p[1] for p in pairs])
        checked = {}
        for i, (path, info) in enumerate(pairs):
            checked[path] = path == info or pair_status(entries[i], jpeg_meta[path])
            if not checked[path]:
                # Never borrow ordering, shooting parameters or AF metadata from an unrelated raw.
                warnings.append(group + " 同名双文件缺少交叉证据，仅保留图像自身信息，不统计该帧 AF 判定。")
                entries[i] = jpeg_meta[path]
        ordered = list(zip(pairs, entries))
        counts = [m.get("ShutterCount") for m in entries]
        if all(isinstance(c, int) for c in counts) and len(set(counts)) == len(counts):
            ordered.sort(key=lambda t: t[1]["ShutterCount"])
            if group != "MF" and max(counts)-min(counts)+1 != len(counts):
                warnings.append(group + " 快门计数有间隔，请检查序列完整性。")
        elif not demo:
            warnings.append(group + " 缺少唯一快门计数，按文件名自然排序，请核对跨编号回卷。")
        previous = None
        for index, ((path, info), meta) in enumerate(ordered, 1):
            verified = checked[path]
            count = meta.get("ShutterCount")
            break_before = isinstance(previous, int) and isinstance(count, int) and count != previous+1
            previous = count
            if isinstance(count, int) and meta.get("Model"):
                key = (meta["Model"], count, meta.get("SubSecDateTimeOriginal"))
                if key in seen:
                    warnings.append("同机型重复出现相同快门编号和时间，请排查重复照片。")
                seen.add(key)
            if group == "MF" and meta.get("FocusMode") and meta.get("FocusMode") not in ("Manual", "MF"):
                warnings.append("MF 目录有非手动对焦记录，请确认这是合适的清晰参考。")
            if progress:
                progress(group, index, len(pairs))
            img, origin = read_image(path, et, meta)
            if size is None:
                size, source = img.size, origin
            if img.size != size or origin != source:
                raise ValueError(f"{group}/{path.name} 尺寸或图像来源不同，请统一方向、分辨率和处理方式。")
            box = roi_box(size, rect)
            crop = img.crop(box)
            score = round(tenengrad(crop.convert("L")), 5)
            for k in ("Model", "FirmwareVersion", "LensModel", "LensFirmwareVersion",
                      "ISO", "ExposureTime", "FNumber", "FocalLength", "Orientation", "CropHiSpeed",
                      "FocusMode", "AFAreaMode"):
                if group == "MF" and k in ("FocusMode", "AFAreaMode"):
                    continue
                if k in meta:
                    settings[k].add(str(meta[k]))
            record = {"run": group, "frame": index, "file": path.name,
                      "pairVerified": verified, "breakBefore": break_before,
                      "metadataSource": info.name if verified else path.name, "roiScore": score, "meta": meta,
                      "img": encode(crop)}
            (refs if group == "MF" else records).append(record)
    if not et and not demo:
        warnings.append("未检测到 ExifTool，仅作盲评。")
    if any(k == "FocusMode" and any(v.upper() != "AF-C" for v in vals)
           for k, vals in settings.items()):
        warnings.append("存在非 AF-C 模式记录，请核对对照设置。")
    for name, values in settings.items():
        if len(values) > 1:
            warnings.append(name + " 在输入照片中发生变化。")
    if min(size) < 1000 and not demo:
        warnings.append("输入图像短边不足 1000 像素，预览可能掩盖轻微失焦。")
    if any(r["roiScore"] == 0 for r in refs):
        warnings.append("参考区域没有可见梯度，请重新选择目标。")
    if demo:
        warnings.append("程序生成的测试纹理，既没有真机照片也没有读数，不可据此推断按键效果。")
    warnings = list(dict.fromkeys(warnings))
    random.Random(seed).shuffle(records)
    for i, r in enumerate(records):
        r["id"] = f"F{i+1:04d}"
    data = {"schema": 1, "demo": demo, "size": size, "source": source, "box": box,
            "seed": seed, "refs": refs, "records": records, "warnings": warnings}
    data["session"] = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                                separators=(",", ":")).encode()).hexdigest()[:24]
    return data


def write_review(data, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    # JSON block cannot close the enclosing script, including via crafted file names.
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    html = (HERE / "review.html").read_text("utf-8").replace("@@PAYLOAD@@", raw.replace("<", r"\u003c"))
    (output / "review.html").write_text(html, "utf-8")
    small = {**data, "refs": [{k: v for k, v in r.items() if k != "img"} for r in data["refs"]],
             "records": [{k: v for k, v in r.items() if k != "img"} for r in data["records"]]}
    (output / "manifest.json").write_text(json.dumps(small, indent=2, ensure_ascii=False), "utf-8")
    return output / "review.html"


def demo_files(folder):
    """A deterministic sampled resolution pattern. Out-of-plane clutter competes for sharpness."""
    from PIL import ImageFilter
    (folder / ".aflab-synthetic").write_text("synthetic test chart, no camera data\n", encoding="ascii")
    yy, xx = np.mgrid[:576, :864]
    radial = np.hypot(xx - 432, yy - 288)
    inner = (np.sin(.65*xx + .15*yy) + np.cos(.18*xx - .37*yy) > 0)
    outer = ((xx // 3 + yy // 4) % 2 == 0)
    pattern = np.where(radial < 60, np.cos(20*np.arctan2(yy-288, xx-432)) > 0, inner)
    src = Image.fromarray(np.where(pattern, 210, 44).astype("uint8"))
    bg = Image.fromarray(np.where(outer, 235, 21).astype("uint8"))
    mask = Image.fromarray(np.where((abs(xx-432) < 182) & (abs(yy-288) < 182), 255, 0).astype("uint8"))
    for run, radii in {"MF": [.25], "A01": [.25, 1, 2.6, 1.6, .25, 3], "B01": [.4, .3, .6, .3, .35, .5],
                       "A02": [.25, 1.7, 2.5, .3, .8, .4], "B02": [1.7, 2.5, .35, .5, .25, .3]}.items():
        (folder/run).mkdir(parents=True)
        for i, r in enumerate(radii):
            image = Image.composite(src.filter(ImageFilter.GaussianBlur(r)),
                                    bg.filter(ImageFilter.GaussianBlur(max(.1, 2.65-r))), mask)
            image.save(folder/run/f"demo_{i+1:03d}.png")


def main(argv=None):
    p = argparse.ArgumentParser(description="离线固定区域盲评。文件夹包含 MF、A01、B01、A02、B02 等。")
    sub = p.add_subparsers(dest="cmd")
    for cmd in ("prepare", "demo"):
        sp = sub.add_parser(cmd)
        sp.add_argument("--out", type=Path, required=True, help="一个尚不存在的新目录")
        sp.add_argument("--seed", type=int, default=812 if cmd == "demo" else None)
        if cmd == "prepare":
            sp.add_argument("input", type=Path)
            sp.add_argument("--exiftool", help="ExifTool 可执行文件或 Perl 脚本路径")
            sp.add_argument("--box", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    args = p.parse_args(argv)
    if not args.cmd:
        from .window import run
        return run()
    if args.cmd == "demo":
        if args.out.exists():
            raise FileExistsError(args.out)
        folder = args.out.parent / (args.out.name + "-input")
        folder.mkdir(parents=True, exist_ok=False)
        demo_files(folder)
        data = build(folder, seed=args.seed, demo=True)
    else:
        seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**32)
        data = build(args.input, find_et(args.exiftool), args.box, seed)
    print(write_review(data, args.out))


if __name__ == "__main__":
    main()
