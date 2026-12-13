"""Render the frozen held-out aggregate table, no model fitting or external assets."""
import argparse
import csv
from html import escape
from pathlib import Path

INK = "#142f40"
GREY = "#465f70"
MODELS = {"phase": ("相位", "#17649d"), "drive": ("驱动", "#aa4720"), "full": ("相位和驱动", "#006c59")}


def chart(rows):
    grouped = {(r["outcome"], r["name"], r["model"]): r for r in rows if r["unit"] == "group"}
    labels = sorted({k[1] for k in grouped})
    if len(labels) != 12:
        raise ValueError("预期 12 个留出组")
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 864" role="img" aria-labelledby="title desc">',
           '<title id="title">Z8 按组留出时的预测改善</title>',
           '<desc id="desc">横轴是历史模型减扩展模型的 Brier 分数，乘以一千。右侧改善，左侧变差。每行一个验证组。</desc>',
           '<rect width="1320" height="864" fill="#fff"/>',
           '<g font-family="Segoe UI, Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def text(x, y, value, size=18, color=INK, anchor="start", weight=400):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                   f'text-anchor="{anchor}" font-weight="{weight}">{escape(str(value))}</text>')

    def marker(x, y, model, title):
        name, color = MODELS[model]
        out.append(f'<g transform="translate({x:.3f} {y})" fill="{color}"><title>{escape(name+title)}</title>')
        if model == "phase":
            out.append('<circle r="5.2"/>')
        elif model == "drive":
            out.append('<path d="M0 -6L6 0 0 6 -6 0Z"/>')
        else:
            out.append('<rect x="-5" y="-5" width="10" height="10"/>')
        out.append('</g>')

    text(38, 48, "加入相位或驱动读数后，各组的预测改善有多大？", 30, weight=700)
    text(40, 87, "历史模型的 Brier 分数减去扩展模型的分数，再乘以 1,000。正值代表改善。", 19, GREY)
    for x, model in zip((913, 1020, 1127), MODELS):
        marker(x, 80, model, "")
        text(x+14, 87, "加"+MODELS[model][0], 18, MODELS[model][1], weight=600)
    text(40, 161, "留出组", weight=600)
    text(213, 161, "区间", anchor="end", weight=600)
    for i in range(12):
        if i % 2 == 0:
            out.append(f'<rect x="28" y="{181+i*50}" width="1264" height="50" fill="#f1f5f7"/>')
    for outcome, x0, heading in (("move10", 540, "镜位码差绝对值 ≥ 10"), ("drop20", 1080, "框内分数降至一半或更低")):
        text(x0, 130, heading, 21, anchor="middle", weight=600)
        text(x0-230, 161, "事件", anchor="end", weight=600)
        for tick in (-15, -10, -5, 0, 5, 10, 15):
            x = x0+11*tick
            text(x, 161, f"{tick:+}" if tick else "0", 17, GREY, "middle")
            stroke = "#94a5ae" if not tick else "#d3dde2"
            out.append(f'<path d="M{x} 175 V781" stroke="{stroke}" stroke-width="{2 if not tick else 1}"/>')
        for i, label in enumerate(labels):
            base = grouped[outcome, label, "history"]
            y = 206+i*50
            if outcome == "move10":
                text(40, y+6, label, weight=600)
                text(213, y+6, base["n"], anchor="end")
            text(x0-230, y+6, base["events"], anchor="end")
            for dy, model in zip((-13, 0, 13), MODELS):
                row = grouped[outcome, label, model]
                gain = 1000*(float(base["brier"])-float(row["brier"]))
                if abs(gain) > 18:
                    raise ValueError("图形超出预设范围")
                marker(x0+11*gain, y+dy, model, f"  {label}  {heading}  {gain:+.3f}")
    text(40, 818, "每次留出同一组的全部连拍。两个面板使用相同刻度，事件列给出对应终点的观测次数。", 18, GREY)
    text(40, 846, "L6b-60fps 只有两次分数减半。L8 仅含两趟较远距离的连拍。", 18, GREY)
    return "\n".join(out+["</g></svg>", ""])


def main():
    cli = argparse.ArgumentParser(description="按留出组复画 Z8 预测对照图")
    cli.add_argument("--out", required=True, type=Path, help="已含 units.csv 的结果目录")
    folder = cli.parse_args().out
    target = folder/"groups.svg"
    if target.is_symlink():
        cli.error("拒绝覆盖符号链接")
    with (folder/"units.csv").open(encoding="utf-8-sig", newline="") as stream:
        target.write_text(chart(csv.DictReader(stream)), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
