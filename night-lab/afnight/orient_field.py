"""生成可旋转的两张自制方卡，排在同一页 A4 上。仅用 Python 标准库。"""
from __future__ import annotations

import argparse
from pathlib import Path
import random


def control():
    """三种方格尺寸。中心对称位置黑白互补，墨色面积恰好一半。"""
    rng = random.Random(314217)
    a = [[0]*68 for _ in range(68)]
    for i in range(17):
        for j in range(17):
            step = rng.choice((1,2,4))
            for r in range(i*4,i*4+4,step):
                for c in range(j*4,j*4+4,step):
                    bit = rng.getrandbits(1)
                    for y in range(r,r+step):
                        for x in range(c,c+step):
                            a[y][x] = bit
    for y in range(34):
        for x in range(68):
            a[-1-y][-1-x] = 1-a[y][x]
    return a


def ink(rows):
    path = []
    for y,row in enumerate(rows):
        start = None
        for x,b in enumerate([*row,0]):
            if b and start is None:
                start=x
            if not b and start is not None:
                path.append(f"M{start} {y}h{x-start}v1H{start}z")
                start=None
    return "".join(path)


def card(y, name, pattern):
    return f"""<g transform="translate(12 {y})">
<rect width="120" height="120" fill="none" stroke="#666" stroke-width=".15" stroke-dasharray="2 1"/>
<text x="4" y="6" font-size="4" font-weight="bold">{name}</text>
<path d="M60 1L57.8 4H59.4V7H60.6V4H62.2Z"/>
<path d="M1 60H7M113 60H119M60 113V119" stroke="black" stroke-width=".35"/>
<path transform="translate(9 9) scale(1.5)" d="{ink(pattern)}"/>
</g>"""


def caption(y, name, title, lines):
    items = [f'<text x="139" y="{y}" font-size="4.2" font-weight="700">{name}　{title}</text>']
    for i,t in enumerate(lines):
        items.append(f'<text x="139" y="{y+11+6.5*i}" font-size="3.3">{t}</text>')
    return "".join(items)


def printable():
    stripe = [[(x//2+1)%2 for x in range(68)] for _ in range(68)]
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
<title>AF LAB · 单页 A4 方向靶</title>
<style>@page{size:A4 portrait;margin:0}*{box-sizing:border-box}
body{margin:0;background:#e8eeeb;font-family:"Microsoft YaHei",sans-serif}
svg{display:block;margin:auto;background:white;width:min(210mm,100%);height:auto}
@media print{html,body{width:210mm;height:297mm;background:white}svg{width:210mm;height:297mm}}</style>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 210 297" role="img" aria-label="上方为竖条纹主靶，下方为不规则方块对照。两张方卡均须裁下并原地旋转。">
<text x="12" y="14" font-size="5" font-weight="bold">AF LAB　 /　 纹理方向试验</text>
<text x="197" y="14" font-size="3.3" text-anchor="end">A4　·　实际大小 100%　·　关闭页眉页脚</text>
""" + card(21,"T",stripe) + card(147,"C",control()) + caption(32,"T","条纹主靶",[
        "黑白条各宽 3 mm。","沿虚线剪下，贴平。","每次只挂一张方卡。","",
        "箭头朝上　0° 竖纹","箭头朝右　90° 横纹","转纸靶，机身保持不动。","",
        "用四边标记找中心。","对焦框内只留纹理，","不要画十字或贴胶带。"
    ]) + caption(158,"C","宽频对照",[
        "不等大小的方块。","与主靶使用同一位置、","同样的两种纸面朝向。","",
        "箭头朝上　0°","箭头朝右　90°","角度均相对房间。","",
        "试拍 4 次，正式 16 次。","开始前核对两把标尺。"
    ]) + """
<path d="M12 279H62M12 277V281M62 277V281M195 214V264M193 214H197M193 264H197" fill="none" stroke="black" stroke-width=".35"/>
<text x="67" y="280" font-size="3.5">50 mm</text>
<text x="190" y="241" text-anchor="end" font-size="3.5">50 mm</text>
<text x="197" y="280" text-anchor="end" font-size="3.3">方卡边长 120 mm　 /　 图案边长 102 mm</text>
</svg></html>
"""


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True,help="新建打印页的文件路径")
    a=p.parse_args()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf8",newline="\n") as f:
        f.write(printable())


if __name__=="__main__":
    main()
