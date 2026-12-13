"""Check NFView's normalized Z5II boxes and a precise swipe comparison geometry.

No photos or GUI. Optionally run two audited AF functions from a hash-pinned
local copy of the upstream Python source. No downloads, app startup or imports
of NFView, its resource loader, its web server or its image processing stack.
"""
import argparse
import ast
import builtins
import csv
from dataclasses import dataclass
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT.parent / "af-lab/examples/z5/fixtures.json"
SIZES = ROOT / "examples/geometry/photos.csv"
BASE = ROOT / "examples/overlay-audit"
COMMIT = "332209d8bdc03e64fa86305ed67d57761ce2e012"
METADATA = "eefbab6875ccb0f86283d601be8e5c8e25c0330f7b2a3bc945254ec4bcd708c5"
FIXTURE_HASH = "d23104ea61bdf05710c97e086a7cb6ac0c78586d430fc0e736dfc876a356f905"
SIZES_HASH = "334db541b8c05a40d83ecaed469a4a309dc97456114b53912500b569315d44e7"


@dataclass(frozen=True)
class Shot:
    ident: int
    data: bytes
    size: tuple[int, int]
    points: tuple[str, ...]


def read_input(path, expected):
    text = path.read_text("utf8")
    if sha256(text.encode()).hexdigest() != expected:
        raise ValueError(f"Check input against published LF version: {path.name}")
    return text


def fixtures():
    """Only the 11 identified CC0, orientation 1, Z5II bitmap records."""
    rows = csv.DictReader(io.StringIO(read_input(SIZES, SIZES_HASH)))
    sizes = {int(f["id"]): (int(f["w"]), int(f["h"])) for f in rows}
    shots = {}
    for case in json.loads(read_input(CASES, FIXTURE_HASH))["cases"]:
        i, ref = case["id"], case["reference"]
        raw = bytes.fromhex(case["af_info2_hex"])
        if not (len(raw) == 80 and raw[:4] == b"0402" and raw[5] == 197 and raw[7] == 0
                and not any(raw[62:74]) and ref["Model"] == "NIKON Z5_2"
                and case["orientation"] == ref["Orientation"] == 1
                and sha256(raw).hexdigest() == case["af_info2_sha256"]):
            raise ValueError(f"Unexpected metadata at {i}")
        mask = int.from_bytes(raw[10:48], "little")
        labels = tuple(f"{chr(65+j//23)}{1+j%23}" for j in range(299) if (mask >> j) & 1)
        if mask >> 299 or ",".join(labels) != ref["AFPointsUsed"]:
            raise ValueError(f"Unexpected point names at {i}")
        shots[i] = Shot(i, raw, sizes[i], labels)
    if set(shots) != set(sizes) or len(shots) != 11:
        raise ValueError("Fixture set mismatch")
    return shots


def box(label, size):
    """Independent calculation for uncropped cells in these four outputs only."""
    w, h = size
    if (w, h) not in ((6048, 4032), (3984, 2656), (4032, 4032), (6048, 3400)):
        raise ValueError("Only known landscape/square dimensions are covered")
    # Only DX meets both of the source's size-ratio tests in this dataset.
    grid_w, grid_h = (w, h) if w == 3984 else (6048, 4032)
    dx, dy = 260/grid_w, 286/grid_h
    u = .5 + (int(label[1:])-12)*dx
    v = .5 + (ord(label[0])-ord("G"))*dy
    result = (u-dx/2, v-dy/2, u+dx/2, v+dy/2)
    if min(result) < 0 or max(result) > 1:
        raise ValueError("Out-of-frame cell requires separate clipping analysis")
    return result


def screen(label):
    """1600 x 1172 CSS px. Closed side panels, filmstrip on, fit, no pan."""
    l, t, r, b = box(label, (4032, 4032))
    x, y = 296+1008*l, 76+1008*t
    return x, y, x+max(8, 1008*(r-l)), y+max(8, 1008*(b-t))


def side(rect, split):
    """Classify paths before line width and antialiasing. Split is in CSS px."""
    x0, _, x1, _ = rect
    return "A" if x1 <= split else "B" if x0 >= split else "cross"


def swipe(a, b, percent):
    if a.size != (4032, 4032) or b.size != a.size or not 3 <= percent <= 97:
        raise ValueError("Only 1:1 fixtures with a reachable split")
    split = 16*percent
    points_a, points_b = set(a.points), set(b.points)
    covered = {pt for pt in points_a | points_b if side(screen(pt), split) == "A"}
    counts = [sum(side(screen(pt), split) == key for pt in b.points) for key in ("A", "cross", "B")]
    return dict(A=a.ident, B=b.ident, percent=percent, split_x=split,
                B_rects=len(points_b), over_A=counts[0], crossing=counts[1], over_B=counts[2],
                B_only_over_A=" ".join(sorted(covered & (points_b-points_a))),
                A_only_on_left=" ".join(sorted(covered & (points_a-points_b))))


def layers(a, b):
    for pt in sorted(set(a.points) | set(b.points)):
        l, t, r, bot = screen(pt)
        yield dict(label=pt, A_7744=int(pt in a.points), B_7740=int(pt in b.points),
                   left_css=f"{l:.6f}", top_css=f"{t:.6f}", right_css=f"{r:.6f}",
                   bottom_css=f"{bot:.6f}", side_at_50=side(screen(pt), 800))


def turns(shots):
    # A 90-degree clockwise transform about image boundaries. Only orientation 1
    # is observed. For the other cases we vary the displayed pixel transform.
    for ident, pt in ((7740, "M12"), (7745, "H8")):
        shot = shots[ident]
        l, t, r, b = box(pt, shot.size)
        u, v = (l+r)/2, (t+b)/2
        for outer, turned in ((1, False), (6, False), (6, True)):
            w, h = shot.size[::-1] if turned else shot.size
            assumed = outer == 6 and w <= h  # base AF dimensions always 6048 x 4032
            def pixel_center(rotated):
                return ((1-v)*w, u*h) if rotated else (u*w, v*h)
            x, y = pixel_center(assumed)
            ref_x, ref_y = pixel_center(turned)
            yield dict(source_id=ident, label=pt, synthetic=int(outer != 1), outer_orientation=outer,
                       displayed_cw_deg=90*turned, w=w, h=h, overlay_cw_deg=90*assumed,
                       x=round(x), y=round(y), expected_x=round(ref_x), expected_y=round(ref_y),
                       distance=f"{math.hypot(x-ref_x, y-ref_y):.6f}")


def pinned_decoder(path):
    """Admit the reviewed LF bytes only, then isolate two original functions."""
    source = path.read_bytes()
    if sha256(source).hexdigest() != METADATA:
        raise ValueError("Wrong metadata.py SHA-256. Refusing to load.")
    nodes = ast.parse(source).body
    geometry = next(n.value for n in nodes if isinstance(n, ast.AnnAssign)
                    and isinstance(n.target, ast.Name) and n.target.id == "_EXPEED7_AF_GEOMETRY")
    wanted = {"_apply_dx_crop", "recorded_focus_boxes"}
    module = ast.Module([n for n in nodes if isinstance(n, ast.FunctionDef) and n.name in wanted],
                        type_ignores=[])
    names = ("any int str float dict list tuple max min len range bytes "
             "OSError ValueError TypeError IndexError").split()
    scope = {"__builtins__": {n: getattr(builtins, n) for n in names},
             "_EXPEED7_AF_GEOMETRY": ast.literal_eval(geometry),
             "struct": struct, "Any": object, "RAW_EXTENSIONS": {".nef"}}
    exec(compile(module, "pinned-nfview-metadata", "exec"), scope)
    return scope["recorded_focus_boxes"]


def check_upstream(shots, decoder):
    def call(shot, size, orientation):
        meta = dict(model="NIKON Z5_2", af_info2=shot.data, orientation=orientation, maker_endian="<")
        boxes, _ = decoder(Path("unused.NEF"), size, meta=meta)
        if len(boxes) != len(shot.points):
            raise ValueError(f"Box count mismatch at {shot.ident}")
        return boxes

    count = 0
    for shot in shots.values():
        actual = call(shot, shot.size, 1)
        for label, rect in zip(shot.points, actual, strict=True):
            if max(abs(x-y) for x, y in zip(box(label, shot.size), rect, strict=True)) > 1e-12:
                raise ValueError(f"Box mismatch at {shot.ident} {label}")
            count += 1
    checks = 0
    for row in turns(shots):
        shot = shots[row["source_id"]]
        size = row["w"], row["h"]
        actual = call(shot, size, row["outer_orientation"])
        l, t, r, b = actual[shot.points.index(row["label"])]
        if math.hypot((l+r)*size[0]/2-row["x"], (t+b)*size[1]/2-row["y"]) > 1e-8:
            raise ValueError("Rotation result mismatch")
        checks += 1
    return dict(metadata_commit=COMMIT, metadata_sha256=METADATA, real_bitmaps=len(shots),
                real_rectangles=count, orientation_checks_including_controls=checks,
                normalized_tolerance=1e-12, pixel_tolerance=1e-8)


def table(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def render(shots):
    a, b = shots[7744], shots[7740]
    combos = [(a, b), (b, a), (a, a), (b, b)]
    return {"layers.csv": table(list(layers(a, b))),
            "swipe.csv": table([swipe(x, y, p) for x, y in combos for p in (3, 50, 97)]),
            "rotation.csv": table(list(turns(shots)))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--metadata", type=Path, help="also exercise a local pin of NFView metadata.py")
    p.add_argument("--out", type=Path, help="write tables to a new directory instead of checking them")
    args = p.parse_args()
    shots = fixtures()
    files = render(shots)
    if args.metadata:
        record = check_upstream(shots, pinned_decoder(args.metadata))
        files["verified.json"] = json.dumps(record, sort_keys=True, indent=2)+"\n"
        print(files["verified.json"], end="")
    else:
        print("Independent formulas only. Supply --metadata to also run the pinned AF decoder.")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, content in files.items():
            (args.out/name).write_text(content, encoding="utf8", newline="\n")
    else:
        for name, content in files.items():
            if (BASE/name).read_text("utf8") != content:
                raise ValueError(f"Unexpected output: {name}")
    print(*files["swipe.csv"].splitlines()[:4], sep="\n")


if __name__ == "__main__":
    main()
