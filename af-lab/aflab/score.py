"""Recalculate AF Lab blind scores from a manifest and finished labels offline."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
import io
import json
from math import comb
from pathlib import Path
import re
from statistics import median

STATUS = ("unjudgeable", "unverified_pair", "missing_mode", "other_mode",
          "missing_or_invalid_result", "afc_0", "afc_1")


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"JSON 含重复键 {key!r}")
        result[key] = value
    return result


def _read(path):
    raw = path.read_bytes()
    return (json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique),
            hashlib.sha256(raw).hexdigest())


def _validate(manifest, labels):
    for doc in (manifest, labels):
        if not isinstance(doc, dict) or type(doc.get("schema")) is not int or doc["schema"] != 1:
            raise ValueError("需要 schema=1 的 manifest 和评分 JSON")
    session = manifest.get("session")
    if not isinstance(session, str) or not session or session != labels.get("session"):
        raise ValueError("会话标识缺失或不匹配")
    if type(manifest.get("demo")) is not bool:
        raise ValueError("manifest 的 demo 标记无效")
    if not isinstance(manifest.get("warnings", []), list):
        raise ValueError("manifest 的 warnings 应为列表")
    if labels.get("finished") is not True:
        raise ValueError("请在盲评页完成并揭示分组，再保存评分 JSON")
    marks = labels.get("marks")
    if not isinstance(marks, dict) or any(type(v) is not int or v not in range(4)
                                         for v in marks.values()):
        raise ValueError("评分须为 0 至 3 的整数")
    rows = manifest.get("records")
    if not isinstance(rows, list) or not rows:
        raise ValueError("缺少待评帧")
    ids, groups = set(), defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("帧记录格式错误")
        key, run, index = (row.get(k) for k in ("id", "run", "frame"))
        if not isinstance(key, str) or not re.fullmatch(r"F[0-9]+", key) or key in ids:
            raise ValueError("无效或重复的盲评编号")
        if not isinstance(run, str) or not re.fullmatch(r"[AB][0-9]+", run):
            raise ValueError("无效的趟次编号")
        if type(index) is not int or index < 1:
            raise ValueError("无效的帧号")
        if not isinstance(row.get("meta", {}), dict):
            raise ValueError("无效的元数据格式")
        for flag in ("breakBefore", "pairVerified"):
            if flag in row and type(row[flag]) is not bool:
                raise ValueError(f"{flag} 应为布尔值")
        ids.add(key)
        groups[run].append(row)
    if ids != marks.keys():
        raise ValueError("评分和 manifest 的盲评编号集合不一致")
    a, b = ({r[1:] for r in groups if r.startswith(c)} for c in "AB")
    if a != b or len(a) != len(set(map(int, a))):
        raise ValueError("A/B 趟次未一一配对，或同一编号重复")
    for run, group in groups.items():
        group.sort(key=lambda r: r["frame"])
        if any(r["frame"] != i for i, r in enumerate(group, 1)):
            raise ValueError(f"{run} 内部帧号重复或不连续")
    return groups, sorted(a, key=int)


def _status(row, mark):
    if not row["run"].startswith("A"):
        return "not_A"
    if mark == 3:
        return "unjudgeable"
    if row.get("pairVerified") is False:
        return "unverified_pair"
    meta = row.get("meta", {})
    if not meta.get("FocusMode"):
        return "missing_mode"
    if meta["FocusMode"] != "AF-C":
        return "other_mode"
    result = meta.get("FocusResult")
    if type(result) not in (int, float) or result not in (0, 1):
        return "missing_or_invalid_result"
    return "afc_1" if result else "afc_0"


def _rate(n, d):
    return n / d if d else None


def _coverage(frames):
    count = Counter(f["status"] for f in frames)
    covered = count["afc_1"] + count["afc_0"]
    n = len(frames)
    valid = n - count["unjudgeable"]
    soft = sum(f["status"] == "afc_1" and f["mark"] in (1, 2) for f in frames)
    return {"total": n, "judgeable": valid, "buckets": {k: count[k] for k in STATUS},
            "covered": covered, "coverage_all": _rate(covered, n),
            "coverage_judgeable": _rate(covered, valid),
            "mismatch_n": soft, "mismatch_d": count["afc_1"],
            "mismatch_rate": _rate(soft, count["afc_1"])}


def _run(rows, marks):
    frames = []
    longest = streak = 0
    for r in rows:
        mark = marks[r["id"]]
        if r.get("breakBefore", False):
            streak = 0
        streak = streak + 1 if mark in (1, 2) else 0
        longest = max(streak, longest)
        frames.append({"run": r["run"], "frame": r["frame"], "id": r["id"], "mark": mark,
                       "breakBefore": r.get("breakBefore"), "pairVerified": r.get("pairVerified"),
                       "streak": streak, "status": _status(r, mark)})
    c = Counter(f["mark"] for f in frames)
    n = len(frames)
    valid = n - c[3]
    stats = {"run": rows[0]["run"], "total": n, "judgeable": valid,
             "sharp": c[0], "soft": c[1], "blurred": c[2], "unjudgeable": c[3],
             "strict_judgeable": _rate(c[0], valid), "strict_all": c[0] / n,
             "longest_not_sharp": longest}
    return stats, frames


def _delta(a, b, denominator):
    if not a[denominator] or not b[denominator]:
        return None
    return 100 * (Fraction(a["sharp"], a[denominator]) - Fraction(b["sharp"], b[denominator]))


def _sign_test(lower, higher):
    n = lower + higher
    tail = sum(comb(n, k) for k in range(min(lower, higher) + 1))
    return {"n_non_ties": n, "p_two_sided": min(1, 2 * tail / (1 << n)) if n else None,
            "assumptions": "各有效非持平对独立，零假设下正负方向等可能。小样本检验离散，不能据此证明等效或因果关系。"}


def score(manifest, labels, *, sign_test=False):
    """Return the summary and independent run, pair and frame tables."""
    groups, suffixes = _validate(manifest, labels)
    runs, pairs, frames, diffs = [], [], [], []
    for suffix in suffixes:
        for letter in "AB":
            stats, rows = _run(groups[letter + suffix], labels["marks"])
            runs.append(stats)
            frames.extend(rows)
        a, b = runs[-2:]
        d = _delta(a, b, "judgeable")
        if d is not None:
            diffs.append(d)
        pairs.append({"run_a": a["run"], "run_b": b["run"],
                      "delta_judgeable_pp": float(d) if d is not None else None,
                      "delta_all_pp": float(_delta(a, b, "total")),
                      "direction": "excluded" if d is None else "tie" if d == 0
                      else "A_lower" if d < 0 else "A_higher"})
    directions = Counter(p["direction"] for p in pairs)
    summary = {
        "schema": 1, "session": manifest["session"], "demo": manifest["demo"],
        "warnings": list(manifest.get("warnings", [])),
        "frames_total": len(frames), "unjudgeable": sum(r["unjudgeable"] for r in runs),
        "pairs": {"total": len(pairs), "valid": len(diffs), "excluded": directions["excluded"],
                  "A_lower": directions["A_lower"], "tie": directions["tie"],
                  "A_higher": directions["A_higher"],
                  "median_delta_judgeable_pp": float(median(diffs)) if diffs else None},
        "A_status": _coverage([f for f in frames if f["status"] != "not_A"]),
    }
    if any(f["breakBefore"] is None for f in frames):
        summary["warnings"].append("部分帧无 breakBefore，按趟内输入顺序视为相邻。")
    if any(f["pairVerified"] is None for f in frames):
        summary["warnings"].append("部分帧无 pairVerified，按旧版规则保留。未核实这些帧的配对。")
    if sign_test:
        summary["sign_test"] = _sign_test(directions["A_lower"], directions["A_higher"])
    return summary, runs, pairs, frames


def check_csv(raw, summary, frames):
    """Check identity and labels in the browser's frame export, irrespective of order."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    columns = reader.fieldnames or []
    required = {"session", "demo", "id", "run", "frame", "label"}
    if not required.issubset(columns) or len(columns) != len(set(columns)):
        raise ValueError("浏览器 CSV 缺少必需列或有重复列")
    expected = {r["id"]: r for r in frames}
    names = ("严格清晰", "轻微发软", "明显模糊", "无法判断")
    for row in reader:
        f = expected.pop(row["id"], None)
        if (f is None or None in row or row["session"] != summary["session"]
                or row["demo"] != str(summary["demo"]).lower() or row["run"] != f["run"]
                or row["frame"] != str(f["frame"]) or row["label"] != names[f["mark"]]):
            raise ValueError(f"浏览器 CSV 第 {reader.line_num} 行与会话或评分不符")
        for flag in ("pairVerified", "breakBefore"):
            expected_flag = "" if f[flag] is None else str(f[flag]).lower()
            if row.get(flag, "") != expected_flag:
                raise ValueError(f"浏览器 CSV 第 {reader.line_num} 行的 {flag} 与记录不符")
    if expected:
        raise ValueError("浏览器 CSV 缺帧")


def export(manifest_path, labels_path, out, *, sign_test=False, check=None):
    manifest, m_hash = _read(manifest_path)
    labels, l_hash = _read(labels_path)
    summary, runs, pairs, frames = score(manifest, labels, sign_test=sign_test)
    summary["sha256"] = {"manifest": m_hash, "labels": l_hash}
    if check is not None:
        raw = check.read_bytes()
        check_csv(raw, summary, frames)
        summary["sha256"]["checked_browser_csv"] = hashlib.sha256(raw).hexdigest()
    tables = {"run.csv": runs, "pair.csv": pairs, "frame.csv": frames}
    out.mkdir(parents=True, exist_ok=True)
    for name in (*tables, "summary.json"):
        if (out / name).exists():
            raise FileExistsError(f"{name} 已存在，请指定新的输出目录")
    for name, rows in tables.items():
        with (out / name).open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["demo", *rows[0]])
            writer.writeheader()
            writer.writerows({"demo": summary["demo"], **r} for r in rows)
    with (out / "summary.json").open("x", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="从本地 manifest 和已完成的盲评 JSON 独立复算各趟清晰率")
    parser.add_argument("--manifest", type=Path, required=True, help="盲评页旁的 manifest.json")
    parser.add_argument("--labels", type=Path, required=True, help="揭示分组后保存的 labels-*.json")
    parser.add_argument("--out", type=Path, required=True, help="结果目录，不覆盖同名文件")
    parser.add_argument("--check-csv", type=Path, help="可选，核对盲评页逐帧 CSV 的会话、编号、趟次和评分")
    parser.add_argument("--sign-test", action="store_true",
                        help="附加双侧精确符号检验，须能假设各非持平对独立且零假设下方向等可能")
    args = parser.parse_args(argv)
    try:
        summary = export(args.manifest, args.labels, args.out, sign_test=args.sign_test, check=args.check_csv)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    if summary["demo"]:
        print("合成演示，不能视为相机实测。")
    p = summary["pairs"]
    delta = p["median_delta_judgeable_pp"]
    amount = "无有效对" if delta is None else f"{delta:+.1f} 个百分点"
    print(f"有效配对 {p['valid']}/{p['total']}，A−B 中位数 {amount}。")
    print(args.out / "summary.json")


if __name__ == "__main__":
    main()
