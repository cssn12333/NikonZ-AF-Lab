"""留出后的解释性复核和交互图，不参与候选选型。"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from . import dropout as m
from .dropout_run import hashes, write

COLUMNS = ("last","hold","linear","cap","age","fade","plain","legacy")


def diagnostics(folder):
    stamp=json.loads((folder/"frozen.json").read_text("utf8"))
    if stamp["hashes"]!=hashes():
        raise ValueError("冻结版本不符")
    generation=m.DESIGN["test"]
    fade=m.Policy(**stamp["params"])
    rows=[]
    record=[]
    for duration in generation["duration_ms"]:
        groups={}
        for seed in range(generation["start_seed"],generation["start_seed"]+generation["seeds"]):
            for profile in range(len(generation["profiles"])):
                case=m.generate("test",seed,profile,"background",duration,"continue")
                end=case.event+duration
                filtered=list(m.observer(case.samples,case.cfg))
                accepted=[s.t for s in filtered if s.last==s.t and case.event<=s.t<end]
                groups.setdefault(profile,[]).append(int(bool(accepted)))
                if record or duration!=max(generation["duration_ms"]):
                    continue
                trio=tuple(m.generate("test",seed,profile,"missing",duration,k) for k in m.DESIGN["motion"])
                arrival=m.earliest(trio)
                for t in sorted(trio[0].windows()["clear"]):
                    if t<=arrival and m.lower_bound(trio,arrival,t)==2:
                        for w in trio:
                            states=m.trajectories(w,[m.Policy("hold"),m.Policy("linear"),m.Policy("cap"),fade])
                            record.append(dict(seed=seed,profile=profile,event=w.event,end=end,
                                               exposure=t,arrival=arrival,motion=w.motion,truth=w.truth[t],
                                               **{p:q[t] for p,q in states.items()}))
                        break
        for i,vals in groups.items():
            rows.append(dict(duration=duration,profile=i,trials=len(vals),accepted_background=sum(vals)))
    write(folder/"gate.csv",rows)
    write(folder/"clear_example.csv",record)


def render(folder):
    with (folder/"summary.csv").open(encoding="utf8") as f:
        data={}
        for row in csv.DictReader(f):
            if (row["window"]!="clear" or row["fault"]=="clean" or row["profile"]!="-1"):
                continue
            k="/".join((row["fault"],row["duration"],row["motion"]))
            data.setdefault(k,{})[row["policy"]]=[int(row["hits"]),int(row["n"])]
    if len(data)!=30 or any(set(r)!=set(COLUMNS) for r in data.values()):
        raise ValueError("主窗口不完整")
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>遮挡之后 · 继续外推吗？</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;width:min(92%,900px);padding:26px 0;background:#f5f6f1;color:#153837;font:16px/1.55 system-ui,"Microsoft YaHei",sans-serif}
header,.row,label,.legend{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
header{padding:5px 0 12px;border-bottom:1px solid #becdc6;font-size:14px;font-weight:650}
h1{font-size:clamp(25px,4vw,35px);margin:18px 0 6px}p{color:#456460;margin:6px 0 14px}
section{background:white;border:1px solid #d6e1db;padding:20px;border-radius:12px;margin:14px 0}
select,button{font:inherit;color:#153837;background:white;border:1px solid #95ada5;border-radius:6px;min-height:42px;padding:5px 10px}
input{width:100%;accent-color:#007567}button{cursor:pointer}
#weights{font-size:15px;color:#516460}
.legend{margin:16px 0;padding:10px 0;justify-content:flex-start;font-size:14px}
.legend span::before{display:inline-block;content:"";background:var(--c);width:14px;height:12px;margin-right:6px}
#delta{font-size:19px;display:block;margin:18px 0 0;color:#126052}
.line{display:grid;grid-template-columns:155px auto 73px;align-items:center;gap:10px;margin:13px 0}
.track{display:flex;border-radius:3px;overflow:hidden;height:22px;background:#e9efec}
.line b{text-align:right;font-variant-numeric:tabular-nums}.line small{color:#556962}
footer{font-size:14px}
@media(max-width:560px){section{padding:12px}.line{grid-template-columns:91px auto 55px;gap:5px;font-size:14px}.legend{gap:7px}.row{gap:8px}select,button{font-size:15px}.line small{display:block}}
</style>
<header>AF LAB　/　短时失测<span>仅合成 · 事后情景加权</span></header>
<h1>短时失测后，要不要继续外推？</h1>
<p>选一种干扰，改变三种运动的假设比例。比较干扰结束后前两次曝光的模拟焦面命中率。以下比例由你指定，无法从机身数据读出。</p>
<section><div class="row"><label>干扰<select id="fault"><option value="missing">测距缺失</option><option value="background">测距跳到背景</option></select></label>
<label>时长<select id="dur"><option value="0">四档等权</option><option>40</option><option>100</option><option>180</option><option>260</option></select> ms</label></div>
<label style="margin-top:18px">继续迎面的比例<input type="range" id="go" min="0" max="100" value="50"></label>
<label>其余情况中急停的比例<input type="range" id="stop" min="0" max="100" value="50"></label>
<div class="row"><b id="weights"></b><button id="equal">三种运动等权</button></div></section>
<section>
<div class="row"><b>命中率及各运动的贡献</b><span id="denom"></span></div>
<div class="legend"><span style="--c:#00796a">继续迎面</span><span style="--c:#4367a2">急停</span><span style="--c:#c7782a">反向</span><span style="--c:#e9efec">未命中</span></div>
<div id="ranking"></div><b id="delta" aria-live="polite"></b>
</section>
<footer><p>灰底长度为加权失误率。保持指令保留上一份提前量，退回测距会要求镜头回到最后一次接受的读数。渐减根据失测时间和斜率误差调整续推量。末两项另改了跳变处理。</p>
<p>当前候选仅通过 13 项预设检验中的 8 项。页面只重算这批数据的加权平均，不能把某个滑块位置当作真实人群分布或机身参数。</p></footer>
<script>
const data=@@DATA@@,$=id=>document.getElementById(id);
const methods={last:"退回测距",hold:"保持指令",linear:"持续外推",cap:"上限 120 ms",age:"只按时长",fade:"时长与误差渐减",plain:"无跳变保护",legacy:"旧稳健策略"};
const colors=["#00796a","#4367a2","#c7782a"];
function draw(){
 const a=Number($("go").value)/100,b=Number($("stop").value)/100,parts=[a,(1-a)*b,(1-a)*(1-b)];
 const names=["继续","急停","反向"],group=["continue","stop","reverse"].map(x=>data[$("fault").value+"/"+$("dur").value+"/"+x]);
 $("weights").textContent=parts.map((w,k)=>names[k]+" "+(100*w).toFixed(1)+"%").join("　");
 $("denom").textContent="每种运动 "+group[0].cap[1]+" 次";
 const board=$("ranking");board.replaceChildren();const rates={};
 for(const [key,title] of Object.entries(methods)){
    const row=document.createElement("div"),text=document.createElement("span"),track=document.createElement("div"),v=document.createElement("b");
    row.className="line";track.className="track";text.textContent=title;
    let rate=0;
    group.forEach((x,k)=>{const size=100*parts[k]*x[key][0]/x[key][1],bar=document.createElement("div");rate+=size;
      bar.style.width=size+"%";bar.style.background=colors[k];track.append(bar)});
    rates[key]=rate;v.textContent=rate.toFixed(1)+"%";row.append(text,track,v);board.append(row)
 }
 const d=rates.linear-rates.hold;
 $("delta").textContent="持续外推与保持指令相比，命中率"+(Math.abs(d)<.005?"持平。":(d>0?"提高 ":"下降 ")+Math.abs(d).toFixed(2)+" 个百分点。")
}
for(const id of ["fault","dur","go","stop"])$(id).oninput=draw;
$("equal").onclick=()=>{$("go").step="any";$("go").value=100/3;$("stop").value=50;draw()};
draw()
</script></html>
"""
    (folder/"index.html").write_text(html.replace("@@DATA@@",json.dumps(data,separators=(",",":"))),"utf8",newline="\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    folder=p.parse_args().data
    diagnostics(folder)
    render(folder)


if __name__=="__main__":
    main()
