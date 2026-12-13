"""Replay a raster-derived ETL transition record independently of synthetic timing trials."""

from __future__ import annotations

from collections import defaultdict
import argparse
import csv
from hashlib import sha256
from io import BytesIO
from itertools import permutations
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parents[1]/"examples/timing_external"
BANDS = (8,10,12)
SHIFTS = (-1,0,1)
PERIODS = (1,2,4,8)


def write(path,rows):
    with path.open("w",encoding="utf-8",newline="") as stream:
        w = csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read(path):
    with path.open(encoding="utf-8",newline="") as stream:
        return list(csv.DictReader(stream))


def extract(path):
    """Optional digitization from the specific open-access PDF. No network requests."""
    if sha256(path.read_bytes()).hexdigest()!=json.loads((HERE/"protocol.json").read_text("utf-8"))["pdf_sha256"]:
        raise ValueError("源 PDF 指纹不一致")
    import fitz
    from PIL import Image
    coords = json.loads((HERE/"calibration.json").read_text("utf-8"))
    with fitz.open(path) as doc:
        with Image.open(BytesIO(doc.extract_image(54)["image"])) as fig:
            if fig.size!=(1900,774):
                raise ValueError("图版分辨率不符")
            img = fig.convert("RGB")
    rows = []
    for start,end,x0,y0,y1,top,bottom,ax,ay,bx,by in coords["panels"]:
        for shift in SHIFTS:
            for i in range(80):
                time = i/4
                x = round(x0+13*time)+shift
                ink = []
                for y in range(top,bottom):
                    if ax<=x<bx and ay<=y<by:
                        continue
                    red,green,blue = img.getpixel((x,y))
                    if blue-red>=18 and blue-green>=8:
                        ink.append(y)
                if not ink and not (0<=time<=.5 or 3.75<=time<=5.25):
                    raise ValueError(f"曲线中断，无法判读 {start}/{end} {time} ms, x={x}")
                def relative(y):
                    return (y-y1)/(y1-y0)*100
                dist = [abs(relative(y)) for y in ink]
                rows.append(dict(start_ma=start,end_ma=end,shift_px=shift,time_ms=time,x=x,
                                 clipped=int(not ink),y_median=median(ink) if ink else "",
                                 error_pct=round(relative(median(ink)),6) if ink else "",
                                 nearest_pct=round(min(dist),6) if ink else "",
                                 farthest_pct=round(max(dist),6) if ink else ""))
    return rows


def track(rows,band,ink):
    field = {"center":"error_pct","nearest":"nearest_pct","farthest":"farthest_pct"}[ink]
    return [not int(r["clipped"]) and abs(float(r[field]))<=band for r in rows]


def outcome(hits,indices):
    seen = [i for i in indices if hits[i]]
    first = seen[0] if seen else None
    pair = next((j for i,j in zip(indices,indices[1:]) if hits[i] and hits[j]),None)
    return first,pair,int(any(i>first and not hits[i] for i in indices)) if first is not None else 0


def suffix(hits):
    if not hits or not hits[-1]:
        return None
    return max((i for i,b in enumerate(hits) if not b),default=-1)+1


def group_curves(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[int(r["start_ma"]),int(r["end_ma"]),int(r["shift_px"])].append(r)
    expected = {(a,b,s) for a,b in permutations((70,130,190),2) for s in SHIFTS}
    if set(groups)!=expected:
        raise ValueError("需要六个电流阶跃及三组横向位置")
    for pts in groups.values():
        if [float(r["time_ms"]) for r in pts]!=[i/4 for i in range(80)]:
            raise ValueError("图读时间栅格不全")
        for r in pts:
            bounds = [r[k] for k in ("nearest_pct","error_pct","farthest_pct")]
            if str(r["clipped"])=="1":
                if any(x!="" for x in bounds):
                    raise ValueError("裁切位置不可填入光焦度读数")
            elif (str(r["clipped"])!="0" or
                  not 0<=float(bounds[0])<=float(bounds[2])<float("inf") or
                  not abs(float(bounds[1]))<=float(bounds[2])):
                raise ValueError("墨迹读数与边界不符")
    return groups


def evaluate(rows):
    curves,probes = [],[]
    for (start,end,shift),pts in group_curves(rows).items():
        for band in BANDS:
            for ink in ("center","nearest","farthest"):
                info = dict(start_ma=start,end_ma=end,sign="up" if end>start else "down",
                            shift_px=shift,band_pct=band,ink=ink)
                hits = track(pts,band,ink)
                stable = suffix(hits)
                first,pair,loss = outcome(hits,range(80))
                def stamp(k):
                    return k/4 if k is not None else ""
                ambiguous = sum(not int(p["clipped"]) and
                                float(p["nearest_pct"])<=band<float(p["farthest_pct"]) for p in pts)
                curves.append(dict(**info,first_ms=stamp(first),pair_ms=stamp(pair),
                                   suffix_ms=stamp(stable),relapse=loss,unknown_crossings=ambiguous,
                                   clipped=sum(int(r["clipped"]) for r in pts)))
                for period in PERIODS:
                    for phase in range(4*period):
                        idx = range(phase,80,4*period)
                        f,p,l = outcome(hits,idx)
                        probes.append(dict(**info,step_ms=period,phase_ms=phase/4,
                                           first_ms=stamp(f),pair_ms=stamp(p),relapse=l,
                                           ref_suffix_ms=stamp(stable),
                                           first_early=int(f is not None and f<stable) if stable is not None else "",
                                           pair_early=int(p is not None and p<stable) if stable is not None else ""))
    return curves,probes


def summarize(probes):
    groups = defaultdict(list)
    for r in probes:
        for sign in ("both",r["sign"]):
            groups[r["shift_px"],r["band_pct"],r["ink"],sign,r["step_ms"]].append(r)
    summary = []
    for (shift,band,ink,sign,step),group in groups.items():
        valid = [r for r in group if r["ref_suffix_ms"]!=""]
        first = sum(r["first_ms"]!="" for r in valid)
        pair = sum(r["pair_ms"]!="" for r in valid)
        summary.append(dict(shift_px=shift,band_pct=band,ink=ink,sign=sign,step_ms=step,
                            n=len(group),valid_suffix=len(valid),observed_first=first,observed_pair=pair,
                            first_early=sum(r["first_early"] for r in valid),
                            pair_early=sum(r["pair_early"] for r in valid),
                            observed_relapse=sum(r["relapse"] for r in valid),
                            missed_relapse=sum(r["first_early"] and not r["relapse"] for r in valid)))
    return summary


def main(argv=None):
    p = argparse.ArgumentParser(description="复核公开液态可调透镜阶跃测量的稀疏采样，不读取或控制相机。")
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--pdf",type=Path,help="若指定原始公开 PDF，则先复查图 1(b) 的坐标。")
    args = p.parse_args(argv)
    if args.out.resolve().is_relative_to(HERE.resolve()):
        p.error("请使用独立输出目录")
    args.out.mkdir(parents=True,exist_ok=True)
    if args.pdf:
        rows = extract(args.pdf)
        write(args.out/"samples.csv",rows)
    else:
        rows = read(HERE/"samples.csv")
    curves,probes = evaluate(rows)
    summary = summarize(probes)
    write(args.out/"dense.csv",curves)
    write(args.out/"phases.csv",[p for p in probes if p["ink"]=="center" and p["shift_px"]==0])
    write(args.out/"summary.csv",summary)
    # These diagnostics were designed after looking at the registered comparison.
    from .timing_external_audit import audit
    extra,cases = audit(rows)
    write(args.out/"posthoc.csv",extra)
    write(args.out/"posthoc_cases.csv",cases)
    from .timing_external_view import draw
    (args.out/"results.svg").write_text(draw(rows,summary),encoding="utf-8",newline="\n")
    for r in summary:
        if r["shift_px"]==0 and r["band_pct"]==10 and r["ink"]=="center" and r["sign"]=="both":
            print(r)


if __name__=="__main__":
    main()
