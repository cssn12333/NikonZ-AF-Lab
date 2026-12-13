"""Produce static local reading copies of this project's trusted Markdown only."""
from html import escape
from pathlib import Path
import os,re,sys
import markdown
from markdown.extensions.toc import slugify_unicode

ROOT=Path(__file__).resolve().parents[1]
OTHER=ROOT.parent/'af-lab'
sys.path.insert(0,str(OTHER))
from aflab.docs import STYLE

EXTRA="""
:root{scroll-padding-top:12px}
body{letter-spacing:.005em}
article{max-width:1030px}
article img{display:block;width:auto;max-width:100%;height:auto;border:1px solid #d9e0dc;border-radius:8px;background:#fff;margin:22px auto}
details{background:#e9efeb;border:1px solid #d6e2dd;border-radius:8px;padding:10px 18px;margin:14px 0 24px;color:#1f4c4d}
details li{margin:2px 0}details a{text-decoration:none}details a:hover{text-decoration:underline}
summary{cursor:pointer;font-size:14px;font-weight:600}
nav div{flex-wrap:wrap}nav a:first-child{letter-spacing:.025em}
nav a:hover{text-decoration:underline}footer{width:min(1030px,92%);margin:auto;border-top:1px solid #cedeD6;padding:20px 0 44px}
footer a{margin-right:20px}
@media(max-width:600px){td{min-width:85px}article{padding:8px 0 25px}article img{border-radius:2px}pre{font-size:13px}nav div{gap:10px;padding:13px 0}nav a:first-child{font-size:14px}}
@media print{h2,h3{break-after:avoid}img{max-height:185mm;object-fit:contain}summary,details,footer{display:none}}
"""


def destination(p):
    # Keep the machine-generated timing report fixture identical to CLI output.
    if p==ROOT/'examples/timing/example/report.md':
        return ROOT/'examples/timing/reading.html'
    return p.with_suffix('.html')


def render(p):
    dest=destination(p)
    top='../'*(len(dest.relative_to(ROOT).parts)-1)
    source_link=p.relative_to(dest.parent).as_posix()
    raw=p.read_text('utf8')
    title=escape(raw.splitlines()[0].lstrip('# ').replace(chr(96),''))
    md=markdown.Markdown(extensions=['tables','fenced_code','sane_lists','toc'],
                         extension_configs={'toc':{'toc_depth':'2-2','slugify':slugify_unicode}})
    body=md.convert(raw)
    def repl(m):
        target=m[1]
        if ':' not in target and not target.startswith('/'):
            path=(p.parent/(target+'.md')).resolve()
            if path.is_file() and (path.is_relative_to(ROOT) or
                                   path.is_relative_to(OTHER) and path.with_suffix('.html').exists()):
                return 'href="'+Path(os.path.relpath(destination(path),dest.parent)).as_posix()+(m[2] or '')+'"'
        return m[0]
    body=re.sub(r'href="([^"]+?)\.md(#[^"]*)?"',repl,body)
    body=body.replace('<table>','<div class="table" tabindex="0"><table>').replace('</table>','</table></div>')
    if len(md.toc_tokens)>=3:
        body=body.replace('</h1>',f'</h1><details><summary>本页目录 · {len(md.toc_tokens)} 节</summary>{md.toc}</details>',1)
    nav=f'<a href="{top}index.html">← AF LAB / Z</a><a href="{top}README.html">使用说明</a><a href="{source_link}">Markdown</a>'
    html=f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data: file:">
<title>{title} · AF Lab</title><style>{STYLE}{EXTRA}</style></head>
<body id="top"><nav><div>{nav}</div></nav><article>{body}</article>
<footer><a href="#top">回到开头</a><a href="{top}index.html">研究首页</a><a href="{top}docs/reproduce.html">复算方法</a></footer></body></html>
"""
    dest.write_text(html,'utf8',newline='\n')


def main():
    sources=[ROOT/'README.md',*sorted((ROOT/'docs').glob('*.md')),*sorted((ROOT/'examples').rglob('*.md'))]
    paths=[p for p in sources if p.exists()]
    for p in paths:render(p)
    print('Reading editions:',len(paths))


if __name__=='__main__':main()
