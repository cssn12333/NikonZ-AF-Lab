"""Write the static results figure and an auditable blind-reversal replay."""

import argparse
import csv
import json
from pathlib import Path

from .robust import EXAMPLES, old
from .robust_report import replay


def figure(data):
    with (data/"scores.csv").open(encoding="utf-8",newline="") as stream:
        score = next(r for r in csv.DictReader(stream) if r["policy"]=="robust")
    plan = json.loads((EXAMPLES/"protocol.json").read_text(encoding="utf-8"))
    selected = replay(data,"drop_reverse",1,.96,86011,1)
    old.write_csv(data/"drop_example.csv",selected)
    ink, ok, bad, thin, muted = "#102d32","#087165","#a34422","#d3ddd4","#506669"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="994" viewBox="0 0 1160 994">',
           '<title>稳健预测留出评分及缺测反向算例</title>',
           '<rect width="1160" height="994" fill="#f4f4ef"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def label(x,y,value,size=16,color=ink,align="start",weight=400):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                   f'text-anchor="{align}" font-weight="{weight}">{value}</text>')

    def line(x,y,u,v,color=thin,w=1):
        svg.append(f'<path d="M{x} {y}L{u} {v}" stroke="{color}" stroke-width="{w}"/>')

    def dot(x,y,color,r=4):
        svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')

    label(48,52,"持续误锁时命中率提高，反向和换人仍有代价",28,weight=700)
    label(1110,48,"AF NIGHT   /   合成仿真   ·   非相机实测",16,ok,"end",600)
    label(48,90,"每项按预先约定的门槛判定。除最后一行外，变化均相对 cv5。",17,muted)
    label(48,135,"主计分窗口",16,muted)
    for x,title in ((347,"变化"),(459,"门槛"),(552,"判定")):
        label(x,135,title,16,muted,"end")
    label(1110,92,"命中率变化 / 百分点",16,muted,"end")
    for n in (-5,0,10,20,30,40):
        x = 651+11*n
        label(x,135,f"{n:+d}" if n else 0,15,muted,"middle")
        line(x,149,x,579,muted if not n else thin)
    line(48,148,1110,148)
    labels = ["匀速迎面","随机加速度","静止","急停前三张","反向前三张","缺测反向前三张",
              "持续偏近误锁","持续偏远误锁","偏近单点异常","偏远单点异常","向近换人前五张",
              "向远换人前五张","反向对比 short_2.0"]
    floors = {**plan["floors_pp_vs_cv5"],"reverse_vs_short":.5}
    for j, ((key,minimum),title) in enumerate(zip(floors.items(),labels)):
        change = float(score[key+"_pp"])
        col = ok if change>=minimum else bad
        y = 166+33*j
        label(48,y+6,title,17)
        label(347,y+6,f"{change:+.3f}",17,col,"end",600)
        label(459,y+6,f"{minimum:+.1f}",17,ink,"end")
        label(552,y+6,"通过" if change>=minimum else "未过",16,col,"end")
        end = round(651+11*change,2)
        line(651,y,end,y,col,6)
        dot(end,y,col)
    line(48,589,1110,589)
    label(48,634,"缺测期间继续外推，会错过真正的转向",24,weight=700)
    label(48,669,"最差并列窗口之一   /   配置 1，0.96 m/s，种子 86011，相位序号 1。三次曝光中，cv5 全中，稳健策略全失。",16,muted)
    label(48,712,"目标与焦面 / m⁻¹",15,muted)
    for j,(color,txt) in enumerate(((ink,"真实位置"),(ok,"cv5 焦面"),(bad,"稳健策略焦面"))):
        line(630+j*155,706,653+j*155,706,color,3)
        label(660+j*155,712,txt,15,color)
    x = lambda t: round(110+(t-1000)*1.78,2)
    y = lambda q: round(912-(q-.30)*2440,2)
    svg.append(f'<rect x="{x(1128)}" y="740" width="{x(1268)-x(1128)}" height="177" fill="#e2e5dd"/>')
    for q in (.30,.32,.34,.36):
        label(90,y(q)+5,f"{q:.2f}",15,muted,"end")
        line(105,y(q),1106,y(q))
    for t in range(1000,1501,100):
        label(x(t),941,str(t),15,muted,"middle")
    label(x(1133),759,"反向并缺测 140 ms",15,ink)
    rows = [r for r in selected if 1000<=r["t_ms"]<=1560]
    for r in rows:
        if r["primary"]:
            xx = x(r["t_ms"])
            line(xx,766,xx,917,muted)
            label(xx+6,780 if r["t_ms"]<1300 else 757,r["t_ms"],14,muted)
    for col,key in ((ink,"truth_q"),(ok,"cv5_lens_q"),(bad,"robust_lens_q")):
        points = " ".join(f'{x(r["t_ms"])},{y(r[key])}' for r in rows)
        dash = 'stroke-dasharray="6 4"' if key=="truth_q" else ""
        svg.append(f'<polyline points="{points}" stroke="{col}" fill="none" stroke-width="2.8" {dash}/>')
        for r in rows:
            if r["primary"]:
                dot(x(r["t_ms"]),y(r[key]),col)
    label(48,978,"按采样或曝光时刻连线，竖线标记三次曝光。灰色区域是强制缺测区间。",15,muted)
    label(1110,978,"时间 / ms",15,muted,"end")
    (data/"result.svg").write_text("\n".join(svg+["</g></svg>"])+"\n",encoding="utf-8",newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    figure(parser.parse_args().data)
