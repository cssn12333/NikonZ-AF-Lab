"""Compare two completed AF Lab v0.1.0 ratings without opening any image viewer."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import webbrowser
from collections import Counter
from datetime import datetime
from fractions import Fraction
from html import escape
from pathlib import Path
from statistics import median

from . import bounds

score = bounds.original
BASE = bounds.BASE
EXAMPLE = BASE/"night-lab"/"examples"/"raters"
DEMO = BASE/"af-lab"/"examples"
OUTPUT = BASE/"private"/"outputs"/"raters"
LABELS = ("严格清晰", "轻微发软", "明显模糊", "无法判断")
KEYS = ("sharp", "soft", "blur", "unknown")
STANDARDS = ("strict", "usable")
RATINGS = ("one", "two", "one_common", "two_common")
MARKER = '<script type="application/json" id="payload">'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":"), sort_keys=True).encode("utf8")


def verify_page(raw, manifest):
    """Check the unsigned AF Lab payload ID, without executing the HTML."""
    text = raw.decode("utf-8-sig")
    if text.count(MARKER) != 1:
        raise ValueError("需要原版 review.html 内唯一的评分数据块")
    data, end, _ = text.split(MARKER, 1)[1].partition("</script>")
    if not end:
        raise ValueError("盲评页的数据块不完整")
    payload = json.loads(data, object_pairs_hook=score._unique)
    if not isinstance(payload, dict):
        raise ValueError("盲评页数据必须为对象")
    session = payload.pop("session", None)
    if session != manifest.get("session") or hashlib.sha256(canonical(payload)).hexdigest()[:24] != session:
        raise ValueError("盲评页会话指纹与原始数据或清单不符")
    for key in ("refs", "records"):
        rows = payload.get(key)
        if not isinstance(rows, list) or not rows:
            raise ValueError("盲评页缺少参考或待评裁片")
        for r in rows:
            if not isinstance(r, dict) or not isinstance(r.get("img"), str) or not r.pop("img"):
                raise ValueError("盲评页缺少裁片")
    if canonical(dict(payload, session=session)) != canonical(manifest):
        raise ValueError("盲评页与清单里的分组、顺序或字段不符")


def binary_disagreement(a, b, threshold):
    if 3 in (a, b):
        return None
    return int((a <= threshold) != (b <= threshold))


def frame_table(first, second):
    # The original scorer validates the ID sets and run order independently.
    other = {f["id"]: f for f in second}
    result = []
    for row in first:
        pair = other[row["id"]]
        if (row["run"], row["frame"]) != (pair["run"], pair["frame"]):
            raise ValueError("同一盲评编号对应不同趟次或帧号")
        a, b = row["mark"], pair["mark"]
        result.append(dict(run=row["run"], frame=row["frame"], id=row["id"],
                           pairVerified=row['pairVerified'], breakBefore=row['breakBefore'],
                           one=a, two=b, exact=int(a == b), both=int(3 not in (a, b)),
                           strict_diff=binary_disagreement(a, b, 0),
                           usable_diff=binary_disagreement(a, b, 1)))
    return result


def describe(rows):
    cells = Counter((r["one"], r["two"]) for r in rows)
    counts = {"n": len(rows)}
    for index, key in enumerate(("one", "two")):
        labels = Counter(r[key] for r in rows)
        for j, label in enumerate(KEYS):
            counts[key+"_"+label] = labels[j]
    both = sum(r["both"] for r in rows)
    identical = sum(r["exact"] for r in rows)
    counts.update(both=both, only_one=len(rows)-counts["one_unknown"]-both,
                  only_two=len(rows)-counts["two_unknown"]-both,
                  neither=cells[3, 3], same_all=identical,
                  same_known=identical-cells[3, 3],
                  sharp_soft=cells[0, 1]+cells[1, 0],
                  sharp_blur=cells[0, 2]+cells[2, 0],
                  soft_blur=cells[1, 2]+cells[2, 1])
    counts["strict_diff"] = counts["sharp_soft"] + counts["sharp_blur"]
    counts["usable_diff"] = counts["sharp_blur"] + counts["soft_blur"]
    if (both != counts["same_known"]+counts["strict_diff"]+counts["soft_blur"]
            or sum(counts[a] for a in ("both", "only_one", "only_two", "neither")) != len(rows)):
        raise ArithmeticError("一致性计数不守恒")
    return counts


def run_counts(rows, threshold):
    """Four fixed denominators and two sensitivity sets for one run."""
    agreed = sum(max(r["one"], r["two"]) <= threshold for r in rows)
    unknown = sum(not r["both"] for r in rows)
    disputed = sum(r[STANDARDS[threshold]+"_diff"] == 1 for r in rows)
    rates = {}
    for name in RATINGS:
        key = name.split("_")[0]
        selected = [r[key] for r in rows if r[key] != 3 and ("_" not in name or r["both"])]
        rates[name] = Fraction(sum(x <= threshold for x in selected), len(selected)) if selected else None
    common = (agreed, disputed, len(rows)-unknown)
    full = (agreed, disputed+unknown, len(rows))
    return rates, common, full


def pair_result(a, b, threshold):
    left = run_counts(a, threshold)
    right = run_counts(b, threshold)
    result = {}
    for name in RATINGS:
        x, y = left[0][name], right[0][name]
        result[name+"_pp"] = None if x is None or y is None else 100*(x-y)
    for j, label in enumerate(("common", "full"), 1):
        x, y = left[j], right[j]
        if x[2] and y[2]:
            lo, hi, _, _ = bounds.compare(x, y)
        else:
            lo = hi = None
        result[label+"_lo_pp"] = lo
        result[label+"_hi_pp"] = hi
    return result


def numeric(x):
    return float(x) if x is not None else None


def summarize(effects):
    total = len(effects)
    def nonempty(key):
        return [e[key] for e in effects if e[key] is not None]

    result = dict(total_pairs=total)
    for name in RATINGS:
        valid = nonempty(name+"_pp")
        result[name] = dict(valid=len(valid), median_pp=float(median(valid)) if valid else None,
                            a_higher=sum(x > 0 for x in valid), tied=valid.count(0),
                            b_higher=sum(x < 0 for x in valid))
    for key in ("common", "full"):
        lows, highs = nonempty(key+"_lo_pp"), nonempty(key+"_hi_pp")
        lo, hi = (median(lows), median(highs)) if lows else (None, None)
        result[key] = dict(valid=len(lows), lo_pp=numeric(lo), hi_pp=numeric(hi),
                           direction=bounds.band(lo, hi) if lows else "无可比对")
    return result


def calculate(manifest, one, two, *, first_csv=None, second_csv=None):
    originals = [score.score(manifest, labels) for labels in (one, two)]
    if any(("demo" in d and d["demo"] is not manifest["demo"]) for d in (one, two)):
        raise ValueError("演示与实拍标记不一致")
    for raw, record in zip((first_csv, second_csv), originals, strict=True):
        if raw is not None:
            score.check_csv(raw, record[0], record[3])
    source = originals[0][3]
    frames = frame_table(source, originals[1][3])
    grouped = {r["run"]: [] for r in originals[0][1]}
    for r in frames:
        grouped[r["run"]].append(r)
    runs = [dict(run=name, **describe(rows)) for name, rows in grouped.items()]
    cells = Counter((r["one"], r["two"]) for r in frames)
    matrix = [dict(one=a, two=b, count=cells[a, b]) for a in range(4) for b in range(4)]
    paired = []
    effects = {}
    for threshold, criterion in enumerate(STANDARDS):
        rows = []
        for i, pair in enumerate(originals[0][2]):
            a, b = pair["run_a"], pair["run_b"]
            values = pair_result(grouped[a], grouped[b], threshold)
            rows.append(values)
            if threshold == 0:
                for name, record in zip(("one", "two"), originals, strict=True):
                    if numeric(values[name+"_pp"]) != record[2][i]["delta_judgeable_pp"]:
                        raise ArithmeticError("与原版严格清晰差值不符")
            paired.append(dict(criterion=criterion, A=a, B=b,
                               **{key: numeric(x) for key, x in values.items()}))
        effects[criterion] = summarize(rows)
    for name, record in zip(("one", "two"), originals, strict=True):
        native = record[0]["pairs"]
        stats = effects["strict"][name]
        if (stats["median_pp"], stats["valid"]) != (native["median_delta_judgeable_pp"], native["valid"]):
            raise ArithmeticError("与原版配对结果不符")
    report = dict(schema=1, demo=manifest["demo"], identical_marks=one["marks"] == two["marks"],
                  input_warning_count=len(originals[0][0]["warnings"]),
                  unverified=sum(f["pairVerified"] is False for f in source),
                  missing_pair_flag=sum(f["pairVerified"] is None for f in source),
                  missing_break_flag=sum(f["breakBefore"] is None for f in source),
                  counts=describe(frames), criteria=effects)
    return report, {"matrix": matrix, "runs": runs, "pairs": paired, "frames": frames}

def ratio(n, d):
    return f"{n} / {d}　{100*n/d:.1f}%" if d else "无可判帧"


def table(captions, rows, matrix=False):
    parts = ['<div class="wrap" tabindex="0"><table><thead><tr>']
    parts.extend('<th scope="col">'+escape(c)+'</th>' for c in captions)
    parts.append('</tr></thead><tbody>')
    for i, row in enumerate(rows):
        parts.append('<tr><th scope="row">'+escape(str(row[0]))+'</th>')
        for j, cell in enumerate(row[1:]):
            attr = ''
            if matrix:
                if i == j:
                    attr = ' class="agree"'
                elif {i, j} == {0, 1}:
                    attr = ' class="edge"'
            parts.append(f'<td{attr}>'+escape(str(cell))+'</td>')
        parts.append('</tr>')
    parts.append('</tbody></table></div>')
    return "".join(parts)


def render(report, tables):
    c = report["counts"]
    out = ["""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>同一张，判得一样吗？ · AF Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f6f0;color:#17383e;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif}
main,footer,header div{width:min(1020px,92%);margin:auto}header{background:#12333a;color:white;padding:24px 0}
header b{color:#b4eac8;font-size:14px;letter-spacing:.08em}h1{font-size:clamp(26px,5vw,38px);margin:4px 0}
h2{font-size:22px;margin:26px 0 8px}p{margin:10px 0}a{color:#07574d}small{display:block;margin:10px 0;color:#486263;font-size:14px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:12px;margin:20px 0}
.cards div,.wrap{background:white;border-radius:10px;border:1px solid #cfdbd5}.cards div{padding:12px 16px}
strong{font-size:clamp(17px,2.6vw,22px);display:block;color:#08674f;font-variant-numeric:tabular-nums}
.wrap{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap;font-variant-numeric:tabular-nums}
th,td{padding:9px 14px;text-align:right;border-bottom:1px solid #dfebe5}th{background:#e8efeb;font-size:15px}
th:first-child{text-align:left}.agree{background:#dff3e8;color:#0a5140}.edge,.warn{background:#fff0d7;color:#773e19}
.warn,.notice{padding:12px 16px;border-left:4px solid #b6722e}.notice{background:#e0f0eb;border-color:#18725b}
footer{border-top:1px solid #bfd0c8;padding:20px 0 32px;margin-top:22px}a{display:inline-block;margin-right:20px}
@media print{.wrap{overflow:visible}th,td{padding:4px;font-size:11px}tr,h2{break-inside:avoid}}
</style></head><body><header><div><b>AF LAB　/　两人盲评复核</b><h1>同一张，判得一样吗？</h1>"""]
    if report["demo"]:
        out.append('<b>合成练习 · 两套评分均为虚构 · 不代表器材表现</b>')
    out.append(f'<p>共 {c["n"]} 张。甲、乙是评分人，A、B 是拍摄条件。</p></div></header><main>')
    if report["identical_marks"]:
        out.append('<p class="warn">两套记录逐张相同。请确认拿到了两份分别保存的提交，程序无法区分完全一致与复制。</p>')
    if not report.get("payload_verified"):
        out.append('<p class="warn">未找到原盲评页。已核对两人评分的会话和编号，无法重算会话指纹或核实清单是否改动。</p>')
    if report["input_warning_count"] or report["unverified"]:
        out.append(f'<p class="warn">原计分器有 {report["input_warning_count"]} 条提示，明确未核实文件配对 {report["unverified"]} 张，缺配对标志 {report["missing_pair_flag"]} 张，缺断点标志 {report["missing_break_flag"]} 张。请先查看原盲评报告，下面保留这些照片。</p>')
    out.append('<div class="cards">')
    for caption, n, d in [("四档同判，含双方无法判断", c["same_all"], c["n"]),
                          ("双方可判覆盖", c["both"], c["n"]),
                          ("双方可判中三档同判", c["same_known"], c["both"]),
                          ("双方可判中严格清晰分歧", c["strict_diff"], c["both"])]:
        out.append(f'<div>{caption}<strong>{ratio(n,d)}</strong></div>')
    out.append(f'</div><p>仅甲能判 {c["only_one"]} 张，仅乙能判 {c["only_two"]} 张，两人都无法判断 {c["neither"]} 张。严格清晰分歧中，清晰与轻微发软的分界占 {c["sharp_soft"]} 张，清晰与明显模糊占 {c["sharp_blur"]} 张。</p>')
    cells = {(r["one"], r["two"]): r["count"] for r in tables["matrix"]}
    out.append(table(("甲 ↓　乙 →", *LABELS),
                     [[label]+[cells[i, j] for j in range(4)] for i, label in enumerate(LABELS)], True))
    out.append(f'<small>行是甲，列是乙。对角为同判。两格浅橙标出严格清晰与轻微发软的互判。若把轻微发软也算可用，分歧变为 {ratio(c["usable_diff"], c["both"])}。</small>')
    out.append('<h2>结论会随评分人改变吗？</h2><p>每趟先算达标率，每对用 A 持续按住 AF-ON 减 B 预对焦后松开，汇总各对差值的中位数，单位为百分点。有效对等权。任一趟在所用分母下为空，该对跳过。</p>')
    for key, title in (("strict", "严格清晰"), ("usable", "把轻微发软也算可用")):
        effect = report["criteria"][key]
        rows = []
        for label, name in zip(("甲 · 甲可判", "乙 · 乙可判", "甲 · 双方可判", "乙 · 双方可判"), RATINGS, strict=True):
            q = effect[name]
            rows.append((label, f'{q["valid"]} / {effect["total_pairs"]}', bounds.fmt(q["median_pp"]),
                         q["a_higher"], q["tied"], q["b_higher"]))
        out.append(f'<h3>{title}</h3>')
        out.append(table(("评分人 · 分母", "有效对", "中位差", "A 高", "持平", "B 高"), rows))
        x, y = (effect[k]["median_pp"] for k in ("one_common", "two_common"))
        if x is not None and y is not None and x*y < 0:
            out.append('<p class="warn">只看双方都能判的同一批照片，甲、乙给出的 A 与 B 优劣方向相反。</p>')
        lines = []
        for name, label in (("common", "仅双方可判，允许二分类冲突任选一方"), ("full", "全部已拍，再补至少一人无法判断的帧")):
            q = effect[name]
            detail = "无可比对"
            if q["valid"]:
                detail = f'{bounds.fmt(q["lo_pp"])} 至 {bounds.fmt(q["hi_pp"])}，{q["direction"]}'
            lines.append(f'{label}（{q["valid"]} 对）<b>{detail}</b>')
        out.append('<p class="notice">'+'<br>'.join(lines)+'</p>')
    out.append('<p>先看双方可判的同一批照片。二分类同判固定，冲突可逐张判达标或未达标。第二行还允许给至少一人无法判断的照片任意补判，可能纳入更多配对。两端是这些选择下能达到的极值，不代表置信度。目标出画时补判可能没有物理含义。两人同判也可能都错。</p>')
    out.append('<h2>在哪一趟分歧？</h2>')
    rows = [[r["run"], r["n"], r["one_unknown"], r["two_unknown"], r["both"], r["same_known"],
             r["strict_diff"], r["sharp_soft"]] for r in tables["runs"]]
    out.append(table(("趟次", "全帧", "甲未知", "乙未知", "双方可判", "三档同判", "严格分歧", "清晰↔轻微发软"), rows))
    out.append('<small>末三列只计双方可判。逐帧 CSV 用 0、1、2、3 依次表示严格清晰、轻微发软、明显模糊和无法判断。分歧列留空表示至少一人无法判断。</small>')
    differences = [[r["run"], r["frame"], r["id"], LABELS[r["one"]], LABELS[r["two"]],
                    "至少一人无法判断" if not r["both"] else "严格清晰分歧" if r["strict_diff"] else "发软与模糊"]
                   for r in tables["frames"] if not r["exact"]]
    if differences:
        out.append('<h2>两人判分不同的照片</h2><p>双方提交锁定后再对照原图。按趟内帧号或盲评编号查找，在原始记录之外写下原因。</p>')
        out.append(table(("趟次", "帧号", "盲评编号", "甲", "乙", "分歧"), differences))
    status = '原网页数据指纹及清单已核对' if report.get('payload_verified') else '未复核原网页'
    files = report.get("sha256", {})
    checked = "、".join(name for key, name in (("one_csv", "甲"), ("two_csv", "乙")) if key in files)
    csv_status = f"已核对原逐帧 CSV（{checked}）" if checked else "未提供原逐帧 CSV"
    out.append(f'<small>{status}。{csv_status}。会话标识与散列无法证明身份或独立作答。请将含逐帧评分的报告留在本机。</small></main>')
    out.append('<footer><a href="report.json">摘要 JSON</a><a href="matrix.csv">交叉表 CSV</a><a href="runs.csv">逐趟 CSV</a><a href="pairs.csv">逐对 CSV</a><a href="frames.csv">逐帧 CSV</a></footer></body></html>')
    return "".join(out)


def export(manifest, first, second, out, *, page=None, first_csv=None, second_csv=None):
    if first.samefile(second):
        raise ValueError("两份评分必须分别保存，不能选择同一文件两次")
    m, mh = score._read(manifest)
    a, ah = score._read(first)
    b, bh = score._read(second)
    hashes = dict(manifest=mh, one=ah, two=bh)

    def checked_bytes(path, name):
        if path is None:
            return None
        raw = path.read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return raw

    report, tables = calculate(m, a, b, first_csv=checked_bytes(first_csv, "one_csv"),
                               second_csv=checked_bytes(second_csv, "two_csv"))
    adjacent = manifest.with_name("review.html")
    if page is None and adjacent.exists():
        page = adjacent
    if page is not None:
        verify_page(checked_bytes(page, "review"), m)
    report.update(payload_verified=page is not None, sha256=hashes)
    html = render(report, tables)
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        with (out/(name+".csv")).open("x", encoding="utf8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["demo", *rows[0]], lineterminator="\n")
            w.writeheader()
            w.writerows({"demo": report["demo"], **r} for r in rows)
    (out/"report.json").write_text(json.dumps(report, ensure_ascii=False,
                                    allow_nan=False, indent=2)+"\n", encoding="utf8", newline="\n")
    path = out/"index.html"
    path.write_text(html, encoding="utf8", newline="\n")
    return path


def demo(out):
    return export(DEMO/"blind"/"manifest.json", EXAMPLE/"labels-1.json", EXAMPLE/"labels-2.json",
                  out, page=DEMO/"blind.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="复算附带的两套合成评分")
    for key in ("manifest", "first", "second", "page", "first-csv", "second-csv", "out"):
        parser.add_argument("--"+key, type=Path)
    a = parser.parse_args()
    chosen = (a.manifest, a.first, a.second)
    given = any((*chosen, a.page, a.first_csv, a.second_csv))
    if a.demo and given:
        parser.error("演示请单独使用 --demo")
    if given and not all(chosen):
        parser.error("请同时指定 --manifest、--first、--second")
    out = a.out or OUTPUT/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    if a.demo:
        print(demo(out).resolve())
        return
    if given:
        print(export(*chosen, out, page=a.page, first_csv=a.first_csv, second_csv=a.second_csv).resolve())
        return
    import tkinter as tk
    from tkinter import filedialog, messagebox
    root = tk.Tk()
    root.withdraw()
    try:
        paths = []
        for prompt in ("选择原盲评页旁的 manifest.json", "选择甲揭示分组后保存的评分 JSON",
                       "选择乙揭示分组后另存的评分 JSON"):
            name = filedialog.askopenfilename(title=prompt, filetypes=[("JSON", "*.json")])
            if not name:
                return
            paths.append(Path(name))
        page = export(*paths, out).resolve()
        print(page)
        if not webbrowser.open(page.as_uri()):
            messagebox.showinfo("复核完成", str(page))
    except Exception as exc:
        messagebox.showerror("无法复核", str(exc))
    finally:
        root.destroy()


if __name__ == "__main__":
    main()

