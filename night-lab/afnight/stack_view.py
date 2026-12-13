"""Render a self-contained local explorer from the stack study's numerical tables."""
import argparse
import csv
import json
from pathlib import Path


def render(folder):
    def rows(name):
        with (folder / (name+".csv")).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    curves = rows("profiles")
    series = [("USAF_HD", "native"), ("USAF_HD", "mean2"), ("USAF_HD", "mean4"),
              ("USAF_HD", "mean8"), ("USAF_SD", "native")]
    chart = [{m: [float(r[m]) for r in curves if (r["scene"], r["scale"]) == key]
              for m in "TNSB"} for key in series]
    local = [[r["scene"], r["metric"], r["region"], int(r["global_index"]),
              int(r["local_index"]), float(r["loss"])] for r in rows("local")]
    stress = [[r["key"], r["case"], r["metric"], int(r["trials"]), int(r["within1"]),
               int(r["lost_gt5"])] for r in rows("stress")
              if r["group"] == "eligible" and r["key"] in ("development", "holdout", "USAF_HD", "USAF_SD")]
    if any(len(v) != 20 or max(v) <= 0 for item in chart for v in item.values()) or (
            len(local) != 144 or len(stress) != 112):
        raise ValueError("请先生成完整数据表及追加尺度分析")
    block = json.dumps([chart, local, stress], allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    page = PAGE.replace("@@DATA@@", block)
    if not (folder/"../../docs/stack.md").is_file():
        page = page.replace('<a href="../../docs/stack.md">完整报告</a>　', "")
    return page


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>从一组实拍中挑最清晰的一张</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f4ef;color:#102d32;font:16px/1.7 "Microsoft YaHei",sans-serif}
main{max-width:1020px;margin:auto;padding:40px 32px}header,section{border-bottom:1px solid #b4c6bf;padding:22px 0}
h1,h2{letter-spacing:-.03em;line-height:1.3;margin:0 0 12px}h1{font-size:clamp(26px,4vw,42px)}h2{font-size:23px}
p{margin:10px 0}small,header p{color:#465e61}small{display:block}a{color:#086f65}button,select{font:inherit;cursor:pointer;
padding:6px 12px;border:1px solid #a5b8af;border-radius:6px;color:inherit;background:#fffef8}
button[aria-pressed=true]{background:#102d32;color:white;border-color:#102d32}
nav{display:flex;flex-wrap:wrap;gap:7px;margin:18px 0 0}label{display:inline-block;margin:8px 12px 8px 0}
svg{width:100%;display:block;color:#102d32}strong,.num{font-variant-numeric:tabular-nums;font-weight:700}
.num{color:#076f66;font-size:14px;letter-spacing:.08em;margin-bottom:7px}
#grid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:12px 0}
#grid div{min-height:90px;border-radius:6px;padding:10px 14px;display:flex;justify-content:space-between;align-items:center;gap:5px}
#grid b{font-size:23px}table{font-size:15px;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td,th{padding:7px 10px;text-align:right;border-bottom:1px solid #d4ded9}td:first-child,th:first-child{text-align:left}
#desc{min-height:30px}footer{margin:24px 0 4px;color:#465e61;font-size:14px}
@media(max-width:600px){main{padding:15px}body{font-size:15px}#grid div{padding:5px;display:block;text-align:center}#grid b{display:block;font-size:19px}
table{font-size:13px}td,th{padding:7px 3px}button{font-size:14px;padding:6px 9px}h2{font-size:20px}}
</style>
<main>
<header><div class="num">实拍焦栈研究　/　离线复核</div>
<h1>同一批照片，哪一张最清晰？</h1>
<p>选择一种指标，下方三项分析会一起更新。结果来自显微镜标靶和 Sony 实拍场景，不能外推为尼康的合焦率。</p>
<nav aria-label="清晰度指标" id="metrics"></nav><small id="desc"></small></header>
<section><div class="num">01　标靶的 20 个物镜位置</div>
<h2>换一个测量尺度，峰值会变吗？</h2>
<label>青色曲线　<select id="scale"><option>原尺寸 HD</option><option>HD 按 2×2 平均</option><option>HD 按 4×4 平均</option><option>HD 按 8×8 平均</option><option>原尺寸 SD</option></select></label>
<p id="peak" aria-live="polite"></p>
<svg id="chart" role="img" aria-label="焦位曲线。背景浅绿色为原作者标注的清晰范围"></svg>
<small>横轴为第几级，纵轴为各曲线相对自身最高分的百分比。浅绿带是作者人工判读的清晰区间（第 14 至 16 级），赭色虚线固定显示 HD 按 4×4 平均后的曲线。两条线重合时仅显青色。</small>
</section>
<section><div class="num">02　Sony 的九个固定测区</div><h2>按整图挑照片，局部会损失多少分数？</h2>
<label>实拍场景　<select id="scene"><option value="sony01">01 · 探索</option><option value="sony02">02 · 探索</option><option value="sony03">03 · 留出</option><option value="sony04">04 · 留出</option></select></label>
<p id="global" aria-live="polite"></p><div id="grid"></div>
<small>每格对应画面中一个 96×96 测区。数字为局部峰值帧和选用整图最高分帧时的局部分数损失，赭色表示损失超过 5%。没有各区域的人工合焦标签。</small>
</section>
<section><div class="num">03　受控扰动</div><h2>分数峰值与它自己原先的位置相比</h2>
<label>样本　<select id="split"><option value="holdout">Sony 留出</option><option value="development">Sony 探索</option><option value="USAF_SD">标靶 SD</option><option value="USAF_HD">标靶 HD</option></select></label>
<table><thead><tr><th>扰动</th><th>次数</th><th>偏移 ≤1 级</th><th>损失 &gt;5%</th></tr></thead><tbody id="stress"></tbody></table>
<small>只纳入亮度与纹理达标的测区。单纯增益每区一次，其他扰动每区使用三组随机数。损失按扰动前的曲线计算。相邻帧、各区及各次扰动不构成独立拍摄。</small></section>
<footer>原始资料来自 <a href="https://researchdata.bath.ac.uk/1063/">Joe Knapper · University of Bath</a> 与
<a href="https://sites.google.com/view/cvia/downloads">Pertuz 等 · CVIA</a>。本页仅含独立复算的数字。<br>
<a href="../../docs/stack.md">完整报告</a>　<a href="profiles.csv">整图曲线</a>　<a href="local.csv">局部对照</a>　<a href="stress.csv">扰动统计</a></footer>
</main>
<script>
const [curves,local,data]=@@DATA@@;
const $=id=>document.getElementById(id);
const metrics={T:['T 原始梯度','Tenengrad，水平和垂直 Sobel 梯度平方和的平均。'],
 N:['N 亮度归一化','原始梯度分数除以区域平均灰度的平方，最低分母为 1。'],
 S:['S 平滑后归一化','先做 5×5 平滑，再计算梯度并按原灰度均值的平方归一化。'],
 B:['B 中频能量','计算每像素 1/16 至不足 1/4 周期的频带能量，按窗能量和亮度归一化。']};
const names={gain_up:'逐级增亮',gain_down:'逐级减暗',white8:'等强白噪声',ramp_up:'噪声递增',ramp_down:'噪声递减',shift:'位置轻移',mixed:'增亮叠加噪声与位移'};
let m='T';
for (const k of Object.keys(metrics)) {
 const b=document.createElement('button');b.id='m'+k;b.textContent=metrics[k][0];b.onclick=()=>{m=k;draw()};$('metrics').append(b)
}
function plot(){
 const c=$('chart'), w=Math.max(275,Math.round(c.getBoundingClientRect().width)), h=w<500?200:240;
 c.setAttribute('viewBox','0 0 '+w+' '+h);
 const left=46, width=w-left-18, step=width/19, top=12, span=h-43;
 const X=i=>left+step*i, Y=x=>top+span*(1-x);
 const trace=(v,color,dash)=>'<polyline points="'+v.map((x,i)=>X(i)+','+Y(x/Math.max(...v))).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2.5" stroke-dasharray="'+dash+'"/>';
 const labels=(x,y,s,anchor)=>'<text x="'+x+'" y="'+y+'" font-size="12" fill="#435c60" text-anchor="'+anchor+'">'+s+'</text>';
 let svg='<rect x="'+X(12.5)+'" y="'+top+'" width="'+step*3+'" height="'+span+'" fill="#d9ebd8"/>';
 for(let v=0;v<=1;v+=.25)svg+='<path d="M'+left+','+Y(v)+'h'+width+'" stroke="#bacbc3"/>'+labels(left-7,Y(v)+4,100*v+'%','end');
 for(let i of [0,4,9,14,19])svg+=labels(X(i),h-8,i+1,'middle');
 const v=curves[$('scale').selectedIndex][m], q=curves[2][m], p=v.indexOf(Math.max(...v)), near=v.filter(x=>x>=.95*v[p]).length;
 svg+=trace(q,'#a75426','6 5')+trace(v,'#087b70','none')+'<circle cx="'+X(p)+'" cy="'+top+'" r="5" fill="#087b70"/>';
 c.innerHTML=svg;
 $('peak').textContent='峰值在第 '+(p+1)+' 级。有 '+near+' 级达到峰值的 95% 或以上。';
}
function draw(){
 for(const k of Object.keys(metrics))$('m'+k).setAttribute('aria-pressed',String(k===m));
 $('desc').textContent=metrics[m][1];plot();
 const part=local.filter(r=>r[0]===$('scene').value&&r[1]===m);
 $('global').textContent='整图选中第 '+part[0][3]+' 张，九区中有 '+part.filter(r=>r[5]>.05).length+' 区损失超过 5%。';
 $('grid').replaceChildren();
 for(const [, ,id, ,idx,loss] of part){
  const div=document.createElement('div');div.style.background=loss>.05?'#f1daca':'#dceae4';
  const label=document.createElement('span'),b=document.createElement('b');label.textContent=id+' · 第 '+idx+' 张';b.textContent=(100*loss).toFixed(1)+'%';div.append(label,b);$('grid').append(div);
 }
 $('stress').innerHTML=Object.entries(names).map(([key,name])=>{
  const r=data.find(x=>x[0]===$('split').value&&x[1]===key&&x[2]===m);
  return '<tr><td>'+name+'</td><td>'+r[3]+'</td><td>'+r[4]+'</td><td>'+r[5]+'</td></tr>'
 }).join('');
}
for(const k of ['scene','scale','split'])$(k).onchange=draw;
window.addEventListener('resize',plot);draw()
</script>
</html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description="从本地数值表重建焦栈研究交互页，不读取原图。")
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parents[1]/"examples"/"stack",
                        help="数值表所在目录，更新其中的 explore.html")
    args = parser.parse_args(argv)
    target = args.folder/"explore.html"
    if target.is_symlink():
        parser.error("禁止写入符号链接")
    html = render(args.folder)
    target.write_text(html, encoding="utf-8", newline="\n")
    print(target)


if __name__ == "__main__":
    main()
