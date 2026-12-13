"""Generate an offline, accessible mosaic row explorer from aggregate tables only."""
from pathlib import Path
import csv,json

HERE=Path(__file__).resolve().parents[1]/'examples/rows'


def read(name):
    with (HERE/(name+'.csv')).open('r',encoding='utf8',newline='') as stream:
        return list(csv.DictReader(stream))


def build():
    info=read('primary')+read('holdout')
    phases=read('phases')+read('holdout_phases')
    exact={r['file']:r for k in ('primary','holdout') for r in read('../row-ties/'+k)}
    alt={r['file']:r for r in read('decoder_change')}
    rows=[]
    for r in info:
        key=r['file'] if 'file' in r else r['id']+'.NEF'
        cells=[[v['cfa'],v['metric'],int(v['phase']),float(v['reduction_pct']),
                float(v['negative_pct']),float(v['exact_pct']),int(v['n'])]
               for v in phases if v['id']==r['id']]
        if len(cells)!=72:raise ValueError(key)
        strict=exact[key]
        hit=[v for v in cells if v[0]=='B' and v[1]=='h1' and v[2]==int(r['tested'])]
        if len(hit)!=1 or hit[0][6]!=int(strict['n']) or int(strict['phase'])!=int(r['tested']):
            raise ValueError('Tie audit mismatch')
        hit[0][4]=float(strict['strict_pct'])
        rows.append([key.rsplit('.',1)[0],r['model'],r['stage'],r['passed'],
                     float(r['reduction_pct']),float(alt[key]['dnglab_pct']),int(r['tested']),cells])
    rows.sort(key=lambda r: r[2]=='comparator')
    return HTML.replace('@@',json.dumps(rows,separators=(',',':')).replace('<',r'\u003c'))


HTML=r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Z5II 行周期 · RAW 读数</title><style>
*{box-sizing:border-box}
body{margin:0;font:16px/1.7 system-ui,"Microsoft Yahei",sans-serif;background:#f4f5f1;color:#142e33;font-variant-numeric:tabular-nums}
main,nav{width:min(1120px,92%);margin:auto}
header{background:#12343a;color:white}
nav{display:flex;align-items:center;gap:22px;flex-wrap:wrap;padding:15px 0;font-size:14px}
nav b{letter-spacing:1px;margin-right:auto}nav a{color:white;text-decoration:none}
h1{font-size:clamp(26px,3.4vw,41px);line-height:1.3;letter-spacing:-.04em;margin:31px 0 12px}
p{margin:7px 0 14px} .sub{color:#4a6368}h2{font-size:20px;margin:0 0 11px}
.frame{border:1px solid #d8e0dc;border-radius:10px;background:white;padding:22px;min-width:0}
.shell{margin:22px 0 14px;display:grid;grid-template-columns:minmax(0,1.56fr) minmax(300px,1fr);gap:16px}
label{font-weight:600;display:block;font-size:14px}
input,select,button{font:inherit;max-width:100%;cursor:pointer}
select{margin-top:4px;background:#fff;border:1px solid #99adae;color:inherit;padding:7px 12px;border-radius:6px}
.tools{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:20px}
.scale{display:inline-block;width:10px;height:10px;background:#107060;border-radius:2px;margin-right:4px}.plus{background:#a15d24}
.lead{font-size:14px;color:#54696c;margin:10px 0 16px}
#map{display:grid;gap:3px;margin:16px 0}
.cell{border-radius:5px;min-height:34px;display:grid;place-items:center;font-size:14px;font-weight:600}
.odd{background:#f3f3ef;color:#8aa}
strong.cell{border-bottom:1px solid #b9caca;border-radius:0;font-weight:500;font-size:13px}
.rnum{font:13px Consolas,monospace;letter-spacing:.8px;color:#3d6669}
.ribbon{margin:15px 0 4px;padding:12px;background:#e9f4ef;border-radius:6px;border-left:3px solid #127567}
.hot{outline:2px solid #0c3638;outline-offset:-2px}
a{color:#095e5b;text-underline-offset:3px}
.row{background:transparent;border:0;border-bottom:1px solid #d6e5e3;display:grid;grid-template-columns:112px 1fr 65px;gap:6px;text-align:left;width:100%;align-items:center;font-size:14px;padding:7px 4px;color:#1a3738}
.row:hover,.row[aria-pressed=true]{background:#e9f4ef}.row[aria-pressed=true]{font-weight:bold}
.track{height:11px;background:#ecf0ed;display:block}.track b{background:#0d7868;height:100%;display:block}
.row:last-child{border:0}.right{text-align:right}
section{margin-bottom:13px}
#one{font-size:24px;color:#135e59;font-weight:700}.label{font:600 13px Consolas,monospace;letter-spacing:1.2px;color:#506c71}
.small{font-size:14px;color:#456365}.end{padding:6px 0 35px}
@media(max-width:840px){.shell{grid-template-columns:1fr}.frame{padding:15px}.cell{font-size:12.6px}.tools{gap:9px}nav{gap:12px}.row{grid-template-columns:110px 1fr 65px}.cell{min-height:30px}nav b{width:100%}}
</style></head><body>
<header><nav><b>AF LAB　/　RAW 12</b><a href="../../index.html">研究首页</a><a href="../../docs/rows.html">读方法</a><a href="../../docs/spectral.html">看频谱</a></nav></header>
<main><h1>每隔十二行，蓝位有什么变化？</h1>
<p class="sub">读的是解码后的原始数值。选一张照片，查看同色相邻像素之间的局部起伏。绿色越深，该组的插值残差越小。这里无法直接看到相位对焦像素。</p>
<div class="tools"><label>样本<br><select id="sample"></select></label><label>同色像素取样<br><select id="metric"><option value="h1">水平 · 左右各隔 2 像素</option><option value="h2">水平 · 左右各隔 4 像素</option><option value="v1">垂直 · 上下各隔 2 像素</option></select></label></div>
<div class="shell">
<section class="frame"><div class="label" id="mode"></div><div id="one"></div>
<p id="result" class="small" aria-live="polite"></p>
<div class="lead"><span class="scale"></span>残差下降　<span class="scale plus"></span>残差增加　 ·　空格表示这一行没有该色位</div>
<div id="map" role="table" aria-label="行号余数和四个色位的相对残差"></div>
<div class="small" id="caption"></div></section>
<section class="frame"><h2>各张照片的蓝位降幅</h2>
<p class="small">点选一行切换样本。这里固定使用左右各隔 2 像素的主指标，条长上限 40%。</p>
<div id="list"></div><p class="small">Z5II 固定检查行号除以 12 余 9 的位置。其余机型仅展示各自降幅最大的蓝位。</p>
<div class="ribbon" id="other"></div><p id="explain" class="small"></p></section>
</div><section class="frame"><h2>读图时可以先看两个例子</h2>
<p>切到 PB-01，最强的一组仍是余 9，但降幅小于预设的 10%，外部复核没有全过。再看 D750，即使每个色位都挑最大值，蓝位水平降幅仍很小。</p>
<p class="small">每个格子与同色另外五组比较。行号从解码数组顶端的 0 开始。G1 与红色在同一行，G2 与蓝色在同一行。数值基于局部区域的中位数和对数对比，不能用于换算合焦率。主指标用<a href="../../docs/row-ties.html">整数法排除平手</a>后计算同向比例。补充指标沿用原浮点法。</p>
</section>
<div class="end"><a href="phases.csv">主表</a>　<a href="holdout_phases.csv">四份补测</a>　<a href="decoder_change.csv">两种解码器</a>　<a href="../../docs/row-coordinates.html">行号约定</a></div>
</main><script>
const raw=@@, get=id=>document.getElementById(id), sel=get("sample"),metric=get("metric");
const dsc={discovery:"首次选定",held:"其他画幅",extra:"跨来源复核",comparator:"其他机型单例"};
function el(tag,t,cls){let x=document.createElement(tag);if(cls)x.className=cls;x.textContent=t;return x}
raw.forEach(([name,model,stage,pass,pct],i)=>{
 let label=model+" · "+name;sel.add(new Option(label,i));
 let button=el("button","","row");button.append(el("span",model+" "+name));
 let bar=el("span","","track"),v=el("b","");v.style.width=Math.min(100,2.5*Math.max(0,pct))+"%";bar.append(v);
 button.append(bar,el("span",pct.toFixed(2)+"%","right"));
 button.onclick=()=>{sel.value=i;update()};get("list").append(button);
});
function update(){
 let i=+sel.value,[name,model,stage,ok,pct,dng,tested,values]=raw[i],metricName=metric.value;
 document.querySelectorAll(".row").forEach((b,j)=>b.setAttribute("aria-pressed",i===j));
 get("mode").textContent=model+"  /  "+name+"  ·  "+dsc[stage];
 let data=values.filter(v=>v[1]===metricName), row=data.find(v=>v[0]==="B"&&v[2]===tested);
 get("one").textContent="余 "+tested+" 的蓝位残差"+(row[3]>=0?"下降 ":"增加 ")+Math.abs(row[3]).toFixed(2)+"%";
 get("result").textContent="共 "+row[6].toLocaleString("zh-CN")+" 块，其中 "+row[4].toFixed(2)+"% 的残差更低。三点差分恰好为零占 "+row[5].toFixed(3)+"%。";
 const map=get('map');map.replaceChildren();
 function addRow(items,header=false){
    let line=el('div','');line.setAttribute('role','row');line.style.cssText='display:grid;grid-template-columns:14% repeat(4,1fr);gap:3px';
    for(let item of items){item.setAttribute('role',header?'columnheader':'cell');line.append(item)}
    map.append(line)
 }
 let colors=['R','G1','G2','B'];
 addRow(['余数',...colors].map(t=>el('strong',t,'cell')),true);
 for(let p=0;p<12;p++){
    let items=[el("span",String(p).padStart(2,"0"),"cell rnum")];
    for(let c of colors){
       let v=data.find(t=>t[0]===c&&t[2]===p);
       if(!v){items.push(el('span','','cell odd'));continue}
       let z=v[3],strength=Math.min(1,Math.abs(z)/25);
       let x=el("span",(Math.abs(z)<.05?"≈":z<0?"−":"+")+Math.abs(z).toFixed(1)+"%","cell"+(c==="B"&&p===tested?" hot":""));
       x.style.background="rgba("+(z>=0?"1,107,94,":"156,78,14,")+(0.055+0.91*strength)+")";
       x.style.color=strength>.62?"white":"#112c31";
       x.title=c+" · "+v[6]+" 块 · "+z.toFixed(4)+"%";items.push(x)
    }
    addRow(items);
 }
 get("caption").textContent=metricName==="h1"?"框线标记主检验使用的蓝位。正值表示残差较低，负值表示较高。":"本页左侧已切到补充比较。主检验阈值只针对左右各隔 2 像素的情况。";
 get("other").textContent="同一蓝位主指标　LibRaw "+pct.toFixed(3)+"%　dnglab "+dng.toFixed(3)+"%";
 get("explain").textContent=stage==="comparator"?"单项参考，未设跨机型通过判据。":ok==="True"?"这份文件的五项主检查通过。需结合其他文件一起阅读。":"未过门槛。此文件的降幅低于 10%，保留在结果中。";
}
sel.onchange=metric.onchange=update;update();
</script></body></html>"""

if __name__=='__main__':
    (HERE/'explore.html').write_text(build(),'utf8',newline='\n')
