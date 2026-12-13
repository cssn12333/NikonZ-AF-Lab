"""Offline planning from paired AF Lab run counts. No photos or individual labels read."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import re

if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"

from scipy.stats import binomtest
from .power_core import cost, power_curve
from .power import write_table

LIMIT = 200
DIRECTIONS = (.6, .7, .8, .9)


def read_pilot(path):
    """Parse precisely the count columns, ignoring rounded rates. Never drop a missing arm."""
    records = {}
    markers = set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        names = reader.fieldnames or []
        need = {"run", "total", "judgeable", "sharp", "demo"}
        if not need.issubset(names) or len(set(names)) != len(names):
            raise ValueError("列名缺失或重复，使用含 demo、run、total、judgeable、sharp 的 run.csv")
        if ("soft" in names) != ("blurred" in names):
            raise ValueError("soft 和 blurred 需成组提供")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"第 {reader.line_num} 行列数有误")
            label = re.fullmatch(r"([AB])([0-9]+)", row["run"])
            if not label:
                raise ValueError("趟名须形如 A01、B01")
            key = (int(label[2]), label[1])
            if key in records:
                raise ValueError("配对编号和组别重复")
            markers.add(row["demo"].lower())
            cols = ("total", "judgeable", "sharp", "soft", "blurred", "unjudgeable")
            counts = {c: int(row[c]) for c in cols if c in names and re.fullmatch("[0-9]+", row[c])}
            if len(counts) != len(set(cols) & set(names)):
                raise ValueError("各项计数须为非负整数")
            total, valid, sharp = [counts[c] for c in cols[:3]]
            if not (total >= valid >= sharp and total > 0):
                raise ValueError("需满足总数 ≥ 可判 ≥ 清晰，且总数正")
            if "soft" in names and counts["soft"] + counts["blurred"] + sharp != valid:
                raise ValueError("三档合计与可判数不符")
            if "unjudgeable" in names and counts["unjudgeable"] + valid != total:
                raise ValueError("可判与不可判合计有误")
            records[key] = (sharp, valid, total)
    if not records or markers not in ({"true"}, {"false"}):
        raise ValueError("输入为空或混入不同、无效 demo 标记")
    pairs = {key[0] for key in records}
    up = down = tie = invalid = 0
    for i in pairs:
        if (i, "A") not in records or (i, "B") not in records:
            raise ValueError(f"第 {i} 对不完整。两趟均须保留")
        a, na, _ = records[i, "A"]
        b, nb, _ = records[i, "B"]
        if not na or not nb:
            invalid += 1
        elif a*nb > b*na:
            up += 1
        elif a*nb < b*na:
            down += 1
        else:
            tie += 1
    sizes = [r[2] for r in records.values()]
    k, m = len(pairs), up+down
    ci = binomtest(m, k).proportion_ci(confidence_level=.95, method="exact")
    return dict(demo=markers == {"true"}, pairs=k, up=up, down=down, tie=tie, invalid=invalid,
                informative=m, h=m/k, low=float(ci.low), high=float(ci.high),
                min_frames=min(sizes), max_frames=max(sizes), frames_per_run=sum(sizes)/len(sizes),
                unknown=sum(r[2]-r[1] for r in records.values()), exposures=sum(sizes))


def project(data, fps=7., reset=8., review=.7):
    n = data["frames_per_run"]
    unit = cost(1, n, fps, reset, review)
    plans = []
    for label in ("low", "h", "high"):
        for q in DIRECTIONS:
            values = power_curve(LIMIT, data[label], q)[1:]
            first = next((i for i, p in enumerate(values, 1) if p >= .8), None)
            plans.append(dict(scenario=label, q=q, first80=first, power=values.round(9).tolist()))
    return dict(pilot=data, curves=plans, fps=fps, reset=reset, review=review, unit=unit, limit=LIMIT)


def rows(result):
    p = result["pilot"]
    for curve in result["curves"]:
        for k, value in enumerate(curve["power"], 1):
            yield dict(demo=p["demo"], scenario=curve["scenario"], h=p[curve["scenario"]],
                       q=curve["q"], pairs=k, power=value, first80=curve["first80"],
                       exposures=round(2*k*p["frames_per_run"], 3), minutes=round(k*result["unit"], 3))


def main(argv=None):
    cli = argparse.ArgumentParser(description="读取 AF Lab run.csv，按假设的方向概率和时间规划下一次独立配对。")
    cli.add_argument("--input", type=Path, required=True, help="仅一组条件的 run.csv，含 demo、run 和计数")
    cli.add_argument("--out", type=Path, required=True, help="写入或更新 plan.html、planning.csv、pilot_summary.json")
    cli.add_argument("--fps", type=float, default=7, help="实际每秒帧数，默认 7")
    cli.add_argument("--reset-s", type=float, default=8, help="每趟重置与记录用时，默认 8 秒，另加预对焦 1 秒")
    cli.add_argument("--review-s", type=float, default=.7, help="每张盲评用时，默认 0.7 秒")
    args = cli.parse_args(argv)
    try:
        result = project(read_pilot(args.input), args.fps, args.reset_s, args.review_s)
        args.out.mkdir(exist_ok=True, parents=True)
        page, table, summary = [args.out/name for name in ("plan.html", "planning.csv", "pilot_summary.json")]
        for path in (page, table, summary):
            if path.is_symlink() or path.exists() and path.samefile(args.input):
                raise ValueError("拒绝覆盖输入或符号链接")
        data = json.dumps(result, separators=(",", ":"), allow_nan=False)
        page.write_text(PAGE.replace("__DATA__", data), encoding="utf-8", newline="\n")
        write_table(table, list(rows(result)))
        info = {k: v for k, v in result.items() if k != "curves"}
        summary.write_text(json.dumps(info, indent=2)+"\n", encoding="utf-8", newline="\n")
        print(page)
    except (OSError, ValueError, csv.Error) as exc:
        cli.error(str(exc))


PAGE = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>AF-ON 试拍与配对规划</title>
<style>
*{box-sizing:border-box}body{background:#f4f4ef;color:#102d32;font:16px/1.7 system-ui,"Microsoft Yahei",sans-serif;margin:0}
main{width:min(980px,92vw);margin:3em auto}header{border-top:4px solid;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;padding-top:1em}
header,b,strong,output{font-weight:700}h1{font-size:clamp(26px,5vw,42px);line-height:1.24;margin:20px 0}h2{font-size:20px}
mark{color:#8b451b;background:#f4e5cd;padding:0 .5em}section{background:#fffefa;border:1px solid #d0d8ce;padding:clamp(12px,3vw,28px);margin:1.6em 0}
.choices,.cards{display:grid;grid-template-columns:1fr 1fr;gap:20px}.cards{grid-template-columns:repeat(4,1fr);font-size:14px}
select,input{font:inherit;width:100%;accent-color:#046e63;color:inherit}select{background:transparent;border:1px solid #9eaaa0;padding:8px;margin-top:6px}
output{color:#046e63}.cards b{font-size:clamp(20px,3vw,30px);display:block;line-height:1.4}.cards div{border-top:1px solid #adbbb4;padding-top:6px}
figure{margin:1em 0 1.5em}svg{display:block;width:100%;height:190px;overflow:visible}
small,figcaption,footer{font-size:14px;color:#435b5e}label{display:block}a{color:#00665c}p{margin:.8em 0}
#scenario{border-left:3px solid #ab6027;padding-left:12px}
@media(max-width:640px){main{margin:1em auto}.choices{grid-template-columns:1fr;gap:12px}.cards{grid-template-columns:1fr 1fr}svg{height:148px}}
</style></head>
<body><main><header>AF-ON　/　静态盲评与配对规划 <mark id="demo"></mark></header>
<h1>这次试拍，能给下一次什么线索？</h1>
<p>每对有两趟。A 全程按住，B 在第一张前松开。两趟都从同侧重新起焦。仅当两趟都有可判帧且严格清晰率不同，这一对才提供方向。</p>
<p id="input"></p><p id="interval"></p>
<section><div class="choices">
<label>有方向的配对占比 h<select id="h" aria-label="有方向的配对占比"></select></label>
<label>其中偏向某一方向的概率 q<select id="q" aria-label="条件方向概率"></select></label></div>
<p id="scenario">q 是你给出的假设。70% 表示有方向的对里，平均七成偏向同一侧。它与清晰率相差多少个百分点是两件事。</p>
<label>下一批独立配对数　<output for="n" id="count"></output><input type="range" id="n" min="1" value="20"></label>
<div class="cards" aria-live="polite"><div>检出概率<b id="power"></b></div><div>预计总张数<b id="frames"></b></div><div>约需分钟<b id="time"></b></div><div>首次达到 80%<b id="first"></b></div></div>
<figure><svg id="chart" role="img" aria-label="双侧符号检验功效与配对数曲线" viewBox="0 0 600 180" preserveAspectRatio="none">
<path d="M3,171 H597 M3,10 V171" stroke="#a2aba9" fill="none"/><path d="M3,42.2 H597" stroke="#ab6027" stroke-width="1.5" stroke-dasharray="6 5"/>
<path id="curve" stroke="#00665c" fill="none" stroke-width="2.5" vector-effect="non-scaling-stroke"/>
<path id="line" stroke="#102d32" stroke-width="1.5"/><circle id="point" r="5" fill="#ab6027"/></svg>
<figcaption>从左至右 1–200 对，纵轴 0–100%。绿线是双侧符号检验的功效，虚线是 80%，竖线为当前数量。精确检验有台阶，达到后也可能回落。</figcaption></figure>
<p id="bound"></p><small id="cost"></small></section>
<h2>怎样理解这个范围</h2>
<p>假定未来每对独立，保持相同的拍摄与判读流程，h 和 q 固定。先枚举有方向的对数，再计算双侧 5% 检验的拒绝概率。h 的两个端点只用来换假设，不能当成功效的置信区间。</p>
<p>同日漂移、系统漏判或挑片都会改变结果。先定好要拍几对，保留持平和无法判定的趟。五对用于排查流程，不能从中推定相机效应，或看到显著便提前停止。</p>
<footer>离线计算 · 试拍方向只作描述 · <a href="planning.csv">查看全部规划表</a> · <a href="pilot_summary.json">核对输入摘要</a></footer>
</main>
<script>
const d=__DATA__,p=d.pilot,$=id=>document.getElementById(id),pct=x=>(100*x).toFixed(1)+'%',put=(id,s)=>{$(id).textContent=s};
put('demo',p.demo?'合成试拍 · 无实测':'用户汇总 · 仅作规划');
put('input','输入 '+p.pairs+' 对，共 '+p.exposures+' 张，其中不可判 '+p.unknown+' 张。A 更高 '+p.up+' 对，B 更高 '+p.down+' 对，持平 '+p.tie+' 对，缺少可判分母 '+p.invalid+' 对。');
put('interval','有方向 '+p.informative+' / '+p.pairs+'，占 '+pct(p.h)+'。在独立且同分布的假设下，95% 精确区间从 '+pct(p.low)+' 到 '+pct(p.high)+'。');
put('cost','按试拍平均每趟 '+p.frames_per_run.toFixed(1)+' 帧（范围 '+p.min_frames+'–'+p.max_frames+'），每秒 '+d.fps+' 帧，每趟重置记录 '+d.reset+' 秒、预对焦 1 秒，每张盲评 '+d.review+' 秒。搭台、参考照与休息另算。');
for(const [key,label] of [['low','区间下端'],['h','试拍占比'],['high','区间上端']])$('h').add(new Option(label+' · '+pct(p[key]),key));
for(const q of [...new Set(d.curves.map(c=>c.q))])$('q').add(new Option(pct(q),q));
$('h').value='h';$('q').value='0.7';$('n').max=d.limit;
const X=i=>3+594*(i-1)/(d.limit-1),Y=v=>171-161*v;
function show(){
 const c=d.curves.find(c=>c.scenario===$('h').value&&c.q===+$('q').value),k=+$('n').value,v=c.power[k-1];
 put('count',k+' 对 / '+(2*k)+' 趟');put('power',pct(v));put('frames',Math.round(2*p.frames_per_run*k));put('time',(d.unit*k).toFixed(1));put('first',c.first80?c.first80+' 对':'未达到');
 put('bound',k<=5?'即使每对都同向，双侧 p 值最低也有 '+Math.min(1,2**(1-k)).toFixed(4)+'。这个规模过不了 5% 的门槛。':'至少需要 6 个有方向的配对才有机会达到双侧 5% 显著性。当前读数是未来重复实验的检出概率。');
 $('curve').setAttribute('d',c.power.map((v,i)=>(i?'L':'M')+X(i+1)+','+Y(v)).join(' '));
 $('line').setAttribute('d','M'+X(k)+',10 V171');$('point').setAttribute('cx',X(k));$('point').setAttribute('cy',Y(v));
}
for(const id of ['h','q','n'])$(id).addEventListener('input',show); show();
</script></body></html>
'''


if __name__ == "__main__":
    main()
