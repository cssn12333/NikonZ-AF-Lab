"""Offline rate and phase explorer from derived counts only."""
from pathlib import Path
import json
from .rates import ROOT,read,plan


def build():
    rows={}
    phase={}
    caps=plan()["caps"]
    for row in read(ROOT/"grid.csv"):
        key="/".join(row[k] for k in ("split","fps","lag","mm","aperture"))
        block=rows.setdefault(key,[])
        if row["cap"]!=caps[len(block)]:raise ValueError("Grid order")
        block.append([int(row[k]) for k in
            ("shots","hold","secant","ramp","timed","maximum","visible","hold_in","secant_in","ramp_in","timed_in")])
    for row in read(ROOT/"phase.csv"):
        if (row["cap"],row["policy"]) not in (("0.28","ramp"),("0.56","secant")):continue
        key=row["fps"]+"/"+row["lag"]
        block=phase.setdefault(key,[dict() for _ in range(16)])
        p=block[int(row["shift"])]
        p[row["policy"]]=int(row["hits"])
        p["n"]=int(row["shots"])
        p["ms"]=float(row["shift_ms"])
    if len(rows)!=32 or any(len(z)!=13 for z in rows.values()) or len(phase)!=4:
        raise ValueError("Incomplete data")
    for z in phase.values():
        for q in z:
            if set(q)!={"ramp","secant","ms","n"}:raise ValueError("Incomplete phase")
    return PAGE.replace("@@data@@",json.dumps([rows,phase,caps],separators=(",",":")))


PAGE=r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>速度、预测与曝光 · Nikon Z AF Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif;color:#183738;background:#f4f5f1;font-variant-numeric:tabular-nums}
main,nav{width:min(1140px,92%);margin:auto}nav{display:flex;flex-wrap:wrap;gap:15px;padding:16px 0;align-items:center}
nav b{font-size:15px;letter-spacing:.06em;margin-right:auto}header{background:#123337;color:white}
header a{color:white}a{color:#11665b;text-underline-offset:3px}h1{font-size:clamp(26px,4vw,38px);line-height:1.3;margin:30px 0 12px;letter-spacing:-.03em}
h2{font-size:21px;margin:0 0 11px}p{margin:8px 0 16px}small,.muted{font-size:14px;color:#456364}
.panel{background:white;border:1px solid #d4ded9;border-radius:12px;padding:23px;margin:20px 0}
.filters{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
label{font-size:14px;display:block;color:#355353}
select{display:block;width:100%;color:#123337;background:white;border:1px solid #a5c1ba;padding:9px;font:inherit;border-radius:7px;margin:5px 0 0}
.kpis{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin:20px 0 8px}
.kpis>div{padding:14px;background:#f0f5f1;border-radius:8px;font-size:14px}
.kpis b{display:block;font-size:clamp(20px,3.5vw,32px);font-weight:650;letter-spacing:-.025em;line-height:1.45}
.kpis>div:first-child{background:#dff2e9;color:#085749}.kpis>div:nth-child(2){background:#fbecdc;color:#8e461e}
svg{display:block;max-width:100%;width:100%;height:auto;margin:12px 0 0}
.legend{display:flex;flex-wrap:wrap;gap:8px 16px;font-size:14px;align-items:center;margin:15px 0}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{width:19px;height:4px;border-radius:2px}
details{margin:14px 0}summary{cursor:pointer;color:#11665b}
.scroll{overflow:auto}table{width:100%;empty-cells:show;font-size:15px;border-collapse:collapse;white-space:nowrap;text-align:right}
th,td{padding:7px 9px;border-bottom:1px solid #d5e1dd}
th{text-align:right;background:#eff4f1}td:first-child,th:first-child{text-align:left}.key{background:#e5f4ee}
.note{border-left:4px solid #ca802c;background:#fbf4e6;padding:12px 16px;margin:10px 0 18px;font-size:15px}
#phasebars{display:grid;grid-template-columns:repeat(16,minmax(0,1fr));gap:4px;position:relative;margin:18px 0 24px}
.bar{cursor:pointer;border:0;aspect-ratio:auto;background:linear-gradient(#f1f4f2 49.5%,#9bb1ac 49.5% 50.5%,#f1f4f2 50.5%);position:relative;height:145px;padding:0;min-width:0;border-radius:3px}
.bar span{font-size:13px;position:absolute;top:100%;left:50%;transform:translateX(-50%);color:#385955}
.bar em{display:block;position:absolute;width:100%;left:0}
button[aria-pressed="true"]{outline:2px solid #183738;outline-offset:1px}button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #3779ad;outline-offset:2px}
footer{margin:18px 0 42px}footer a{display:inline-block;margin-right:16px}
@media(max-width:720px){.panel{padding:12px}.filters{grid-template-columns:1fr 1fr;gap:10px}nav{font-size:14px}nav b{width:100%}.kpis{grid-template-columns:1fr 1fr;gap:6px}.kpis div{padding:9px}.kpis div:last-child{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:3px 10px;align-items:center}.kpis b{font-size:21px}#phasebars{gap:3px}.bar span{font-size:11px}}
</style></head><body><header><nav><b>NIKON Z　/　AF LAB</b>
<a href="../../index.html">研究首页</a><a href="../../docs/rates.html">方法与反例</a><a href="grid.csv">汇总表</a></nav></header>
<main><h1>速度加倍，照片就更容易拍清吗？</h1>
<p>把记录的行走轨迹交给四种控制方法。速度限制作用于对焦距离的倒数。每次曝光只检查几何离焦直径是否在 12 µm 以内。镜头和相机为假设，结果不代表某台设备。</p>
<section class="panel"><h2>01　换速度，也换指令</h2>
<div class="filters" id="options">
<label>轨迹<select id="split"><option value="additional">追加 36 段</option><option value="reference">原始 36 段</option></select></label>
<label>焦距与光圈<select id="design"><option value="85/1.8">85 mm · f/1.8</option><option value="85/4">85 mm · f/4</option><option value="35/1.8">35 mm · f/1.8</option><option value="35/4">35 mm · f/4</option></select></label>
<label>每秒张数<select id="fps"><option>7</option><option>8</option></select></label>
<label>延迟（毫秒）<select id="lag"><option>30</option><option>80</option></select></label>
<label>左侧方法<select id="one"><option value="3">匀速走完</option><option value="2">直奔终点</option><option value="4">对齐曝光</option><option value="1">保持读数</option></select></label>
<label>右侧方法<select id="two"><option value="2">直奔终点</option><option value="3">匀速走完</option><option value="4">对齐曝光</option><option value="1">保持读数</option></select></label>
<label>左侧与右侧限速（m⁻¹/s）<select id="pair"><option value="3/7">0.28 对 0.56</option><option value="3/3">均为 0.28</option><option value="7/7">均为 0.56</option><option value="1/3">0.14 对 0.28</option><option value="7/10">0.56 对 1.12</option></select></label>
<label>计数口径<select id="mask"><option value="0">所有曝光</option><option value="6">水平入画</option></select></label>
</div>
<div class="kpis" aria-live="polite"><div id="a"></div><div id="b"></div><div id="gap"></div></div>
<p class="muted" id="den"></p>
<div class="legend" id="legend"></div><div id="plot"></div>
<p class="muted">横轴按比例加倍。圆圈标出两栏的选择。横向画外仍提供理想读数，仅入画时计分的曲线没有另算全知上限。</p>
<details><summary>查看每档命中张数</summary><div class="scroll" tabindex="0"><table id="details"></table></div></details>
<p class="note">先把右侧也改为“匀速走完”。再只换成“对齐曝光”。比较同一算法时能看到单独改变速度的影响。两项一起改时，差异不能单归给马达。</p>
<p><b>保持读数</b>追最新的测量值。<b>直奔终点</b>以最大速度去下一次收到测量时的预计位置，早到就停。<b>匀速走完</b>去同一个位置，用满这段时间。<b>对齐曝光</b>若中间会拍照，把目标改为预计曝光位置。<b>全知上限</b>提前知道全部轨迹。</p></section>
<section class="panel"><h2>02　只把曝光时间往后挪</h2>
<p>这项事后检查只跟随上面的每秒张数和延迟。固定追加 36 段、85 mm f/1.8、全部曝光，用 0.28 的匀速走完减 0.56 的直奔终点。每段截到 16 种时序都有的相同张数。</p>
<p id="phaseinfo"></p>
<div class="legend"><span><i style="background:#087456"></i>慢速匀速走完多中</span><span><i style="background:#b55823"></i>快速直奔终点多中</span></div>
<div id="phasebars"></div>
<small>点一个柱子查看差值。编号 0–15，每格推迟 3.90625 毫秒。高度按当前组最大绝对差缩放。</small>
<p id="phaseval" aria-live="polite"></p>
<p class="note">运动记录每 62.5 毫秒才有一次。模型在这之间用直线插值。偏移量只是改变曝光与输入的相对节拍，不能视作机身曝光延迟或快门速度。</p>
</section>
<footer><a href="phase.csv">时序表</a><a href="pairs.csv">成对比较</a><a href="edges.csv">相邻档位</a><a href="plan.json">事先约定</a><a href="../../docs/reachable-data.html">行走数据来源</a></footer>
</main>
<script>
const [grid,phase,caps]=@@data@@, get=id=>document.getElementById(id), val=id=>get(id).value;
const labels=['','保持读数','直奔终点','匀速走完','对齐曝光','全知上限'];
const ink=['','#746586','#b55823','#087456','#245f9e','#62716a'];
const signed=(v,d=0)=>(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(d);
let active=0;
function draw(){
 const key=[val('split'),val('fps'),val('lag'),val('design')].join('/'), rows=grid[key];
 const [a,b]=val('pair').split('/').map(Number), i=+val('one'), j=+val('two'),m=+val('mask');
 const n=rows[0][m], x=rows[a][i+m],y=rows[b][j+m];
 const dark=['','#4e3962','#853800','#07523b','#173f73'];
 for(let [which,k] of [['a',i],['b',j]]){get(which).style.color=dark[k];get(which).style.background=ink[k]+'19'}
 const display=(idx,method,v)=>labels[method]+' · '+caps[idx]+'<b>'+v+' / '+n+'</b>'+(100*v/n).toFixed(2)+'%';
 get('a').innerHTML=display(a,i,x);get('b').innerHTML=display(b,j,y);
 get('gap').innerHTML='左侧减右侧<b>'+signed(x-y)+' 张</b>'+signed(100*(x-y)/n,2)+' 个百分点';
 get('den').textContent='参考分母为 '+rows[0][0]+' 次曝光，其中 '+rows[0][6]+' 次的目标点水平入画。';
 const series=m?[1,2,3,4]:[1,2,3,4,5];
 get('legend').innerHTML=series.map(k=>'<span><i style="background:'+ink[k]+'"></i>'+labels[k]+'</span>').join('');
 const W=Math.max(296,get('plot').clientWidth),H=W<570?280:335,l=43,r=W-20;
 const X=t=>l+(r-l)*Math.log2(+caps[t]/.07)/5;
 const Y=v=>14+(H-70)*(1-v/n);
 let body='<svg role="img" aria-label="速度与模型命中率，数值可在下表查看" viewBox="0 0 '+W+' '+H+'">';
 function text(px,py,txt,anchor='middle'){body+='<text x="'+px+'" y="'+py+'" fill="#324f54" font-size="12" text-anchor="'+anchor+'">'+txt+'</text>'}
 for(let p=0;p<=100;p+=25){
    let yy=Y(n*p/100);body+='<path d="M'+l+' '+yy+'H'+r+'" stroke="#dce3df"/>';
    text(l-5,yy+4,p+'%','end');
 }
 for(let t of [0,1,3,7,10,12])text(X(t),H-36,caps[t]);
 text((l+r)/2,H-10,'虚拟焦位限速（m⁻¹/s）');
 for(let k of series){
    let d=rows.map((row,t)=>(t?'L':'M')+X(t)+' '+Y(row[k+m])).join('');
    body+='<path fill="none" stroke="'+ink[k]+'" stroke-width="2.6" d="'+d+'" '+(k===5?'stroke-dasharray="5 4"':'')+'/>';
 }
 for(let [t,k,sz] of [[a,i,7],[b,j,4]]){
    body+='<circle fill="#fff" cx="'+X(t)+'" cy="'+Y(rows[t][k+m])+'" r="'+sz+'" stroke="'+ink[k]+'" stroke-width="2.6"/>';
 }
 get('plot').innerHTML=body+'</svg>';
 get('details').innerHTML='<thead><tr><th>限速</th>'+series.map(k=>'<th>'+labels[k]+'</th>').join('')+'</tr></thead><tbody>'+
 rows.map((row,t)=>'<tr class="'+(t===a||t===b?'key':'')+'"><td>'+caps[t]+'</td>'+series.map(k=>'<td>'+row[k+m]+'</td>').join('')+'</tr>').join('')+'</tbody>';
}
function bars(){
 let rows=phase[val('fps')+'/'+val('lag')], diff=rows.map(p=>p.ramp-p.secant), span=Math.max(...diff.map(Math.abs),1);
 get('phaseinfo').textContent=val('fps')+' 张/秒 · '+val('lag')+' ms。'+diff.filter(v=>v>0).length+' 档慢侧多中，'+diff.filter(v=>v<0).length+' 档快侧多中。每档 '+rows[0].n+' 次曝光。';
 let root=get('phasebars');root.replaceChildren();
 function choose(i){
    active=i;Array.from(root.children).forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
    let x=rows[i];get('phaseval').textContent='第 '+i+' 档 · 推迟 '+x.ms+' ms，慢侧 '+x.ramp+' 张，快侧 '+x.secant+' 张，差 '+signed(diff[i])+' 张。';
 }
 diff.forEach((v,i)=>{
    let button=document.createElement('button');button.className='bar';button.type='button';button.onclick=()=>choose(i);
    button.setAttribute('aria-label','第 '+i+' 档，差 '+signed(v)+' 张');
    button.innerHTML='<em style="'+(v>=0?'bottom:50%;background:#087456':'top:50%;background:#b55823')+';height:'+(46*Math.abs(v)/span)+'%"></em><span>'+i+'</span>';
    root.append(button)
 });choose(active)
}
get('options').addEventListener('change',()=>{draw();bars()});window.addEventListener('resize',draw);draw();bars();
</script></body></html>"""

if __name__=="__main__":
    (ROOT/"index.html").write_text(build(),encoding="utf8",newline="\n")
