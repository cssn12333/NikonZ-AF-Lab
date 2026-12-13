"""Regenerate the projected effects and a separate deterministic failure example."""
import argparse
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
try:
    from afnight import adaptive as ad
finally:
    sys.path.pop(0)

INK, TEAL, CLAY, MUTED, PALE = "#102d32", "#087165", "#a34c27", "#506969", "#d6ded7"


def diagnostic(chosen):
    # A clean inverse-distance ramp with one positive spike. This is not a holdout trial.
    cfg = ad.sim.Config(measure_ms=21, command_ms=12, sigma=.0014)
    tape = [(20*i, .290 + .002*i + (.030 if i == 5 else 0)) for i in range(12)]
    ps = [ad.Policy("cv5"), chosen, ad.Policy("once", chosen.action, chosen.k, 1)]
    cmds = {p.name: list(ad.commands(tape, cfg, p)) for p in ps}
    return [dict(t_ms=t, observed=round(q, 6), ideal=round(.290 + .0001 * (t + cfg.lead_ms), 6),
                 **{k: round(seq[i].target, 6) for k, seq in cmds.items()})
            for i, (t, q) in enumerate(tape) if t >= 60]


def render(data):
    name = json.loads((data/"frozen.json").read_text("utf-8"))["choice"]
    action, k = name.split("_")
    sample = diagnostic(ad.Policy(name, action, float(k)))
    ad.write_csv(data/"example.csv", sample)
    with (data/"summary.csv").open(encoding="utf-8", newline="") as f:
        table = {(r["scene"], r["window"], r["policy"]): r for r in csv.DictReader(f)}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 902" width="1160" height="902">',
           '<title>留出集相对命中率与单点异常的影响</title>',
           '<rect width="1160" height="902" fill="#f4f4ef"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def label(x, y, text, size=17, color=INK, anchor="start", weight=400):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                   f'text-anchor="{anchor}" font-weight="{weight}">{text}</text>')

    def line(x1, y1, x2, y2, color=PALE, width=1):
        svg.append(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{color}" stroke-width="{width}"/>')

    label(48, 51, "短窗口能挽回多少首张命中？", 29, weight=700)
    label(1112, 48, "AF NIGHT    /    合成仿真    ·    非相机实测", 16, TEAL, "end", 600)
    label(48, 86, "留出集按相同曝光配对。偏近离群只持续一个采样周期，计分覆盖其后三张曝光。", 17, MUTED)
    label(48, 132, "场景和窗口", 16, MUTED)
    for x, text in [(323, "cv5"), (460, name), (612, "变化 / 百分点")]:
        label(x, 132, text, 16, MUTED, "end")
    for n in range(-20, 6, 5):
        x = 1010 + 17*n
        label(x, 132, f"{n:+d}" if n else "0", 15, MUTED, "middle")
        line(x, 146, x, 492, MUTED if n == 0 else PALE)
    line(48, 146, 1112, 146)
    rows = [("stop", "primary", "急停首张"), ("reverse", "primary", "反向首张"),
            ("stop", "next_two", "急停第 2–3 张"), ("reverse", "next_two", "反向第 2–3 张"),
            ("approach", "primary", "连续迎面"), ("static", "primary", "静止"),
            ("spike_far", "primary", "偏远离群后三张"), ("spike_near", "primary", "偏近离群后三张"),
            ("blind_reverse", "primary", "缺测反向首张")]
    for i, (scene, window, title) in enumerate(rows):
        y = 167 + i*38
        value = float(table[scene, window, name]["delta_pp"])
        color = TEAL if value >= 0 else CLAY
        label(48, y+6, title, 18)
        for x, policy in [(323, "cv5"), (460, name)]:
            label(x, y+6, f'{float(table[scene,window,policy]["hit_pct"]):.2f}%', 18, INK, "end")
        label(612, y+6, f"{value:+.2f}", 18, color, "end", 700)
        end = round(1010 + value*17, 2)
        line(1010, y, end, y, color, 6)
        svg.append(f'<circle cx="{end}" cy="{y}" r="5" fill="{color}"/>')
    line(48, 500, 1112, 500)
    label(48, 544, "一个偏近读数，为什么会引发向远处的指令？", 25, weight=700)
    label(48, 578, "独立算例  /  单位 m⁻¹。曲线显示对焦指令，未经过执行器。120 ms 恢复正常时，两点差分把回落当成反向。", 16, MUTED)
    x = lambda t: 115 + (t - 60) * 6.05
    y = lambda q: round(810 - (q - .20) * 1130, 2)
    for q in [.20, .25, .30, .35]:
        label(89, y(q)+6, f"{q:.2f}", 15, MUTED, "end")
        line(106, y(q), 1090, y(q))
    for t in range(60, 221, 20):
        label(x(t), 835, str(t), 15, MUTED, "middle")
    for t in (100, 120):
        line(x(t), 635, x(t), 810, PALE)
    for j, (key, title, color) in enumerate([("ideal","匀速所需指令",MUTED), ("cv5","cv5",TEAL), (name,name,CLAY)]):
        line(660 + j*160, 610, 686 + j*160, 610, color, 3)
        label(695 + j*160, 616, title, 15, color)
        points = " ".join(f'{x(s["t_ms"])},{y(s[key])}' for s in sample)
        dash = 'stroke-dasharray="6 5"' if j == 0 else ""
        svg.append(f'<polyline points="{points}" stroke="{color}" stroke-width="3" fill="none" {dash}/>')
        if j:
            for item in sample:
                svg.append(f'<circle cx="{x(item["t_ms"])}" cy="{y(item[key])}" r="4" fill="{color}"/>')
    label(x(100)-9, y(.3432)-14, "100 ms 离群", 15, CLAY, "end")
    label(x(120)+13, y(.2138)+8, "0.2138", 15, CLAY, weight=700)
    label(1112, 873, "采样时刻 / ms", 16, MUTED, "end")
    label(48, 873, "数据  /  summary.csv   ·   example.csv     |     理想提前量 63 ms，仅用于下图", 15, MUTED)
    (data/"effects.svg").write_text("\n".join(svg+["</g></svg>"])+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=HERE)
    render(p.parse_args().data)
