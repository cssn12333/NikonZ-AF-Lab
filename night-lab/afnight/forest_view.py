"""Build a portable self-contained summary of published detector geometry."""
from pathlib import Path
import csv, json

ROOT=Path(__file__).resolve().parents[1]/'examples/forest'


def build():
    def load(key):
        with (ROOT/(key+'.csv')).open(encoding='utf8') as f:
            return [{k:(v if k=='scope' else float(v) if v else None) for k,v in row.items()} for row in csv.DictReader(f)]
    data={k:load(k) for k in ['guidance','radii','uncertainty']}
    raw=json.dumps(data,separators=(',',':')).replace('<',r'\u003c')
    return PAGE.replace('%%DATA%%',raw)


PAGE=r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>一个绿框有几种分母 · AF Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;background:#f4f4f0;color:#162b32;font-variant-numeric:tabular-nums}main,nav{width:min(94%,1050px);margin:auto}nav,.row,.legend,.choices{display:flex;align-items:center;flex-wrap:wrap;gap:12px 16px}nav,.row{justify-content:space-between}nav{padding:18px 0;border-bottom:1px solid #bdccc6;font-size:14px}nav b{font:700 14px Consolas,monospace;letter-spacing:2px;margin-right:auto}a{color:#075f5b;text-underline-offset:4px}main{padding:28px 0 48px}
h1,h2,p,h3{margin:0}h1{font-size:clamp(26px,3.5vw,39px);line-height:1.3;letter-spacing:-.6px}h2{font-size:19px}p{margin-top:6px;color:#435a60}h3{font-size:15px;font-weight:550}.note{font-size:14px;line-height:1.6}.choices{gap:6px;margin:20px 0}button,select{color:#183238;font:inherit;background:#fff;border:1px solid #c1ceca;border-radius:6px;padding:8px 12px;cursor:pointer;font-size:15px}
button:hover,button[aria-pressed=true]{background:#164646;color:white;border-color:#164646}
section{background:white;border:1px solid #d0dcda;border-radius:12px;margin:14px 0;padding:22px}
.shell{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(240px,1fr);gap:16px}.shell section{margin:0}
.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}.metric{padding-left:15px;border-left:3px solid #27897a}.metric:nth-child(2){border-color:#a75b1c}.metric:nth-child(3){border-color:#52719c}.metric b{font-size:clamp(27px,3.1vw,36px)}small{font-weight:500;font-size:15px;color:#51636b}.metric p{font-size:14px}
#bar{display:flex;border-radius:5px;overflow:hidden;margin:22px 0 14px;background:#eef1ee;height:47px}.slice{display:flex;justify-content:center;align-items:center;background:var(--k);color:#fff;font-weight:600;white-space:nowrap;overflow:hidden}
.legend span{display:flex;gap:6px;align-items:center;font-size:14px}.legend i{width:12px;height:12px;border-radius:2px;background:var(--k)}.badge{font-size:12px;letter-spacing:.4px;padding:4px 8px;color:#236157;background:#e5f0e9;border-radius:4px}input[type=range]{width:100%;accent-color:#16776a;margin:12px 0;height:24px}
output{font-size:24px;font-weight:650;line-height:1.5}.rule{padding:13px 0 0;margin-top:13px;border-top:1px solid #d4e0dc}
#range{margin-top:19px;background:#18383b;color:white;padding:16px 18px;border-radius:9px}#range p{color:#d3e9e2}.axis{display:flex;justify-content:space-between;color:#54696d;font-size:13px}
#rows{display:grid;grid-template-columns:minmax(96px,150px) 1fr minmax(60px,110px);gap:14px 12px;margin-top:18px;align-items:center}
.track{height:18px;border-radius:2px;background:#e7ece9}.fill{height:100%;background:#10776d;border-radius:2px}.number{text-align:right;font-weight:650}.kpi{font-size:33px;color:#116158}.label{font:600 13px Consolas,monospace;color:#587073;letter-spacing:1.2px}
@media(max-width:720px){.shell{grid-template-columns:1fr}.metrics{grid-template-columns:1fr;gap:17px}.metric{display:grid;grid-template-columns:1fr auto;align-items:center;gap:2px 9px}.metric p{grid-column:1/-1;margin:0}section{padding:16px}.row,nav{gap:9px}.choices button{font-size:13px;padding:7px}#rows{font-size:13px;grid-template-columns:89px 1fr 62px;gap:11px 7px}nav b{width:100%}body{font-size:15px}main{padding-top:19px}.legend{gap:6px 12px}}
</style></head>
<body><nav><b>AF LAB / BIRD 1000</b><a href="../../index.html">研究首页</a><a href="../../docs/forest.html">复算与限制</a><a href="../eye-review/index.html">无提示练习</a></nav>
<main><div class="label">Z8　·　384 × 256　/　公开候选复算</div>
<h1>选中鸟，离选中眼睛还有多远？</h1>
<p>主选落在鸟身框内就可能得到几何支持。只有先选了眼、又靠近人工确认的眼位置，才计入这里的眼命中。</p>
<div class="choices" id="tabs" aria-label="数据范围"></div>
<section class="metrics" id="metrics"></section>
<div class="shell"><section>
<div class="row"><h2>有眼标注的照片</h2><span class="badge" id="frame"></span></div>
<p class="note">先固定这批照片。下面改变眼中心间距离的容许值。原始比较用 4 px。</p>
<div id="bar"></div><div class="legend" id="legend"></div>
<div class="rule"><div class="row"><label for="radius">眼中心容差</label><output id="distance"></output></div>
<input type="range" min="0" max="7" step="1" value="4" id="radius"><div class="axis"><span>仅重合点</span><span>最大 8 px</span></div>
<p id="sentence" aria-live="polite"></p></div>
<div class="rule"><h3>再看全部候选</h3><p class="note" id="f1"></p></div>
</section>
<section><h2>参考点本身会不会偏？</h2><p class="note">固定 4 px 判据，允许每个参考眼点独立移到相邻区域。下方显示最少、最多能有几次命中。</p>
<div class="row rule"><label for="epsilon">允许移动</label><select id="epsilon"><option value="0">0 px</option><option value="1">1 px</option><option value="2" selected>2 px</option><option value="4">4 px</option></select></div>
<div id="range"><output id="interval"></output><p class="note" id="meaning"></p></div>
<p class="note rule" id="same"></p><p class="note">该范围只覆盖几何扰动。漏标眼、选错个体或看到原厂候选后保留原框的影响仍待独立复核。</p>
</section></div>
<section><h2>换一组照片，结论会变吗？</h2><p class="note">各组独立计算有眼标注时的主选眼命中比例，随左上容差更新。后两行是常规组的两个来源，不能和常规组再相加。</p><div id="rows"></div></section>
<p class="note">来源为 <a href="https://github.com/aoyukkk/forest-bird-af/tree/e448bc11ad3d65b71c721482e33cc94fafb5ab5b/benchmark/1000">forest-bird-af contributors，2026</a> 的公开标注与原厂离线候选，元数据采用 CC BY 4.0。这里重算的是几何对应，不能判断实际焦面、曝光瞬间人眼清晰率或机内绿框。</p>
</main><script>
const D=%%DATA%%;
const $=id=>document.getElementById(id),T=(tag,t,c)=>{let e=document.createElement(tag);e.textContent=t;if(c)e.className=c;return e},fmt=v=>v.toFixed(2)+"%";
const keys={pooled:"合计",hard:"难例",ordinary:"常规","local-photo":"常规 · 本地",NABirds:"常规 · NABirds"},rads=[0,1,2,3,4,5,6,8];
let scope="pooled";
for(const [id,name] of Object.entries(keys)){let b=T("button",name);b.dataset.key=id;b.onclick=()=>{scope=id;draw()};$("tabs").append(b)}
function draw(){
const g=D.guidance.find(x=>x.scope===scope),r=rads[+$("radius").value],v=D.radii.find(x=>x.radius===r&&x.scope===scope),e=D.uncertainty.find(x=>x.epsilon===+$("epsilon").value&&x.scope===scope);
for(const b of $("tabs").children)b.setAttribute("aria-pressed",b.dataset.key===scope);
$("metrics").replaceChildren();
const labeled=g.labelled_eye_frames, n=g.selected_eyes-g.eye_selected_unassessed-g.selected_eye_on_absent;
for(const [title,a,b,desc] of [["有几何支持",g.supported,g.present,"分母为有鸟的输入。按原先 4 px 口径。"],["主选眼命中",v.selected_hits,labeled,"分母为有眼标注的输入。"],["已选眼且可核实",v.selected_hits,n,"另有 "+g.eye_selected_unassessed+" 次选眼无法核实。"]]){
let item=T("div","","metric"),val=T("b",a+" ");val.append(T("small"," / "+b));item.append(T("h3",title),val,T("p",desc));$("metrics").append(item)}
$("frame").textContent=labeled+" 张";$("bar").replaceChildren();$("legend").replaceChildren();
for(const [label,count,color] of [["原框完全相同",g.same_rect,"#116b62"],["其他命中",v.selected_hits-g.same_rect,"#4766a3"],["超出容差",n-v.selected_hits,"#ae5721"],["未选眼",g.labelled_eye_not_selected,"#697c81"]]){
let s=T("div",count/labeled>.09?count:"","slice");s.style.setProperty("--k",color);s.style.width=count/labeled*100+"%";$("bar").append(s);
let l=T("span",""),i=T("i","");i.style.setProperty("--k",color);l.append(i,label+" "+count);$("legend").append(l)}
$("distance").textContent=r+" px";$("radius").setAttribute("aria-valuetext",r+" px");$("sentence").textContent="按 "+r+" px，有眼标注时的命中率为 "+fmt(v.labelled_hit_pct)+"。"+(scope==="hard"?"对 "+v.hard_groups+" 个有眼标注的关联组等权后为 "+fmt(v.group_pct)+"。":"");
$("f1").textContent="允许同图多个眼候选作一对一匹配，可配对 "+v.tp+" 个，多出 "+v.fp+" 个，漏掉 "+v.fn+" 个，眼检测 F1 为 "+fmt(v.f1_pct)+"。";
$("interval").textContent=e.hits_lower+"–"+e.hits_upper+" / "+labeled;$("meaning").textContent="共 "+e.uncertain+" 张可能跨过判定线。范围来自允许的位置移动，没有假定其概率。";
$("same").textContent="按原有 4 px，在 "+g.labelled_eye_hit_4px+" 次主选眼命中中，"+g.same_rect+" 次眼框四个坐标与原厂候选完全相同。";
$("rows").replaceChildren();
for(const id of ["hard","ordinary","local-photo","NABirds"]){let q=D.radii.find(x=>x.scope===id&&x.radius===r);
let el=T("div","","track"),bar=T("div","","fill");bar.style.width=q.labelled_hit_pct+"%";el.append(bar);
$("rows").append(T("span",keys[id]),el,T("span",fmt(q.labelled_hit_pct),"number"))}
}
$("radius").oninput=$("epsilon").onchange=draw;draw();
</script></body></html>
"""

if __name__=='__main__':
    (ROOT/'explore.html').write_text(build(),'utf8',newline='\n')
