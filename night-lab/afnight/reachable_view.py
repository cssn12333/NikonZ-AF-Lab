"""Build a self-contained viewer from the exact scan and verified paths."""
import argparse
import csv
import gzip
import json
from pathlib import Path
from . import reachable as r


def payload(source):
    with gzip.open(source/"proofs.jsonl.gz","rt",encoding="utf8") as stream:
        proofs=[json.loads(s) for s in stream]
    with (source/"scan.csv").open(encoding="utf8",newline="") as stream:
        scan=list(csv.DictReader(stream))
    output=[]
    for case,proof,row in zip(r.cases(),proofs,scan,strict=True):
        checked,_,_=r.run_case(case,proof)
        if proof["number"]!=case.number or {k:str(v) for k,v in checked.items()}!=row:
            raise ValueError("Certificate and table disagree")
        times,den,both,_,_,_=case.build()
        n=len(times)
        joint=set(proof["joint"]["selected"])
        def mask(values):
            return "".join("1" if ok else "0" for ok in values)
        tracks={}
        for name,offset in (("A",0),("R",n)):
            line=both[offset:offset+n]
            tracks[name]=[
                mask(a.lo<=pos*den<=a.hi for a,pos in zip(line,
                    r.controller(name,case.subject,case.cap,case.delay,times,rule)))
                for rule in ("hold","secant","greedy")]
            tracks[name].append(mask(j in proof[name]["selected"] for j in range(n)))
            tracks[name].append(mask(j+offset in joint for j in range(n)))
        output.append({**checked,"tracks":tracks})
    return output


def overview(rows):
    selected=[item for item in rows if (item["subject"],item["cap"],item["delay"],item["um"])==("1","0.28",30,12)]
    parts=['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 360" role="img" aria-label="四种假设光学条件下迎面全中最远推进距离与可补帧数">
<rect width="1060" height="360" rx="14" fill="#f2f6f4"/><g font-family="Microsoft YaHei, sans-serif" fill="#123c3e">
<text x="32" y="43" font-size="24" font-weight="700">从 4 米走到 1 米，迎面连拍的前几张能全部命中？</text>
<text x="32" y="76" font-size="16">假设速度 1 m/s，7 张/s，焦位限速 0.28 m⁻¹/s，延迟 30 ms，容许离焦圆直径 12 µm</text>''']
    for j,c in enumerate(selected):
        y=104+j*47
        seq=c["tracks"]["A"][1]
        parts.append(f'<text x="32" y="{y+20}" font-size="17">{c["f_mm"]} mm　f/{c["aperture"]}</text>')
        for i,val in enumerate(seq):
            colour="#176b65" if val=="1" else "#e29a43" if i<c["A_all_prefix"] else "#d2dedc"
            parts.append(f'<rect x="{215+i*28}" y="{y}" width="24" height="26" rx="4" fill="{colour}"/>')
        parts.append(f'<text x="826" y="{y+20}" font-size="18" font-weight="700">{c["A_all_prefix"]}/21 张　至 {c["A_prefix_m"]:.2f} m</text>')
    for i,(color,desc) in enumerate((("#176b65","两点预测命中"),("#e29a43","理想规划可补"),("#d2dedc","不能再保持此前全中"))):
        x=32+i*204
        parts.append(f'<rect x="{x}" y="310" width="17" height="17" fill="{color}"/><text x="{x+25}" y="325" font-size="15">{desc}</text>')
    parts.append('<text x="1025" y="325" font-size="15" text-anchor="end">合成上界　·　同一限速　·　无实机标定</text></g></svg>')
    return "".join(parts)


PAGE="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>迎面连拍的焦位上界</title><style>
*{box-sizing:border-box}body{margin:auto;padding:26px 14px 56px;max-width:1120px;background:#f2f6f4;color:#123c3e;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif}
header,section{padding:20px 24px;border-radius:16px;background:white;margin-bottom:14px;border:1px solid #d6e3de}
header{background:#123c3e;color:white}header b{color:#f3cf93}h1,h2,p{margin:4px 0 10px}h1{font-size:clamp(23px,3vw,30px)}h2{font-size:19px}
#controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(138px,1fr));gap:12px}
label{font-size:14px;font-weight:600}select,button{font:inherit;color:inherit;border:1px solid #b4ccc6;background:#f6f9f6;border-radius:7px;padding:7px}
select{width:100%;display:block;margin-top:6px}button{cursor:pointer;font-size:14px;margin:12px 10px 0 0}
strong{font-size:24px;color:#106860}#answers{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px;margin-bottom:12px}
#answers div{border-left:3px solid #e5b062;padding-left:12px}#answers span{display:block;color:#526567;font-size:14px}
.bar{display:grid;grid-template-columns:128px minmax(0,1fr) 56px;align-items:center;gap:8px;margin:8px 0;font-size:14px}
.cells{display:flex;gap:2px;height:20px}.cells i{background:#dce5e3;flex:1;border-radius:3px}.cells i.h{background:#176b65}.cells i.m{background:#f0cc99}
small{color:#496565}#summary{font-size:18px;font-weight:600}#limit{color:#874e11}
@media(max-width:600px){header,section{padding:15px}.bar{grid-template-columns:94px minmax(0,1fr) 42px;font-size:12px;gap:5px}.cells{gap:1px}}
</style>
<header><b>合成试验　/　576 组　/　全离线</b><h1>从 4 米走来，前几张能全中？</h1>
<p>按 7 张/秒计算，第一张在开始后 1/7 秒。焦位是距离的倒数。给定的焦位限速仅用于比较，不能从马达名称换算。</p></header>
<section><div id="controls"></div><button id="reset">回到 85 mm f/1.8 参照</button><button id="f4">只改成 f/4</button><small id="case"></small></section>
<section aria-live="polite"><div id="answers"></div><p id="limit"></p>
<h2>一直迎面，走到 1 米</h2><div id="A"></div>
<h2>到 2.5 米立即折返，走回 4 米</h2><div id="R"></div>
<small>每格一张，深绿命中，浅灰未命中。最后一行用浅橙标出未命中。横向按曝光顺序排列。单路最优和共用路径各展示一个解，可能还有其他并列解。</small>
<p id="summary"></p><p id="loss"></p></section>
<section><h2>如何读这些数字</h2>
<p>“从头全中”要求第一张到该张全部达标。全程总数可以牺牲某些早期照片。区间相交就可能命中，不要求始终贴住目标中心。距离四舍五入到厘米。</p>
<p>保持和两点外推每 20 ms 采样一次无噪读数，经过设置的延迟生效。贪心预知每张真值，逐张追中心。单路最优预先知道走哪条路。共用路径优化两条路的总命中数，到转折时刻加延迟才允许分路。</p>
<p>初始精确对在 4 米，延迟结束前不动。忽略加速、换向耗时和测距误差。离焦圆按理想薄透镜几何计算。这些都是人为试验条件，不能据此给某支镜头贴实测数值。</p></section>
<script>
const rows=@@ROWS@@;
const $=id=>document.getElementById(id);
const fields={f_mm:"焦距 mm",aperture:"拍摄光圈 f/",um:"离焦圆上限 µm",subject:"接近速度 m/s",cap:"焦位限速 m⁻¹/s",delay:"固定延迟 ms"};
for(const [key,title] of Object.entries(fields)){
 const label=document.createElement("label");label.textContent=title;
 const el=document.createElement("select");el.id=key;
 for(const v of new Set(rows.map(r=>r[key])))el.add(new Option(String(v),String(v)));
 el.onchange=show;label.append(el);$("controls").append(label);
}
function show(){
 const r=rows.find(row=>Object.keys(fields).every(key=>String(row[key])===$(key).value));
 const n=r.frames_each;
 $("case").textContent="扫描编号 "+r.number;
 const stats=[["从头全中至",r.A_all_prefix?r.A_prefix_m.toFixed(2)+" 米":"首张不可达"],["从头全中张数",r.A_all_prefix+" / "+n],["迎面最高命中数",r.A_max+" / "+n],["迎面全中所需限速",r.A_all_min_cap==="inf"?"首张受锁定限制":r.A_all_min_cap.toFixed(4)+" m⁻¹/s"]];
 $("answers").innerHTML=stats.map(([k,v])=>"<div><span>"+k+"</span><strong>"+v+"</strong></div>").join("");
 const pair=r.A_first_conflict.split("-");
 $("limit").textContent=r.A_first_conflict?(pair[0]==="0"?"初始焦位":"第 "+pair[0]+" 张")+" 与第 "+pair[1]+" 张的容差区间之间，时间不足以走完最小距离。":"预知这条轨迹时，迎面所有曝光都能落在容差内。";
 for(const b of ["A","R"]){
   const names=["保持读数","两点外推","预知贪心","单路最优","共用路径"];
   $(b).innerHTML=r.tracks[b].map((line,j)=>'<div class="bar"><span>'+names[j]+'</span><div class="cells">'+Array.from(line,(c,i)=>'<i title="第 '+(i+1)+' 张 '+(c==="1"?"命中":"未中")+'" class="'+(c==="1"?"h":j===4?"m":"")+'"></i>').join("")+'</div><span>'+String(line.split("1").length-1)+'/'+n+'</span></div>').join("");
 }
 $("summary").textContent="两条可能路线合计最多命中 "+r.joint_max+" / "+(2*n)+" 张。";
 $("loss").textContent="若一开始就知道路线，受限速与起步等待限制，至少漏 "+r.unavoidable_speed+" 张。"+(r.extra_shared?"转折确认前共用一条路径，至少再漏 "+r.extra_shared+" 张。":"转折确认前共用一条路径，这组条件下仍可达到相同总数。")+"两条路线等权，合计数不能当作同一次拍摄。";
}
function reset(){
 const init={f_mm:85,aperture:1.8,um:12,subject:1,cap:.28,delay:30};
 for(const [k,v] of Object.entries(init))$(k).value=String(v);
 show();
}
$("reset").onclick=reset;$("f4").onclick=()=>{$("aperture").value="4";show()};reset();
</script></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=r.ROOT)
    parser.add_argument("--out",type=Path,required=True)
    opt=parser.parse_args()
    rows=payload(opt.data)
    opt.out.mkdir(parents=True,exist_ok=False)
    html=PAGE.replace("@@ROWS@@",json.dumps(rows,separators=(",",":")).replace("<",r"\u003c"))
    (opt.out/"index.html").write_text(html,"utf8",newline="\n")
    (opt.out/"limits.svg").write_text(overview(rows),"utf8",newline="\n")


if __name__=="__main__":
    main()

