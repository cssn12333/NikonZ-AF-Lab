"""A self-contained view of only aggregate motion-replay counts."""
import json
from . import transfer as t


def build():
    grid={}
    segments=json.loads((t.ROOT/"summary.json").read_text("utf8"))["full"]["trajectories"]
    for row in t.lead.l.g.read(t.ROOT/"grid.csv"):
        k="/".join(row[q] for q in ("fps","delay","mm","aperture","tau_ms","noise"))
        case=grid.setdefault(k,{"n":[int(row[q]) for q in ("shots","visible","draws")]})
        case[row["cap"]+row["policy"]]=[int(row[q]) for q in ("hit","hit_in","first")]
    if len(grid)!=192 or {len(x) for x in grid.values()}!={11}:raise ValueError("Grid coverage")
    return HTML.replace("@@values@@",json.dumps(grid,separators=(",",":"))).replace("@@segments@@",str(segments))


HTML=r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>预测能补多少速度差 · 25 场行走轨迹</title><style>
*{box-sizing:border-box}
body{background:#f3f5f0;color:#153337;margin:0;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
header{background:#102e33;color:white}nav,main,.lead{width:min(1120px,92%);margin:auto}
nav{display:flex;align-items:center;gap:16px;flex-wrap:wrap;padding:16px 0;border-bottom:1px solid #284b50}
nav b{margin-right:auto;font:600 16px Consolas,monospace;letter-spacing:.05em}
a{color:#086456;text-underline-offset:4px}nav a{color:white;text-decoration:none;font-size:14px}
.lead{padding:22px 0 25px}.lead span{font-size:14px;color:#a9e5be;letter-spacing:.065em}h1{font-size:clamp(28px,4vw,38px);line-height:1.28;letter-spacing:-.04em;margin:8px 0}
h2{font-size:21px;margin:0 0 8px;letter-spacing:-.01em}.lead p{max-width:930px;color:#e0ebe7;font-size:15px;margin:4px 0}
section{padding:21px;background:white;border:1px solid #d1dfd8;border-radius:12px;margin:18px 0}
p{margin:8px 0 12px}small,.hint{font-size:14px;color:#45605e}.hint{margin-top:2px}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
label{font-size:14px;display:block}button,select{color:#153337;border:1px solid #aac1b6;border-radius:7px;background:white;padding:9px 11px;font:inherit;cursor:pointer}
select{display:block;width:100%;margin-top:5px}button[aria-pressed=true]{color:white;background:#18594e;border-color:#18594e}button:focus-visible,select:focus-visible{outline:3px solid #3486ad;outline-offset:2px}
.picks{display:flex;gap:8px;flex-wrap:wrap;margin:15px 0 5px;font-size:14px}
#reset{margin-left:auto;background:#f4f5ef}
.deck{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px;margin:13px 0 19px}
.tile{background:#f3f5ef;padding:13px 16px;border-radius:9px;font-size:14px;border:2px solid transparent}
.tile strong{display:block;font-size:clamp(24px,3vw,31px);font-weight:600;margin:5px 0;line-height:1.15;letter-spacing:-.025em}
.tile small{display:block}.tile.on{border-color:#1a6961;background:#f2f8f6}
.pos{color:#03624d}.neg{color:#964018}
.emphasis{padding:12px 14px;background:#f7f1df;border-radius:8px;line-height:1.65;font-size:15px}
.row{display:grid;grid-template-columns:134px minmax(0,1fr) 75px;align-items:center;gap:12px;margin:6px 0}
.row span{font-size:15px}.row b{text-align:right;font-size:16px}
.track{position:relative;background:#edf1ee;height:23px;border-radius:3px;overflow:hidden}
.track em{display:block;height:100%}.track i{position:absolute;top:0;bottom:0;width:1px;background:#fff9}
.chart h3{font-size:15px;margin:15px 0 6px}
.chart h3 small{font-weight:400;margin-left:11px}
.chart{display:grid;grid-template-columns:1fr 1fr;column-gap:30px}
.scroll{overflow:auto}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:15px;text-align:right}td,th{border-bottom:1px solid #dbe3df;padding:9px}th{background:#edf3ef}
td:first-child,th:first-child{text-align:left}footer{margin:18px 0 38px}footer a{display:inline-block;margin-right:14px}
details{margin:13px 0}summary{cursor:pointer;color:#065b51}
@media(max-width:960px){.chart{grid-template-columns:1fr}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:680px){nav b{width:100%}nav{gap:10px 17px}.lead{padding:20px 0}section{padding:14px}.deck{grid-template-columns:1fr;gap:6px}
.tile{padding:8px 10px;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center}.tile strong{font-size:23px}.tile small{grid-column:1/-1}#reset{margin-left:0}.row{grid-template-columns:110px minmax(0,1fr) 59px;gap:5px}.row span,.row b{font-size:14px}.grid{gap:8px}select{padding:8px 5px}}
</style></head><body><header>
<nav><b>AF LAB / Z</b><a href="../../index.html">研究首页</a><a href="../../docs/transfer.html">核查报告</a><a href="../rates/index.html">速度曲线</a></nav>
<div class="lead"><span>25 场行走记录 · 5,010 段 · 192 种设置</span><h1>预测能补多少速度差？</h1>
<p>轨迹来自 Hermes 走廊实验。相机和镜头是模型，曝光时只判几何离焦直径是否在 12 µm 内。每秒改变 0.28 或 0.56 倒数米是设定的限速，不能对应到实际马达型号。</p></div></header>
<main><section><h2>换一个条件，检查差值是否还在</h2>
<div class="grid" id="knobs">
<label>焦距和光圈<select id="optics"><option value="85/1.8">85 mm · f/1.8</option><option value="85/4">85 mm · f/4</option><option value="35/1.8">35 mm · f/1.8</option><option value="35/4">35 mm · f/4</option></select></label>
<label>连拍节拍<select id="fps"><option value="7">每秒 7 张</option><option value="8">每秒 8 张</option></select></label>
<label>测距读数延迟<select id="delay"><option value="30">30 ms</option><option value="80">80 ms</option></select></label>
<label>一阶响应时间常数<select id="tau"><option value="31.25">31.25 ms</option><option value="0">0 ms</option><option value="15.625">15.625 ms</option><option value="62.5">62.5 ms</option></select></label>
<label>慢侧方法<select id="slow"></select></label><label>快侧方法<select id="fast"></select></label>
<label>计入哪些曝光<select id="frame"><option value="all">全部</option><option value="first">仅各段首张</option><option value="rest">仅后续</option><option value="inside">仅水平入画</option></select></label>
<label>下方图表的误差<select id="err"><option value="iid">各次独立</option><option value="ar85">前后相关</option><option value="exact">无噪声</option></select></label></div>
<div class="picks"><button id="same">两侧都用四点提前</button><button id="initial">只看首张</button><button id="after">只看后续</button><button id="reset">恢复主比较</button></div>
</section>
<section><h2>慢侧减快侧，单位为百分点</h2>
<p class="hint">正值表示慢侧命中较多。下面三组使用相同轨迹和曝光时刻，只改测距误差。边框对应下方图表。</p>
<div class="deck" id="cards" aria-live="polite"></div>
<p id="verdict" class="emphasis"></p>
<p id="sample" class="hint"></p>
<h2>同一条件下，把两边的方法都列出来</h2>
<div class="chart" id="chart"></div>
<p class="hint">横条取 0 到 100%，白线每 25 个百分点一格。两点直奔以最快允许速度前往预测目标，其余方法匀速走完。四点表示最多用最近四次测距，提前量固定为 31.25 ms。</p>
<details><summary>核对各自的分子、分母和百分比</summary><div class="scroll" tabindex="0"><table><thead><tr><th>限速和方法</th><th>命中次数</th><th>模拟总次数</th><th>命中率</th></tr></thead><tbody id="numbers"></tbody></table></div></details></section>
<section><h2>这个模型省略了什么</h2>
<p>首个位置准确，之后每秒测 16 次。两组有噪声条件的标准差均为 0.0015 m⁻¹，前后相关的一组把相邻相关系数设为 0.85。实际相机的误差、滞后和速度没有测过。失去主体、遮挡、快门抖动和镜头换向不在这个模型里。</p>
<p>资料清单另有三场未收录在原始压缩包，缺失场次没有补数。不能把每场的重复计算当成更多人的实拍照片。</p></section>
<footer><a href="primary.csv">分场主结果</a><a href="grid.csv">完整计数</a><a href="sensitivity.csv">敏感性</a><a href="../../docs/lead.html">算法细节</a><a href="https://doi.org/10.34735/ped.2009.14">Hermes 数据来源</a></footer>
</main><script>
const grid=@@values@@,segments=@@segments@@;
const get=id=>document.getElementById(id),val=id=>get(id).value;
const methods={secant:'两点直奔',ramp:'两点匀速',fit4:'四点拟合',lead2:'两点提前',lead4:'四点提前'};
const noises={iid:'独立误差',ar85:'相关误差',exact:'无噪声'};
const pretty=x=>x.toLocaleString('zh-CN'), signed=x=>(x>0?'+':x<0?'−':'')+(Math.abs(x)>0 && Math.abs(x)<.005?'<0.005':Math.abs(x).toFixed(2));
for(let id of ['slow','fast'])for(let [key,name] of Object.entries(methods))get(id).add(new Option(name,key));
function numbers(entry,policy){
 const [total,inside,reps]=entry.n, [all,seen,first]=entry[policy];
 const [a,b]={all:[all,total],inside:[seen,inside],first:[first,segments],rest:[all-first,total-segments]}[val('frame')];
 return {hit:a,n:b*reps,pct:100*a/(b*reps),samples:b,reps}
}
function plot(){
 let base=[val('fps'),val('delay'),val('optics'),val('tau')].join('/')+'/';
 let lines='',gaps=[],scope=val('frame');
 for(let [key,title] of Object.entries(noises)){
    let item=grid[base+key], a=numbers(item,'0.28'+val('slow')), b=numbers(item,'0.56'+val('fast'));
    let d=a.pct-b.pct;gaps.push(d);
    lines+='<div class="tile '+(key===val('err')?'on':'')+'"><span>'+title+'</span><strong class="'+(d<0?'neg':'pos')+'">'+signed(d)+'</strong><small>慢 '+a.pct.toFixed(2)+'%　快 '+b.pct.toFixed(2)+'%</small></div>';
 }
 get('cards').innerHTML=lines;
 const x=grid[base+val('err')],a=numbers(x,'0.28'+val('slow')), b=numbers(x,'0.56'+val('fast'));
 const old=numbers(x,'0.28'+val('fast')),equal=numbers(x,'0.56'+val('slow'));
 const first=methods[val('slow')], second=methods[val('fast')];
 let result='两侧同用“'+first+'”时，慢侧减快侧为 '+signed(a.pct-equal.pct)+' 个百分点。';
 if(val('slow')!==val('fast')){
   result='原先两侧都用“'+second+'”时，慢侧减快侧为 '+signed(old.pct-b.pct)+'。只把慢侧换成“'+first+'”，差值为 '+signed(a.pct-b.pct)+'。'+result;
 }
 get('verdict').textContent=noises[val('err')]+'　'+result;
 get('sample').textContent='每轮计入 '+pretty(a.samples)+' 个曝光位置，重复 '+a.reps+' 轮。'+(scope==='inside'?'入画仅限水平方向，画外仍有测量。':'未剔除水平出画时刻。')+(scope==='first'?'首张位于起始约 '+(1000/Number(val('fps'))).toFixed(1)+' ms 后。':'');
 let graph='',body='';
 for(let [cap,title,ink] of [['0.28','慢侧','#16685c'],['0.56','快侧','#315f86']]){
    graph+='<div><h3>'+title+'<small>'+cap+' m⁻¹/s</small></h3>';
    for(let [k,name] of Object.entries(methods)){
       const p=numbers(x,cap+k), sel=k===val(cap==='0.28'?'slow':'fast');
       const mark=(sel?'● ':'')+name;
       graph+='<div class="row"><span>'+mark+'</span><div class="track"><em style="background:'+ink+';width:'+p.pct+'%;opacity:'+(sel?'1':'.57')+'"></em><i style="left:25%"></i><i style="left:50%"></i><i style="left:75%"></i></div><b>'+p.pct.toFixed(2)+'%</b></div>';
       body+='<tr><td>'+cap+' · '+mark+'</td><td>'+pretty(p.hit)+'</td><td>'+pretty(p.n)+'</td><td>'+p.pct.toFixed(4)+'%</td></tr>';
    }
    graph+='</div>';
 }
 get('chart').innerHTML=graph;get('numbers').innerHTML=body
}
function reset(){
 for(let node of document.querySelectorAll('select'))node.selectedIndex=0;
 get('slow').value='lead4';plot()
}
get('initial').onclick=()=>{get('frame').value='first';plot()};
get('after').onclick=()=>{get('frame').value='rest';plot()};
get('same').onclick=()=>{get('slow').value='lead4';get('fast').value='lead4';plot()};
get('reset').onclick=reset;get('knobs').addEventListener('change',plot);reset();
</script></body></html>"""

if __name__=="__main__":
    (t.ROOT/"index.html").write_text(build(),encoding="utf8",newline="\n")
