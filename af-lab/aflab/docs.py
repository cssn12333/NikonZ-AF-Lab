"""Optional local reading editions. Render only this project's trusted Markdown."""
from html import escape
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f5f6f2;color:#183133;font:16px/1.85 system-ui,"Microsoft YaHei",sans-serif}
nav{background:#102e32;color:#fff}
nav div,article{width:min(1060px,92%);margin:auto}
nav div{padding:16px 0;display:flex;align-items:center;gap:22px;font-size:14px}
nav a{color:#fff;text-decoration:none}
nav a:first-child{font:bold 16px Consolas,monospace;letter-spacing:.06em;margin-right:auto}
article{padding:20px 0 60px;overflow-wrap:anywhere}
h1,h2,h3{line-height:1.4;text-wrap:balance}
h1{font-size:clamp(26px,3vw,36px);letter-spacing:-.02em;margin:28px 0 22px}
h2{margin:38px 0 20px;padding-top:24px;border-top:1px solid #c9d8d4;font-size:23px}
h3{font-size:19px;margin:30px 0 12px}
a{color:#006b61;text-underline-offset:3px;text-decoration-thickness:1px}
li{margin:8px 0}
ul,ol{padding-left:1.6em}
code,pre{font:14px/1.6 Consolas,monospace}code{background:#e4ece8;padding:.1em .28em;border-radius:3px}
pre{overflow:auto;color:#f5faf7;background:#163438;border-radius:7px;padding:16px}pre code{background:none;padding:0}
.table{overflow:auto;margin:14px 0 24px;border:1px solid #d5dfdc;border-radius:6px;background:#fff}
table{width:100%;border-collapse:collapse;font-size:14.5px;line-height:1.7;min-width:600px;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:10px 13px;vertical-align:top;border:1px solid #e1e8e4;border-width:0 1px 1px 0}
th{background:#dfece6}td:first-child{font-weight:550}td{min-width:70px}
table.wide td:first-child,table.wide th:first-child{width:20%;min-width:145px}
tr:last-child td{border-bottom:none}
tr:hover td{background:#f3f8f4}
blockquote{margin:10px 0;padding:5px 16px;border-left:4px solid #447d75}
@media(max-width:600px){body{font-size:15px}nav div{gap:12px}h1{margin-top:16px}}
@media print{body{background:white;font-size:10pt}nav{display:none}.table{overflow:visible}table{min-width:0;font-size:8pt}td,th{min-width:0;padding:4px}tr{break-inside:avoid}pre{white-space:pre-wrap;background:white;color:black}}
"""


def render(path):
    import markdown
    top = "../" * (len(path.relative_to(ROOT).parts) - 1)
    text = path.read_text("utf-8")
    title = escape(text.splitlines()[0].strip("# "))
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    def link(match):
        value = match[1]
        if ":" not in value and (path.parent / (value+".md")).resolve().is_relative_to(ROOT):
            if (path.parent / (value+".md")).is_file():
                return 'href="'+value+'.html"'
        return match[0]
    body = re.sub(r'href="([^"]+)\.md"', link, body)
    body = body.replace("<table>", '<div class="table"><table>').replace("</table>", "</table></div>")
    if path.stem == "landscape":
        body = body.replace("<table>",'<table class="wide">')
    page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title} · AF Lab</title><style>{STYLE}</style>
<nav><div><a href="{top}index.html">← AF LAB</a><a href="{top}README.html">使用说明</a><a href="{path.name}">Markdown</a></div></nav>
<article>{body}</article></html>
"""
    path.with_suffix(".html").write_text(page, encoding="utf-8", newline="\n")


def main():
    paths = [ROOT/"README.md", *sorted((ROOT/"docs").glob("*.md")), ROOT/"examples/z5/issue-draft.md"]
    for path in paths:
        render(path)
    print(f"Generated {len(paths)} local reading editions")


if __name__ == "__main__":
    main()
