"""静态三卡实拍入口。只在原有判读完成后检查三组参考，保留原始诊断。"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from html import escape
import json
from pathlib import Path
import webbrowser

from . import tri_session


def protect(result):
    """逐张核查参考自身的判读。上游可能已经因一张参考而将所有 display 设为未知。"""
    issues = []
    counts = Counter()
    calibrated = bool(result["calibration"])
    for row in result["rows"]:
        group = row["group"]
        if group not in tri_session.REF:
            continue
        counts[group] += 1
        reason = row["reason"]
        if row["cards"] is None:
            reason = "localization"
        elif reason in ("ok", "no_calibration"):
            if row["flags"]:
                reason = "quality"
            elif calibrated and row["guarded"] == "unknown":
                reason = "unreadable"
            else:
                continue
        issues.append(dict(group=group, file=row["file"], reason=reason,
                           flags=list(row["flags"]), error=row.get("error")))

    insufficient = [g for g in tri_session.REF if counts[g] < 3]
    problems = []
    if not calibrated:
        problems.append("无法建立三组参考的标定")
    if insufficient:
        problems.append("、".join(insufficient) + " 参考不足三张")
    if issues:
        failed = Counter(r["group"] for r in issues)
        problems.append("参考未通过逐张检查（" + "、".join(
            f"{g} {failed[g]} 张" for g in tri_session.REF if failed[g]) + "）")
    guard = dict(suppressed=bool(problems), calibrated=calibrated,
                 insufficient=insufficient, issues=issues, problems=problems)
    checked = {**result, "field_guard": guard}
    if problems:
        message = "整批方向读数已停用。" + "。".join(problems) + "。请检查参考并重拍。"
        checked["warnings"] = [message, *result["warnings"]]
        checked["rows"] = [{**r, "display": "unknown"} for r in result["rows"]]
    return checked


def write(result, dest):
    """实拍输出。底层判读留在 readings.json，停用时网页只含检查所需的信息。"""
    report = protect(result)
    page = tri_session.write(report, dest)
    if not report["field_guard"]["suppressed"]:
        return page

    # 只改本次新生成的报告。沿用原页的单帧、列表与计数逻辑。
    head, start, body = page.read_text(encoding="utf8").partition(
        '<script id="data" type="application/json">')
    _, end, tail = body.partition("</script>")
    if not start or not end or head.count("<main>") != 1:
        raise ValueError("三卡网页模板已变，请核对实拍保护提示。")
    notice = ('<section role="alert" style="border:2px solid #a94b12;background:#fff3df">'
              '<h2 style="color:#85390c">' + escape(report["warnings"][0]) + '</h2>'
              '<p>所有照片的方向均记未知。下方“逐张检查”可核对 NEAR、MF、FAR。'
              '这是整批参考的问题，待测照片的独立盲评分保留。</p></section>')
    head = head.replace("<main>", "<main>\n" + notice)
    # 方向、比值、能量和标定锚点不写入停用页，保留原有可选缩略图和边长。
    rows = []
    for row in report["rows"]:
        item = {k: row[k] for k in ("group", "file", "reason", "flags", "error", "chips") if k in row}
        sides = [{"side": c["side"]} for c in row["cards"]] if row["cards"] else None
        rows.append(dict(item, cards=sides, display="unknown", index=None, ratios=None))
    payload = json.dumps({**report, "calibration": None, "rows": rows},
                         ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    page.write_text(head + start + payload.replace("<", r"\u003c") + end + tail,
                    encoding="utf8", newline="\n")
    return page


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--input", type=Path)
    choice.add_argument("--demo", action="store_true")
    parser.add_argument("--show-charts", action="store_true", help="本机网页内嵌三张卡片的裁片")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--exiftool")
    args = parser.parse_args(argv)
    tri_session.cv2.setNumThreads(1)
    gui = not args.demo and args.input is None
    if gui:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        ui = tk.Tk()
        ui.withdraw()
    try:
        if gui:
            folder = filedialog.askdirectory(title="选择含 NEAR、MF、FAR 和 A01、B01 的实验目录")
            if not folder:
                return
            args.input = Path(folder)
        root = tri_session.ROOT
        dest = args.out or root / "private/outputs/three" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        if dest.exists():
            raise FileExistsError(dest)
        if args.demo:
            page = tri_session.write(tri_session.demo(), dest)
        else:
            if dest.resolve().is_relative_to((root / "night-lab").resolve()):
                raise ValueError("实拍结果请写到项目外。")
            report = tri_session.session(args.input, args.show_charts, args.exiftool)
            page = write(report, dest)
        print(page)
        if gui:
            webbrowser.open(page.as_uri())
    except Exception as error:
        if not gui:
            raise
        messagebox.showerror("未生成报告", str(error))
    finally:
        if gui:
            ui.destroy()


if __name__ == "__main__":
    main()
