"""Offline paired sensitivity bounds after finishing the original AF Lab blind review."""
import argparse, csv, json, sys, webbrowser
from collections import defaultdict
from datetime import datetime
from fractions import Fraction
from html import escape
from math import gcd
from pathlib import Path
from statistics import median

BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/"af-lab"))
from aflab import score as original


def possible_tie(sa,ua,na,sb,ub,nb):
    """Integer counts, so straddling zero need not permit equality."""
    g=gcd(na,nb)
    a,b=na//g,nb//g
    return max((sa+a-1)//a,(sb+b-1)//b)<=min((sa+ua)//a,(sb+ub)//b)


def compare(a,b):
    """Sharp counts and unknown counts, observed exposure denominators held fixed."""
    sa,ua,na=a
    sb,ub,nb=b
    for s,u,n in (a,b):
        if any(type(k)!=int for k in (s,u,n)) or min(s,u)<0 or n<=0 or s+u>n:
            raise ValueError("Invalid counts")
    low=100*(Fraction(sa,na)-Fraction(sb+ub,nb))
    high=100*(Fraction(sa+ua,na)-Fraction(sb,nb))
    valid=None if na==ua or nb==ub else 100*(Fraction(sa,na-ua)-Fraction(sb,nb-ub))
    equal=possible_tie(sa,ua,na,sb,ub,nb)
    if not (low<=high and (valid is None or low<=valid<=high) and (not equal or low<=0<=high)):
        raise ArithmeticError("Unexpected bounds")
    return low,high,valid,equal


def longest(frames,cut,include):
    """Range endpoint of below-threshold runs over unknown assignments."""
    best=now=0
    for row in frames:
        if row["breakBefore"]:now=0
        value=row["mark"]
        bad=(value>cut) if value!=3 else include
        now=(now+1 if bad else 0)
        best=max(best,now)
    return best


def band(low,high):
    if low>0:return "A 高"
    if high<0:return "B 高"
    if low==high:return "持平"
    if low==0:return "A 高或平"
    if high==0:return "B 高或平"
    return "可反转"


def headcounts(run,cut):
    return run["sharp"]+(run["soft"] if cut else 0),run["unjudgeable"],run["total"]


def calculate(manifest,labels):
    base,runs,pairs,frames=original.score(manifest,labels)
    sequence=defaultdict(list)
    for f in frames:sequence[f["run"]].append(f)
    results=[]
    streaks=[]
    assurance={}
    for cut,kind in enumerate(("strict","usable")):
        effects=[]
        for a,b in zip(runs[::2],runs[1::2],strict=True):
            counts=[headcounts(r,cut) for r in [a,b]]
            lo,hi,valid,equal=compare(*counts)
            effects.append((lo,hi,valid))
            results.append(dict(kind=kind,A=a["run"],B=b["run"],
                         a_success=counts[0][0],a_unknown=counts[0][1],a_n=counts[0][2],
                         b_success=counts[1][0],b_unknown=counts[1][1],b_n=counts[1][2],
                         valid_pp=None if valid is None else float(valid),low_pp=float(lo),high_pp=float(hi),
                         tie_possible=equal,possible=band(lo,hi)))
        for r in runs:
            q=sequence[r["run"]]
            mn,mx=longest(q,cut,False),longest(q,cut,True)
            streaks.append(dict(kind=kind,run=r["run"],min_frames=mn,max_frames=mx,
                                gaps=sum(f["breakBefore"] is True for f in q),
                                missing_flags=sum(f["breakBefore"] is None for f in q)))
            if not cut and mn!=r["longest_not_sharp"]:raise ValueError("Streak baseline changed")
        l,h=map(median,zip(*[r[:2] for r in effects]))
        kept=[r[2] for r in effects if r[2] is not None]
        valid=float(median(kept)) if kept else None
        if not cut and valid!=base["pairs"]["median_delta_judgeable_pp"]:
            raise ValueError("Original score and valid-pair median disagree")
        assurance[kind]=dict(total_pairs=len(effects),valid_pairs=len(kept),valid_pp=valid,
                low_pp=float(l),high_pp=float(h),direction=band(l,h),
                certain_a=sum(lo>0 for lo,_,_ in effects),certain_b=sum(hi<0 for _,hi,_ in effects),
                reversible=sum(lo<0<hi for lo,hi,_ in effects))
    report=dict(schema=1,demo=base["demo"],total=base["frames_total"],unjudgeable=base["unjudgeable"],
                input_warning_count=len(base["warnings"]),
                unverified=sum(f["pairVerified"] is False for f in frames),
                unavailable_order=sum(f["breakBefore"] is None for f in frames),
                medians=assurance)
    return report,results,streaks


def fmt(value):
    if value is None:return "无可比对"
    if value==0:return "0.00"
    if abs(value)<.005:return "微正" if value>0 else "微负"
    return f"{value:+.2f}".replace("-","−")


def render(info,rows,streaks):
    out=["""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>未判照片能改变方向吗 · AF Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.72 system-ui,"Microsoft YaHei",sans-serif;color:#15353c;background:#f5f5ef}
main,header div,footer{width:min(1080px,92%);margin:auto}header{background:#12333a;color:white;padding:27px 0 30px}
header b{color:#b4eac8;font-size:14px;letter-spacing:.08em}h1{font-size:clamp(26px,5vw,39px);margin:6px 0}
h2{font-size:22px;margin:25px 0 11px}p{margin:10px 0}.box{background:white;border:1px solid #cedad7;padding:16px;border-radius:11px}
strong{font-size:clamp(19px,3vw,26px);color:#04674e}a{color:#0b5a58}footer{margin-top:24px;padding:14px 0 30px;border-top:1px solid #bdcfc9}
.wrap{overflow-x:auto;border-radius:8px;border:1px solid #d6dfdb;background:white}
table{width:100%;border-collapse:collapse;font-size:15px;white-space:nowrap;font-variant-numeric:tabular-nums}
td,th{padding:10px;text-align:left;border-bottom:1px solid #e1e7e3}th{background:#e4ede9}
small{display:block;margin:9px 0;color:#445f60;font-size:14px}.warn{color:#81401c;background:#fff3d4;padding:12px;border-left:4px solid #bd772f}
@media print{.wrap{overflow:visible}td,th{padding:3px;font-size:10px}tr{break-inside:avoid}}
</style></head><body><header><div><b>AF LAB　/　配对盲评复核</b><h1>未判照片能改变方向吗？</h1>"""]
    if info["demo"]:out.append("<b>合成练习 · 不用于判断器材表现</b>")
    out.append(f'<p>共 {info["total"]} 张，无法判断 {info["unjudgeable"]} 张。以 A 持续按住减 B 预对焦后松开，差值单位均为百分点。</p></div></header><main>')
    if info["input_warning_count"] or info["unverified"] or info["unavailable_order"]:
        out.append(f'<p class="warn">原评分警告 {info["input_warning_count"]} 条，明确未核实同名配对 {info["unverified"]} 张，未记断点标志 {info["unavailable_order"]} 张。请核对原报告。分组、漏片和顺序问题无法由下面的范围解决。</p>')
    out.append("<p>把已拍但无法判断的照片分别按最有利于 B 和最有利于 A 处理，所有已判照片保持不变。范围两端都能达到。它只衡量未判记录的影响，不能表示统计置信度。若目标出画，假设给它判清晰没有物理依据。</p>")
    for key,title in [("strict","严格清晰"),("usable","若把轻微发软也算作可用")]:
        r=info["medians"][key]
        out.append(f'<h2>{title}</h2><div class="box"><strong>{fmt(r["low_pp"])} 至 {fmt(r["high_pp"])}　{r["direction"]}</strong><p>全部 {r["total_pairs"]} 对的差值中位数范围。仅看可判帧时有 {r["valid_pairs"]} 对可比，中位数为 {fmt(r["valid_pp"])}。</p>')
        out.append(f'<p>无论怎样补判，A 高的有 {r["certain_a"]} 对，B 高的有 {r["certain_b"]} 对。另有 {r["reversible"]} 对能向两边翻转。</p></div>')
        out.append('<small>每个三元数依次为达到标准、无法判断、总张数。末列核查单对是否存在精确平手。</small><div class="wrap" tabindex="0"><table><thead><tr><th>趟次</th><th>A</th><th>B</th><th>可判帧差</th><th>全部帧差的范围</th><th>方向</th><th>可持平</th></tr></thead><tbody>')
        for q in rows:
            if q["kind"]!=key:continue
            triples=[' / '.join(str(q[k+'_'+j]) for j in ('success','unknown','n')) for k in ('a','b')]
            values=[q["A"]+' · '+q["B"],*triples,fmt(q["valid_pp"]),
                         fmt(q["low_pp"])+' 至 '+fmt(q["high_pp"]),q["possible"],"是" if q["tie_possible"] else "否"]
            out.append('<tr>'+''.join('<td>'+escape(v)+'</td>' for v in values)+'</tr>')
        out.append('</tbody></table></div>')
    out.append('<h2>最长连续未严格清晰</h2><p>把未知当中断或当未达标，已知编号断档始终截断。只统计已有照片，相邻照片未必连续曝光。先与预检报告核对顺序，再引用。</p>')
    out.append('<div class="wrap" tabindex="0"><table><thead><tr><th>趟次</th><th>最短可能</th><th>最长可能</th><th>断点</th><th>缺断点标志</th></tr></thead><tbody>')
    for r in streaks:
        if r["kind"]=="strict":out.append('<tr>'+''.join('<td>'+escape(str(r[k]))+'</td>' for k in ("run","min_frames","max_frames","gaps","missing_flags"))+'</tr>')
    out.append('</tbody></table></div><p>以上均对每对等权。可判结果会跳过整趟无法判断的配对。两个分母的中位数可能涉及不同配对。范围跨零时，单对也未必能恰好持平。这里未对未拍到的照片、不同趟的系统误差或评图者偏好作校正。</p></main>')
    out.append('<footer><a href="report.json">摘要 JSON</a>　<a href="pairs.csv">逐对 CSV</a>　<a href="streaks.csv">逐趟 CSV</a></footer></body></html>')
    return "".join(out)

def export(manifest,labels,out):
    m,mh=original._read(manifest)
    l,lh=original._read(labels)
    report,pairs,streaks=calculate(m,l)
    report["sha256"]={"manifest":mh,"labels":lh}
    html=render(report,pairs,streaks)
    out.mkdir(parents=True,exist_ok=False)
    for name,rows in [("pairs",pairs),("streaks",streaks)]:
        with (out/(name+".csv")).open("x",encoding="utf8",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    path=out/"index.html"
    path.write_text(html,encoding="utf8",newline="\n")
    return path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path)
    p.add_argument("--labels",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if bool(a.manifest)!=bool(a.labels):p.error("请同时指定 --manifest 和 --labels")
    gui=not a.manifest
    out=a.out or BASE/"private/outputs/bounds"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    if gui:
        import tkinter as tk
        from tkinter import filedialog,messagebox
        root=tk.Tk()
        root.withdraw()
    try:
        if gui:
            def choose(title):
                name=filedialog.askopenfilename(title=title,filetypes=[("JSON","*.json")])
                return Path(name) if name else None
            a.manifest=choose("第一步，选择盲评页旁的 manifest.json")
            if not a.manifest:return
            a.labels=choose("第二步，选择完成并揭示分组后保存的评分 JSON")
            if not a.labels:return
        page=export(a.manifest,a.labels,out).resolve()
        print(page)
        if gui:webbrowser.open(page.as_uri())
    except Exception as exc:
        if not gui:raise
        messagebox.showerror("无法复核",str(exc))
    finally:
        if gui:root.destroy()


if __name__=="__main__":main()
