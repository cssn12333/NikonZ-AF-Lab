"""Render a self-contained Z8 audit explorer using aggregate CSV and JSON files only."""

import argparse
import csv
import json
import re
from pathlib import Path

from .z8 import REV


def aggregate(folder: Path):
    """Select only aggregate fields. Never put individual photos or paths in the HTML."""
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    if summary["revision"] != REV:
        raise ValueError("请使用 aflab.z8 生成的同一版本聚合表")

    def read(name):
        with (folder / name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    turns = {x["burst"]: x for x in read("turns.csv")}
    rows = {}
    for x in read("spectrum.csv"):
        if x["usable"] != "True":
            continue
        key = x["burst"]
        if not re.fullmatch("B[0-9]{2}", key):
            raise ValueError("连拍编号无效")
        turn = turns[key]
        if x["n"] != turn["n"] or float(x["span_s"]) != float(turn["span_s"]):
            raise ValueError(f"{key} 的时长或样本数不匹配")
        if key not in rows:
            rows[key] = dict(n=int(x["n"]), fps=float(x["fps"]), gap=int(x["max_gap_ms"]),
                             span=float(x["span_s"]), clean=x["scene"] == "Clean_Bird_Target",
                             rev={str(k): int(turn[f"rev_{k}"]) for k in (1, 2, 5, 10)}, fits={})
        rows[key]["fits"][x["series"]] = {
            k: float(x[k]) for k in ("peak_hz", "peak_r2", "band_hz", "band_r2", "df")
        }
    if len(rows) != summary["harmonic"]["recorded"]["n"] or len(rows) != 23:
        raise ValueError("逐趟频率结果不完整")
    for row in rows.values():
        if set(row["fits"]) != {"recorded", "uniform", "winsor", "box_adjusted"}:
            raise ValueError("缺少敏感性检验结果")
    bins = {
        name: {group: {field: int(b[field]) for field in ("n", "ge2")} for group, b in block.items()}
        for name, block in summary["step_bins"].items()
    }
    windows = {k: {field: int(x["windows"][field]) for field in ("n", "peak_in_band")}
               for k, x in summary["fps60"].items()}
    return dict(rows=rows, bins=bins, windows=windows)


def render(data):
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return PAGE.replace("@REV@", REV).replace("@DATA@", payload.replace("<", r"\u003c"))


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>Z8 连拍复核 · 镜位、锐度与摆动频率</title>
<style>
:root{--ink:#102d32;--jade:#087565;--rust:#a7471e;--line:#c9d2cc;--muted:#476064;--bg:#f4f4ef;--sheet:#fffefa}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1120px,94%);margin:0 auto;padding:30px 0 38px}
header{border-top:4px solid var(--ink);padding:16px 0 20px}
.flex{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
small,.meta,footer{font-size:13px;color:var(--muted)}
.mark{font-weight:750;letter-spacing:.1em;text-transform:uppercase;color:var(--jade)}
h1,h2,h3,p{margin:0} h1{font-size:clamp(28px,3.1vw,42px);line-height:1.25;letter-spacing:-.025em;margin:12px 0 8px}
h2{font-size:clamp(19px,2.1vw,25px);line-height:1.4}h3{font-size:16px}h2 b{font:600 .78em/1 Consolas,monospace;color:var(--jade);margin-right:14px}
p{max-width:76em}
section{background:var(--sheet);padding:23px 28px;border:1px solid var(--line);border-radius:10px;margin-bottom:16px}
.desc{margin:8px 0 14px;color:var(--muted);font-size:14px}
button,select{font:inherit;color:inherit;cursor:pointer;border:0;background:transparent;border-radius:5px}
button:hover{background:#e5ede7}
button:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid var(--rust);outline-offset:3px}
.choices{background:var(--bg);padding:3px;display:inline-flex;gap:2px;border:1px solid #dbe0db;border-radius:7px;font-size:13px}
.choices button{padding:5px 13px;min-width:33px}
.choices button[aria-pressed=true]{background:var(--ink);color:white}
.part{display:grid;grid-template-columns:1.72fr 1fr;gap:30px;align-items:center}
.bins{display:grid;grid-template-columns:5.3em minmax(0,1fr) 5.3em 5.2em;gap:9px 10px;align-items:center}
.bins .right{text-align:right}.axis{display:flex;justify-content:space-between;color:var(--muted);font-size:12px}
.track{height:18px;background:repeating-linear-gradient(to right,#d3ddd5 0 1px,#eef1ed 1px 25%);border-right:1px solid #d3ddd5}
.fill{height:100%;background:var(--jade);min-width:1px}
.num{font-size:18px;font-weight:700;color:var(--jade);text-align:right}
.note{border-left:3px solid var(--jade);padding-left:17px;font-size:14px}
.note strong{font-size:17px} .note p{margin-top:5px}
.controls{display:flex;gap:12px 24px;align-items:center;flex-wrap:wrap;background:var(--bg);padding:10px 14px;border-radius:7px;font-size:14px}
.controls label,.param{display:flex;gap:9px;align-items:center;flex-wrap:wrap}
.controls .choices{background:var(--sheet)}
select{background:var(--sheet);border:1px solid var(--line);padding:6px}
.legend{display:flex;flex-wrap:wrap;gap:7px 25px;margin:16px 0 8px;font-size:14px;font-weight:600}
.green{color:var(--jade)}.orange{color:var(--rust)}
.flag{display:inline-block;width:14px;height:11px;background:#f5e4c7;margin-right:7px}
#chart{display:flex;gap:8px;align-items:stretch}
.ruler{position:relative;width:22px;color:var(--muted);text-align:right;font-size:12px;flex-shrink:0;height:192px;margin-top:8px}
.ruler span{position:absolute;right:0;transform:translateY(-50%)}
.plot{flex:1;min-width:0;padding:8px 2px;overflow-x:auto}
#strips{display:flex;height:226px;position:relative;isolation:isolate}
#strips:before{content:"";height:192px;position:absolute;inset:0;border-bottom:1px solid var(--line);pointer-events:none;background:repeating-linear-gradient(to bottom,#cfdbd6 0 1px,transparent 1px 48px),linear-gradient(to bottom,transparent 0 12.5%,#f7e8ce 12.5% 37.5%,transparent 37.5%)}
.point{flex:1;position:relative;font-size:13px;padding:0;color:var(--muted);border-radius:3px}
.point span{position:absolute;bottom:0;left:0;right:0;text-align:center}
.point[aria-pressed=true],.point:hover{background:#0a76651a}
.point[aria-pressed=true] span{color:var(--ink);font-weight:700;text-decoration:underline;text-underline-offset:4px}
.point i{position:absolute;display:block;left:50%;width:10px;height:10px;background:var(--jade);border-radius:50%;transform:translate(-80%,-50%);box-shadow:0 0 0 1.25px white}
.point i.diamond{background:var(--rust);border-radius:1px;transform:translate(-20%,-50%) rotate(45deg);height:9px;width:9px}
.metrics{display:grid;grid-template-columns:1.2fr 1fr 1fr 1fr;gap:12px;margin:5px 0 10px;padding:13px 16px;background:#eef3ef;border-radius:7px}
.metrics strong{display:block;font-size:22px;line-height:1.35}
.metrics small{display:block}
.hint{margin:4px 0;font-size:13px;color:var(--muted)}
#pooled{margin-top:10px}
details{border-top:1px solid var(--line);margin-top:15px;padding-top:12px;font-size:14px}
summary{cursor:pointer;font-weight:650;color:var(--jade)}
details p{margin-top:8px}
a{color:var(--jade);text-underline-offset:3px}
footer p{margin-top:6px}
@media(max-width:800px){main{padding-top:18px}section{padding:19px 16px}.part{grid-template-columns:1fr;gap:18px}.metrics{grid-template-columns:1fr 1fr}.controls{gap:10px;padding:9px}.choices button{padding:5px 9px}.plot{scrollbar-width:thin}.mark{font-size:12px}}
@media(max-width:480px){body{font-size:14px}section{padding:16px 12px}.bins{grid-template-columns:4.3em minmax(0,1fr) 4.5em 4.5em;gap:9px 6px;font-size:13px}.axis,.bins small{font-size:11px}.num{font-size:15px}.axis span:nth-child(even){display:none}.meta{font-size:12px}.metrics{padding:11px}.metrics strong{font-size:18px}.metrics small{font-size:12px}.controls{font-size:13px}}
@media print{main{width:100%;padding:0}section{break-inside:avoid}body{font-size:12px;print-color-adjust:exact}#strips{min-width:0!important}.point{font-size:10px}.hint{display:none}h1{font-size:24px}}
</style>
</head>
<body><main>
<header>
<div class="flex meta"><span class="mark">AF LAB &nbsp; / &nbsp; NIKON Z8</span><span>500 mm f/5.6 PF + FTZ &nbsp; · &nbsp; 三脚架 &nbsp; · &nbsp; 静态仿真鸟</span></div>
<h1>焦点在变，照片就会变软吗？</h1>
<p>同框连拍里，镜位码变化较大时，锐度分数也更容易大幅波动。数一数镜位换了几次方向，再看有没有持续的周期，两种结果会有多大差别？</p>
</header>
<noscript>请开启浏览器的 JavaScript，或直接阅读 <a href="../../docs/z8-audit.html">复核报告</a>。</noscript>
<section>
<div class="flex"><h2><b>01</b>镜位变化与锐度波动</h2>
<div class="choices" id="scope" role="group" aria-label="距离码筛选">
<button data-value="unchanged_dist" aria-pressed="true">距离码相同</button><button data-value="all" aria-pressed="false">不限距离码</button>
</div></div>
<p class="desc">只比较同趟相邻、同框、同曝光、机身均判合焦的稳态照片。若两帧中较高的框内锐度分数达到较低分的 2 倍，就记为大波动。</p>
<div class="part"><div class="bins" id="bins"></div><div class="note" id="explain" aria-live="polite"></div></div>
<p class="hint" style="margin-top:16px">分组用实验遥测 hw_lens_enc_clean 的绝对差。10 码是十进制分组边界，2 倍是探索阈值。两者都不能用来判定废片。</p>
</section>
<section>
<h2><b>02</b>换向有多快，摆动有多规律？</h2>
<p class="desc">一列代表一趟。圆点标出最能解释镜位波动的单频，菱形把两次换向折算成一次往返。浅色带标记上游提出的每秒 5–7 次。两趟约 10 fps 的连拍容易混叠，已排除。</p>
<div class="controls">
<label>连拍范围<select id="range"><option value="all">全部 23 趟</option><option value="fast">仅 60 fps</option><option value="clean">无遮挡</option><option value="occluded">有前景</option></select></label>
<label>频率拟合<select id="fit"><option value="recorded">按原时间戳</option><option value="uniform">改作等间隔</option><option value="winsor">缩尾至 5%–95%</option><option value="box_adjusted">控制框位置与尺寸</option></select></label>
<div class="param"><span>换向计数门槛</span><div class="choices" id="threshold" role="group" aria-label="最小变化码数">
<button data-value="1" aria-pressed="true">1</button><button data-value="2" aria-pressed="false">2</button><button data-value="5" aria-pressed="false">5</button><button data-value="10" aria-pressed="false">10</button>
</div><span>码</span></div>
</div>
<div class="legend" aria-live="polite"><span class="green" id="peaks"></span><span class="orange" id="rates"></span><span><i class="flag"></i>5–7 区间</span></div>
<div id="chart"><div class="ruler" aria-hidden="true"><span style="top:0">8</span><span style="top:25%">6</span><span style="top:50%">4</span><span style="top:75%">2</span><span style="top:100%">0</span></div><div class="plot"><div id="strips"></div></div></div>
<p class="hint">点选编号查看该趟数据。窄屏可左右滑动。主频搜索范围为 1–8 Hz，落在下界的峰只能说明低频成分较强。</p>
<div id="inspector" aria-live="polite"><div id="metrics" class="metrics"></div><p id="caution"></p></div>
<p id="pooled"></p>
<details><summary>如何复算，哪些结论还需实拍验证</summary>
<p>频率拟合先扣除常数和线性趋势，再按 0.01 Hz 搜索正余弦。带内最佳偏 R² 表示 5–7 Hz 内最好的单个频率能解释多少剩余波动，不能当作命中率。按框调整时每种框单设截距，可能消去一部分真实运动。缩尾把两端极值压至分位数，保留所有时点。</p>
<p>计换向时只取达到指定码数的相邻变化，忽略平段，统计余下正负号改变的次数，再除以两倍观察时长。合并往返率按总换向数和总时长计算。短时间抖动也会增加换向数。改变最小变化量不影响圆点。</p>
<p>分箱使用全部 25 趟的相邻照片，频率图只用 23 趟符合采样条件的镜位序列，二者独立筛选。相邻帧对会共用照片，框内纹理、抖动和 JPEG 处理均影响锐度。本页没有原片，无法判定哪张照片失焦。实验镜位码和原厂 LensPositionAbsolute 的对应关系也未经校准。</p>
</details>
</section>
<footer>
<div class="flex"><span>依据 Tony-Liu217 的 <a href="https://github.com/Tony-Liu217/Nikon-Z8-Expeed7-AF-Research-and-Optimization/tree/@REV@/data/4.24_official" target="_blank" rel="noopener noreferrer">Z8 04.24 公开表 · 3e77842</a> 独立复算</span>
<span><a href="../../docs/z8-audit.html">复核报告</a> &nbsp; <a href="summary.json">汇总</a> &nbsp; <a href="spectrum.csv">频率</a> &nbsp; <a href="turns.csv">换向</a> &nbsp; <a href="pairs.csv">帧对</a></span></div>
<p>本页只内嵌聚合数据，离线可用。结果限于此样本，不能据此推断 Z5II 或其他镜头的表现。</p>
</footer></main>
<script>
"use strict";
const db=@DATA@;
const $=id=>document.getElementById(id);
const fixed=(v,d=2)=>Number(v).toFixed(d),pct=v=>fixed(v*100)+"%";
let k="1",chosen="B28";
function choices(id,fn){
  $(id).querySelectorAll("button").forEach(b=>b.onclick=()=>{
    $(id).querySelectorAll("button").forEach(o=>o.setAttribute("aria-pressed",o===b));
    fn(b.dataset.value);
  });
}
function bars(scope){
  const b=db.bins[scope],t=b.total,z=b["10_plus"];
  $("bins").innerHTML='<small>变化码数</small><div class="axis"><span>0</span><span>10%</span><span>20%</span><span>30%</span><span>40%</span></div><small class="right">波动占比</small><small class="right">对数</small>';
  for(const [key,name] of [["zero","0 码"],["1_to_9","1–9 码"],["10_plus","≥10 码"]]){
    const q=b[key],ratio=q.ge2/q.n;
    $("bins").innerHTML+='<b>'+name+'</b><div class="track"><div class="fill" style="width:'+ratio*250+'%"></div></div><span class="num">'+pct(ratio)+'</span><span class="right">'+q.ge2+' / '+q.n+'</span>';
  }
  $("explain").innerHTML='<strong>'+t.n+' 对中有 '+t.ge2+' 对锐度波动 ≥2 倍</strong><p>其中 '+z.ge2+' 对的镜位码变化至少为 10。反过来看，这一组仍有 '+(z.n-z.ge2)+' 对未达到 2 倍。'+(scope==="unchanged_dist"?"仅看距离码，会漏掉这些波动。":"放宽条件多了 10 对，大波动数没变。")+'</p>';
}
function draw(){
  const R=$("range").value,M=$("fit").value;
  const entries=Object.entries(db.rows).filter(([,d])=>R==="all" || (R==="fast"?d.fps>50:R==="clean"?d.clean:!d.clean));
  if(!entries.some(([key])=>key===chosen))chosen=entries[0][0];
  const chart=$("strips"); chart.replaceChildren(); const width=chart.parentElement.clientWidth-4;
  const step=width/Math.max(1,Math.floor(width/36));chart.style.minWidth=entries.length*step+"px";
  let n=0,m=0,changes=0,span=0;
  const inBand=v=>v>=5 && v<=7;
  for(const [key,d] of entries){
    const f=d.fits[M],v=d.rev[k]/(2*d.span),a=document.createElement("button");
    n+=inBand(f.peak_hz);m+=inBand(v);changes+=d.rev[k];span+=d.span;
    a.className="point";a.dataset.key=key;a.setAttribute("aria-pressed",key===chosen);
    a.title=key+" 主峰 "+fixed(f.peak_hz)+" Hz，折算往返率 "+fixed(v)+" 次/秒";
    a.setAttribute("aria-label",a.title);
    a.innerHTML='<i style="top:'+((8-f.peak_hz)*24)+'px"></i><i class="diamond" style="top:'+((8-v)*24)+'px"></i><span>'+key+'</span>';
    a.onclick=()=>{chosen=key;chart.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",b===a));selectBurst();};
    chart.appendChild(a);
  }
  $("peaks").textContent="● 主峰（Hz）　带内 "+n+"/"+entries.length+" 趟";
  $("rates").textContent="◆ 往返率（次/秒）　带内 "+m+"/"+entries.length+" 趟";
  $("pooled").innerHTML="所选 "+entries.length+" 趟共换向 <b>"+changes+"</b> 次，观察时长共 "+fixed(span)+" 秒，折合每秒 <b class='orange'>"+fixed(changes/(2*span))+"</b> 次往返。"+(R==="fast"?"":"可切到「仅 60 fps」，比较 1 码和 5 码时的结果。");
  selectBurst();
  const active=chart.querySelector('[aria-pressed="true"]'),view=chart.parentElement;
  view.scrollLeft=Math.max(0,Math.round((active.offsetLeft-(view.clientWidth-active.clientWidth)/2)/step)*step);
}
function selectBurst(){
  const d=db.rows[chosen],f=d.fits[$("fit").value],v=d.rev[k]/(2*d.span),w=db.windows[chosen];
  const tile=(label,title,sub,style="")=>'<div><small>'+label+'</small><strong class="'+style+'">'+title+'</strong><small>'+sub+'</small></div>';
  $("metrics").innerHTML=tile(d.clean?"无遮挡":"带前景",chosen+" · "+d.n+" 帧",fixed(d.fps,1)+" fps，跨度 "+fixed(d.span)+" s")
    +tile("全段主峰",fixed(f.peak_hz)+" Hz","偏 R² "+pct(f.peak_r2),"green")
    +tile("5–7 Hz 内最佳偏 R²",pct(f.band_r2),"对应 "+fixed(f.band_hz)+" Hz","green")
    +tile("折算往返率",fixed(v)+" 次/秒",d.rev[k]+" 次换向，门槛 "+k+" 码","orange");
  $("caution").textContent=w?"另按原时间戳看局部变化，"+w.peak_in_band+"/"+w.n+" 个短窗的主峰落在 5–7 Hz。每窗 30 帧，步长 6 帧，搜索 2–8 Hz。窗口重叠，不能算作独立实测。"
    :"记录的最大帧间隔 "+d.gap+" ms。拟合前扣除趋势和所选控制项后，剩余 "+f.df+" 个自由度。单趟频率分辨能力约 "+fixed(1/d.span)+" Hz。";
}
choices("scope",bars);choices("threshold",v=>{k=v;draw();});
$("range").onchange=$("fit").onchange=draw;
bars("unchanged_dist");draw();
window.addEventListener("resize",draw);
</script></body></html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description="离线把 Z8 聚合表转为中文交互页面")
    parser.add_argument("--data", default=Path("examples/z8"), type=Path,
                        help="包含 summary.json、spectrum.csv、turns.csv 的聚合结果目录")
    args = parser.parse_args(argv)
    path = args.data / "explore.html"
    try:
        if path.is_symlink():
            raise ValueError("不能覆盖符号链接")
        html = render(aggregate(args.data))
        path.write_text(html, encoding="utf-8", newline="\n")
    except (OSError, KeyError, ValueError) as e:
        parser.error(str(e))
    print(path)


if __name__ == "__main__":
    main()
