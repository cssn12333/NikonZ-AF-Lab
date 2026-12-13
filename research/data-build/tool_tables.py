"""Aggregate the optical model and metadata tests without copying source records."""

from collections import defaultdict
from statistics import mean

from verify import read, read_json, require, total

SYNTHETIC = "合成测试"
SAMPLE = "公开样本汇总"


def nfview(folder, emit):
    synthetic = read(folder / "synthetic.csv")
    require([sum(r["scenario"] == "M" and r["status"] == s for r in synthetic)
             for s in ("aligned", "offset", "missing")] == [4, 4, 4], "M output sizes")
    emit("tools/nfview-size", "NFView 合成图的框中心与尺寸对照", SYNTHETIC, synthetic, 42)
    real = read(folder / "real.csv")
    bitmap = [r for r in real if r["coords_available"] == "0"]
    direct = [r for r in real if r["coords_available"] == "1"]
    results = []
    for key in ("beta", "dev"):
        def boxes(r):
            return int(r[key + "_boxes"])

        results.append(dict(
            build=key, body="Z50_2", files=len(real), nonempty_files=sum(boxes(r) > 0 for r in real),
            bitmap_files=len(bitmap), direct_files=len(direct), bitmap_boxes=sum(map(boxes, bitmap)),
            direct_boxes=sum(map(boxes, direct)), all_boxes=sum(map(boxes, real)),
        ))
    emit("tools/nfview-jpeg", "NFView 两版读取 Z50II 大图的返回框计数", SAMPLE, results, 2)

    # The per-box median is available in the report, not recoverable from per-file medians.
    grouped = defaultdict(list)
    for r in read(folder / "nef-frames.csv"):
        grouped[r["body"], r["layout"]].append(r)
    text = (folder / "README.md").read_text(encoding="utf-8-sig").splitlines()
    results = []
    for (body, layout), group in sorted(grouped.items()):
        labels = {"native": "原生 " + ("FX" if body == "Z5_2" else "DX"),
                  "wide": "16∶9", "square": "1∶1", "DX": "DX"}
        label = body.replace("_2", "II") + " " + labels[layout]
        matches = [x.split("|") for x in text if x.startswith("|" + label + "|")]
        require(len(matches) == 1, f"missing or duplicate report row for {label}")
        _, _, files, count, median, peak, _ = matches[0]
        require(len(group) == int(files) and sum(int(r["fields"]) for r in group) == int(count), label)
        require(round(max(float(r["peak"]) for r in group), 2) == float(peak), label)
        results.append(dict(body=body, layout=layout, files=files, boxes=count,
                            median_center_error_px=median, max_center_error_px=peak))
    emit("tools/nfview-nef", "NFView 读取 NEF 内嵌预览与裁切参照的中心差", SAMPLE, results, 7)


def exiftool(folder, emit):
    tests = []
    fields = "version slot type_code remainder tested exact missing wrong warnings".split()
    for variant in ("stock", "trial"):
        for row in read(folder / "ExifTool-first" / (variant + ".csv")):
            require(total(row, "exact missing wrong warnings") == int(row["tested"]), variant)
            tests.append(dict(variant=variant, **{k: row[k] for k in fields}))
    emit("tools/exiftool-burst-enumeration", "ExifTool 13.68 连拍起始编号分组枚举", SYNTHETIC, tests, 64)

    versions = {r["version"]: r for r in read(folder / "Burst56-history/versions.csv")}
    results = []
    for row in read(folder / "Burst56-history/trial.csv"):
        version = row["version"]
        base = versions[version]
        checks = len(base["tap_failed"].split()) + int(row["original_tap_pass"])
        require(base["layout"] == "split" and checks == int(base["tap_checks"]), version)
        require(base["empty"] == base["empty2"] == row["trial_empty"] == row["trial_empty2"] == "-", version)
        results.append(dict(
            version=version, production=base["production"], tap_checks=base["tap_checks"],
            original_tap_pass=row["original_tap_pass"], trial_tap_pass=row["trial_tap_pass"],
            cases=11, original_case_pass=row["original_case_pass"], trial_case_pass=row["trial_case_pass"],
            unchanged=row["unchanged"], empty_controls=2, original_kept_empty=2, trial_kept_empty=2,
        ))
    emit("tools/exiftool-burst-history", "ExifTool 13.51 至 13.68 逐版连拍解析专项测试", SYNTHETIC, results, 18)


def bitmap(folder, emit):
    grouped = defaultdict(list)
    scores = defaultdict(list)
    for r in read(folder / "scores.csv"):
        grouped[r["model"], int(r["width"])].append(r)
        scores[r["id"]].append(int(r["edges"]))
    ref = read_json(folder / "summary.json")
    results = []
    for (body, width), group in sorted(grouped.items()):
        def count(field):
            return sum(int(r[field]) for r in group)

        avg = mean(int(r["edges"]) / int(r["points"]) for r in group)
        unique = tied = 0
        for r in group:
            values = scores[r["id"]]
            require(len(values) == 29, "candidate widths")
            if max(values) == int(r["edges"]):
                if values.count(max(values)) == 1:
                    unique += 1
                else:
                    tied += 1
        require(count("horizontal") + count("vertical") == count("edges"), "edge sum")
        require(len(group) == len({r["id"] for r in group}) == ref[body]["files"], body)
        require(count("points") == ref[body]["points"], body)
        if width == ref[body]["table_columns"]:
            require(unique == len(group), "best bitmap width")
        results.append(dict(
            body=body, columns=width, files=len(group), points=count("points"),
            horizontal=count("horizontal"), vertical=count("vertical"), edges=count("edges"),
            mean_edges_per_point=f"{avg:.6f}", single_group_files=sum(r["groups"] == "1" for r in group),
            unique_best_files=unique, tied_best_files=tied,
        ))
    emit("tools/bitmap-columns", "AFInfo2 位图候选列数与邻接得分", SAMPLE, results, 58)


def exiv2(folder, emit):
    for group, kind, name, label in (
        ("files", SAMPLE, "public", "公开文件"),
        ("synthetic", SYNTHETIC, "synthetic", "合成 JPEG"),
    ):
        rows = []
        for test, base in (("paired", "parent"), ("release", "0.28.9")):
            summary = read_json(folder / (test + ".json"))
            r = summary[group]
            n = r["Z5_2_bitmap"] + r["Z5_2_direct"] + r.get("Z50_2_bitmap", 0) + r["Z50_2_direct"]
            require(n * 80 == r["reconstructed_bytes"], "AFInfo2 size")
            out = dict(
                baseline=base, records_0402=n, z5ii_bitmap=r["Z5_2_bitmap"], z5ii_direct=r["Z5_2_direct"],
                z50ii_bitmap=r.get("Z50_2_bitmap", 0), z50ii_direct=r["Z50_2_direct"],
                legacy_controls=r["D750_legacy"], numeric_matches=r["compared_nonempty_numeric"],
                point_name_matches=r["point_names"], reconstructed_bytes=r["reconstructed_bytes"],
            )
            if group == "synthetic":
                out["artist_preserved_0402"] = summary.get("preserved_0402_after_artist", "")
            rows.append(out)
        emit("tools/exiv2-0402-" + name, f"Exiv2 0402 字段与字节重建对照（{label}）", kind, rows, 2)


def build(lab, emit):
    folder = lab / "补充研究"
    emit("optics/axial-defocus", "固定焦位下轴向位移、圆斑直径及条纹振幅响应", "光学模型",
         read(folder / "Eye-defocus/distances.csv"), 66)
    nfview(folder / "NFView-size", emit)
    exiftool(folder, emit)
    bitmap(folder / "Bitmap-columns", emit)
    exiv2(folder / "Exiv2-9547", emit)
