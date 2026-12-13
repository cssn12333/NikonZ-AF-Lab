"""从汇总及本地逐项表绘图。频点统计为看到主结果后补做的解释性分析。"""
from __future__ import annotations
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median
from xml.etree.ElementTree import Element, SubElement, tostring

INK, GRAY, GOOD, MISS, NO = "#143739", "#496764", "#007767", "#c7512c", "#c5d1cd"
TEXTURES = {"edge":"单边缘", "bars":"不等宽条纹", "repeat":"6 px 周期", "broken":"周期加台阶"}


def page(title, desc):
    svg = Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 1160 640",
                  width="1160", height="640", role="img")
    SubElement(svg,"title").text = title
    SubElement(svg,"desc").text = desc
    SubElement(svg,"style").text = 'text{font-family:"Microsoft YaHei",system-ui,sans-serif;font-variant-numeric:tabular-nums}'
    rect(svg,0,0,1160,640,"#f5f6f1")
    txt(svg,44,44,"合成实验   /   双子孔径位移",18,GOOD,"start",700)
    txt(svg,1112,44,"原格像素   ·   每组 384 次",18,GRAY,"end")
    txt(svg,44,102,title,34,INK,"start",700)
    txt(svg,44,140,desc,19,GRAY)
    return svg


def txt(svg,x,y,value,size=18,color=INK,anchor="start",weight=400):
    SubElement(svg,"text",x=str(x),y=str(y),fill=color,
               **{"font-size":str(size),"text-anchor":anchor,"font-weight":str(weight)}).text = str(value)


def rect(svg,x,y,w,h,fill):
    SubElement(svg,"rect",x=str(x),y=str(y),width=str(w),height=str(h),fill=fill)


def save(svg,path):
    path.write_text(tostring(svg,encoding="unicode")+"\n",encoding="utf8",newline="\n")


def orientation(rows,folder):
    svg = page("转动纹理，位移估计会怎样变化？",
               "角度取纹理法线与测量轴的夹角。0° 表示横跨边缘，90° 表示沿边缘平移。数字为误差不超过 0.25 px 的比例。")
    for j,(name,color) in enumerate([("达标",GOOD),("已接受但超差",MISS),("拒判",NO)]):
        x = (44,159,367)[j]
        rect(svg,x,170,22,14,color)
        txt(svg,x+31,184,name)
    txt(svg,1112,184,"两点模型   /   全格   /   基准条件   /   强位移   /   筛选法",17,GRAY,"end")
    for j,deg in enumerate([0,30,45,60,90]):
        x=257+j*175
        txt(svg,x+71,236,f"{deg}°",23,INK,"middle",700)
        for i,(texture,label) in enumerate(TEXTURES.items()):
            y=262+i*80
            if not j:
                txt(svg,44,y+27,label,23)
            r=rows[texture,str(deg)]
            hit, reject = int(r["hit"]), int(r["reject"])
            txt(svg,x+71,y+24,f'{float(r["hit_pct"]):.1f}%',23,GOOD if hit else GRAY,"middle",700)
            origin=x
            for n,color in [(hit,GOOD),(384-hit-reject,MISS),(reject,NO)]:
                w=142*n/384
                if w: rect(svg,origin,y+37,w,13,color)
                origin+=w
    rect(svg,44,573,1068,1,NO)
    txt(svg,44,611,"每格按全部请求计算，含拒判。相位和正负位移成对使用，共 24 个随机区组。结果不代表机身对焦成功率。",18,GRAY)
    save(svg,folder/"orientation.svg")


def aliases(trials,folder):
    svg=page("周期相差一轮，估计方向就可能翻转",
             "横轴是真实位移，纵轴是筛选法接受的估计。实线表示估计等于真值，橙色虚线与实线相差 6 px。灰带中的短线表示拒判。")
    for j,texture in enumerate(("repeat","broken")):
        rows = trials[texture,"base"]
        left=97+j*541
        xx=lambda x: left+54*(x+4)
        yy=lambda y: 366-31*y
        txt(svg,left,191,TEXTURES[texture],23,INK,"start",700)
        reject=sum(r["reason"]!="ok" for r in rows)
        opposite=sum(r["reason"]=="ok" and float(r["candidate"])*float(r["truth"])<0 for r in rows)
        txt(svg,left+432,191,f"反号 {opposite}   /   拒判 {reject}",18,GRAY,"end")
        rect(svg,left,211,432,310,"white")
        for tick in range(-4,5,2):
            rect(svg,xx(tick),211,1,310,NO if tick else GRAY)
            rect(svg,left,yy(tick),432,1,NO if tick else GRAY)
            txt(svg,xx(tick),549,tick,16,GRAY,"middle")
            txt(svg,left-11,yy(tick)+6,tick,16,GRAY,"end")
        for a,b,d in [(-4,4,0),(-4,-1,6),(1,4,-6)]:
            SubElement(svg,"line",x1=str(xx(a)),x2=str(xx(b)),y1=str(yy(a+d)),y2=str(yy(b+d)),
                       stroke=MISS if d else INK,**{"stroke-width":"1.5","stroke-dasharray":"5 4" if d else "none"})
        rect(svg,left,559,432,15,"#e1e7e4")
        for r in rows:
            truth=float(r["truth"])
            if r["reason"]!="ok":
                rect(svg,round(xx(truth)-1,2),562,2,9,GRAY)
            else:
                value=float(r["candidate"])
                SubElement(svg,"circle",cx=str(round(xx(truth),2)),cy=str(round(yy(value),2)),
                           r="2.8",fill=GOOD if abs(value-truth)<=.25 else MISS,opacity=".62")
    txt(svg,44,612,"沿法线测量，使用基准全格和两点模型。绿色为误差不超过 0.25 px，橙色为超差。相同或接近的读数会重叠。",18,GRAY)
    save(svg,folder/"alias.svg")


def render(folder,source):
    with (folder/"summary.csv").open(encoding="utf8") as f:
        rows={(r["texture"],r["relative_deg"]):r for r in csv.DictReader(f)
              if [r[k] for k in ("model","condition","scope","sampling","method")] ==
              ["point","base","strong","full","guard"]}
    if len(rows)!=20 or any(int(r["n"])!=384 for r in rows.values()):
        raise ValueError("方向表不完整")
    trials=defaultdict(list)
    with (source/"trials.csv").open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            if (r["model"]=="point" and r["scope"]=="strong" and r["sampling"]=="full"
                    and r["angle"]=={"x":"0","y":"90"}[r["axis"]]):
                trials[r["texture"],r["condition"]].append(r)
    if len(trials)!=12 or any(len(v)!=384 for v in trials.values()):
        raise ValueError("逐项表不完整")
    extra=[]
    for (t,c),v in sorted(trials.items()):
        extra.append(dict(texture=t,condition=c,n=len(v),median_bins=median([int(x["bins"]) for x in v]),
                          raw_hit=sum(abs(float(x["truth"])-float(x["raw"]))<=.25 for x in v),
                          guard_hit=sum(x["reason"]=="ok" and abs(float(x["truth"])-float(x["candidate"]))<=.25 for x in v)))
    with (folder/"frequency.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=extra[0])
        w.writeheader()
        w.writerows(extra)
    orientation(rows,folder)
    aliases(trials,folder)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    render(args.out,args.run)


if __name__=="__main__":
    main()
