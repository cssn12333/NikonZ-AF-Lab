"""Interactive cards comparing all simulated rulings, with abstentions intact."""
from pathlib import Path
import csv,json

EX=Path(__file__).resolve().parents[1]/'examples'


def group():
    tables={}
    for key,dim in [('tri-bench',['method','profile']),('wave',['method','profile']),
                    ('witness',['rule','cal','condition']),('reseat',['arm']),('spacing',['method','rms','gap'])]:
        table={}
        with (EX/key/'summary.csv').open(encoding='utf8',newline='') as file:
            for row in csv.DictReader(file):
                if row.get('setup','pooled')!='pooled':continue
                tag='/'.join(str(float(row[k])) if k in ('gap','rms') else row[k] for k in dim)
                data=[int(row[k]) for k in ['correct','wrong_direction','held_center','unknown']]
                if sum(data)!=int(row['total']):raise ValueError('Count mismatch')
                bucket=row['bucket'].replace('small','weak')
                if bucket in table.setdefault(tag,{}):raise ValueError('Duplicate bucket')
                table[tag][bucket]=data
        if any(not {'zero','strong','weak'}<=set(v) for v in table.values()):
            raise ValueError('Missing phase')
        tables[key]=table
    return tables


def build():
    return HTML.replace('@@DATA@@',json.dumps(group(),separators=(',',':')).replace('<',r'\u003c'))


HTML=r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';script-src 'unsafe-inline';style-src 'unsafe-inline'">
<title>判断偏近还是偏远 · 五组压力测试</title><style>
*{box-sizing:border-box}
body{margin:0;background:#f5f6f2;color:#143334;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
header{background:#10363b;color:#fff}main,nav{width:min(1130px,92%);margin:auto}
main{padding:26px 0 32px}nav{display:flex;gap:19px;align-items:center;padding:17px 0;flex-wrap:wrap;font-size:14px}
nav b{margin-right:auto;letter-spacing:1.5px}nav a{color:white;text-decoration:none}
a{color:#0d6a5e;text-underline-offset:4px}
h1{font-size:clamp(25px,3.4vw,38px);line-height:1.36;letter-spacing:-.03em;margin:7px 0 14px}
p{margin:4px 0 12px}h2{font-size:19px;line-height:1.45;margin:2px 0 9px}
button,select{cursor:pointer;font:inherit;border-radius:6px;border:1px solid #abc2bb;padding:8px 13px;color:#184740;background:white;max-width:100%}
button[aria-pressed=true]{background:#0e675e;color:white;border-color:#0e675e}
button:hover{border-color:#107467}
#tabs,#picker,.legend{display:flex;gap:9px;flex-wrap:wrap;margin:18px 0}
#picker{margin:10px 0}
label{display:flex;align-items:center;gap:8px;font-size:14px;color:#45625f}
.sub{font-size:14px;color:#536766}
.panel{background:white;border:1px solid #d9e2dd;border-radius:9px;margin:14px 0;padding:20px}
.count{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:18px}
.stat{border-left:3px solid #12766a;background:#f0f5f1;border-radius:3px;padding:12px 15px}
.stat strong{display:block;font-size:clamp(25px,3vw,35px);line-height:1.3}
.stat:nth-child(2){border-color:#bd4c22}.stat:nth-child(3){border-color:#778592}
.dot{display:inline-block;width:10px;height:10px;margin-right:5px}
.chart{margin:16px 0;display:grid;gap:16px}
.series{display:grid;grid-template-columns:minmax(125px,19%) 1fr;gap:12px;font-size:14px;align-items:start;line-height:1.5}
.series span{overflow-wrap:anywhere}.bar{height:17px;display:flex;border-radius:3px;background:#eaf0ec;overflow:hidden;min-width:10px}
.bar i{display:block}.nums{font-size:13px;color:#4b5e61;margin-top:5px;display:flex;gap:5px 15px;flex-wrap:wrap}
.note{font-size:15px;padding:10px 13px;border-left:3px solid #aa814b;background:#f9f0df;margin:16px 0 5px}
.tag{font:600 13px Consolas,monospace;color:#506c71;letter-spacing:1px}
.foot{display:flex;gap:19px;flex-wrap:wrap;margin:15px 0}
@media(max-width:650px){.count{grid-template-columns:1fr}.stat{display:grid;grid-template-columns:1fr auto;gap:4px;align-items:center;padding:9px}.stat small{grid-column:1/-1}.series{grid-template-columns:1fr;gap:6px}.panel{padding:14px}.legend{gap:6px 13px}#tabs button{font-size:14px;padding:7px 9px}body{font-size:15px}nav{gap:12px}nav b{width:100%}.nums{gap:3px 11px}}
</style></head><body><header><nav><b>AF LAB　/　SYNTHETIC</b><a href="../../index.html">研究首页</a><a href="../../docs/tri-target.html">摆位说明</a><a href="../tri-demo/index.html">逐张看图</a></nav></header>
<main><div class="tag">模拟数据 · 所有拒判均计入分母</div>
<h1>同一套三卡读数，什么时候会报错方向？</h1>
<p>选一个实验，再改判据或干扰强度。“偏近 / 偏远”指焦面相对参考的位置，不能直接代表照片是否清晰。这里没有尼康的实测命中率。</p>
<div id="tabs"></div><section class="panel"><h2 id="question"></h2><p id="details" class="sub"></p><div id="picker"></div>
<div id="count" class="count" aria-live="polite"></div><p class="note" id="note"></p></section>
<section class="panel">
<div id="view"></div><div class="legend sub"></div><div class="chart" id="chart"></div>
<p id="interpret" class="sub"></p></section>
<div class="foot"><a id="doc" href="../../docs/tri-bench.html">阅读实验细节</a><a id="csv" href="summary.csv">查看整张 CSV</a><a id="plan" href="protocol.json">看预设方案</a></div>
</main><script>
const raw=@@DATA@@;
const names={guarded:"标定后检查范围",raw:"选三卡最高分",calibrated:"只做标定",display:"实拍网页规则",reciprocal:"要求双侧反向变化",
base:"基础",shake:"直线运动",dim:"弱光",processing:"处理改变",tilt:"姿态改变",side_glare:"单侧暗且糊",wrong_reference:"装置改变",
ideal:"理想圆瞳",aberration:"加像差",field:"加场曲与倾斜",missed_ref:"只换中央参考",
centered:"正常参考",biased:"同向偏移",sweep:"扫焦混选前三",
clean:"原图",dim_one:"只压暗一侧",soft_one:"只模糊一侧",joint:"单侧又暗又糊",soft_all:"整幅变糊",
nominal:"接近几何中心",mixed:"混用前三张",locked:"峰值处锁定再拍",returned:"回到峰值有误差",
strong:"主测试",weak:"微小偏移",zero:"焦面未动",repeat:"复拍所选焦位"};
const experiments={
 wave:["只替换手动合焦参考，会影响同一张照片吗？","每个机位只换三张中央参考。最后两组待测像素完全相同。主测试为 0.5 至 1.5 步，微小偏移 0.25 步。","参考通过程序检查，仍可能全部偏向一侧。看最后两行，特别留意焦面未动时的误报。",[["判据",["display","guarded","raw"]]],["ideal","aberration","field","missed_ref"],"zero",3],
 witness:["单侧变暗和变糊，哪个影响更大？","同一张数字图像分开压暗、模糊或同时改变两者。主测试为 0.5、1 和 1.5 步，微小偏移 0.25 步。","切换到双侧反向条件时，检查未知是否随误报下降而增加。",[["判据",["display","reciprocal"]],["中央参考",["centered","biased","sweep"]]],["clean","dim_one","soft_one","joint","soft_all"],"zero",3],
 reseat:["扫焦之后，该用哪三张当参考？","五种参考使用相同的待测照片。另有两张固定在扫焦选定位置的独立复拍，和几何零位分开。","所选焦位的复拍检验重复性。几何中心和最高纹理分数可能不在同一个位置。",[],["nominal","biased","mixed","locked","returned"],"strong",3],
 spacing:["拉大前后卡间距，能抵抗运动模糊吗？","相同的焦位需求，三种不同的卡距。主测试以 2 和 4 像素的几何离焦需求计算，微小偏移为 1 像素。","间距以中卡合焦时侧卡的设计弥散直径表示。RMS 是施加的运动轨迹均方根半径，不是相机防抖档数。",[["判据",["display","guarded"]],["轨迹 RMS",["0.0","1.0","2.5","5.0"]]],["2.0","4.0","6.0"],"strong",1],
 "tri-bench":["基础几何模型里，哪些干扰会让读数失效？","七种条件使用相同机位与相同标定参考，待测图另行生成。主测试为 0.5 至 1.5 步，微小偏移 0.25 步。","最后一项同时改变了装置尺寸、姿态和成像条件。不能用它单独衡量换参考的影响。",[["判据",["guarded","calibrated","raw"]]],["base","shake","dim","processing","tilt","side_glare","wrong_reference"],"strong",0]
};

const get=id=>document.getElementById(id), colors=["#09786c","#bd4f25","#c6a351","#a9b4bc"];
function make(tag,text,cls){let x=document.createElement(tag);if(cls)x.className=cls;x.textContent=text;return x}
let exp="wave",bucket="zero",fields=[],focus=3;
function label(key){return exp==="spacing"&&/^\d/.test(key)?Number(key)+" px":names[key]||key}
const total=v=>v.reduce((a,b)=>a+b,0), pct=(v,n)=>(100*v/n).toFixed(2)+"%";
function baseKey(){return fields.slice(0,-1).map(t=>t.value)}
function lookup(key,what){
 const id=[...baseKey(),key].join("/");
 return raw[exp][id][what];
}
function pick(title,options,initial,fn){
 const node=make("label",title),sel=make("select","");
 options.forEach(t=>sel.add(new Option(label(t),t)));sel.value=initial;sel.onchange=fn;node.append(sel);fields.push(sel);return node
}
function setup(e){
 exp=e;let [question,details,note,items,series,def,idx]=experiments[e];
 bucket=def;focus=idx;fields=[];
 get("question").textContent=question;get("details").textContent=details;get("note").textContent=note;
 get("picker").replaceChildren();
 for(let [t,o] of items)get("picker").append(pick(t,o,o[0],draw));
 get("picker").append(pick("重点看",series,series[focus],()=>{focus=fields.at(-1).selectedIndex;draw()}));
 get("doc").href="../../docs/"+e+".html";get("csv").href="../"+e+"/summary.csv";get("plan").href="../"+e+"/protocol.json";
 let choices=["strong","weak","zero"];if(exp==="reseat")choices.push("repeat");
 get("view").replaceChildren();
 choices.forEach(t=>{let b=make("button",names[t]);b.dataset.kind=t;b.onclick=()=>{bucket=t;draw()};b.style.margin="3px 6px 4px 0";get("view").append(b)});
 document.querySelectorAll("#tabs button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.id===exp));draw();
}
function draw(){
 const list=experiments[exp][4],key=list[focus];
 const strong=lookup(key,"strong"),z=lookup(key,"zero");
 const data=[["主测试方向正确",strong[0],total(strong)],["零位误报方向",z[1],total(z)],["零位未知",z[3],total(z)]];
 get("count").replaceChildren();
 for(let [t,n,N] of data){
   let b=make("div",t,"stat");b.append(make("strong",pct(n,N)),make("small",label(key)+" · "+n.toLocaleString("zh-CN")+" / "+N.toLocaleString("zh-CN")));get("count").append(b);
 }
 document.querySelectorAll("#view button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.kind===bucket));
 let same=bucket==="zero"||bucket==="repeat";
 let texts=same?["报中间","误报方向","—","未知"]:["方向正确","方向相反","报中间","未知"];
 let legend=document.querySelector(".legend");legend.replaceChildren();get("chart").replaceChildren();
 texts.forEach((t,i)=>{if(t==="—")return;let b=make("span",""),dot=make("span","","dot");dot.style.background=colors[i];b.append(dot,t);legend.append(b)});
 list.forEach((s,j)=>{
   let v=lookup(s,bucket),n=total(v),row=make("div","","series"),info=make("div",""),bar=make("div","","bar"),nums=make("div","","nums");
   row.append(make(j===focus?"b":"span",(j===focus?"● ":"")+label(s)));
   v.forEach((c,i)=>{if(texts[i]==="—")return;let r=make("i","");r.style.width=(100*c/n)+"%";r.style.background=colors[i];bar.append(r);
     nums.append(make("span",texts[i]+" "+c+"（"+pct(c,n)+"）"))});
   info.append(bar,nums);row.append(info);get("chart").append(row)
 });
 get("interpret").textContent="每行 "+total(lookup(key,bucket)).toLocaleString("zh-CN")+" 次判读。"+(same?"期望结果为中间。仅凭中间无法确认主卡清晰。":"真实移动方向由生成器给出，报中间和未知均未计入方向正确。")+"上方三项始终分别显示所选条件的主测试与几何零位。";
}
for(let [k,v] of Object.entries({wave:"只换参考",witness:"明暗和模糊",reseat:"峰值复拍",spacing:"间距与运动","tri-bench":"几何压力"})){
 let b=make("button",v);b.dataset.id=k;b.onclick=()=>setup(k);get("tabs").append(b)
}
setup(Object.hasOwn(experiments,location.hash.slice(1))?location.hash.slice(1):"wave");
</script></body></html>"""


if __name__=='__main__':
    (EX/'tri-bench/explore.html').write_text(build(),'utf8',newline='\n')
