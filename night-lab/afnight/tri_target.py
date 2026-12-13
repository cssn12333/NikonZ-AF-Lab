"""Metric chart and thin-lens planner. Units inside the model are mm."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import csv
from math import cos, sin, tau, isfinite
from pathlib import Path
import random


@dataclass(frozen=True)
class Setup:
    f_mm: float
    aperture: float
    distance_m: float
    diameter_px: float=4.0
    sensor_mm: float=35.9
    width: int=6048

    @property
    def pitch(self):
        return self.sensor_mm/self.width

    @property
    def center(self):
        return 1000*self.distance_m

    def gap_q(self):
        """Inverse distance offset whose predicted blur is diameter_px at center focus."""
        f=self.f_mm
        return self.pitch*self.diameter_px*self.aperture*(1-f/self.center)/f**2

    def object_position(self, step):
        """Positive step points closer to the camera."""
        q=1/self.center+step*self.gap_q()
        if q<=0 or 1/q<=self.f_mm:
            raise ValueError("无有限目标位置。请减小错层量或缩短中心物距。")
        return 1/q

    def sensor_position(self, focus_mm):
        if focus_mm<=self.f_mm:
            raise ValueError("The subject must lie beyond the focal length")
        return self.f_mm/(1-self.f_mm/focus_mm)

    def blur_px(self, subject_mm, focus_mm):
        """Signed geometric diameter, positive for subject nearer than focus."""
        return ((1/subject_mm-1/focus_mm)*self.sensor_position(focus_mm)*self.f_mm
                /self.aperture/self.pitch)

    def side_px(self, subject_mm, focus_mm):
        # Distance and offset are measured along the axis. Use the chief ray.
        return 80*self.sensor_position(focus_mm)/subject_mm/self.pitch

    def validate(self):
        values=asdict(self).values()
        if not all(isfinite(x) and x>0 for x in values) or self.center<=self.f_mm:
            raise ValueError("所有输入均须为正数且物距须大于焦距。")
        if self.object_position(1)<=self.f_mm or not isfinite(self.object_position(-1)):
            raise ValueError("Invalid depth")
        return self

    def cards(self):
        self.validate()
        out=[]
        # Off-axis cards move in x with depth, so their projected centers are equally spaced.
        nearest=self.object_position(1)
        for name,k in (("left_near",1),("center",0),("right_far",-1)):
            obj=self.object_position(k)
            x=-k*144*obj/nearest
            px=self.side_px(obj,self.center)
            out.append({"card":name,"axial_mm":round(obj,2),"offset_mm":round(obj-self.center,2),
                        "x_mm":round(x,2),"frame_px":round(px,2),
                        "signed_blur_px":round(self.blur_px(obj,self.center),5)})
        return out


def presets():
    for focal,distances in ((35,(1.2,1.8,2.5)),(85,(2,3,4))):
        for distance in distances:
            for aperture in (4,1.8):
                yield Setup(focal,aperture,distance)


def squares():
    """Binary chart. Coordinates in mm relative to black-frame center."""
    def rect(a,b,c,d):
        return [(a,b),(c,b),(c,d),(a,d)]
    yield 0,rect(-40,-40,40,40)
    yield 1,rect(-37,-37,37,37)
    rng=random.Random(836241)
    for r in range(40):
        row=[rng.getrandbits(1) for _ in range(40)]+[0]
        start=None
        for c,value in enumerate(row):
            if value:
                if start is None: start=c
            elif start is not None:
                yield 0,rect((start-20)*1.6,(r-20)*1.6,(c-20)*1.6,(r-19)*1.6)
                start=None
    def arc(radius,a=0,b=tau,n=180,x=0,y=0):
        return [(x+radius*cos(a+(b-a)*j/n),y+radius*sin(a+(b-a)*j/n)) for j in range(n+1)]
    yield 1,arc(17)
    # Unequal wedge widths make the orientation identifiable.
    for j in range(20):
        a=tau*j/20
        b=a+tau*(.35+.3*((7*j)%13)/12)/20
        yield 0,[(0,0),*arc(16,a,b,10)]
    yield 1,arc(2.5)
    yield 0,arc(1.25,x=.6,y=-.4)


def graphic():
    shapes=[]
    for v,pts in squares():
        p="M"+"L".join(f"{x:.4f} {y:.4f}" for x,y in pts)+"Z"
        shapes.append(f'<path fill="#{"fff" if v else "000"}" d="{p}"/>')
    return "".join(shapes)


def printable():
    blocks=[]
    labels=[("L","近卡","左侧","比中卡靠近相机","01"),("C","主卡","中央","对焦点固定在此卡中央","02"),
            ("R","远卡","右侧","比中卡远离相机","03")]
    for j,(l,title,side,opp,idx) in enumerate(labels):
        y=9+94.5*j
        blocks.append(f"""<g transform="translate(10 {y})">
<rect width="100" height="90" stroke="#888" stroke-dasharray="2,1.5" stroke-width=".17" fill="none"/>
<use xlink:href="#chart" x="45" y="45"/>
<text x="95" y="45" text-anchor="middle" font-size="4.4" font-weight="bold">{l}</text>
<text x="110" y="10" font-size="3.3">AF LAB　/　{idx}　·　三深度靶</text>
<path d="M110 15H187" stroke="black" stroke-width=".32"/>
<text x="110" y="28" font-size="7" font-weight="bold">{title}　{side}</text>
<text x="110" y="39" font-size="4">{opp}</text>
<text x="110" y="51" font-size="3.3">沿虚线裁下，贴在硬板上。</text>
<text x="110" y="58" font-size="3.3">三块纸面保持平行，黑框中心同高。</text>
<text x="110" y="65" font-size="3.3">按实际大小打印。黑框外边长 80 mm。</text>
<path d="M110 78H160M110 76V80M160 76V80" stroke="black" stroke-width=".38"/>
<text x="165" y="79" font-size="3.4">50 mm</text></g>""")
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>三深度对焦测试靶 · A4</title>
<style>*{box-sizing:border-box}body{margin:0;background:#ddd}
svg{width:210mm;height:297mm;display:block;margin:10px auto;background:white;font-family:Arial,"Microsoft YaHei",sans-serif}
@page{size:A4 portrait;margin:0}@media print{html,body{width:210mm;height:297mm;background:white}svg{margin:0}}
</style><svg viewBox="0 0 210 297" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">
<defs><g id="chart">"""+graphic()+"</g></defs>\n"+"\n".join(blocks)+"</svg></html>\n"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--custom",nargs=4,type=float,metavar=("MM","FSTOP","M","PX"))
    a=p.parse_args()
    settings=[Setup(*a.custom).validate()] if a.custom else list(presets())
    rows=[{**asdict(s),**r} for s in settings for r in s.cards()]
    a.out.mkdir(parents=True,exist_ok=False)
    with (a.out/"distances.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    (a.out/"print.html").write_text(printable(),encoding="utf-8",newline="\n")
    print(len(rows),"card placements. Pure geometric approximation, no lens calibration.")


if __name__=="__main__":
    main()
