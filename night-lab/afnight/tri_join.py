"""揭盲后核对主卡评分与三卡方向。只读三份 JSON，按组名和读图文件名精确匹配。"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
from html import escape
import json
import math
from pathlib import Path
import re
import sys
import webbrowser

from . import tri_field, tri_session

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "af-lab"))
from aflab import score

HUMAN = ("严格清晰", "轻微发软", "明显模糊", "无法判断")
LABELS = {"near": "近", "center": "中间", "far": "远", "unknown": "未知"}
REFERENCES = ("NEAR", "MF", "FAR")
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/tri-demo/readings.json"


def _key(group, name):
    if not isinstance(group, str) or not (group in REFERENCES or re.fullmatch(r"[AB][0-9]+", group)):
        raise ValueError("存在无法识别的组名。")
    if not isinstance(name, str) or not re.fullmatch(r'[^/\\:*?"<>|\x00-\x1f]+\.(?:nef|jpg|jpeg|png)', name, re.I):
        raise ValueError(f"{group} 缺少有效的读图文件名。请使用原始 JSON。")
    return group, name


def _index(rows, group_field):
    lookup = {}
    order = Counter()
    stems = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("发现无效记录。")
        group, name = _key(row.get(group_field), row.get("file"))
        stem = group, Path(name).stem.casefold()
        if stem in stems:
            raise ValueError(f"{group}/{name} 重复或同一组内有同名文件冲突。")
        stems.add(stem)
        order[group] += 1
        lookup[group, name] = (order[group], row)
    return lookup


def _same(expected, found, label):
    if expected == found:
        return
    notes = []
    for kind, diff in (("三卡缺少", expected - found), ("三卡多出", found - expected)):
        if diff:
            example = "、".join("/".join(k) for k in sorted(diff)[:3])
            notes.append(f"{kind} {len(diff)} 张（{example}）")
    raise ValueError(f"{label} 文件集合不一致。" + "。".join(notes) + "。整批停止，请核对输入。")


def _readings(doc, size):
    """从存档观测复查参考条件。只允许停用或保留原 display，绝不提升未知帧。"""
    if "calibration" not in doc or not (doc["calibration"] is None or isinstance(doc["calibration"], dict)):
        raise ValueError("三卡记录缺少有效标定状态，请重新生成。")
    legacy = "field_guard" not in doc
    stated = doc.get("field_guard", {})
    if not legacy and (not isinstance(stated, dict) or type(stated.get("suppressed")) is not bool):
        raise ValueError("实拍保护标记损坏，请重新生成。")
    if not legacy and (type(stated.get("calibrated")) is not bool
                       or any(not isinstance(stated.get(k), list) for k in ("problems", "issues", "insufficient"))
                       or (not stated["suppressed"] and (not stated["calibrated"] or any(
                           stated[k] for k in ("problems", "issues", "insufficient"))))):
        raise ValueError("实拍保护信息缺失或相互矛盾。请重新生成三卡报告。")
    if size is not None and (not isinstance(size, (list, tuple)) or len(size) != 2 or
                             not all(type(v) is int and v > 0 for v in size)):
        raise ValueError("盲评图像尺寸有误。")
    rows = []
    for r in doc["rows"]:
        if (not isinstance(r.get("display"), str) or r["display"] not in LABELS
                or not isinstance(r.get("flags"), list) or not all(isinstance(x, str) for x in r["flags"])
                or "cards" not in r):
            raise ValueError("缺少有效的 display、flags 或 cards。请提供三卡入口生成的 readings.json。")
        cards = r["cards"]
        if cards is not None:
            if not isinstance(cards, list) or len(cards) != 3:
                raise ValueError("三卡观测数量不符。")
            for card in cards:
                if not isinstance(card, dict) or not all(
                    type(card.get(k)) in (int, float) and math.isfinite(card[k]) and card[k] > 0
                    for k in ("x", "y", "contrast", "score", "side")
                ):
                    raise ValueError("三卡观测缺失或数值无效。")
                if size and (card["x"] >= size[0] or card["y"] >= size[1]):
                    raise ValueError("三卡中心超出盲评图像范围。请核查两份报告是否同源。")
                flags = card.get("flags")
                if not isinstance(flags, list) or any(f not in r["flags"] for f in flags):
                    raise ValueError("卡片质量标记与逐张记录不符。")
        rows.append({k: r[k] for k in ("group", "file", "cards", "flags")})
    review = tri_field.protect(tri_session.classify_all(rows, doc["synthetic"]))
    checked = review["field_guard"]
    notes = []
    if legacy:
        notes.append("原三卡记录没有 field_guard。已按当前实拍入口另查参考，保留原记录中的未知。")
    if stated.get("suppressed"):
        notes.append("原实拍入口已停用整批方向。")
    if not doc["calibration"]:
        notes.append("原记录没有可用标定。")
    refused = any(r["display"] == "unknown" for r in doc["rows"] if r["group"] in REFERENCES)
    if refused and not stated.get("suppressed"):
        notes.append("原记录有未判读的参考。")
    notes.extend(checked["problems"])
    blocked = bool(refused or stated.get("suppressed") or checked["suppressed"] or not doc["calibration"])
    if not blocked:
        for old, new in zip(doc["rows"], review["rows"], strict=True):
            if old["display"] != "unknown" and old["display"] != new["display"]:
                raise ValueError("三卡展示值与存档观测不符。请重新生成，不能用底层方向替换未知。")
    return dict(legacy=legacy, suppressed=blocked, notes=notes)


def matrix(frames):
    table = [[0] * len(LABELS) for _ in HUMAN]
    for row in frames:
        table[row["mark"]][list(LABELS).index(row["display"])] += 1
    return table


def join(manifest, labels, readings):
    summary, _, _, frames = score.score(manifest, labels)
    if (not isinstance(readings, dict) or type(readings.get("schema")) is not int
            or readings["schema"] != 1 or not isinstance(readings.get("rows"), list)):
        raise ValueError("请提供 schema=1 的三卡 readings.json。")
    if readings.get("synthetic") is not manifest["demo"]:
        raise ValueError("演示与实拍标记缺失或不一致。不能跨类型对齐。")
    for warnings in (summary["warnings"], readings.get("warnings", [])):
        if not isinstance(warnings, list) or any(not isinstance(s, str) for s in warnings):
            raise ValueError("原报告提示格式损坏。")
    refs = manifest.get("refs")
    if not isinstance(refs, list) or len(refs) < 3 or any(
            not isinstance(r, dict) or r.get("run") != "MF" for r in refs):
        raise ValueError("盲评清单需保留至少三张同批 MF 参考。")
    blind = _index(manifest["records"] + refs, "run")
    three = _index(readings["rows"], "group")
    for group in REFERENCES:
        if sum(g == group for g, _ in three) < 3:
            raise ValueError(group + " 至少需要三张参考。")
    _same({k for k in blind if k[0] == "MF"}, {k for k in three if k[0] == "MF"}, "MF 参考")
    _same({k for k in blind if k[0] != "MF"}, {k for k in three if k[0] not in REFERENCES}, "A/B")
    guard = _readings(readings, manifest.get("size"))
    files = {r["id"]: r["file"] for r in manifest["records"]}
    groups = defaultdict(list)
    joined = []
    for row in frames:
        key = row["run"], files[row["id"]]
        number, obs = three[key]
        item = {k: row[k] for k in ("run", "frame", "id", "mark", "pairVerified", "breakBefore")}
        item.update(file=key[1], tri_number=number,
                    display="unknown" if guard["suppressed"] else obs["display"])
        groups[key[0]].append(item)
        joined.append(item)
    runs = [dict(group=name, n=len(items), matrix=matrix(items),
                 order_changes=sum(r["frame"] != r["tri_number"] for r in items))
            for name, items in groups.items()]
    return dict(schema=1, session=summary["session"], synthetic=summary["demo"],
                match="group_and_image_basename_only", same_source_verified=False,
                references={g: sum(k[0] == g for k in three) for g in REFERENCES},
                guard=guard, warnings=dict(blind=summary["warnings"], three=readings.get("warnings", [])),
                matrix=matrix(joined), runs=runs, frames=joined)

def _table(headers, rows):
    heading = "".join(f"<th>{escape(str(v))}</th>" for v in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f'<div class="scroll" tabindex="0"><table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table></div>'


def _grid(counts):
    rows = [[label, *row, sum(row)] for label, row in zip(HUMAN, counts, strict=True)]
    totals = [sum(col) for col in zip(*counts)]
    rows.append(["总数", *totals, sum(totals)])
    return _table(["主卡盲评", *LABELS.values(), "总数"], rows)


def render(report):
    frames = report["frames"]
    n = len(frames)
    bad = sum(r["pairVerified"] is False for r in frames)
    no_pair = sum(r["pairVerified"] is None for r in frames)
    no_break = sum(r["breakBefore"] is None for r in frames)
    order = sum(r["order_changes"] for r in report["runs"])
    blind_unknown = sum(r["mark"] == 3 for r in frames)
    tri_unknown = sum(r["display"] == "unknown" for r in frames)
    guard = report["guard"]
    title = "合成练习 · 不代表实拍" if report["synthetic"] else "本机记录 · 含原文件名"
    out = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>主卡盲评和三卡方向 · AF Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f1;color:#173537;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif}
header{background:#113538;color:white}main,header div{max-width:1050px;width:92%;margin:auto;padding:22px 0}
header b{color:#ffda9e}h1{margin:4px 0;font-size:clamp(24px,4vw,34px)}h2{font-size:21px;margin:10px 0 2px}
p{margin:8px 0}small{display:block;color:#395c5b}.warn,section,details{background:white;margin:0 0 16px;padding:15px 20px;border:1px solid #ccdbd7;border-radius:10px;overflow-wrap:anywhere}
.warn{background:#fff3e0;color:#773e0c;border-left:5px solid #b3531e}.scroll{overflow:auto;margin:10px 0}
summary{cursor:pointer;color:#07574e;font-weight:650}table{border-collapse:collapse;width:100%;font-size:15px;white-space:nowrap}
td,th{text-align:right;border-bottom:1px solid #dae4df;padding:7px 10px}td:first-child,th:first-child{text-align:left}
th{background:#e4efeb}tbody tr:hover{background:#f6f5d8}section tbody tr:last-child{font-weight:bold}
a{color:#08604f}@media(max-width:600px){section,details,.warn{padding:10px}td,th{padding:5px 7px}}
</style><header><div><b>AF LAB　/　""" + title + """</b><h1>主卡盲评和三卡方向</h1>
按组别和读图文件名逐张对齐 · 已揭盲</div></header><main>"""]
    if guard["suppressed"]:
        out.append('<div class="warn" role="alert"><b>整批方向停用，以下方向全部记未知。</b> 保留原盲评。</div>')
    out.append('<div class="warn"><b>尚未验证同一原片。</b> 三份记录没有共同的照片散列。'
               '按拍摄记录核实同一机身、机位、批次与参考。换过原片、同名覆盖或无法确认时，请停止联读。</div>')
    if guard["notes"]:
        out.append('<div class="warn">' + "　".join(escape(s) for s in guard["notes"]) + "</div>")
    out.append(f'<section><h2>{n} 张对齐　·　{len(report["runs"])} 趟</h2>'
               f'<p>主卡无法判断 {blind_unknown} 张，三卡方向未知 {tri_unknown} 张。两者可以重叠。</p>'
               '<p>按行读主卡盲评，按列读三卡方向。中间仅表示未测出明确方向。所有照片保留在分母中。</p>'
               + _grid(report["matrix"]) +
               '<small>上表汇总照片张数。连拍帧共享机位与参考，不作为独立重复。请展开各趟查看，'
               '不能根据共同出现的次数判断原因、推算失焦量或比较器材。</small></section>')
    mf = report["references"]["MF"]
    out.append(f'<section><h2>文件与顺序核对</h2><p>已核对 {mf} 张 MF 的文件名。NEAR 和 FAR 只在三卡侧，'
               '无法跨报告核对。所有参考均未进入计数。</p>'
               f'<p>两边趟内序号不同 {order} 张。逐张表按盲评趟内帧号排列，同时列出三卡序号。'
               '两边即使顺序相同，也不能证明连续曝光。</p>'
               f'<p>盲评明确未核实同名配对 {bad} 张，配对标记缺失 {no_pair} 张，断点标记缺失 {no_break} 张。'
               '这里的配对仅指盲评输入文件，不能认证两套报告来自同一次拍摄。</p></section>')
    for src, label in [("blind", "盲评"), ("three", "三卡")]:
        messages = report["warnings"][src]
        if messages:
            out.append('<div class="warn"><b>' + label + '原报告提示</b><p>' +
                       "</p><p>".join(escape(s) for s in messages) + '</p></div>')
    out.append("<h2>逐趟核对</h2><p>展开趟次可看到每个文件。序号两列供检查顺序，配对时没有使用它们。</p>")
    pair = {True: "单文件或已核对", False: "未核实", None: "缺标记"}
    gap = {True: "有断点", False: "未标断点", None: "缺标记"}
    for run in report["runs"]:
        name = run["group"]
        out.append(f'<details><summary>{escape(name)}　{run["n"]} 张　·　序号不同 {run["order_changes"]} 张</summary>')
        out.append(_grid(run["matrix"]))
        rows = [[r["file"], r["frame"], r["tri_number"], r["id"], HUMAN[r["mark"]],
                 LABELS[r["display"]], pair[r["pairVerified"]], gap[r["breakBefore"]]]
                for r in frames if r["run"] == name]
        out.append(_table(["读图文件", "盲评帧号", "三卡序号", "盲评编号", "主卡", "方向", "配对", "帧前"],
                          rows) + "</details>")
    out.append('<p><a href="report.json">保存的逐张记录和输入 JSON 散列</a>　·　含文件名，请勿公开实拍报告。</p></main></html>')
    return "".join(out)

def demo():
    """直接使用合成三卡的数值，不读任何图像。盲评标签和序号是教学假设。"""
    readings, _ = score._read(EXAMPLE)
    records, refs, marks = [], [], {}
    patterns = {"A01": [2, 1, 0, 1, 2, 0, 3, 2, 0], "B01": [0, 1, 3, 0, 0, 0, 2, 1, 0]}
    for row in readings["rows"]:
        g = row["group"]
        if g == "MF":
            refs.append(dict(run=g, frame=len(refs)+1, file=row["file"]))
        if g not in patterns:
            continue
        j = sum(t["run"] == g for t in records)
        number = 2-j if g == "A01" and j < 2 else j+1
        key = f"F{len(records)+1:04d}"
        marks[key] = patterns[g][j]
        item = dict(run=g, frame=number, file=row["file"], id=key,
                    pairVerified=True, breakBefore=False)
        if g == "B01" and j == 1:
            del item["breakBefore"]
            del item["pairVerified"]
        records.append(item)
    common = dict(schema=1, session="tri-join-synthetic-v1")
    manifest = dict(**common, demo=True, records=records[::-1], refs=refs,
                    warnings=["教学示例。主卡分数、顺序和缺失标记由程序填写，没有人给照片打分。"])
    labels = dict(**common, marks=marks, finished=True)
    return manifest, labels, readings


def _encode(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf8")


def _save(report, dest, files=None):
    page = render(report)
    data = _encode(report)
    dest.mkdir(parents=True, exist_ok=False)
    for name, content in (files or {}).items():
        (dest / name).write_bytes(content)
    (dest / "report.json").write_bytes(data)
    target = dest / "index.html"
    target.write_text(page, encoding="utf8", newline="\n")
    return target.resolve()


def export_demo(dest):
    manifest, labels, readings = demo()
    report = join(manifest, labels, readings)
    files = {"manifest.json": _encode(manifest), "labels.json": _encode(labels)}
    report["sha256"] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    report["sha256"]["readings.json"] = hashlib.sha256(EXAMPLE.read_bytes()).hexdigest()
    return _save(report, dest, files)


def export(manifest, labels, readings, dest):
    if dest.exists():
        raise FileExistsError("输出目录已存在，请另选新目录。")
    if any(dest.resolve().is_relative_to((ROOT / name).resolve()) for name in ("night-lab", "af-lab")):
        raise ValueError("含本机文件名的结果请保存在公开项目目录外。")
    m, mh = score._read(manifest)
    l, lh = score._read(labels)
    score.score(m, l)  # 在选择或读取三卡文件之前，先确认已揭盲及会话一致。
    if callable(readings):
        readings = readings()
        if readings is None:
            return None
    t, th = score._read(readings)
    report = join(m, l, t)
    report["sha256"] = {"manifest.json": mh, "labels.json": lh, "readings.json": th}
    return _save(report, dest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--readings", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args(argv)
    inputs = (args.manifest, args.labels, args.readings)
    if any(inputs) and (args.demo or not all(inputs)):
        parser.error("请同时提供 --manifest、--labels、--readings，或单独使用 --demo。")
    gui = not args.demo and not any(inputs)
    dest = args.out or ROOT / "private/outputs/join" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    if gui:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        ui = tk.Tk()
        ui.withdraw()
    try:
        if gui:
            def choose(prompt):
                selected = filedialog.askopenfilename(title=prompt, filetypes=[("JSON", "*.json")])
                return Path(selected) if selected else None
            manifest = choose("第一步，选择本次盲评页旁的 manifest.json")
            if not manifest:
                return
            labels = choose("第二步，选择完成并揭示分组后保存的 labels-*.json")
            if not labels:
                return
            inputs = (manifest, labels, lambda: choose("第三步，选择同批三卡报告的 readings.json"))
        page = export_demo(dest) if args.demo else export(*inputs, dest)
        if page:
            print(page)
            if gui:
                webbrowser.open(page.as_uri())
    except Exception as exc:
        if not gui:
            raise
        messagebox.showerror("未生成对齐报告", str(exc))
    finally:
        if gui:
            ui.destroy()


if __name__ == "__main__":
    main()
