"""Rebuild numerical non-identifiability examples and the timing figure."""

import argparse
import csv
from pathlib import Path

from . import timing as t


def position(ms,hidden=False):
    """Illustrative output trajectory, entirely separate from the Monte Carlo study."""
    q = .300-.050*min(1.,max(0.,(ms-100)/180))
    if not hidden or not 40<ms<160:
        return q
    knots = [(40,.300),(90,.2525),(95,.25),(115,.25),(120,.2525),(160,position(160))]
    for (a,x),(b,y) in zip(knots,knots[1:]):
        if a<=ms<=b:
            return x+(y-x)*(ms-a)/(b-a)


def counterexamples():
    rows = []
    for case,start,body,motor in (("A",0,25,75),("B",0,85,15),("C",60,15,25),("D",0,None,None)):
        first = 90 if case=="D" else 271
        for stamp in (30,173,316,459,602):
            q = position(stamp,case=="D")
            rows.append(dict(case=case,af_start_ms=start,body_ms=body,drive_wait_ms=motor,
                             first_ms=first,response_from_af_ms=first-start,
                             exposure_ms=stamp,observable_q=round(q,8),
                             label="H" if q<=.2525+1e-12 else "M"))
    return rows


def render(out):
    with (out/"holdout.csv").open(encoding="utf-8",newline="") as f:
        table = {(r["setting"],r["direction"]):r for r in csv.DictReader(f) if r["n"]=="96"}
    t.write_csv(out/"equivalent.csv",counterexamples())
    ink,teal,clay,muted,grid = "#102d32","#087165","#a34826","#496564","#d3ded5"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1150" height="906" viewBox="0 0 1150 906">',
           '<title>七张每秒连拍的估计误差与帧间混叠</title>',
           '<rect width="1150" height="906" fill="#f4f4ef"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']

    def text(x,y,txt,size=16,color=ink,anchor="start",weight=400):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
                   f'font-weight="{weight}">{txt}</text>')

    def line(x,y,u,v,color=grid,w=1):
        svg.append(f'<path d="M{x} {y}L{u} {v}" stroke="{color}" stroke-width="{w}"/>')

    text(46,51,"每秒 7 张，能测多准？",30,weight=700)
    text(1104,48,"AF NIGHT   /   纯合成检验    ·    非实机测速",17,teal,"end",600)
    text(46,91,"每个方向 96 趟，独立重复 64 次。数字是估计总体中位数时的绝对误差中位数，单位 ms，越低越好。",17,muted)
    for x,title in [(472,"近到远"),(880,"远到近")]:
        text(x,138,title,21,ink,"middle",600)
        for j,heading in enumerate(("首张清晰","每趟中点","区间拟合")):
            text(x+124*(j-1),177,heading,16,muted,"middle")
    line(46,191,1104,191)
    rows = [("random","随机相位，理想时钟"),("fixed","固定相位，理想时钟"),
            ("rounded","量化、丢帧及不确定标签"),("external","独立起点误差 ±18 ms"),
            ("screen_as_zero","错拿屏幕响应作零点"),("gated","首张等待合焦或超时"),
            ("relapse","短暂合焦后再次失焦")]
    for i,(key,name) in enumerate(rows):
        y = 222+38*i
        text(46,y,name,17)
        for x,direction in [(472,"near_far"),(880,"far_near")]:
            row = table[key,direction]
            for j,k in enumerate(("naive","bracket","mid")):
                v = float(row[k+"_ms_medae"])
                color = teal if v<25 else clay if v>=75 else ink
                text(x+124*(j-1),y,f"{v:.1f}",18,color,"middle",600 if j==2 else 400)
    line(46,475,1104,475)
    text(46,510,"简单中点只保留有清晰结果的趟。末次仍未找回时，提前结束连拍可能使它严重偏向较快的结果。",16,muted)
    text(46,563,"同样的照片，两种不同的首次清晰时间",24,weight=700)
    text(46,598,"第一种轨迹在 271 ms 首次清晰，第二种在 90 ms 短暂清晰。各次曝光的焦面位置完全相同。",17,muted)
    x = lambda v: round(110+v*2.08,2)
    y = lambda q: round(802-(q-.250)*2800,2)
    svg.append(f'<rect x="110" y="{y(.2525)}" width="990" height="{y(.2475)-y(.2525)}" fill="#bddbcf"/>')
    for z in (.25,.275,.30):
        line(110,y(z),1100,y(z))
        text(93,y(z)+5,f"{z:.3f}",15,muted,"end")
    for val in (30,173,316,459):
        line(x(val),639,x(val),820,muted)
        text(x(val),842,f"{val} ms",15,muted,"middle")
    for hidden,color in ((False,teal),(True,clay)):
        pts=" ".join(f"{x(s)},{y(position(s,hidden))}" for s in range(476))
        dash='stroke-dasharray="7 5"' if hidden else ""
        svg.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="3" {dash}/>')
    for val in (30,173,316,459):
        svg.append(f'<circle cx="{x(val)}" cy="{y(position(val))}" r="5" fill="{ink}"/>')
    text(245,631,"虚线  /  帧间短暂清晰",16,clay)
    text(595,631,"实线  /  单次过渡",16,teal)
    text(46,882,"纵轴为焦面位置（m⁻¹）。黑点表示曝光采样，浅绿色为本算例的清晰容差带。",15,muted)
    (out/"results.svg").write_text("\n".join(svg+["</g></svg>"])+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    data = p.parse_args().data
    if data.resolve()==t.HERE.resolve():
        p.error("使用独立复算目录")
    render(data)
