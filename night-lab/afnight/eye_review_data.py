"""Offline Forest Bird pilot sampling. This module never retrieves images or metadata."""
import base64
from collections import defaultdict
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from . import forest

BUNDLE = "forest-bird-benchmark-500-v1-inputs.zip"
ZIP_SHA = "d03a9eb2e7efaf9f97d895ed2070b0d0f4007f1bbc58e142edbd23e38e3912c2"
DEMO_SEED = "d6c51b12fa984b77a9c8c285610f91ac"
STRATA = ("box", "point", "unlabelled")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def token(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()[:32]


def b64(blob):
    return base64.b64encode(blob).decode("ascii")


def sample(rows, seed, count=8):
    """Sample groups, then one row per group. First strata have priority. No prediction filters."""
    pools = {k:defaultdict(list) for k in STRATA}
    for row in rows:
        birds = [t for t in row["items"] if t["kind"]=="bird"]
        eyes = [t for t in row["items"] if t["kind"]=="eye"]
        if len(birds) != 1 or len(eyes)>1 or row["presence"] != "present":
            continue
        group = row["group"]
        check(bool(group), "缺少关联组")
        kind = ("point" if "point_xy" in eyes[0] else "box") if eyes else "unlabelled"
        pools[kind][group].append(row)
    chosen, used = [], set()
    for kind, groups in pools.items():
        order = sorted(groups.keys()-used, key=lambda g:token(seed, "group", kind, g))
        check(len(order)>=count, "独立关联组不够，拒绝重复取样")
        for group in order[:count]:
            used.add(group)
            row = min(groups[group], key=lambda x:token(seed, "case", x["key"]))
            chosen.append((kind,row))
    check(len({r["key"] for _,r in chosen})==len(chosen), "图号重复")
    return chosen


def check_png(blob, row, rec, split, keep):
    from PIL import Image
    check(rec["png_sha256"]==split["png_sha256"]==forest.digest(blob), "PNG 哈希不符")
    check(rec["group"]==row["group"] and rec["historical_split"]==split["split"], "图像分组不符")
    with Image.open(io.BytesIO(blob)) as picture:
        check((picture.format, picture.size, picture.mode)==("PNG", (384,256), "RGB")
              and not picture.is_animated, "输入尺寸或色彩模式不符")
        raw = b"".join(c.tobytes() for c in picture.split())
        check(forest.digest(raw)==row["sha"]==rec["input_sha256"], "RGB 平面哈希不符")
        if keep:
            buf = io.BytesIO()
            # Drop filenames, comments, EXIF and any optional chunks.
            Image.frombytes("RGB", picture.size, picture.tobytes()).save(buf, format="PNG")
            return "data:image/png;base64,"+b64(buf.getvalue())


def photos(base, seed):
    data = forest.metadata(base, fetch=False)
    hard = {r["key"]:r for r in forest.selected_dataset(data) if r["cohort"]=="hard"}
    split = forest.unique(json.loads(data["data/annotations-2026-10-25/splits/evaluation-split-v1.json"])["images"])
    selected = dict((r["key"],kind) for kind,r in sample(hard.values(),seed))
    path = base/BUNDLE
    with path.open("rb") as f:
        check(hashlib.file_digest(f,"sha256").hexdigest()==ZIP_SHA, "只接受固定的 500 图输入包")
        f.seek(0)
        with ZipFile(f) as archive:
            members = archive.namelist()
            check(len(members)==501 and set(members)=={"manifest.json"} | {"input-png/"+k+".png" for k in hard},
                  "压缩包成员缺失或重复")
            manifest = json.loads(archive.read("manifest.json"))
            check(manifest["cohort_sha256"]==forest.digest(data["benchmark/500/cohort.json"]) and
                  (manifest["width"],manifest["height"])==(384,256), "图像队列错误")
            records = forest.unique(manifest["images"])
            check(hard.keys()==records.keys(), "图号未对齐")
            result = []
            for key, row in hard.items():
                rec = records[key]
                check(rec["png"]=="input-png/"+key+".png", "图名未对齐")
                image = check_png(archive.read(rec["png"]),row,rec,split[key],key in selected)
                if image:
                    eyes = [forest.point(t) for t in row["items"] if t["kind"]=="eye"]
                    chosen = forest.selection(row["candidates"])
                    machine = [forest.point(chosen)] if chosen and chosen["kind"]=="eye" else []
                    result.append(dict(key=key,group=row["group"],stratum=selected[key],image=image,
                                       original=eyes,selected=machine))
    return result


def drawings():
    """Vector practice cards. Deliberately include missing, ambiguous and multiple targets."""
    birds = [[(204,82)],[],[(86,119),(279,72)],[(169,110)],[(291,82)],[(110,95)]]
    result = []
    for i,coords in enumerate(birds):
        shapes = ['<svg xmlns="http://www.w3.org/2000/svg" width="384" height="256" viewBox="0 0 384 256">',
                  '<rect width="384" height="256" fill="#dde5da"/>',
                  '<path fill="#c8d7c7" d="M0 165Q110 70 180 132T384 106V256H0Z"/>',
                  '<path d="M0 235L384 155M49 225L0 135M251 182L315 66" stroke="#788974" stroke-width="7"/>',
                  '<path d="M0 240L205 209L384 205" fill="none" stroke="#6d5846" stroke-width="10"/>']
        for j,(x,y) in enumerate(coords):
            body = ("#375669","#a06446","#455d55")[(i+j)%3]
            shapes.extend([f'<g transform="translate({x} {y})">',
                           f'<path fill="{body}" d="M-50 76L-77 111L-29 90Q41 92 18 9C23 -14 -10 -39 -29 -8L-44 25Z"/>',
                           '<path fill="#fae6bb" d="M15 6Q34 79 -23 89Q-61 68 15 6Z"/>',
                           '<path fill="#253f4a" d="M-14 19Q-30 1 -51 46L-64 82Q-3 65 -14 19Z"/>',
                           '<path fill="#bd842b" d="M16 -4L39 3L16 8Z"/>'])
            if i!=3:
                shapes.append('<circle r="5" fill="#f2d995"/><circle r="3.4" fill="#141d23"/>')
            shapes.append('</g>')
        if i==3:
            shapes.append('<path d="M75 190L245 47" stroke="#756655" stroke-width="24"/>')
        shapes.append('</svg>')
        result.append(dict(key=f"demo-{i}",group=f"practice-{i}",stratum="practice",
                           image="data:image/svg+xml;base64,"+b64("".join(shapes).encode()),
                           original=[] if i==3 else coords,selected=[] if not coords or i==3 else
                           [(coords[0][0]+(5 if i==4 else 0),coords[0][1])]))
    return result
