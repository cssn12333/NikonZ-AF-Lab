"""Build local reading pages from the trusted adjacent notes. Python Markdown 3.9."""
from pathlib import Path
import html,re,sys
import markdown

ROOT = Path(__file__).resolve().parent
PROJECTS = ['Eye-defocus','Bitmap-columns','ExifTool-first','Burst56-history','Exiv2-9547','NFView-size']
STYLE = """
*{box-sizing:border-box}body{margin:0;color:#172f36;background:#f3f3ed;font:17px/1.88 system-ui,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:#006760;text-underline-offset:.2em;text-decoration-thickness:1px}a:hover{color:#9b3b09}a:focus-visible{outline:3px solid #ca7504;outline-offset:4px}
main,.nav,.foot{width:min(960px,94%);margin:auto}.nav,.foot{display:flex;gap:16px;flex-wrap:wrap;justify-content:space-between;align-items:center;padding:20px 4px;font-size:14px}.nav strong{letter-spacing:.14em;font-size:13px;font-weight:700}
main{background:#fffffc;padding:clamp(18px,5.5vw,58px);border:1px solid #e0e2d8;border-radius:18px}h1,h2,h3{line-height:1.36;text-wrap:pretty}
h1{font-size:clamp(1.65rem,4.5vw,2.42rem);margin:0 0 .6em}h2{font-size:1.4rem;margin:1.95em 0 .65em;padding-top:.95em;border-top:1px solid #d5ded9}h3{font-size:1.12rem;margin:1.3em 0 .5em}p{margin:.8em 0}
h1+p,p.intro{font-size:1.07em}li{margin:.7em 0}ul,ol{padding-left:1.55em}li::marker{color:#06735c;font-weight:bold}
code,pre{font: .9em/1.65 "Cascadia Mono",consolas,monospace}code{background:#f0f3ed;border-radius:4px;padding:.13em .31em}pre{padding:15px 17px;background:#16363c;color:#f8f6e9;border-radius:10px;overflow:auto;white-space:pre}pre code{background:none;font-size:1em;padding:0}
.scroll{max-width:100%;overflow-x:auto;border-radius:10px;border:1px solid #cfddd6;margin:18px 0 12px}table{border-collapse:collapse;width:100%;font-size:.91em;line-height:1.6;text-align:left}th,td{padding:12px 14px;vertical-align:top;min-width:102px}th{background:#16393a;color:#fff}th a{color:#f6f9ca}td{border-top:1px solid #dbe3de}tr:nth-child(even) td{background:#f2f6f1}
#landing tr td:first-child{min-width:170px;font-weight:bold}#landing tr td:nth-child(2){min-width:220px}#landing tr td:last-child{min-width:132px}#landing .nav{color:#faf9ef}#landing .nav a{color:#a6f1d9}#landing{background:linear-gradient(#102f34 0,#173d3e 285px,#f3f3ed 285px)}
#landing main{border-top:6px solid #f3a44a}#landing li>a:first-child{font-weight:bold}.actions{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}.actions a{color:#fff;background:#00675b;text-decoration:none;border-radius:10px;padding:10px 18px;font-weight:700}.actions a+ a{background:#173d3e}.actions a:hover{background:#98400e}.foot{color:#46625e;padding-bottom:38px}
@media(max-width:660px){body{font-size:16px}.nav,.foot{padding:14px 2px;gap:8px}.nav strong{font-size:12px}.nav a{font-size:13px}th,td{padding:10px}h2{font-size:1.24rem}.actions a{padding:8px 12px;flex:1 1 auto;text-align:center}
#landing table,#landing tbody,#landing tr,#landing td{display:block}#landing td{border:none;background:none;padding:5px 10px}#landing tr{padding:7px;background:#f2f6f1}#landing tr+tr{border-top:1px solid #bfcfc6}#landing thead{display:none}}
"""
def render(doc):
    sub = doc.parent!=ROOT
    prefix = '../' if sub else ''
    body=markdown.markdown(doc.read_text('utf8'),extensions=['tables','fenced_code','sane_lists'],output_format='html5')
    body=re.sub(r'href="(?!https?://)([^"]+)\.md"',r'href="\1.html"',body)
    body=body.replace('<table>','<div class="scroll" role="region" aria-label="数据表" tabindex="0"><table>').replace('</table>','</table></div>')
    title=html.unescape(re.sub(r'<[^>]+>','',body.split('</h1>')[0]))
    en=doc.name in ('report.md','PR-review.md')
    if sub:
        nav='<a href="../index.html">← 补充研究</a>'
        if doc.name!='README.md':
            nav+='<a href="README.html">本项说明</a>'
    else:
        nav='<a href="ExifTool-first/README.html">先看投稿材料 →</a>'
        body=body.replace('</p>','''</p><div class="actions"><a href="Eye-defocus/index.html">试算大光圈离焦</a><a href="Bitmap-columns/index.html">重排实拍点阵</a></div>''',1)
    return f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; object-src 'none'">
<title>{html.escape(title)} · Nikon Z 补充研究</title><style>{STYLE}</style></head>
<body id="{'note' if sub else 'landing'}"><div class="nav"><strong>NIKON Z　 /　AF　 ·　2026.12.13</strong>{nav}</div>
<main lang="{'en' if en else 'zh-CN'}">{body}</main>
<div class="foot"><a href="{prefix}index.html">补充研究首页</a><a href="{doc.name}">查看 Markdown</a><span>原创代码 MIT　·　研究内容 CC BY 4.0</span></div></body></html>
'''

if __name__=='__main__':
    out=Path(sys.argv[1]).resolve()
    out.mkdir(parents=True,exist_ok=False)
    items=[ROOT/'README.md']+[d for p in PROJECTS for d in sorted((ROOT/p).glob('*.md'))]
    for doc in items:
        rel=doc.relative_to(ROOT)
        target=out/('index.html' if doc.parent==ROOT else rel.with_suffix('.html'))
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('x',encoding='utf8',newline='\n') as f:
            f.write(render(doc))
    print(len(items),'pages')
