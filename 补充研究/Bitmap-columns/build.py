"""Embed the checked CSV into a single offline viewer."""
import argparse, json
from pathlib import Path
from columns import load,tests,calculate

ROOT = Path(__file__).resolve().parent

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    args = p.parse_args()
    tests()
    rows = load(ROOT/'masks.csv')
    calculate(rows)
    records = [dict(id=r['id'],model=r['model'],bits=r['indices']) for r in rows]
    records.extend([dict(id='单点',model='合成',bits=[22]),
                    dict(id='斜线',model='合成',bits=[0,22,44,66])])
    source = (ROOT/'viewer.txt').read_text('utf8')
    if source.count('@@RECORDS@@')!=1:
        raise ValueError('template')
    raw = json.dumps(records,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        f.write(source.replace('@@RECORDS@@',raw))

if __name__=='__main__':
    main()
