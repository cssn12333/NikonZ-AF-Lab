"""Audit two unnamed AFInfo2 words without naming, repairing or projecting them.

Run from night-lab. The CC0-only replay needs only the sibling af-lab fixtures.
No network or ExifTool dependency. Gallery headers and full NEFs remain local.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from math import hypot, sqrt
from pathlib import Path
from statistics import mean, median
from struct import unpack_from

from . import gallery

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT.parent / "af-lab/examples/z5/fixtures.json"
PLAN = ROOT / "examples/word/plan.md"
IDS = (7735, 7736, 7737, 7738, *range(7740, 7747))
COLS, ROWS = 23, 13
N = COLS*ROWS
CENTER = (11, 6)


@dataclass(frozen=True)
class Frame:
    key: str
    source: str
    af: bytes
    mode: str
    orientation: int

    def __post_init__(self):
        if len(self.af) != 80 or self.af[:4] != b"0402" or self.af[7] not in (0, 1):
            raise ValueError("Unexpected AFInfo2")
        if self.bitmap and (self.af[5] != 197 or self.bits == 0 or self.bits >> N):
            raise ValueError("Need Auto-area and 1 to 299 valid active bits")

    @property
    def bitmap(self):
        return self.af[7] == 0

    @property
    def bits(self):
        return int.from_bytes(self.af[10:48], "little")

    def word(self, offset, order="little"):
        if offset not in (8, 76):
            raise ValueError("Unexpected word")
        return int.from_bytes(self.af[offset:offset+2], order)


def load_cc(raw_dir=None):
    cases = json.loads(FIXTURE.read_text("utf-8"))["cases"]
    if sorted(c["id"] for c in cases) != list(IDS):
        raise ValueError("CC0 fixture list")
    out = []
    for case in cases:
        key = str(case["id"])
        af = bytes.fromhex(case["af_info2_hex"])
        if sha256(af).hexdigest() != case["af_info2_sha256"]:
            raise ValueError(key+" AF digest")
        if raw_dir is not None:
            digest = sha256()
            with (raw_dir/(key+".NEF")).open("rb") as f:
                prefix = f.read(1 << 20)
                digest.update(prefix)
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
            if digest.hexdigest() != case["archive_nef_sha256"]:
                raise ValueError(key+" NEF digest")
            block, _, mode, _ = gallery.parse(prefix)
            if (block, mode) != (af, case["focus_mode"]):
                raise ValueError(key+" fixture mismatch")
        out.append(Frame(key, "CC0", af, case["focus_mode"], case["orientation"]))
    return out


def load_media(folder):
    # These exact prefix digests identify the pairs verified in the gallery audit.
    # Recheck carrier equality, not just matching filename stems.
    entries, result, paired = {}, [], set()
    for name, row in gallery.load_index().items():
        with (folder/name).open("rb") as f:
            data = f.read(int(row["bytes"]))
        if sha256(data).hexdigest() != row["prefix_sha256"]:
            raise ValueError(name+" header digest")
        entries[name] = gallery.parse(data)
        if name.endswith(".jpg"):
            tiff = data[12:4+int.from_bytes(data[4:6], "big")]
            orientation = int.from_bytes(gallery.read_ifd(tiff, gallery.ifd0(tiff),
                                                         0x112, 3, 1), "little")
            af, _, mode, _ = entries[name]
            result.append(Frame(name[:-4], name.split("-")[0], af, mode, orientation))
    for card in result:
        name = card.key+".jpg"
        partner = gallery.pair_name(name)
        if partner:
            if entries[name] != entries[partner] or partner in paired:
                raise ValueError(name+" pair mismatch")
            paired.add(partner)
    if len(result) != 119 or len(paired) != 35 or len(entries) != len(result)+len(paired):
        raise ValueError("Unaccounted media")
    return result


@dataclass(frozen=True)
class Transform:
    offset: int = 8
    order: str = "little"
    base: int = 0
    traversal: str = "row"
    flip_x: bool = False
    flip_y: bool = False

    def predict(self, row):
        i = row.word(self.offset, self.order)-self.base
        if not 0 <= i < N:
            return None
        x, y = (i % COLS, i // COLS) if self.traversal == "row" else divmod(i, ROWS)
        return COLS-1-x if self.flip_x else x, ROWS-1-y if self.flip_y else y

    def label(self):
        return (f"{self.offset}_{self.order}_{self.base}_{self.traversal}"
                f"_{int(self.flip_x)}{int(self.flip_y)}")


PRIMARY = Transform()
RULES = tuple(Transform(*a) for a in product((8, 76), ("little", "big"), (0, 1),
                                            ("row", "column"), (False, True), (False, True)))


def name(point):
    return None if point is None else chr(65+point[1])+str(point[0]+1)


class Region:
    """Distances between grid centers in lattice units; no pixel conversion."""

    def __init__(self, bits):
        if not 0 < bits < 1 << N:
            raise ValueError("Invalid grid")
        self.active = frozenset((i % COLS, i // COLS) for i in range(N) if bits & (1 << i))
        xs, ys = zip(*self.active)
        self.left, self.right, self.top, self.bottom = min(xs), max(xs), min(ys), max(ys)
        self.centroid = (mean(xs), mean(ys))
        self.boundary = frozenset((x, y) for x, y in self.active
                                  if any(p not in self.active for p in
                                         ((x-1, y), (x+1, y), (x, y-1), (x, y+1))))

    def fits(self, point):
        if point is None:
            return False
        x, y = point
        return max(x-self.left, self.right-x, y-self.top, self.bottom-y) <= 3

    def possible_centers(self):
        return {(x, y) for x in range(max(0, self.right-3), min(COLS, self.left+4))
                for y in range(max(0, self.bottom-3), min(ROWS, self.top+4))}

    def distances(self, point):
        if point is None:
            raise ValueError("Out of range")
        x, y = point
        return (hypot(x-self.centroid[0], y-self.centroid[1]),
                min(hypot(x-i, y-j) for i, j in self.active),
                min(hypot(x-i, y-j) for i, j in self.boundary),
                min(x-self.left, self.right-x, y-self.top, self.bottom-y))


def rounded(x):
    return None if x is None else round(x, 6)


def describe(regions, points):
    values = [reg.distances(p) for reg, p in zip(regions, points) if p is not None]
    inside = sum(p in g.active for g, p in zip(regions, points))
    return dict(n=len(regions), valid=len(values), hits=inside,
                outside_box=sum(v[3] < 0 for v in values), on_box=sum(v[3] == 0 for v in values),
                on_active_edge=sum(v[2] == 0 for v in values),
                mean_centroid=rounded(mean(v[0] for v in values) if values else None),
                median_centroid=rounded(median(v[0] for v in values) if values else None),
                mean_nearest=rounded(mean(v[1] for v in values) if values else None),
                max_nearest=rounded(max(v[1] for v in values) if values else None),
                mean_boundary=rounded(mean(v[2] for v in values) if values else None),
                fit7=sum(g.fits(p) for g, p in zip(regions, points)))


def permutation(matrix):
    """Exact expectation and variance of sum_i M[i, permutation(i)]."""
    n = len(matrix)
    if n == 0 or any(len(row) != n for row in matrix):
        raise ValueError("Expected a square matrix")
    avg = sum(map(sum, matrix)) / n**2
    rows = [sum(row)/n for row in matrix]
    cols = [sum(col)/n for col in zip(*matrix)]
    var = (sum((v-rows[i]-cols[j]+avg)**2 for i, row in enumerate(matrix)
               for j, v in enumerate(row))/(n-1) if n > 1 else 0.)
    unmatched = (sum(v for i, row in enumerate(matrix) for j, v in enumerate(row)
                     if i != j)/(n-1) if n > 1 else None)
    return n*avg, var, unmatched


def grouped(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return groups


def baseline(label, rows, metric, collapse=False):
    # Each duplicate mask gets one vote. Average over the predictions attached
    # to that mask, including disagreements. Permute groups as whole units.
    n, obs, expected, variance, fixed, uniform = 0, 0., 0., 0., 0., 0.
    other, other_n = 0., 0
    for group in grouped(rows, lambda r: r.source).values():
        blocks = list(grouped(group, lambda r: r.bits if collapse else r.key).values())
        regions = [Region(b[0].bits) for b in blocks]
        predictions = [[PRIMARY.predict(r) for r in block] for block in blocks]
        matrix = []
        for reg in regions:
            target = reg.active if metric == "member" else reg.possible_centers()
            fixed += CENTER in target
            uniform += len(target)/N
            matrix.append([sum(p in target for p in ps)/len(ps) for ps in predictions])
        avg, var, off = permutation(matrix)
        n += len(blocks)
        obs += sum(row[i] for i, row in enumerate(matrix))
        expected += avg
        variance += var
        if off is not None:
            other += off
            other_n += len(blocks)
    return dict(group=label, metric=metric, unit="mask_within_source" if collapse else "exposure",
                n=n, observed=rounded(obs), uniform=rounded(uniform), fixed_center=rounded(fixed),
                shuffled=rounded(expected), shuffled_sd=rounded(sqrt(variance)),
                different_n=other_n, different=rounded(other) if other_n else None)


def directly(rows):
    records = []
    for (mode, area), group in sorted(grouped(rows, lambda r: (r.mode, r.af[5])).items()):
        coords = [unpack_from("<HH", r.af, 66) for r in group]
        result = dict(mode=mode, area=area, n=len(group), positions=len(set(coords)),
                      zero_8=sum(r.word(8) == 0 for r in group),
                      zero_76=sum(r.word(76) == 0 for r in group),
                      zero_mask=sum(r.bits == 0 for r in group))
        for cols in (21, 23):
            for offset in (8, 76):
                matches = None
                if (mode, area) == ("AF-S", 193):
                    matches = 0
                    for r, (x, y) in zip(group, coords):
                        i, rx = divmod(x-3023, 261)
                        j, ry = divmod(y-2016, 284)
                        if rx or ry:
                            raise ValueError("Outside known AF-S lattice")
                        matches += r.word(offset) == (j+6)*cols+cols//2+i
                result[f"match_{cols}_{offset}"] = matches
        records.append(result)
    return records


def crosses(rows):
    """Report ties, not an optimistically selected winner on a new source."""
    sources = sorted({r.source for r in rows})
    if len(sources) < 2:
        return []
    result = []
    for source in sources:
        test = [r for r in rows if r.source == source]
        train = [r for r in rows if r.source != source]
        for offset in (8, 76):
            def hits(rule, sample):
                return sum(rule.predict(row) in Region(row.bits).active for row in sample)
            train_scores = {r: hits(r, train) for r in RULES if r.offset == offset}
            best = max(train_scores.values())
            ties = [r for r, value in train_scores.items() if value == best]
            results = [hits(rule, test) for rule in ties]
            result.append(dict(source=source, offset=offset, train_n=len(train), train_hits=best,
                               tied=len(ties), test_n=len(test), test_min=min(results),
                               test_max=max(results), rules="|".join(r.label() for r in ties)))
    return result


def assess(rows):
    records = [r for r in rows if r.bitmap]
    direct = [r for r in rows if not r.bitmap]
    regions = [Region(r.bits) for r in records]
    predictions = [PRIMARY.predict(r) for r in records]
    if not records or None in predictions:
        raise ValueError("This corpus requires valid primary candidates")
    sources = grouped(records, lambda r: r.source)
    by_mask = grouped(records, lambda r: r.bits)
    by_word = grouped(records, lambda r: r.word(8))
    by_size = grouped(records, lambda r: ("bits_1_19" if r.bits.bit_count() < 20 else
                                         "bits_20_39" if r.bits.bit_count() < 40 else "bits_40_up"))
    by_orient = grouped(records, lambda r: "orientation_"+str(r.orientation))
    subsets = {"all": records, **dict(sorted(sources.items())), **dict(sorted(by_size.items())),
               **dict(sorted(by_orient.items()))}
    groups = []
    for group, items in subsets.items():
        g = [Region(r.bits) for r in items]
        p = [PRIMARY.predict(r) for r in items]
        groups.append(dict(group=group, masks=len(set(r.bits for r in items)),
                           words=len(set(r.word(8) for r in items)),
                           min_bits=min(len(reg.active) for reg in g),
                           max_bits=max(len(reg.active) for reg in g),
                           unique_fit7=sum(len(reg.possible_centers()) == 1 for reg in g),
                           **describe(g, p)))
    transforms, variants = [], {}
    for rule in RULES:
        points = tuple(rule.predict(r) for r in records)
        variants.setdefault(points, len(variants)+1)
        transforms.append(dict(rule=rule.label(), predictions_id=variants[points],
                               **describe(regions, points)))
    exceptions = []
    for r, reg, p in zip(records, regions, predictions):
        if p in reg.active and reg.fits(p):
            continue
        coords = {rule.predict(r) for rule in RULES} - {None}
        d = reg.distances(p)
        exceptions.append(dict(id=r.key, point=name(p), word=r.word(8), bits=len(reg.active),
                               member=p in reg.active, fit7=reg.fits(p), centroid_distance=rounded(d[0]),
                               nearest=rounded(d[1]), boundary=rounded(d[2]), box_margin=d[3],
                               possible_points=sorted(name(c) for c in coords),
                               possible_hits=sorted(name(c) for c in coords & reg.active)))
    conflicts = [dict(ids=[r.key for r in grp], words=sorted(set(r.word(8) for r in grp)))
                 for grp in by_mask.values() if len({r.word(8) for r in grp}) > 1]
    mask_weight = [sum(PRIMARY.predict(r) in Region(bits).active for r in group)/len(group)
                   for bits, group in by_mask.items()]
    mask_fit = [sum(Region(bits).fits(PRIMARY.predict(r)) for r in group)/len(group)
                for bits, group in by_mask.items()]
    summary = dict(exposures=len(rows), bitmap=len(records), direct=len(direct),
                   global_mask_weighted_hits=rounded(sum(mask_weight)),
                   global_mask_weighted_fit7=rounded(sum(mask_fit)),
                   unique_window_correct=sum(reg.possible_centers() == {p}
                                             for reg, p in zip(regions, predictions)),
                   all_equal=sum(r.word(8) == r.word(76) for r in rows),
                   bitmap_equal=sum(r.word(8) == r.word(76) for r in records),
                   bitmap_word8_range=[min(by_word), max(by_word)],
                   both_high_bytes_zero=sum(r.af[9] == r.af[77] == 0 for r in rows),
                   marker6_bitmap=dict(Counter(r.af[6] for r in records)),
                   marker6_direct=dict(Counter(r.af[6] for r in direct)),
                   unique_masks=len(by_mask), unique_words=len(by_word),
                   words_with_multiple_masks=sum(len({r.bits for r in grp}) > 1
                                                 for grp in by_word.values()),
                   all_fit_some_7x7=sum(bool(g.possible_centers()) for g in regions),
                   identical_mask_different_word=conflicts, exceptions=exceptions,
                   transforms=len(transforms), unique_predictions=len(variants),
                   plan_lf_sha256=sha256(PLAN.read_text("utf-8").encode()).hexdigest())
    baselines = [baseline(label, group, metric, collapse)
                 for label, group in {"all": records, **dict(sorted(sources.items()))}.items()
                 for metric in ("member", "fit7") for collapse in (False, True)]
    return summary, dict(transforms=transforms, groups=groups, baseline=baselines,
                         direct=directly(direct), transfer=crosses(records))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-dir", type=Path, help="fixed gallery header directory, optional")
    p.add_argument("--raw-dir", type=Path, help="also check all 11 CC0 NEFs on disk")
    p.add_argument("--other-dir", type=Path, help="optional existing CC0 shift prefixes")
    p.add_argument("--out", type=Path, required=True, help="new output directory")
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new output directory")
    rows = load_cc(args.raw_dir)
    if args.source_dir:
        rows.extend(load_media(args.source_dir))
    summary, tables = assess(rows)
    if args.other_dir:
        from .word_other import compare
        summary["other_models"] = compare(args.other_dir, IDS)
    summary["full_cc0_verified"] = len(IDS) if args.raw_dir else 0
    summary["gallery_prefixes_verified"] = len(gallery.load_index()) if args.source_dir else 0
    args.out.mkdir(parents=True)
    for key, data in tables.items():
        if not data:
            continue
        with (args.out/(key+".csv")).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    text = json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True)+"\n"
    (args.out/"summary.json").write_text(text, "utf-8", newline="\n")
    print(text, end="")


if __name__ == "__main__":
    main()
