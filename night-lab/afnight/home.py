"""Create the project landing page without remote or embedded media."""
from pathlib import Path
from html import escape

ROOT=Path(__file__).resolve().parents[1]
# Independent experiments can be read in any order.
SECTIONS=[
("先看证据","调研、评测与复算",[
 ("../af-lab/docs/landscape","公开项目与六期视频","从 Z30、Z6III、Z8 到 Z5II，逐项核对现有工作和缺口。"),
 ("aperture","拍摄光圈、焦移与焦点","先查自己的机身与镜头证据，再隔离收光圈的影响。"),
 ("aperture-data","同名 FNumber 相同吗","比较镜头记录、实际拍摄光圈及相同设置下的反例。"),
 ("external-afc","能查到的 Z5II 动态实拍","不同测试的运动、目标和计分单位差在哪儿。"),
 ("cohort","231 个文件，196 次拍摄","去重后只有 6 次 Z5II AF-C。查同型号 24–120mm 的原始记录。"),
 ("lens","镜位码能跨机身通用吗","同一距离读数可以对应多个镜位，距离码还缺少配对。"),
 ("reproduce","复算与数据清单","从免安装读表、命令行到完整分片重跑。"),
 ("distribution","准备对外贡献","候选小包、数据边界、来源与未决事项。")
]),
("准备实测","低成本验证",[
 ("../af-lab/docs/field-guide","一对 AF-ON 对照","保持静止，持续按和预对焦后松开各一趟。"),
 ("preflight","原片预检","分组、混拍、编号冲突和回卷。"),
 ("../af-lab/docs/score","盲评清晰度","固定目标、独立判图、保存未知。"),
 ("bounds","未判照片能改变优劣吗","用原始盲评的两份 JSON 核查可能范围和连续未清晰帧数。"),
 ("raters","同一批由两人独立盲评","核对双方的严格清晰标准、分歧和未知帧。"),
 ("power","为什么五对还不够","控制同趟相关性，按趟规划样本量。"),
 ("tri-target","三卡摆位与拍法","用三个深度的参照观察清晰区域往哪边移。"),
 ("tri-join","三卡逐张核对","揭盲后按组名与实际文件名对齐，避免按顺序拼错照片。"),
 ("eye-field","绿框落在目标眼时，虹膜清楚吗","把目标眼、另一眼、瞬目、虹膜和睫毛分开，按机身模式先核色。"),
 ("orient-field","转 90° 的单页对照","用同一靶面试四次，先只看 AF-S。"),
 ("sync","绿框与照片的时间配对","拿电脑实体编号对齐背屏录像，先盲评再看颜色。"),
 ("overlap","两张照片共用一帧录像","缺失的颜色怎样改变全绿照片里的发软比例。"),
 ("live-status","电脑联机可以替代背屏录像吗","区分对焦坐标、可见框色和曝光同步证据。"),
 ("sync-limits","手机帧间漏掉什么","相邻样本都显示绿色，曝光时仍可能已变色。"),
 ("timing","测得到哪些延迟","用稀疏连拍估计首次达到清晰阈值的区间。"),
 ("timing_external","首次清晰与稳定清晰","真实液态透镜调焦曲线检验时序假设。")
]),
("RAW 行周期","从文件读到的规律",[
 ("rows","Z5II 的 12 行数值特征","7 张最低残差在同一蓝位，额外四张有一张没过幅度门槛。"),
 ("row-ties","图块平手时的整数复算","原先 22 项同向计数中有 6 项须更正，均不改变通过与否。"),
 ("spectral","另一套频谱方法","独立选择绿色位置，Z6、Zf 重现，Z6II、D750 未通过。"),
 ("row-coordinates","余数 9 和修正行偏移 32","从 RawTherapee 的权重与行标记核对坐标。"),
 ("row-roi","特殊行更容易干扰评分吗","同一窗口错开两行，控制普通换内容造成的影响。"),
 ("@rows/dither","两套解码器为何差 1","2.47 亿个原始采样值的逐点差异可用确定序列重建。"),
 ("orient","边缘方向、重复纹理与错号","双子孔径代理的可辨识性和反号反例。")
]),
("预测与跟焦","控制策略及上限",[
 ("transfer","慢侧能靠预测追回来吗","25 场、5,010 段。切换测距误差，复查首张落后和后续反超。"),
 ("transfer-site","换一批实验数据还成立吗","同场地换项目，核查 5 场、384 段的条件反超。"),
 ("transfer-prefix","前三张补回多少","整段领先的条件下，前三张累计只有 9 场领先。"),
 ("warmup","第一张之前，已经跟了多久","固定曝光时刻，检查改变跟踪时长和首拍相位的影响。"),
 ("reachable","全知也无法追回的照片","从速度和曝光容差求解可达上限，查看 576 组假设。"),
 ("reachable-data","用真实运动轨迹再检验","区分记录的运动与模型设定的相机和执行器。"),
 ("rates","算法能补回两倍速度差吗","用另 36 段行走实测检验速度、指令与快门时序。"),
 ("rates-bound","指令之间的差距","读数到达时焦位相同，曝光时却可能不同。"),
 ("lag","考虑响应滞后","加上响应时间和测距误差，再检查理想化的速度优势。"),
 ("lead","多提前 31.25 ms","比较五种指令，观察何时能补偿滞后及急停的代价。"),
 ("lead-noise","测距误差会相互抵消吗","从最近几次测距的相关性推算预测误差，再和命中率对照。"),
 ("telemetry","镜位码能揭示测距噪声吗","构造测量误差不同、每一次输出焦位却重合的反例。"),
 ("libcamera","报告合焦时还会下发调焦指令吗","独立核对树莓派控制器 475 次调用，不能套用到尼康。"),
 ("../af-lab/docs/simulation","第一版预测基线","虚拟焦位、命令时刻和实际曝光得分。"),
 ("adaptive","急停和反向","首帧改进会不会拖累后两张。"),
 ("robust","异常点与误锁","留出场景有 3 项未过，重点看最差情况。"),
 ("identity","同样换框，谁才是目标","区分误跟、主体身份与操作者主动换人。"),
 ("dropout","失测后是否继续预测","持续迎面和突然停步的收益方向相反。"),
 ("z8-direction","Z8 连拍的两倍波动","相邻反向变化、同趟聚集和时间依赖。"),
 ("z8-prediction","能否提前预警","跨趟预测下一次分数下降或镜位码变化。"),
 ("z8-confounds","分数还是拍摄先后","同一趟的结果码与清晰度看似一致，拍摄顺序也足以解释。"),
 ("z8-policy","预警后要不要跳过照片","175 张预警候选里，69 张分数没有下降。")
]),
("清晰度","眼位、裁片与模糊",[
 ("forest","鸟身与眼睛是两个分母","复核 1,000 个已发布输入中的几何支持和标注流程。"),
 ("eye-review","两人独立复标","用合成练习试走无提示眼位复核流程。"),
 ("texture","框只挪四个像素","同一张图换取样框，分数也会翻倍或减半。"),
 ("stack","真实调焦序列","用分辨率标靶和自然图像核查尺度、局部峰值与盲评。"),
 ("reblur","两帧形状拟合","在合成退化里，哪几项检验能通过。"),
 ("reblur-bath","真实离焦的反例","调焦轨道上的模糊不一定被判为圆形。"),
 ("motion","真实抖动的反例","已知手抖的局部区域仍可能读成圆形。"),
 ("tri-read","纸靶读数和拒绝条件","严重模糊、过曝、遮挡和替代纹理。"),
 ("tri-bench","几何模型的 35,208 幅图","单侧画质改变会让焦面不动时也报方向。"),
 ("wave","只换三张中央参考","同一批待测照片在衍射模型下改变判读。"),
 ("witness","压暗与模糊分开看","两种补救都只通过五项中的两项。"),
 ("reseat","找到峰值再固定重拍","用另一批机位检验参考选择和回位误差。"),
 ("spacing","前后间距与实际抖动形状","将八种实测运动核施加于模拟靶图。"),
 ("spacing-check","三卡间距的数值复核","改变图像计算的精度和采样方式，核查判读是否稳定。")
]),
("文件解析","工具缺口与回归样本",[
 ("afcompat","同为 0402，点名一样吗","对照 Exiv2 和 ExifTool 的实际输出，并逐位检查两种网格。"),
 ("burst56","为什么连拍号会消失","ExifTool 条件判断、五份完整文件及候选修正。"),
 ("infinity","26002 米还是无穷远","同一文件改变读取选项，显示改变而数值不变。"),
 ("gallery","从 AF-A 找到 AF-C","三家评测站的 119 次 Z5II 拍摄。"),
 ("geometry","裁切后四个框越出画面","公开公式、真实文件与未知的回放位置。"),
 ("overlay-audit","比较两张照片时，对焦框属于哪一张","用相同尺寸的两份文件复算 NFView 分界两侧的归属。"),
 ("lattice","单点格距与编号","核对坐标格子和原始样片范围。"),
 ("word","两个数能指明主点吗","两张反例足以否定简单的主点填补。"),
 ("sift","Sift 对高度裁切的处理","把样本元数据与已有实现逐项对照。"),
 ("shift","像素位移的单字节反例","正常拍摄文件也能出现同一标记。"),
 ("shift_positive","还缺哪类阳性对照","记录尚未取得的实拍组与联合筛查的边界。")
])]


def link(k):
    if k.startswith('@'):return 'examples/'+k[1:]+'.html'
    if k.startswith('../'):return k+'.html'
    return 'docs/'+k+'.html'


def build():
    tabs=['<button aria-pressed="true" data-group="all">全部</button>']
    blocks=[]
    keys=[]
    for i,(label,heading,cases) in enumerate(SECTIONS):
        tabs.append(f'<button data-group="{i}" aria-pressed="false">{label}</button>')
        lines=[]
        for key,title,caption in cases:
            keys.append(key)
            lines.append(f'<a class="entry" href="{link(key)}"><b>{escape(title)}</b><span>{escape(caption)}</span></a>')
        blocks.append(f'<section class="bundle" data-group="{i}"><h3>{heading}</h3><div class="grid">{"".join(lines)}</div></section>')
    if len(keys)!=len(set(keys)):raise ValueError("Duplicate")
    missing={p.stem for p in (ROOT/'docs').glob('*.md')}-set(keys)
    if missing:raise ValueError('Unlisted documents: '+str(missing))
    return PAGE.replace('@@TABS@@',''.join(tabs)).replace('@@GROUPS@@',''.join(blocks)).replace('@@COUNT@@',str(len(keys)))

PAGE=r"""<!doctype html><html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>绿框与焦面 · 尼康 Z 自动对焦研究</title><style>
*{box-sizing:border-box}html{scroll-padding-top:14px}
body{margin:0;background:#f4f5f1;color:#12343a;font:16px/1.68 system-ui,"Microsoft Yahei",sans-serif;font-variant-numeric:tabular-nums}
[hidden]{display:none!important}
main,nav,footer,.intro{margin:auto;width:min(1180px,92%)}
a{color:#08675d;text-underline-offset:4px;text-decoration-thickness:1px}
header{background:#102e33;color:#fff}
nav{display:flex;align-items:center;gap:25px;padding:18px 0;flex-wrap:wrap;font-size:14px;border-bottom:1px solid #315056}
nav a,.intro a{color:#f3faf7;text-decoration:none}
nav a:hover,.intro a:hover{text-decoration:underline}
nav b{font:600 16px Consolas,monospace;letter-spacing:1px;margin-right:auto;display:flex;align-items:center;gap:9px}
.ico{display:inline-block;border:2px solid #a5debd;width:22px;height:18px;border-radius:3px;position:relative}
.ico:before{content:"";position:absolute;inset:3px 5px;background:#a5debd}
.intro{display:grid;grid-template-columns:1.1fr 1fr;gap:50px;align-items:center;padding:43px 0 48px}
.kicker{font:600 13px Consolas,monospace;letter-spacing:1.1px;color:#95d5c4}
h1{font-size:clamp(34px,4vw,55px);letter-spacing:-.055em;font-weight:740;margin:15px 0 20px;line-height:1.2}
p{margin:6px 0 15px}.intro p{color:#d2e4e2;max-width:36em}
.intro .links{display:flex;align-items:center;gap:23px;flex-wrap:wrap;margin:26px 0 4px}
.intro a.cta{background:#c6ebbf;color:#10392d;font-weight:700;padding:10px 18px;border-radius:6px}
.figure{background:#1c4046;border:1px solid #36565d;border-radius:11px;display:block;min-width:0;padding:18px 21px}
.figure svg{width:100%;display:block;margin:9px auto 0}
.figure small{color:#bed0d2;line-height:1.5;display:block}
.figure .line{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap}
.figure .line span{font-size:13px;color:#c2eecb}
h2,h3{line-height:1.35;text-wrap:balance}
h2{font-size:clamp(23px,2.2vw,29px);margin:32px 0 9px;letter-spacing:-.035em}
h3{font-size:19px;margin:24px 0 14px}
.sub{color:#50676a;font-size:15px}
.paths,.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
.paths{margin:16px 0 29px}
.path{display:flex;align-items:flex-start;flex-direction:column;background:#fff;padding:20px 21px;border:1px solid #d6dfdc;border-radius:10px}
.path h3{margin:6px 0 7px}.path p{color:#435c61;font-size:15px;margin:1px 0 15px}
.path div{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:15px;margin-top:auto}
.path label{font:700 13px Consolas,monospace;letter-spacing:.7px;color:#387068}
.news{display:grid;grid-template-columns:1fr 1fr;gap:1px;background:#d7e1db;border:1px solid #d7e1db;border-radius:9px;overflow:hidden;margin:14px 0 37px}
.news a{display:block;text-decoration:none;background:#e8f0ea;padding:17px 20px;color:inherit}
.news strong{font-size:18px;color:#0d6259}.news p{font-size:14px;margin:6px 0 0;color:#3b5556}
.news a:hover,.entry:hover{background:#e2f1e8}
.library{border-top:1px solid #cad8d3}
.search{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:12px;margin-bottom:13px}
input,button{font:inherit;line-height:1.5;color:#14423e;border:1px solid #c2d2cc;background:white;border-radius:6px;padding:7px 14px;max-width:100%}
button{cursor:pointer;font-size:14px}
button[aria-pressed=true]{color:#fff;background:#10685c;border-color:#10685c}
button:hover{border-color:#10685c}input{width:min(360px,100%);font-size:15px}
#tabs{display:flex;gap:7px;flex-wrap:wrap;margin:7px 0}
.bundle h3{padding-left:10px;border-left:4px solid #518c79}
.grid{gap:9px}
.entry{display:flex;flex-direction:column;padding:14px 16px;background:white;border:1px solid #dbe3df;border-radius:7px;min-width:0;color:inherit;text-decoration:none}
.entry b{font-size:16px;line-height:1.5}.entry span{color:#526a6b;font-size:14px;margin-top:5px}
footer{border-top:1px solid #d3dfd9;margin-top:38px;padding:18px 0 44px;color:#4f6865;font-size:14px}
footer a{display:inline-block;margin-right:20px}
@media(max-width:900px){.intro{grid-template-columns:1fr 1fr;gap:22px}.paths,.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.path:last-child{grid-column:1/-1}nav{gap:16px}}
@media(max-width:680px){nav b{width:100%;font-size:15px}nav{font-size:13px;gap:9px 17px}.intro{grid-template-columns:1fr;gap:24px;padding:26px 0}
h1{font-size:clamp(28px,7.2vw,38px);letter-spacing:-.045em;margin:11px 0 14px}.intro p{font-size:15px}.intro .links{margin-top:19px;gap:14px;font-size:15px}
.figure{padding:14px 14px}.figure .line b{font-size:15px}
.paths,.grid,.news{grid-template-columns:1fr}.paths{gap:9px}button{font-size:13px;padding:7px 11px}h2{margin-top:24px}
.path{padding:16px}.entry{padding:13px}.search{align-items:stretch}.search input{width:100%}}
</style></head><body id="top">
<header><nav><b><span class="ico"></span> NIKON Z　/　AF LAB</b>
<a href="../af-lab/docs/landscape.html">项目与视频</a><a href="#start">先拍一趟</a><a href="#library">全部研究</a><a href="README.html">交接说明</a></nav>
<div class="intro"><div><div class="kicker">2026.12.13　/　独立研究　·　v0.2.0</div>
<h1>绿框亮了，焦点在哪？</h1>
<p>相机作出合焦判断时，照片里指定的细节有多清晰？这里把框色、镜位记录、焦面方向和成片盲评分开检查。暂按 Z5II 规划，机身和三支镜头还没有实拍标定。</p>
<div class="links"><a class="cta" href="README.html">先看研究结论　→</a><a href="../af-lab/docs/landscape.html">开源调查与六期视频 ↗</a></div>
</div>
<a class="figure" href="examples/rows/explore.html">
<div class="line"><b>蓝色位置的水平残差</b><span>7 份 Z5II 无损 NEF ↗</span></div>
<svg viewBox="0 0 480 196" role="img" aria-label="行号除以十二余九的残差降幅，前 3 张约 27%，另外 4 张为 14.63%、35.7%、4.86%、13.64%">
<path d="M16 148H468 M16 83H468 M16 18H468" fill="none" stroke="#385b60"/>
<path d="M16 115.5H468" stroke="#ecc784" stroke-dasharray="4 5"/>
<path d="M208 8 V176" stroke="#587679" stroke-dasharray="3 5"/>
<g fill="#9bddbc"><rect x="26" y="60.2" width="40" height="87.8" rx="3"/><rect x="88" y="61.1" width="40" height="86.9" rx="3"/><rect x="150" y="60.2" width="40" height="87.8" rx="3"/></g>
<g fill="#73bbc2"><rect x="226" y="100.5" width="40" height="47.5" rx="3"/><rect x="289" y="32" width="40" height="116" rx="3"/><rect x="415" y="103.7" width="40" height="44.3" rx="3"/></g>
<rect x="352" y="132.2" width="40" height="15.8" rx="3" fill="#edc17f"/>
<g fill="#f0ffff" font-family="Consolas,monospace" font-size="16" text-anchor="middle" font-weight="bold">
<text x="46" y="51">27.0</text><text x="108" y="52">26.7</text><text x="170" y="51">27.0</text>
<text x="246" y="91">14.6</text><text x="309" y="23">35.7</text><text x="372" y="110" fill="#f7d399">4.9</text><text x="435" y="95">13.6</text></g>
<g fill="#d5e8e7" font-family="Consolas,monospace" font-size="14" text-anchor="middle">
<text x="46" y="168">7745</text><text x="108" y="168">7744</text><text x="170" y="168">7746</text>
<text x="246" y="168">DK04</text><text x="309" y="168">DK06</text><text x="372" y="168">PB01</text><text x="435" y="168">PB02</text></g>

</svg>
<small>每隔 12 行，最低值都在同一组。图示相对降幅（%），橙色样本未过 10% 的虚线门槛。仅凭这条规律还不能定位物理相位像素。</small></a></div></header>
<main><section id="start"><h2>下次拿到相机，先选一件事做</h2>
<p class="sub">第一项最接近连续对焦问题。另两项分别核查焦面方向和背屏显示。不要在同一轮同时改几个条件。</p>
<div class="paths">
<article class="path"><label>01 / 静态基线</label><h3>按着 AF-ON 会发软吗？</h3>
<p>固定 24–120mm 在 85mm、f/4，对静止纸靶持续按和松开各拍一趟。先确认能分辨清晰与发软。</p>
<div><a href="../af-lab/docs/field-guide.html">第一趟怎么拍</a><a href="../af-lab/examples/blind.html">试盲评</a><a href="examples/preflight/index.html">预检</a><a href="docs/bounds.html">复核</a></div></article>
<article class="path"><label>02 / 焦面参照</label><h3>发软时焦面移向哪边？</h3>
<p>在中央纸靶前后各加一张参照卡。先看 B01 第 6 张的模拟误报，再决定要不要打印。</p>
<div><a href="examples/tri-demo/index.html">看误报</a><a href="examples/tri-target/index.html">算摆位</a><a href="docs/tri-target.html">操作说明</a></div></article>
<article class="path"><label>03 / 绿框判读</label><h3>框色和照片能对上吗？</h3>
<p>电脑显示编号。让手机同时录下实体号码和相机背屏，保留黑屏、变色和缺帧。</p>
<div><a href="docs/sync.html">怎么摆</a><a href="examples/sync/index.html">开编号板</a><a href="examples/sync/review.html">配对示例</a><a href="docs/eye-field.html">人眼实拍</a><a href="examples/eye-field/index.html">核对记录</a></div></article>
</div></section>
<h2>四个值得点开的结果</h2>
<div class="news">
<a href="docs/burst56.html"><strong>同一趟的五个字段为什么全空？　↗</strong>
<p>五个完整文件复现。ExifTool 单行候选修正附有 273 个合成用例，修改仅用于独立测试副本。</p></a>
<a href="examples/tri-bench/explore.html"><strong>只换参考，404 张照片被改判　↗</strong>
<p>576 张几何零位合成照片完全没变。改变三张参考，新增 404 次方向误报。</p></a>
<a href="examples/transfer/index.html"><strong>慢一倍，能靠预测补回来吗？　↗</strong>
<p>用 5,010 段行走轨迹做仿真。测距误差前后独立时领先 5.57 个百分点，相关时落后 4.68。</p></a>
<a href="examples/dropout/index.html"><strong>短暂遮挡后，目标还在靠近吗？　↗</strong>
<p>改动迎面、急停与反向的比例，看继续预测何时帮忙，何时反而漏掉照片。</p></a>
</div>
<section id="library" class="library"><div class="search"><h2>查找研究与操作说明</h2>
<input type="search" id="search" placeholder="输入关键词，如「85」「绿框」「标定」" aria-label="查找研究"></div>
<div id="tabs">@@TABS@@</div>
<div class="sub" id="counter" role="status">共 @@COUNT@@ 个入口</div>
<div id="groups">@@GROUPS@@</div>
</section></main><footer>
<a href="#top">回到开头</a><a href="../af-lab/index.html">首版实验室</a><a href="docs/reproduce.html">复算</a><a href="docs/distribution.html">贡献与许可</a>
<p>本地研究候选版。没有接入相机，没有替换固件，没有对外提交。链接中的外部文献和样本需联网。</p></footer>
<script>
let selection="all";
const buttons=document.querySelectorAll("#tabs button"),bundles=document.querySelectorAll(".bundle"),search=document.getElementById("search");
function filter(){
 let count=0,q=search.value.trim().toLowerCase();
 buttons.forEach(b=>b.setAttribute("aria-pressed",b.dataset.group===selection));
 bundles.forEach(g=>{
   let match=selection==="all"||selection===g.dataset.group, seen=0;
   g.querySelectorAll(".entry").forEach(item=>{
      const txt=(item.textContent+" "+item.getAttribute("href")+" "+g.querySelector("h3").textContent).toLowerCase();
      const show=match&&txt.includes(q);item.hidden=!show;if(show)seen++;
   });
   g.hidden=seen===0;count+=seen;
 });
 document.getElementById("counter").textContent=count?"显示 "+count+" / @@COUNT@@ 个入口":"没有符合条件的入口。可清空搜索，或切回全部。";
}
buttons.forEach(b=>b.addEventListener("click",()=>{selection=b.dataset.group;filter()}));
search.addEventListener("input",filter);filter();
</script></body></html>"""


if __name__=='__main__':
    (ROOT/'index.html').write_text(build(),'utf8',newline='\n')
