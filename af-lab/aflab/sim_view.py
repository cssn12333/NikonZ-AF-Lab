"""Build the self-contained viewer from synthetic-v1 and checked summaries."""
import argparse
import csv
import json
from pathlib import Path

from .sim import summarize
from .sim_model import Config, EXPOSURE_PHASES_MS, POLICIES, SCENES, simulate

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "sim"


def read_rows(file):
    def scalar(value):
        if not value:
            return None
        try:
            return float(value)
        except ValueError:
            return value

    with file.open(encoding="utf-8", newline="") as stream:
        return [{k: scalar(v) for k, v in row.items()} for row in csv.DictReader(stream)]


def dataset():
    meta = json.loads((EXAMPLES / "config.json").read_text(encoding="utf-8"))
    summary = read_rows(EXAMPLES / "summary.csv")
    if (meta["experiment"] != "synthetic-v1" or not meta["synthetic"] or
            meta["baseline"] != vars(Config()) or tuple(meta["scenes"]) != SCENES or
            tuple(meta["policies"]) != POLICIES or
            tuple(meta["shutter_phases_ms"]) != EXPOSURE_PHASES_MS):
        raise ValueError("expected synthetic-v1 configuration")
    traces = {}
    for scene in SCENES:
        traces[scene] = {}
        for policy in POLICIES:
            samples = []
            runs = []
            for seed in meta["seed_list"]:
                frames = list(simulate(scene, Config(), policy, seed))
                samples.extend(frames)
                for phase in EXPOSURE_PHASES_MS:
                    runs.append([
                        [r["t_ms"], round(r["true_q"], 10), round(r["lens_q"], 10),
                         round(r["target_q"], 10), r["status"], r["observed_ms"], r["arrival_ms"]]
                        for r in frames if r["phase_ms"] == phase
                    ])
            expected = next(r for r in summary if r["scene"] == scene and r["policy"] == policy)
            for key, value in summarize(samples).items():
                if (round(value, 10) if isinstance(value, float) else value) != expected[key]:
                    raise ValueError(f"stale baseline: {scene}/{policy}/{key}")
            traces[scene][policy] = runs
    return dict(meta=meta, scores=summary, traces=traces,
                sweep=read_rows(EXAMPLES / "sensitivity.csv"),
                holdout=read_rows(EXAMPLES / "holdout.csv"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=EXAMPLES / "explore.html",
                        help="single HTML file (default: examples/sim/explore.html)")
    out = parser.parse_args(argv).out
    data = json.dumps(dataset(), separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.replace("/*DATA*/", data), encoding="utf-8", newline="\n")
    print(f"Embedded synthetic-v1 trajectories, sweeps and holdout results in {out}")


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>曝光时刻的焦点 · AF Lab 仿真实验</title>
<style>
:root{--paper:#f4f4ef;--ink:#102d32;--soft:#526765;--green:#087567;--rust:#a55020;--line:#d5ddd6;--white:#fffefa;--mint:#dfefe9}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.65 "Segoe UI","Microsoft YaHei UI","PingFang SC",sans-serif;font-variant-numeric:tabular-nums}
main,header,footer{max-width:1256px;margin:auto;padding:0 36px}
button,select,input{font:inherit;color:inherit;accent-color:var(--green)}
button,select{cursor:pointer;border:1px solid var(--line);border-radius:6px;background:var(--white)}
button{padding:7px 14px}
button:hover,select:hover{border-color:var(--green)}
button[aria-pressed=true]{color:white;background:var(--ink);border-color:var(--ink)}
:focus-visible{outline:3px solid #d1813c;outline-offset:3px}
select{padding:6px 9px;min-width:0;background:#fffefa}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline;text-underline-offset:4px}
h1,h2,p,h3,figure{margin:0}h1{font-size:clamp(28px,3.1vw,42px);line-height:1.3;letter-spacing:.01em}
h2{font-size:23px;line-height:1.4}h3{font-size:17px}
.muted,.caption{color:var(--soft);font-size:13px}
.flex,.brand,.controls,.tabs,.legend,.nav{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
.flex{justify-content:space-between}.brand{font-size:13px;letter-spacing:.14em;font-weight:700}
.nav{font-size:13px;color:var(--soft);gap:22px}
header>.flex{padding:20px 0 16px;border-bottom:1px solid #cbd5cc}
.intro{padding:23px 0 21px}
.caution{color:#884111;background:#faebda;padding:6px 12px;border-radius:5px;font-size:13px;font-weight:600}
.code{font-family:Consolas,monospace;font-size:13px;color:var(--soft)}
.tabs{gap:7px}.tabs button{font-size:14px}
.panel{background:var(--white);border:1px solid var(--line);border-radius:13px;overflow:hidden}
#sceneNote{margin:11px 2px 16px;color:var(--soft)}
.controls{gap:18px;padding:16px 21px;border-bottom:1px solid var(--line)}
label{display:flex;align-items:center;gap:7px;font-size:13px;color:var(--soft)}
label select{font-size:14px;color:var(--ink)}
.controls label:nth-last-child(2){margin-left:auto}
.traces{display:grid;grid-template-columns:minmax(0,1fr) 300px;align-items:stretch}
.chart{padding:18px 22px 12px;min-width:0}
#chart{display:block;width:100%;height:287px;cursor:crosshair;touch-action:pan-y}
.legend{color:var(--soft);font-size:13px;gap:16px;margin:5px 0 2px}
.legend i{display:inline-block;width:19px;vertical-align:middle;margin-right:6px;border-top:2px solid}
.legend .test{color:var(--green)}.legend .base{color:var(--rust);border-top-style:dashed}
.legend .band{border:none;background:var(--mint);height:10px}
.legend .cmd{border-top-style:dotted;color:#596f98}
#plotModes button{padding:4px 11px;font-size:13px}
.scrub{display:flex;gap:10px;align-items:center;font-size:13px}
.scrub input{flex:1;width:30px;min-width:20px}.scrub button{line-height:18px;width:30px;padding:5px 0}
.scrub button:disabled{opacity:.35;cursor:default}
#inspector{background:var(--ink);color:white;padding:22px;display:flex;flex-direction:column;gap:13px}
#inspector .caption{color:#c5d7d4}
#inspector strong{font-weight:550;font-size:25px}
#inspector .detail{border-top:1px solid #385357;padding-top:10px}
#inspector .near,#inspector .far{color:#ffc59d}
#inspector .hit{color:#8ae5c8}
#inspector .hidden{color:#d1dcda}
#inspector .large{font-size:29px;letter-spacing:-.4px;line-height:1.2}
#inspector .facts{display:grid;grid-template-columns:1fr auto;gap:3px 9px}
#inspector .facts span:nth-child(even){text-align:right}
#inspector .facts span:nth-child(odd){color:#c5d7d4}
#inspector .bottom{margin-top:auto}
.head{margin:35px 0 14px}
.head p{margin-top:6px;color:var(--soft)}
.accent{color:var(--green);font-size:14px;margin-right:12px;letter-spacing:.05em}
.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px;text-align:right;white-space:nowrap}
th{font-size:13px;background:#e9ede7;color:#4c625e;font-weight:550}
td,th{border-bottom:1px solid #e5e9e3;padding:10px 15px}
td:first-child,th:first-child{text-align:left}
tr:last-child td{border:0}
tr.left td:first-child{border-left:4px solid var(--green);color:var(--green)}
tr.right td:first-child{border-left:4px solid var(--rust);color:var(--rust)}
tr.left{background:#eff8f4}tr.right{background:#fcf5ee}
.rate{display:flex;align-items:center;gap:9px;justify-content:flex-end}
.bar{width:92px;height:7px;background:#dfe7e2;border-radius:3px;display:block}
.bar b{height:100%;display:block;background:#789f97;border-radius:3px}
.left .bar b{background:var(--green)}.right .bar b{background:var(--rust)}
.rate>span{min-width:61px}
.metrics{padding:15px 20px;display:flex;align-items:baseline;flex-wrap:wrap;gap:6px 17px}
.metrics strong{font-size:23px;color:var(--green)}
.note{padding:13px 18px;background:#e9eeee;line-height:1.7;font-size:14px}
#explain{font-size:13px;color:var(--soft);margin:10px 1px}
.subhead{padding:15px 19px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.subhead label{font-weight:500}
#heat td{padding:5px 9px}#heat button{width:100%;min-width:91px;border-color:transparent;padding:7px}
#heat button[aria-pressed=true]{outline:2px solid var(--ink);outline-offset:0}
.holdgrid{display:grid;grid-template-columns:minmax(0,1fr) 310px;gap:20px;align-items:start;padding:0 16px 18px}
#cell{background:#edf1eb;padding:17px 18px;border-radius:8px;display:grid;gap:12px}
#cell strong{font-size:24px}
.pos{color:var(--green)}.neg{color:var(--rust)}
footer{margin-top:36px;margin-bottom:44px}
footer details{padding:17px 0;border-top:1px solid var(--line)}
summary{cursor:pointer;font-weight:600}
footer p{margin:9px 0;color:var(--soft);font-size:14px}
@media(max-width:980px){
 .controls{gap:10px}
 .controls label:nth-last-child(2){margin-left:0}
 .traces{grid-template-columns:minmax(0,1fr) 267px}
 .holdgrid{grid-template-columns:minmax(0,1fr) 255px}
 main,header,footer{padding:0 18px}.chart{padding:15px}
}
@media(max-width:790px){
 .traces,.holdgrid{grid-template-columns:1fr}
 .intro{padding:18px 0 13px}.nav{gap:12px}
 .chart{padding:12px}
 .controls{display:grid;grid-template-columns:1fr 1fr;padding:12px}
 .controls select{width:100%}.controls label{display:grid;gap:2px}
 .tabs{gap:5px}.tabs button{font-size:13px;padding:6px 9px}
 .head{margin:24px 0 12px}h2{font-size:20px}
 .legend{gap:3px 11px;font-size:12px}#inspector{padding:17px;gap:8px}
 #chart{height:240px}.holdgrid{padding:0 10px 10px}
 #heat td,#heat th{padding:5px 6px}#heat button{min-width:68px;padding:6px}
 #plotModes button{padding:3px 7px}
 .bar{width:45px}
}
@media(max-width:450px){main,header,footer{padding:0 11px}#chart{height:214px}.scrub{gap:6px}.nav{font-size:12px}}
</style>
</head>
<body>
<header><div class="flex">
<div class="brand"><svg width="27" height="27" viewBox="0 0 32 32" aria-hidden="true"><path d="M2 11V3h9m10 0h9v8m0 10v8h-9m-10 0H2v-8" fill="none" stroke="#102d32" stroke-width="2.6"/><circle cx="16" cy="16" r="6" fill="#087567"/></svg>AF LAB · 仿真实验 01</div>
<nav class="nav"><a href="#trace">逐帧回放</a><a href="#aggregate">命中率</a><a href="#scan">参数扫描</a><a href="#holdout">留出检验</a></nav>
</div></header>
<main>
<div class="intro flex"><h1>快门落下时，焦点在哪？</h1><span class="caution">合成数据 · 未经实机标定，不能预测器材表现</span></div>
<noscript>请在浏览器中启用 JavaScript 查看离线模拟结果。</noscript>
<div id="trace" class="tabs" aria-label="切换模拟场景"></div>
<p id="sceneNote"></p>
<section class="panel">
<div class="controls">
<label>主策略<select id="primary"></select></label>
<label>对照<select id="compare"></select></label>
<label>噪声种子<select id="seed"></select></label>
<label>快门相位<select id="phase"></select></label>
</div>
<div class="traces">
<figure class="chart">
<div class="flex"><h3>单次模拟 · 14 帧</h3><div class="tabs" id="plotModes" aria-label="纵轴"></div>
<label><input id="cmd" type="checkbox">命令目标</label></div>
<div id="legend" class="legend"></div>
<svg id="chart" role="img" aria-label="曝光时刻的主体与虚拟焦位"></svg>
<div class="scrub"><button id="prev" aria-label="上一帧">‹</button><input type="range" id="frame" aria-label="选择曝光帧" min="0" max="13" step="1"><button id="next" aria-label="下一帧">›</button><span id="frameLabel"></span></div>
<figcaption class="caption">点按图中任一帧查看数据。连线只连接曝光采样点，隐藏的帧不计分。</figcaption>
</figure>
<aside id="inspector" aria-label="当前帧诊断" aria-live="polite"></aside>
</div>
</section>
<div id="explain"></div>
<div class="head" id="aggregate"><h2><span class="accent">01</span>同一场景的全部曝光</h2>
<p>汇总 8 个噪声种子、4 个快门相位。不同相位复用同一条运动轨迹，改变上方种子或相位只切换回放。</p></div>
<section class="panel">
<div class="metrics" id="metrics"></div><div class="scroll"><table id="scores"></table></div>
<div class="note" id="takeaway"></div>
</section>
<div class="head" id="scan"><h2><span class="accent">02</span>瓶颈在延迟、速度，还是测量噪声？</h2>
<p>独立扫描默认模型，变动一个或两个参数。每格均为全程可见命中率。</p></div>
<section class="panel">
<div class="subhead"><div id="scanTabs" class="tabs"></div><div class="flex">
<label>场景<select id="scanScene"></select></label><label id="speedLabel">限速<select id="speed"></select> m⁻¹/s</label>
</div></div>
<div class="scroll"><table id="sweepTable"></table></div>
<div class="note" id="sweepNote"></div></section>
<div class="head" id="holdout"><h2><span class="accent">03</span>换一批条件，结论还成立吗？</h2>
<p>固定策略，另取步速、遮挡时长、噪声、随机种子和时钟相位，共 66 组条件。每格是两种策略的命中率差，单位为百分点。</p></div>
<section class="panel">
<div class="subhead"><div class="tabs" id="holdTabs"></div><span class="caption">点选色块，核对两组原始比率</span></div>
<div class="metrics" id="holdSummary"></div>
<div class="holdgrid"><div class="scroll"><table id="heat"></table></div><aside id="cell" aria-live="polite"></aside></div>
<div class="note" id="holdNote"></div></section>
</main>
<footer>
<details><summary>如何看图与复核数据</summary>
<p>虚拟焦位 q 为物距的倒数，单位 m⁻¹。在虚拟焦位图上，位置越高表示对得越近。误差为镜头 q 减去指定主体 q。|误差| ≤ 0.004 m⁻¹ 计作命中，在 3 米处约等于 3.6 厘米的容差。这个阈值没有对应具体焦距、光圈、景深或分辨率。</p>
<p>默认主体起始距离为 3.8 米。模拟每 20 ms 采样一次，处理 20 ms，命令传输 10 ms。执行器限速 0.28 m⁻¹/s，限加速度 6 m⁻¹/s²，换向刹停后再等 6 ms。每段 2 秒，按 7 fps 曝光，虚拟位置按 1 ms 时间步推进。</p>
<p>预测先使用已经到达的测量，再外推 60 ms。五点拟合和五点预测只相差是否外推。防误锁以五点预测为基础，拒绝超出主体变化先验的跳变，缺测时额外外推最多 120 ms。</p>
<p>“已知未来”可提前知道真实目标，仍受执行器约束。仅限速度的理论上限由可达区间计算，可预知整个轨迹且忽略加速度、延迟和换向。P95 为可见曝光绝对误差的第 95 百分位，主表的连续失焦遇隐藏帧中断。</p>
<p>本页完全离线。默认数据在同目录的 config.json、summary.csv、sensitivity.csv 及 holdout.csv。运行项目内的 python -m aflab.sim_view 可从模型和这些表重新生成本页。详见<a href="../../docs/simulation.html">模型说明</a>。</p>
</details>
<div class="flex"><span class="caption">AF Lab · synthetic-v1 &nbsp; 仅用于比较模拟策略</span><a class="caption" href="#trace">回到曝光轨迹 ↑</a></div>
</footer>
<script>
"use strict";
const D=/*DATA*/;

const $=id=>document.getElementById(id);
const sceneNames={static:'静止',approach:'迎面',stop:'急停',reverse:'反向',occluded:'遮挡缺测',distractor:'误锁背景',switch:'主动换人'};
const names={hold:'保持测量',fit5:'五点拟合',cv2:'两点预测',cv5:'五点预测',guard5:'防误锁预测',future:'已知未来*'};
const scenes={
 static:['主体固定在 3.8 米，观察预测如何放大测量噪声。','静止时，预测会把测量噪声解释成运动。两点预测有 37 次偏差超过容差，保持测量全部命中。','cv2','hold',1000],
 approach:['主体从 3.8 米以 1 m/s 接近，200 ms 后起步，最后到 2 米。','保持测量时 386 次失焦全部偏远。五点预测能缓解当前延迟造成的滞后，在更低限速下会受到执行速度的约束。','cv5','hold',1580],
 stop:['主体迎面走到 3 米，在 1000 ms 突然停下。','急停后首张，五点预测命中 21/32，保持测量命中 24/32。全程改善仍可能错过动作转折。','cv5','hold',1000],
 reverse:['主体迎面走到 3 米，在 1000 ms 转身，以相同速度远离。','反向后首张，五点预测仅命中 7/32，保持测量命中 11/32。估计速度改变需要新的观测，执行器也需要制动。','cv5','hold',1000],
 occluded:['主体继续迎面运动。900 到 1180 ms 遮挡时没有观测，隐藏帧排除。','五点预测在缺测后最多额外外推 120 ms。遮挡持续 280 ms，恢复可见后的首张仍然 0/32 命中。','cv5','hold',1180],
 distractor:['主体迎面走来，在 900 到 1180 ms 被挡住。这段时间传感器误报 8 米处的背景。','防误锁把可见命中数从 190 张提高到 325 张，但恢复可见后的首张仍然全部失焦。切到“主动换人”观察拒绝突跳的代价。','guard5','cv5',1180],
 switch:['目标在 1000 ms 从 3.8 米的人换成 2.5 米的另一人。两人静止，切换是真实需求。','防误锁把真实换人暂时当作异常值。最长连续失焦从五点预测的 4 张延长到 7 张，后半段的损失更明显。','guard5','cv5',1000]
};
const desc={hold:'沿用最后一次有效测量',fit5:'拟合近期观测，不向未来外推',cv2:'根据最近两次观测的速度外推',cv5:'用最近至多五次观测估计速度并外推',guard5:'先剔除异常跳变，再做五点预测',future:'直接使用未来真值，无法在线实现'};
const fmt=(v,d=2)=>Number(v).toFixed(d);
const signed=(v,d=2)=>(Math.abs(v)<0.5*10**(-d)?'':v>0?'+':'−')+fmt(Math.abs(v),d);
const pct=v=>v===null?'—':fmt(v)+'%';
const options=(id,map,key)=>{$(id).innerHTML=Object.entries(map).map(([v,l])=>`<option value="${v}">${l}</option>`).join('');$(id).value=key};
function tabs(id,map,current,onSelect){
 $(id).innerHTML=Object.entries(map).map(([v,l])=>`<button data-id="${v}" aria-pressed="${v===current}">${l}</button>`).join('');
 $(id).onclick=e=>{const b=e.target.closest('button');if(!b)return;
   for(const btn of $(id).children)btn.setAttribute('aria-pressed',btn===b);
   onSelect(b.dataset.id);
 };
}
let scene='distractor',mode='q',series=[],other=[],xcoords=[],last={};
const index=()=>+$('seed').value*D.meta.shutter_phases_ms.length + +$('phase').value;
const score=(key)=>D.scores.find(r=>r.scene===scene&&r.policy===key);
const primary=()=>$('primary').value,compare=()=>$('compare').value;
function selectScene(s){
 scene=s;
 const [note,,a,b,t]=scenes[s];
 $('sceneNote').textContent=note;
 $('primary').value=a;$('compare').value=b;
 loadRuns();
 $('frame').value=series.findIndex(r=>r[0]>=t);
 render();
}
function loadRuns(){
 series=D.traces[scene][primary()][index()];other=D.traces[scene][compare()][index()];
 last={primary:primary(),compare:compare()};
}
function setFrame(n){
 $('frame').value=Math.min(series.length-1,Math.max(0,n));
 draw();
}
function draw(){
 if(!series.length)return;
 const n=+$('frame').value;
 $('prev').disabled=n===0;$('next').disabled=n===series.length-1;
 $('frameLabel').textContent=`第 ${n+1} / ${series.length} 帧`;
 const a=primary(),b=compare(),f=series[n],g=other[n],cmd=$('cmd').checked;
 const legend=(kind,l)=>`<span><i class="${kind}"></i>${l}</span>`;
 $('legend').innerHTML=legend('',mode==='q'?'主体真值':'零误差')+legend('test',names[a])+legend('base',names[b])+legend('band','命中范围')+(cmd?legend('cmd','主策略命令'):'');
 const svg=$('chart'),W=Math.max(259,Math.round(svg.clientWidth)),H=Math.round(svg.clientHeight);
 const small=W<510,L=small?52:65,R=W-11,T=31,B=H-33,tt=t=>L+(R-L)*t/2000;
 const x=series.map(r=>tt(r[0]));xcoords=x;
 const truth=series.map(r=>mode==='q'?r[1]:0);
 const extract=(arr,k)=>arr.map(r=>mode==='q'?r[k]:r[k]-r[1]);
 const lines=[truth,extract(series,2),extract(other,2)];
 if(cmd)lines.push(extract(series,3));
 const lo=truth.map(q=>q-.004),hi=truth.map(q=>q+.004);
 const values=[...lo,...hi,...lines.flat()];
 let low=Math.min(...values),high=Math.max(...values);
 const margin=Math.max(.002,(high-low)*.12);
 low-=margin;high+=margin;
 const idealStep=(high-low)/(small?4:5),unit=10**Math.floor(Math.log10(idealStep));
 const spacing=unit*[1,2,2.5,5,10].find(m=>m*unit>=idealStep);
 low=Math.floor(low/spacing)*spacing;high=Math.ceil(high/spacing)*spacing;
 const y=q=>B-(B-T)*(q-low)/(high-low);
 const points=arr=>arr.map((q,i)=>`${x[i]},${y(q)}`);
 let markup=`<title>${sceneNames[scene]}沿曝光时刻的${mode==='q'?'虚拟焦位':'焦位误差'}</title>`;
 const line=(x1,y1,x2,y2,c,d='')=>`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-dasharray="${d}"/>`;
 const label=(x,y,s,anchor='middle',c='#506863')=>`<text x="${x}" y="${y}" text-anchor="${anchor}" font-size="${small?10.5:12}" fill="${c}">${s}</text>`;
 const obscured=scene==='occluded'||scene==='distractor';
 if(obscured)markup+=`<rect x="${tt(900)}" y="${T}" width="${tt(1180)-tt(900)}" height="${B-T}" fill="#f8e6d6"/>`+label(tt(1040),19,'遮挡','middle','#a55020');
 if(['stop','switch','reverse'].includes(scene)){
   markup+=line(tt(1000),T,tt(1000),B,'#bc7347','4 3')+label(tt(1000),19,sceneNames[scene],'middle','#a55020');
 }
 markup+=label(1,19,mode==='q'?'焦位 (m⁻¹)':'误差 (m⁻¹)','start');
 for(let j=0;j<=Math.round((high-low)/spacing);j++){
   const v=low+spacing*j, text=Math.abs(v)<1e-8?'0':fmt(v,Math.abs(spacing*1000-Math.round(spacing*1000))>.0001?4:Math.abs(spacing*100-Math.round(spacing*100))>.0001?3:2);
   markup+=line(L,y(v),R,y(v),'#e1e8e2')+label(L-7,y(v)+4,text,'end');
 }
 for(let t=0;t<=2000;t+=500)markup+=label(tt(t),B+21,t, t===2000?'end':'middle');
 markup+=label(R,19,'时间 (ms)','end');
 markup+=`<polygon points="${[...points(lo),...points(hi).reverse()].join(' ')}" fill="#b8e3d5" opacity=".65"/>`;
 const curve=(arr,color,w,dash='')=>`<polyline points="${points(arr).join(' ')}" stroke="${color}" stroke-width="${w}" stroke-dasharray="${dash}" stroke-linejoin="round" fill="none"/>`;
 markup+=curve(truth,'#102d32',1.8);
 if(cmd)markup+=curve(lines[3],'#596f98',1.6,'2 4');
 markup+=curve(lines[2],'#a55020',2.2,'7 4')+curve(lines[1],'#087567',2.3);
 markup+=line(x[n],T,x[n],B,'#637a73','3 3');
 for(const [k,col] of [[2,'#a55020'],[1,'#087567']]){
   lines[k].forEach((v,i)=>{
     const radius=i===n?(k===1?4.5:7.5):(k===1?2.5:3.2);
     markup+=`<circle cx="${x[i]}" cy="${y(v)}" r="${radius}" fill="${k===1?col:'#fffefa'}" stroke="${col}" stroke-width="1.7"/>`;
   });
 }
 markup+=`<rect x="${x[n]-3}" y="${B-3}" width="6" height="6" transform="rotate(45 ${x[n]} ${B})" fill="#102d32"/>`;
 svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.innerHTML=markup;
 const status={hit:'命中',near:'偏近',far:'偏远',hidden:'遮挡，不计分'};
 const matches=series.filter(r=>r[4]==='hit').length,visible=series.filter(r=>r[4]!=='hidden').length;
 const moment= f[6]===null?'首条命令尚未到达':a==='future'?'已知未来轨迹，不能在线实现':`最后有效采样 ${f[5]} ms · 命令到达 ${f[6]} ms`;
 $('inspector').innerHTML=`
 <div class="flex"><strong>${f[0]} ms</strong><span class="${f[4]}">${status[f[4]]}</span></div>
 <div><p class="caption">${names[a]} · 有符号误差 (m⁻¹)</p><div class="large ${f[4]}">${signed(f[2]-f[1],5)}</div></div>
 <div class="facts detail"><span>主体距离</span><span>${fmt(1/f[1],3)} m</span>
 <span>主体焦位</span><span>${fmt(f[1],5)} m⁻¹</span>
 <span>镜头焦位</span><span>${fmt(f[2],5)} m⁻¹</span>
 <span>命令目标</span><span>${fmt(f[3],5)} m⁻¹</span></div>
 <div class="detail"><div class="flex"><span>${names[b]}</span><span class="${g[4]}">${status[g[4]]}</span></div>
 <div class="caption">对照误差 ${signed(g[2]-g[1],5)} m⁻¹</div></div>
 <div class="bottom"><div>本趟主策略命中 ${matches} / ${visible} 张</div><div class="caption">${moment}</div></div>`;
}
function overview(){
 const a=primary(),b=compare(),A=score(a),B=score(b);
 $('explain').textContent=`“${names[a]}”${desc[a]}。“${names[b]}”${desc[b]}。正误差偏近，负误差偏远，容差为 ±0.004 m⁻¹。`;
 $('metrics').innerHTML=`<span>${names[a]} − ${names[b]}</span><strong style="color:${A.hit_pct<B.hit_pct?'var(--rust)':'var(--green)'}">${signed(A.hit_pct-B.hit_pct)} 个百分点</strong><span class="muted">每项 ${A.visible} 次可见曝光，排除 ${A.hidden} 次遮挡 · 仅限速上限 ${pct(A.speed_only_ceiling_pct)}</span>`;
 const tableHeader=['策略','可见命中率','命中 / 可见','偏近','偏远','事件后首张','最长连续失焦','P95 (m⁻¹)'];
 let rows=D.meta.policies.map(p=>{
    const r=score(p);
    return `<tr class="${p===a?'left':p===b?'right':''}"><td>${names[p]}</td>
    <td><div class="rate"><i class="bar"><b style="width:${r.hit_pct}%"></b></i><span>${pct(r.hit_pct)}</span></div></td>
    <td>${r.hits} / ${r.visible}</td><td>${r.near_misses}</td><td>${r.far_misses}</td><td>${pct(r.first_after_event_pct)}</td><td>${r.worst_miss_streak} 张</td><td>${fmt(r.p95_abs_q,5)}</td></tr>`;
 });
 $('scores').innerHTML=table(tableHeader,rows);
 $('takeaway').innerHTML=scenes[scene][1]+`<p class="caption">* 已知未来为非因果参照。事件后首张指急停、转向、换人或遮挡结束后的第一张，无事件时留空。</p>`;
}
function table(titles,rows){return `<thead><tr>${titles.map(t=>'<th>'+t+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody>`}
function render(){draw();overview()}

const scans={
 delay_speed:['处理延迟 × 限速','measure_ms','处理延迟 (ms)','approach','降低处理延迟能缩短预测跨度。把限速降到 0.07 m⁻¹/s，再比较迎面时的理论上限，可以看到执行速度对可行轨迹的约束。'],
 noise:['测量噪声','sigma','噪声 σ (m⁻¹)','static','测量抖动时，估计速度也会抖动。可对照五点拟合和五点预测，观察额外外推对静止和迎面主体的不同影响。'],
 guard_rate:['防误锁门限','guard_rate','变化先验 (m⁻¹/s)','distractor','变化先验越大，允许的突跳越大。分别看“误锁背景”和“主动换人”，可以看到同一个门限面对两种需求时的代价。']
};
let scan='delay_speed';
const unique=xs=>[...new Set(xs)];
function selectScan(s){
 scan=s;
 const available=unique(D.sweep.filter(r=>r.sweep===s).map(r=>r.scene));
 options('scanScene',Object.fromEntries(available.map(c=>[c,sceneNames[c]])),scans[s][3]);
 $('speedLabel').style.display=s==='delay_speed'?'flex':'none';
 plotScan();
}
function plotScan(){
 const [,field,label,,note]=scans[scan];
 const items=D.sweep.filter(r=>r.sweep===scan&&r.scene===$('scanScene').value&&
          (scan!=='delay_speed'||r.vmax===+$('speed').value));
 const policies=unique(items.map(r=>r.policy));
 let rows=unique(items.map(r=>r[field])).map(param=>{
    const group=items.filter(r=>r[field]===param);
    return `<tr><td>${param}</td>`+policies.map(p=>{
      const hit=group.find(r=>r.policy===p).hit_pct;
      return `<td style="background:rgba(8,117,103,${hit*.0015})">${pct(hit)}</td>`;
    }).join('')+`<td>${pct(group[0].speed_only_ceiling_pct)}</td></tr>`;
 });
 $('sweepTable').innerHTML=table([label,...policies.map(p=>names[p]),'仅限速上限'],rows);
 $('sweepNote').textContent=note;
}
const holdouts={
 distractor:['误锁背景','post','恢复可见后','遮挡 80、180、420、600 ms 时，9 组中分别有 9、8、3、0 组改善。16 个平局中双方均未在剩余时间内重新命中。遮挡越久，余下的观察时间也越短。'],
 switch:['主动换人','post','换人后','保持相同门限，真实换人后的 3 组命中率都下降。仅靠距离跳变难以识别用户是否切换了拍摄目标。'],
 approach:['迎面','all','全程','五点预测在 9 个迎面条件中都优于保持测量。最小优势仅 0.54 个百分点，不能据此承诺任何实拍提升。'],
 stop:['急停','first','急停首张','9 组中有 7 组在停止后的第一张表现更差。全程平均值会低估动作突变时的失败。'],
 reverse:['反向','first','转身首张','5 组下降、3 组持平、1 组提高。方向改变会使过去观测得出的趋势短时失效。']
};
function holdView(s){
 const [,metric,windowName,note]=holdouts[s],all=D.holdout.filter(r=>r.scene===s);
 const key=metric+'_delta_pp',deltas=all.map(r=>r[key]).sort((a,b)=>a-b);
 const median=(deltas[Math.floor((deltas.length-1)/2)]+deltas[Math.floor(deltas.length/2)])/2;
 const title=`${names[all[0].test]} − ${names[all[0].base]}，${windowName}`;
 $('holdSummary').innerHTML=`<span>${title}</span><strong style="color:${median<0?'var(--rust)':'var(--green)'}">中位差 ${signed(median)} 个百分点</strong>
 <span class="muted">${all.length} 组 · ${deltas.filter(d=>d>0).length} 升 / ${deltas.filter(d=>d===0).length} 平 / ${deltas.filter(d=>d<0).length} 降</span>`;
 const sigmas=unique(all.map(r=>r.sigma));
 const keyFor=r=>s==='switch'?'静止双目标':s==='distractor'?`${r.speed_m_s} m/s · ${r.occlusion_ms} ms`:`${r.speed_m_s} m/s`;
 const rowLabel=s==='switch'?'条件':s==='distractor'?'步速 · 遮挡':'步速';
 let rows=unique(all.map(keyFor)).map(k=>`<tr><td>${k}</td>`+sigmas.map(sig=>{
   const r=all.find(x=>x.sigma===sig&&keyFor(x)===k);
   const d=r[key],tint=d===0?'#f1f1ee':`rgba(${d>0?'8,117,103':'181,89,39'},${.08+.27*Math.min(1,Math.abs(d)/45)})`;
   return `<td><button aria-label="${k}，噪声 ${sig}，差值 ${signed(d)} 个百分点" style="background:${tint};color:var(--ink)" data-case="${r.case_id}">${signed(d)}</button></td>`;
 }).join('')+'</tr>');
 $('heat').innerHTML=table([rowLabel,...sigmas.map(s=>'σ '+s)],rows);
 function detail(id){
   const r=all.find(x=>x.case_id===id),delta=r[key];
   for(const btn of $('heat').querySelectorAll('button'))btn.setAttribute('aria-pressed',+btn.dataset.case===id);
   const base=r[metric+'_base_pct'],test=r[metric+'_test_pct'],n=r[metric+'_n'];
   const entry=(p,v)=>`<div><div class="flex"><span>${names[p]}</span><b>${pct(v)}</b></div><span class="caption">${Math.round(v*n/100)} / ${n} 次可见曝光</span></div>`;
   $('cell').innerHTML=`<div><div class="caption">${keyFor(r)} · σ ${r.sigma} m⁻¹</div><h3>${windowName}命中率差</h3>
   <strong class="${delta<0?'neg':'pos'}">${signed(delta)} 个百分点</strong></div>
   ${entry(r.test,test)}${entry(r.base,base)}
   <div class="caption">每个条件为 8 个新种子 × 5 种新快门相位。颜色仅表示差值大小和方向。</div>`;
 }
 $('heat').onclick=e=>{const b=e.target.closest('button');if(b)detail(+b.dataset.case)};
 detail(all[0].case_id);
 $('holdNote').textContent=note;
}
options('primary',names,'guard5');options('compare',names,'cv5');
options('seed',D.meta.seed_list,'0');
options('phase',D.meta.shutter_phases_ms.map(p=>p+' ms'),'1');
options('speed',{'0.07':'0.07','0.14':'0.14','0.28':'0.28'},'0.28');
tabs('trace',sceneNames,scene,selectScene);
tabs('plotModes',{q:'虚拟焦位',err:'焦位误差'},mode,m=>{mode=m;draw()});
const labels=map=>Object.fromEntries(Object.entries(map).map(([k,r])=>[k,r[0]]));
tabs('scanTabs',labels(scans),scan,selectScan);
tabs('holdTabs',labels(holdouts),'distractor',holdView);
for(const id of ['primary','compare','seed','phase']){
 $(id).onchange=()=>{
   if(primary()===compare())$(id==='primary'?'compare':'primary').value=last[id];
   loadRuns();render();
 };
}
$('frame').oninput=draw;$('cmd').onchange=draw;
$('prev').onclick=()=>setFrame(+$('frame').value-1);$('next').onclick=()=>setFrame(+$('frame').value+1);
$('chart').onclick=event=>{
 const x=event.clientX-$('chart').getBoundingClientRect().left;
 const distances=xcoords.map(t=>Math.abs(t-x));
 setFrame(distances.indexOf(Math.min(...distances)));
};
$('scanScene').onchange=plotScan;$('speed').onchange=plotScan;
selectScene(scene);selectScan(scan);holdView('distractor');
new ResizeObserver(draw).observe($('chart'));
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
