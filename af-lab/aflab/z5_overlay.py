"""Build a self-contained private viewer for 11 verified Z5II camera previews."""

from __future__ import annotations

import argparse
import base64
from hashlib import file_digest
import io
import json
from pathlib import Path
import subprocess

from PIL import Image

from . import burst, z5

MODELS = ("fp_full", "nfview", "digikam")
PREFERRED = {7740: "M12", 7744: "L12", 7745: "H8", 7737: "H8"}
WIDTH = 1512  # 1512:1008, 1512:850 and 1512:1512 are exact ratios for these files.


def verify_archive(path, expected):
    with path.open("rb") as f:
        actual = file_digest(f, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"{path.name} 整文件 SHA-256 不匹配。请提供完整原片。")


def thumbnail(image):
    w, h = image.size
    height, remainder = divmod(h * WIDTH, w)
    if remainder:
        raise ValueError("缩略图尺寸不能保持原比例")
    # Only the RGB pixels survive. Never pass source EXIF, ICC, comment or XMP to the encoder.
    resized = image.resize((WIDTH, height), Image.Resampling.LANCZOS)
    clean = Image.frombytes("RGB", resized.size, resized.tobytes())
    stream = io.BytesIO()
    clean.save(stream, "JPEG", quality=87, optimize=True)
    return base64.b64encode(stream.getvalue()).decode("ascii")


def photo(case, image, origin):
    """Use AFInfo2 formulas only after validating the actual embedded JPEG geometry."""
    frame, points = z5.audit_case(case)
    w, h = image.size
    key = case["id"]
    if origin != "JpgFromRaw":
        raise ValueError(f"{key} 不是 JpgFromRaw")
    if image.size != (points[0]["width"], points[0]["height"]):
        raise ValueError(f"{key} 的预览尺寸 {w}×{h} 与坐标模型不一致")
    ref = case["reference"]
    names = [p["point"] for p in points]
    positions = {
        p["point"]: [[p[f"{m}_x"], p[f"{m}_y"]] for m in MODELS]
        for p in points
    }
    # Include the true centers in the frame even when the formula puts them outside.
    all_xy = [xy for triplet in positions.values() for xy in triplet]
    if any(x < 0 or x >= w or y < 0 for x, y in all_xy):
        raise ValueError(f"{key} 存在本样本集以外的越界方向")
    bottom = max(y for _, y in all_xy)
    return {
        "id": key, "crop": frame["crop"], "raw": case["crop_hi_speed"],
        "w": w, "h": h, "bottom": round(bottom + w * .035) if bottom >= h else h,
        "origin": origin, "orientation": frame["orientation"],
        "compression": frame["compression"], "version": ref["ExifToolVersion"],
        "firmware": ref["FirmwareVersion"], "af": ref["AFInfo2Version"],
        "sha256": case["archive_nef_sha256"], "positions": positions,
        "preferred": PREFERRED.get(key, names[len(names)//2]), "img": thumbnail(image),
    }


def collect(folder, et):
    if not et:
        raise ValueError("需要本地 ExifTool 13.68。可用 --exiftool 指定路径。")
    cases = z5.load_cases()
    for case in cases:
        verify_archive(folder / f"{case['id']}.NEF", case["archive_nef_sha256"])
    # Compares the actual header and every reference field, including the tool version.
    z5.verify_headers(cases, folder, Path(et[-1]))
    result = []
    for case in cases:
        path = folder / f"{case['id']}.NEF"
        image, origin = burst.read_image(path, et, case["reference"])
        with image:
            result.append(photo(case, image, origin))
    return result


def render(photos):
    data = json.dumps(photos, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return PAGE.replace("@@DATA@@", data.replace("<", r"\u003c"))


def destination(out):
    target = (out / "index.html").resolve()
    if target.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("叠加页内含图片，请保存在公开项目目录之外。")
    if target.exists():
        raise FileExistsError("输出目录已有 index.html，请指定新目录。")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="离线复核 11 份 CC0 Z5II 原片并生成含图叠加页")
    parser.add_argument("--source-dir", type=Path, required=True, help="11 个 ID 命名的完整 .NEF 原片所在目录")
    parser.add_argument("--out", type=Path, required=True, help="项目外的本地私有目录，不覆盖 index.html")
    parser.add_argument("--exiftool", type=Path, help="ExifTool 13.68 可执行文件或 Perl 脚本")
    args = parser.parse_args(argv)
    try:
        target = destination(args.out)
        photos = collect(args.source_dir, burst.find_et(args.exiftool))
        page = render(photos)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8", newline="\n") as f:
            f.write(page)
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(f"ExifTool {photos[0]['version']} · {len(photos)} 份整文件校验及 JpgFromRaw 尺寸通过 · "
          f"{sum(len(p['positions']) for p in photos)} 条点记录")
    print(target)


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src data:;style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>AF Lab · Z5II 同片坐标复核</title>
<style>
*{box-sizing:border-box}
:root{--ink:#172e33;--dim:#4c666b;--line:#d3ddda;--teal:#00685f}
body{margin:0;background:#f4f6f2;color:var(--ink);font:15px/1.55 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main,header>div{max-width:1500px;margin:auto;padding:0 clamp(14px,3vw,40px)}
header{background:#112e33;color:white}
header>div,.row{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
header>div{padding-block:13px}
header b{font:700 16px/1.25 Consolas,monospace;letter-spacing:.12em}
header span{font-size:13px;color:#d5e9e4}
h1,h2,p,figure{margin:0}
h1{font-size:24px;line-height:1.3}h2{font-size:17px;margin:0 0 9px}
#headline{margin:15px 0 12px}
button,select,input{font:inherit;color:inherit;cursor:pointer}
button,select{background:white;border:1px solid #becdc9;border-radius:5px;padding:4px 11px}
button:hover,button:focus-visible,select:focus-visible{outline:2px solid #198479;outline-offset:1px}
input{width:16px;height:16px;margin:0;accent-color:var(--teal)}
label{display:flex;align-items:center;gap:7px;cursor:pointer}
small,.sub,footer,details{font-size:13px;color:var(--dim)}
nav{display:grid;grid-template-columns:repeat(11,minmax(74px,1fr));gap:6px;overflow:auto;padding:3px;margin:0 -3px 12px}
nav button{text-align:left;padding:4px;min-width:0;line-height:1.3}
nav img{display:block;object-fit:contain;width:100%;height:clamp(42px,4.1vw,60px);background:#102429;border-radius:3px}
nav span{display:flex;justify-content:space-between;align-items:center;padding:4px 2px 1px;font-weight:600;font-size:13px;flex-wrap:wrap}
nav small{font-size:11px}
button[aria-pressed=true]{background:var(--teal);border-color:var(--teal);color:white}
button[aria-pressed=true] small{color:#e3fffa}
section{display:grid;grid-template-columns:minmax(0,1fr) 346px;gap:14px;align-items:start}
figure{background:#102529;color:#ebf5f5;border-radius:8px;overflow:hidden}
figcaption{padding:10px 15px;background:#1a363a;font-size:14px}
#stage{display:grid;place-items:center;min-height:340px;height:clamp(430px,calc(100vh - 285px),890px);padding:10px}
#art{display:block;width:100%;height:100%;min-height:0;overflow:visible}
#art image{cursor:crosshair}#dots,#cursor{pointer-events:none}
#foot{font-size:13px;padding:8px 14px;color:#c7d9d9}
aside{background:white;border:1px solid var(--line);border-radius:8px;padding:15px 17px}
hr{margin:14px 0;border:0;border-top:1px solid var(--line)}
#layers label{margin:8px 0;font-weight:600}
#layers small{margin-left:auto;font-weight:400}
.symbol{width:22px;line-height:21px;text-align:center;font-weight:800;border-radius:4px;background:#122d31;font-size:18px}
select{font-size:16px;font-weight:600;min-width:84px}
#pointNav{display:flex;gap:5px}
table{width:100%;font-size:13px;border-collapse:collapse;margin:10px 0}
td,th{padding:6px 1px;text-align:right;border-bottom:1px solid #e6ece9;white-space:nowrap}
th{font-weight:500;color:#466064}th:first-child,td:first-child{text-align:left}
#outside{margin-top:10px;font-size:13px;color:#8b3e14}
#outside button{font-size:12px;color:#864016;background:#fff3e2;padding:1px 5px;margin:2px 3px 0 0;border-color:#efd3b1}
#outside button[aria-pressed=true]{background:#884310;color:white;border-color:#884310}
#measured{font:14px/1.6 Consolas,monospace}
#clear{font-size:12px;padding:3px 9px}
aside details{margin:10px 0 0;padding:7px 10px}
#measureForm{display:grid;grid-template-columns:1fr 1fr;gap:5px;margin-top:8px}
#measureForm input{display:block;min-width:0;width:100%;height:30px;cursor:text;border-radius:4px;border:1px solid #9bbab7;padding:2px 6px}
#measureForm label{display:block;min-width:0}
#measureForm button,#measureForm p{grid-column:1/-1}
#error{color:#99320f}
details{margin:12px 0;background:#e8eeea;padding:10px 14px;border-radius:6px;overflow-wrap:anywhere}
summary{font-weight:600;cursor:pointer;color:var(--ink)}
footer{padding:0 0 20px}
@media(max-width:920px){section{grid-template-columns:1fr}#stage{height:min(77vw,680px);min-height:290px}nav{grid-template-columns:repeat(11,82px)}}
@media(max-width:520px){h1{font-size:21px}header span{font-size:11px}figcaption.row{gap:2px}#stage{padding:6px;height:98vw}aside{padding:13px}#foot{font-size:12px}}
</style>
<header><div><b>AF LAB　/　Z5II</b><span>本机离线　·　CC0 公开样本　·　整文件校验通过</span></div></header>
<main>
<div id="headline" class="row"><h1>同一张照片，三种对焦点映射</h1>
<p class="sub">选择样本或使用左右方向键切换。候选中心来自公开公式，尚未与 NX Studio 核对。</p></div>
<nav id="strip" aria-label="选择原片"></nav>
<section>
<figure>
<figcaption class="row"><strong id="caption"></strong><span id="dimensions"></span></figcaption>
<div id="stage">
<svg id="art" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" role="img" aria-label="原片内嵌预览与候选对焦点">
<defs><pattern id="hatch" width="94" height="94" patternUnits="userSpaceOnUse">
<rect width="94" height="94" fill="#332f29"/><path d="M0 94L94 0" stroke="#4b4030" stroke-width="7"/></pattern></defs>
<image id="view" x="0" y="0" preserveAspectRatio="xMidYMid meet"/>
<g id="gutter"></g><g id="dots"></g><g id="cursor"></g>
</svg>
</div>
<div id="foot" class="row"><span>大标记为所选点，符号大小不代表对焦框范围。</span><span id="note"></span></div>
</figure>
<aside>
<div class="row"><h2>坐标图层</h2><span class="sub" id="count"></span></div>
<div id="layers"></div>
<hr>
<div class="row"><div id="pointNav"><button id="back" aria-label="上一个点">‹</button><select id="point" aria-label="点名"></select><button id="next" aria-label="下一个点">›</button></div>
<label><input type="checkbox" id="only">仅看选中点</label></div>
<table><thead><tr><th>模型</th><th>x</th><th>y</th><th>距参照</th></tr></thead><tbody id="coords"></tbody></table>
<p class="sub">原点位于图像左上边界，向右、向下为正。单位为内嵌 JPEG 的像素。</p>
<div id="outside"></div>
<hr>
<div class="row"><h2>手动参照</h2><button id="clear">清除</button></div>
<p id="measured">—</p>
<p class="sub">点击画面标记对照位置，表中给出各候选中心到它的距离。切换照片时清除。手选位置仅供估读。</p>
<details><summary>按参照截图的像素换算</summary>
<form id="measureForm">
<p>量出截图内的实际图像边界，不计黑边。输入目标中心相对图像左上角的坐标。</p>
<label>显示宽度<input id="rw" type="number" min="1" step="any" required></label>
<label>显示高度<input id="rh" type="number" min="1" step="any" required></label>
<label>中心 x<input id="rx" type="number" min="0" step="any" required></label>
<label>中心 y<input id="ry" type="number" min="0" step="any" required></label>
<p id="error" role="alert"></p><button>换算并标记</button>
</form></details>
</aside>
</section>
<details><summary>来源、校验和坐标假设</summary><p id="details"></p><p id="hash"></p>
<p>Focus Points 使用完整画布输入假设，NFView 采用实读 L 尺寸，digiKam 保留裁边前中心。底边外的中心仍可能对应部分可见的框。显示经过缩放的机内 JPEG，只比较位置，无法据此判断清晰度或对焦准确性。</p></details>
<footer>建议核对 7740 的 M12、7744 的 L12，再比较 7745 和 7737 的 H8。样本来自 raw.pixls.us，均为 AF-A 自动区域、方向 1。仅本地读取，无上传。</footer>
</main>
<script type="application/json" id="payload">@@DATA@@</script>
<script>
"use strict";
const $=id=>document.getElementById(id), photos=JSON.parse($("payload").textContent);
const models=[
 ["fp_full","Focus Points","○","#68ffdf","<circle r='1'/>"],
 ["nfview","NFView","＋","#ffe36f","<path d='M-1 0H1M0 -1V1'/>"],
 ["digikam","digiKam","◇","#ff83b1","<path d='M0 -1.25L1.25 0L0 1.25L-1.25 0Z'/>"]];
let pos=0,p,selected,mark=null,names=[];
const src=item=>"data:image/jpeg;base64,"+item.img;
const outside=([x,y])=>x<0||x>=p.w||y<0||y>=p.h;
const cycle=(i,n)=>(i+n)%n;
const fmt=x=>x.toFixed(1);
photos.forEach((item,i)=>{
 const btn=document.createElement("button"),thumb=document.createElement("img"),row=document.createElement("span"),small=document.createElement("small");
 thumb.src=src(item);thumb.alt="";small.textContent=item.crop;row.append(item.id,small);btn.append(thumb,row);
 btn.id="sample"+item.id;btn.onclick=()=>choose(i);$("strip").append(btn);
});
models.forEach(([key,title,icon,color],i)=>{
 const layer=document.createElement("label"),check=document.createElement("input"),symbol=document.createElement("span"),note=document.createElement("small");
 check.type="checkbox";check.id=key;check.checked=true;check.onchange=draw;
 symbol.textContent=icon;symbol.style.color=color;symbol.className="symbol";note.id="outside"+i;
 layer.append(check,symbol,title,note);$("layers").append(layer);
});
function table(){
 const rows=models.map(([,title],i)=>{
  const [x,y]=p.positions[selected][i],d=mark?fmt(Math.hypot(x-mark[0],y-mark[1])):"—";
  return "<tr><td>"+title+"</td><td>"+fmt(x)+"</td><td>"+fmt(y)+"</td><td>"+d+"</td></tr>";
 });
 $("coords").innerHTML=rows.join("");
 $("measured").textContent=mark?"x "+fmt(mark[0])+"  ·  y "+fmt(mark[1])+" px":"未标记";
 $("clear").disabled=!mark;
 $("cursor").innerHTML=mark?"<g transform='translate("+mark.join(" ")+") scale("+(p.w/100)+")' fill='none'><path d='M-1 0H1M0 -1V1' stroke='#111' stroke-width='.45'/><path d='M-1 0H1M0 -1V1' stroke='white' stroke-width='.21'/></g>":"";
}
function draw(){
 const only=$("only").checked;
 const points=only?[selected]:[...names.filter(n=>n!==selected),selected];
 let markup="";
 for(const name of points){
  const focus=name===selected;
  models.forEach(([key,,,color,shape],i)=>{
   if(!$(key).checked)return;
   const [x,y]=p.positions[name][i];
   const scale=Math.max(p.w,p.bottom)*(focus ? .018 : .009)*(i===0 ? 1.05 : i===1 ? .82 : 1.12);
   markup+="<g transform='translate("+x+" "+y+") scale("+scale+")' opacity='"+(focus?1:.8)+"' fill='none' stroke-linecap='round' stroke-linejoin='round'><g stroke='#091619' stroke-width='"+(focus ? .36 : .52)+"'>"+shape+"</g><g stroke='"+color+"' stroke-width='"+(focus ? .19 : .30)+"'>"+shape+"</g></g>";
  });
 }
 $("dots").innerHTML=markup;
 $("point").value=selected;
 for(const button of $("outside").querySelectorAll("button"))button.setAttribute("aria-pressed",String(button.textContent===selected));
 $("note").textContent=selected+"　·　"+(p.bottom>p.h?"斜线区为画外":"所有候选中心都在画内");
 table();
}
function choose(index){
 pos=cycle(index,photos.length);p=photos[pos];mark=null;
 $("measureForm").reset();$("error").textContent="";
 names=Object.keys(p.positions);selected=p.preferred;
 for(const [i,button] of [...$("strip").children].entries())button.setAttribute("aria-pressed",String(pos===i));
 const tab=$("sample"+p.id),strip=$("strip");strip.scrollLeft=tab.offsetLeft-strip.offsetLeft-(strip.clientWidth-tab.clientWidth)/2;
 $("point").replaceChildren(...names.map(name=>new Option(name,name)));
 $("caption").textContent="#"+p.id+"　·　"+p.crop+"　·　"+p.compression;
 $("dimensions").textContent=p.origin+"　"+p.w+" × "+p.h;
 $("count").textContent=names.length+" 个活动点";
 $("art").setAttribute("viewBox","0 0 "+p.w+" "+p.bottom);
 for(const [attr,value] of [["width",p.w],["height",p.h],["href",src(p)]])$("view").setAttribute(attr,value);
 $("gutter").innerHTML=p.bottom>p.h?"<rect y='"+p.h+"' width='"+p.w+"' height='"+(p.bottom-p.h)+"' fill='url(#hatch)'/><path d='M0 "+p.h+"H"+p.w+"' stroke='#ffcd72' stroke-width='10'/><text x='80' y='"+(p.h+186)+"' fill='#ffdc99' font-size='106'>画外</text>":"";
 $("outside").replaceChildren();
 models.forEach(([,title],i)=>{
  const off=names.filter(n=>outside(p.positions[n][i]));
  $("outside"+i).textContent=off.length?off.length+" 点在画外":"全部在画内";
  if(!off.length)return;
  const info=document.createElement("div");info.textContent=title+" · 底边外的中心";$("outside").append(info);
  for(const n of off){const btn=document.createElement("button");btn.textContent=n;btn.onclick=()=>{selected=n;draw()};$("outside").append(btn)}
 });
 const [code,w,h,cw,ch,x,y]=p.raw;
 $("details").textContent="#"+p.id+"　机身固件 "+p.firmware+"　ExifTool "+p.version+"　AFInfo2 "+p.af+"　方向 "+p.orientation+
 "　CropHiSpeed "+code+"　RAW "+w+"×"+h+"，裁切 "+cw+"×"+ch+"，起点 ("+x+", "+y+")。";
 $("hash").textContent="NEF SHA-256　"+p.sha256;
 draw();
}
function step(d){selected=names[cycle(names.indexOf(selected)+d,names.length)];draw()}
$("back").onclick=()=>step(-1);$("next").onclick=()=>step(1);
$("point").onchange=e=>{selected=e.target.value;draw()};$("only").onchange=draw;
$("view").onclick=e=>{
 const q=new DOMPoint(e.clientX,e.clientY).matrixTransform($("art").getScreenCTM().inverse());
 if(!outside([q.x,q.y])){mark=[q.x,q.y];$("error").textContent="";table()}
};
$("clear").onclick=()=>{mark=null;$("error").textContent="";table()};
$("measureForm").onsubmit=e=>{
 e.preventDefault();
 const [w,h,x,y]=["rw","rh","rx","ry"].map(id=>$(id).valueAsNumber);
 mark=null;
 if(Math.abs((w/h)/(p.w/p.h)-1)>.01){
  $("error").textContent="显示比例与原片相差超过 1%，请检查图像边界和裁切。";
 }else if(x>=w||y>=h){
  $("error").textContent="参照中心超出显示范围。";
 }else{
  $("error").textContent="";mark=[x/w*p.w,y/h*p.h];
 }
 table();
};
document.addEventListener("keydown",e=>{
 if(e.target.tagName==="SELECT"||e.ctrlKey||e.altKey||e.metaKey)return;
 if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();choose(pos+(e.key==="ArrowRight"?1:-1))}
});
choose(photos.findIndex(item=>item.id===7740));
</script></html>
"""


if __name__ == "__main__":
    main()
