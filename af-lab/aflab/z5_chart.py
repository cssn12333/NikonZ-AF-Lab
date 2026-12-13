"""Static, dependency-free multi-point projections for the three review cases."""

MODELS = (("fp_full", "○", "Focus Points"), ("nfview", "＋", "NFView"), ("digikam", "◇", "digiKam"))

STYLE = """
*{box-sizing:border-box}
body{margin:0 auto;max-width:1320px;padding:38px 3vw 24px;background:#f6f6f2;color:#152632;
font:16px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
h1{font-size:clamp(26px,3vw,40px);line-height:1.3;margin:.3em 0}
h2{font-size:21px;margin:0;display:flex;justify-content:space-between;align-items:baseline}
small{font-size:13px;font-weight:400;color:#536572}
p{margin:6px 0 14px}
header>strong{letter-spacing:.12em;font-size:13px;color:#136862}
main{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:12px}
article{padding:16px 14px;border:1px solid #d1dadd;background:white;border-radius:7px}
article p{font-size:14px;margin:12px 0 0}
svg{width:100%;height:auto;display:block;margin:8px 0 0}
svg text{font:19px "Segoe UI","Microsoft YaHei",sans-serif;fill:#536572}
svg .warn{fill:#993b21}svg g[transform]{pointer-events:bounding-box}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:4px 3px;border-bottom:1px solid #dce4e8;text-align:right}
th:first-child,td:first-child{text-align:left}
.fp_full{color:#006f69}.nfview{color:#304fc4}.digikam{color:#b33a11}
input{accent-color:#005a54;margin:0 .35em 0 0;vertical-align:middle;width:16px;height:16px}
label{font-weight:600;white-space:nowrap;display:inline-block;margin-right:20px;cursor:pointer}
#fp_full:not(:checked)~main svg .fp_full,#nfview:not(:checked)~main svg .nfview,
#digikam:not(:checked)~main svg .digikam{display:none}
footer{border-top:1px solid #bcc9cb;margin-top:24px;padding-top:10px;font-size:14px;color:#425762}
@media(max-width:960px){main{grid-template-columns:1fr}article{max-width:600px;width:100%;margin:auto}}
@media print{body{padding:0;background:white}main{grid-template-columns:repeat(3,1fr);gap:6px}
article{padding:8px;break-inside:avoid}table,article p{font-size:11px}input{display:none}svg g{display:inline!important}}
"""


def panel(records, sample, key, note):
    points = [p for p in records if p["id"] == sample]
    selected = next(p for p in points if p["point"] == key)
    w, h, crop = selected["width"], selected["height"], selected["crop"]
    scale = 360 / h
    left, top, width = (610 - w * scale) / 2, 30, w * scale
    grid = []
    for k in range(1, 6):
        x = left + width * k / 6
        y = top + 60 * k
        grid.append(f'M{x:.2f} {top}v360M{left} {y}h{width}')
    shapes = {
        "fp_full": '<circle r="6.2"/>',
        "nfview": '<path d="M-5.5 0H5.5M0 -5.5V5.5"/>',
        "digikam": '<path d="M0 -9L9 0L0 9L-9 0Z"/>',
    }
    svg = [
        f'<svg viewBox="0 0 610 484" role="img" aria-label="{sample} {crop} {key} 多点坐标比较">',
        f'<rect x="{left}" y="{top}" width="{width}" height="360" fill="#f8fbfc" stroke="#75929b"/>',
        f'<path d="{"".join(grid)}" stroke="#d9e3e5" stroke-dasharray="4 4"/>',
        f'<text x="{left}" y="21">0, 0</text>',
        f'<text x="{left+width}" y="21" text-anchor="end">{w} × {h}</text>',
    ]
    if crop == "1:1":
        svg += [
            f'<rect x="{left}" y="391" width="{width}" height="71" fill="#fff0e7"/>',
            '<text x="492" y="383" class="warn">画面下沿</text>',
            '<text x="492" y="412" class="warn">L 行</text>',
            '<text x="492" y="451" class="warn">M 行</text>',
        ]
    table = []
    for model, symbol, name in MODELS:
        svg.append(f'<g class="{model}" stroke="currentColor" fill="none">')
        for point in points:
            x, y = point[f"{model}_x"], point[f"{model}_y"]
            sx, sy = left + x * scale, top + y * scale
            emphasized = point["point"] == key
            style = 'stroke-width="2.6"' if emphasized else 'stroke-width="2" opacity=".68"'
            size = 1.55 if emphasized else 0.78
            svg.append(
                f'<g transform="translate({sx:.3f} {sy:.3f}) scale({size})" {style}>'
                f'<title>{name} · {point["point"]} ({x:.2f}, {y:.2f})</title>{shapes[model]}</g>'
            )
        svg.append("</g>")
        x, y = selected[f"{model}_x"], selected[f"{model}_y"]
        table.append(f'<tr><td class="{model}">{symbol} {name}</td><td>{x:.2f}</td><td>{y:.2f}</td></tr>')
    svg.append("</svg>")
    return (
        f'<article><h2>{crop} · {key}<small>#{sample}　{len(points)} 点</small></h2>'
        + "\n".join(svg)
        + f'<table><thead><tr><th>{key} 中心</th><th>x / px</th><th>y / px</th></tr></thead>'
        + '<tbody>' + "".join(table) + f'</tbody></table><p>{note}</p></article>'
    )


def render(points):
    toggles = "".join(
        f'<input id="{k}" type="checkbox" checked><label class="{k}" for="{k}">{s} {name}</label>'
        for k, s, name in MODELS
    )
    figures = [
        panel(points, 7745, "H8", "全画幅下，H8 的圆圈与菱形横向相隔约 529 像素。请对照同一张照片的机内回放。"),
        panel(points, 7737, "H8", "DX 裁切后，H8 的圆圈与菱形几乎重叠。此处采用大尺寸输出画布。"),
        panel(points, 7740, "M12", "方形裁切中，digiKam 公式有 11 个中心落在底边以下。框的部分边缘仍可能可见。"),
    ]
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Z5II 多点坐标复核</title><style>{STYLE}</style></head>
<body><header><strong>NIKON Z5II　/　AFInfo2 0402</strong>
<h1>同一个对焦点，三个工具会把它画在哪里？</h1>
<p>三张公开样本的活动点阵。勾选图层查看不同公式，悬停标记可读出点名和坐标。放大的标记对应下方表格。</p></header>
{toggles}<main>{"".join(figures)}</main>
<footer>仅按公开源码计算中心位置。所有样本的方向均为 1，原点在左上角，横轴向右、纵轴向下。
灰色虚线仅用于比较相对位置。Focus Points 采用完整画布输入假设，NFView 采用 L 尺寸预览假设。
图中没有原始画面，未验证软件最终显示或真实焦平面。数据来自 raw.pixls.us 的 CC0 样本，公式和复核步骤见 z5-metadata.md。</footer>
</body></html>
"""
