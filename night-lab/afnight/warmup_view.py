"""One fixed exposure time, four start times. Uses aggregate counts only."""
from pathlib import Path
import csv,json

ROOT=Path(__file__).resolve().parents[1]/'examples/warmup'

def build():
    data={}
    with (ROOT/'summary.csv').open('r',encoding='utf8',newline='') as f:
        for row in csv.DictReader(f):
            if row['mode']=='history':continue
            key='/'.join(row[k] for k in ('phase','k','mode'))
            if key in data:raise ValueError('Duplicate')
            n,v=map(int,(row['shots'],row['visible']))
            pairs=[]
            for size,suffix in ((n,''),(v,'_in')):
                a,b,c=[int(row[field+suffix]) for field in ('lead28','sec56','lead56')]
                if not (0<size<=n and 0<=min(a,b,c)<=max(a,b,c)<=64*size):raise ValueError('Magnitude')
                for value,name in ((a-b,'cross'),(a-c,'same')):
                    if abs(100*value/(64*size)-float(row[name+suffix+'_pp']))>1e-6:raise ValueError('Stored rate')
                pairs.append([size,a,b,c])
            data[key]=pairs
    if len(data)!=32:raise ValueError('Cells')
    for phase in ['early','minus','nominal','plus']:
        for count in (1,3):
            for scope in (0,1):
                if len({data[f'{phase}/{count}/{d}'][scope][0] for d in [0,2,4,8]})!=1:raise ValueError('Matched masks')
    return PAGE.replace('@@DATA@@',json.dumps(data,separators=(',',':')))


PAGE=r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>第一张之前，已经跟了多久？</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.65 system-ui,"Microsoft Yahei",sans-serif;background:#f4f5ef;color:#102e33;font-variant-numeric:tabular-nums}
main,nav,.hero{width:min(1060px,92%);margin:auto}main{padding:20px 0 35px}a{color:#0e6b60;text-underline-offset:3px}
header{background:#102e33;color:#fff}nav{display:flex;gap:10px 20px;align-items:center;flex-wrap:wrap;padding:12px 0;font-size:14px;border-bottom:1px solid #305057}
nav a{color:inherit;text-decoration:none}nav b{margin-right:auto;font-family:Consolas,monospace;letter-spacing:.1em}
.hero{padding:24px 0 28px}h1{font-size:clamp(26px,3.2vw,40px);margin:0 0 9px;line-height:1.38}h2{font-size:20px;margin:0 0 9px}
p{margin:6px 0}section{padding:22px;background:white;border:1px solid #d3ded8;border-radius:10px;margin-bottom:14px}
.row{display:flex;flex-wrap:wrap;gap:12px;align-items:end}
.row label{flex:1;min-width:min(100%,215px);font-size:14px;font-weight:600}
select,button{font:inherit;color:inherit;border:1px solid #b7c9c4;padding:9px 12px;border-radius:5px;background:#fbfcfc;cursor:pointer}
select{display:block;margin-top:5px;width:100%;height:44px}button{font-size:14px;height:44px}button:hover{background:#edf8f2}
figure{margin:4px 0}svg{display:block;max-width:100%;margin:auto}#curve{height:auto;width:100%}
.legend{display:flex;flex-wrap:wrap;gap:8px 20px;justify-content:center;font-size:14px}.legend span{font-weight:600}
.summary{border-left:3px solid #00715c;padding:11px 14px;background:#eaf5ef;border-radius:3px;margin:12px 0}
.sub{font-size:14px;color:#456166}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap;text-align:right;font-size:14px}td,th{padding:10px 12px;border-bottom:1px solid #dbe5df}th{background:#eff3ee}th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:#eff3ee}
.neg{color:#9c411f}.pos{color:#006c5d}.dif{font-weight:700}.controls{margin-bottom:15px}
summary{cursor:pointer;font-weight:600}footer{display:flex;flex-wrap:wrap;gap:12px;font-size:14px}
@media(max-width:600px){section{padding:14px}nav b{width:100%}h2{font-size:18px}.hero{padding:15px 0}main{padding-top:13px}
.legend{gap:3px 14px;justify-content:start}.row{gap:8px}.row label{flex:1 1 125px;min-width:0}.row label:first-child{flex-basis:100%}
table{font-size:13px}td,th{padding:8px}button{width:100%}p{font-size:15px}}
</style></head><body>
<header><nav><b>AF LAB / Z</b><a href="../../index.html">研究首页</a><a href="../../docs/warmup.html">预热实验</a><a href="../transfer/index.html">误差对照</a></nav>
<div class="hero"><h1>第一张之前，已经跟了多久？</h1><p>用 5,010 段行走轨迹，在同一时刻模拟按下快门。把开始跟踪的时间往前挪，看首张能改善多少。</p>
<p>85 mm · f/1.8 · 每秒 7 张 · 独立测距误差 · 相机与镜头均为假设</p></div></header>
<main><section><div class="row controls">
<label>第一张在起算点之后
<select id="phase"><option value="nominal">142.86 ms · 主条件</option><option value="early">80.00 ms</option><option value="minus">111.61 ms</option><option value="plus">174.11 ms</option></select></label>
<label>计算哪些张<select id="count"><option value="1">仅首张</option><option value="3">前三张合计</option></select></label>
<label>计分范围<select id="inside"><option value="0">全部时刻</option><option value="1">水平入画</option></select></label>
<button id="reset">恢复主条件</button></div>
<p id="timeline"></p><p class="sub">以每段开始后 500 ms 为起算点。四个方案的启动时刻分别是段首后 500、375、250、0 ms。每次启动都给准确的初始焦位。改变第一张时刻会同时改变目标位置。</p></section>
<section><h2>几何离焦达标率</h2>
<div class="legend"><span style="color:#006d59">● 慢侧四点提前</span><span style="color:#a34b24">▲ 快侧两点直奔</span><span style="color:#365c91">□ 快侧四点提前</span></div>
<figure><svg id="curve" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="命中率与预热时长，数值详见表格"></svg></figure>
<div class="summary" id="conclusion" aria-live="polite"></div>
<p class="sub" id="denominator"></p><div class="scroll" tabindex="0"><table>
<thead><tr><th>提前启动</th><th>慢 · 四点</th><th>快 · 两点</th><th>快 · 四点</th><th>慢四减快二</th><th>慢四减快四</th></tr></thead><tbody id="table"></tbody>
</table></div>
<p class="sub">最后两列单位为百分点。横轴为提前时长，最后一段跨度是前两段的两倍。连线只帮助比较，未计算中间点。</p>
<details><summary>查看分子和分母</summary><div class="scroll"><table><thead><tr><th>提前启动</th><th>分母</th><th>慢 · 四点</th><th>快 · 两点</th><th>快 · 四点</th></tr></thead><tbody id="raw"></tbody></table></div></details></section>
<section><h2>怎样读这张图</h2>
<p>想单独看限速的影响，请比较绿色圆点与蓝色空心方块。比较橙色三角与绿色圆点时，同时换了速度上限、拟合窗口、提前量和移动方式。</p>
<p>选择 80 ms、仅首张，看最左侧。此时刚启动的系统还没收到第二次读数，三种结果应该完全重合。若水平入画，模型仍允许在画外收到测距值。</p>
<p>每次命中只要求几何弥散圆直径不超过 12 µm。相同轨迹重复 64 轮，不能当作独立实拍。该试验未模拟目标识别、遮挡、焦点切换，也没有测定机身的预热时长。</p></section>
<footer><a href="summary.csv">全部汇总</a><a href="by-run.csv">分场计数</a><a href="../../docs/transfer-prefix.html">短连拍前 12 张</a><a href="../../docs/telemetry.html">镜位记录的局限</a><a href="https://doi.org/10.34735/ped.2009.14">Hermes 数据来源</a></footer></main>
<script>
const data=@@DATA@@,get=id=>document.getElementById(id),timing={nominal:1000/7,early:80,minus:1000/7-31.25,plus:1000/7+31.25};
const pct=x=>x.toFixed(2)+'%',sign=x=>(x<0?'−':x>0?'+':'')+(Math.abs(x)>0&&Math.abs(x)<.005?'<0.005':Math.abs(x).toFixed(2)),fmt=x=>x.toLocaleString('zh-CN');
function draw(){
  const phase=get('phase').value,k=+get('count').value,side=+get('inside').value;
  const delays=[0,125,250,500],times=Array.from({length:k},(_,j)=>500+timing[phase]+j*1000/7);
  get('timeline').textContent='本次计分的曝光时刻在每段开始后 '+times.map(n=>n.toFixed(2)).join('、')+' ms。';
  const values=[0,2,4,8].map(n=>data[phase+'/'+k+'/'+n][side]);
  const point=values.map(([n,...xs])=>xs.map(w=>100*w/(64*n)));
  const svg=get('curve'),w=Math.max(272,svg.parentElement.clientWidth),h=w<500?270:328;
  const left=43,right=24,x=d=>left+d*(w-left-right)/500,y=p=>h-51-p*(h-73)/100;
  svg.setAttribute('viewBox','0 0 '+w+' '+h);
  let image='';
  const label=(a,b,s,anchor='middle')=>'<text x="'+a+'" y="'+b+'" text-anchor="'+anchor+'" fill="#3c575e" font-size="13">'+s+'</text>';
  for(let j=0;j<=100;j+=20){
    image+='<path d="M'+left+' '+y(j)+'H'+(w-right)+'" fill="none" stroke="#cddbd6" stroke-dasharray="'+(j?'3 4':'0')+'"/>'+label(left-7,y(j)+4,j+'%','end')
  }
  for(let d of delays)image+=label(x(d),h-30,d);
  image+=label(w/2,h-6,'比起算点提前多少毫秒开始跟踪');
  for(let arm of [2,1,0]){
    let color=['#006d59','#a34b24','#365c91'][arm];
    image+='<polyline fill="none" stroke="'+color+'" stroke-width="2.6" stroke-dasharray="'+['0','7 4','3 3'][arm]+'" points="'+delays.map((d,j)=>x(d)+','+y(point[j][arm])).join(' ')+'"/>';
  }
  for(let arm of [2,1,0])for(let j=0;j<4;j++){
     let a=x(delays[j]),b=y(point[j][arm]);
     image+=arm===2?'<rect x="'+(a-8)+'" y="'+(b-8)+'" width="16" height="16" stroke="#365c91" stroke-width="2" fill="white"/>':
        arm===1?'<path d="M'+a+' '+(b-7)+'l7 12h-14z" fill="#a34b24"/>':
                '<circle cx="'+a+'" cy="'+b+'" r="4.6" fill="#006d59"/>';
  }
  svg.innerHTML=image;
  const delta=v=>'<td class="dif '+(v<0?'neg':'pos')+'">'+sign(v)+'</td>';
  get('table').innerHTML=point.map(([a,b,c],j)=>'<tr><td>'+delays[j]+' ms</td><td>'+pct(a)+'</td><td>'+pct(b)+'</td><td>'+pct(c)+'</td>'+delta(a-b)+delta(a-c)+'</tr>').join('');
  get('raw').innerHTML=values.map(([n,...xs],j)=>'<tr><td>'+delays[j]+' ms</td><td>'+[64*n,...xs].map(fmt).join('</td><td>')+'</td></tr>').join('');
  let [a,b,c]=point[3];
  get('conclusion').textContent='从起算点才启动，慢侧四点为 '+pct(point[0][0])+'。提前 500 ms 启动后为 '+pct(a)+'。同样提前 500 ms，快侧两点为 '+pct(b)+'，快侧四点为 '+pct(c)+'。两侧同用四点时，慢减快为 '+sign(a-c)+' 个百分点。';
  get('denominator').textContent='各组同一分母。'+fmt(values[0][0])+' 个曝光位置 × 64 轮配对噪声，共 '+fmt(values[0][0]*64)+' 次判断。';
}
get('reset').onclick=()=>{for(let el of document.querySelectorAll('select'))el.selectedIndex=0;draw()};
for(let el of document.querySelectorAll('select'))el.addEventListener('change',draw);
window.addEventListener('resize',draw);draw();
</script></body></html>"""

if __name__=='__main__':
    (ROOT/'index.html').write_text(build(),'utf8',newline='\n')
