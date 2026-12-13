"""Estimate how well alternate column counts preserve local mask adjacency.

Exploratory, model labels used for group summaries only. No photos or dependencies.
All bit numbers are zero based. No conversion to image coordinates.
"""
import argparse, csv, hashlib, json, math
from pathlib import Path
from fractions import Fraction

WIDTHS = range(11,40)
HERE = Path(__file__).resolve().parent


def load(path):
    with path.open(encoding='utf8',newline='') as f:
        records = list(csv.DictReader(f))
    for key in ['id','image_sha256']:
        if len({r[key] for r in records}) != len(records):
            raise ValueError('duplicate '+key)
    for row in records:
        indices = list(map(int,row['indices'].split()))
        if (not indices or sorted(set(indices))!=indices or len(indices)!=int(row['points'])
                or indices[0]<0 or indices[-1]>=304):
            raise ValueError('unexpected mask')
        row['indices'] = tuple(indices)
    return records


def inspect(indices,width):
    bits = set(indices)
    horizontal = sum(i%width!=width-1 and i+1 in bits for i in bits)
    vertical = sum(i+width in bits for i in bits)
    # Independent coordinate implementation, including component sizes.
    cells = {divmod(i,width) for i in bits}
    edges = sum(abs(r-y)+abs(c-x)==1 for r,c in cells for y,x in cells)//2
    if edges!=horizontal+vertical:
        raise RuntimeError('edge count disagrees')
    sizes = []
    while cells:
        queue = [cells.pop()]
        size = 0
        while queue:
            r,c = queue.pop()
            size += 1
            for v in [(r+1,c),(r-1,c),(r,c-1),(r,c+1)]:
                if v in cells:
                    cells.remove(v)
                    queue.append(v)
        sizes.append(size)
    return dict(width=width,horizontal=horizontal,vertical=vertical,edges=edges,
                groups=len(sizes),largest=max(sizes))


def winners(values):
    return [c for c in WIDTHS if values[c]==max(values.values())]


def summarize(rows, values, expected):
    other = 44-expected
    summed = {c:sum(values[r['id']][c]['edges'] for r in rows) for c in WIDTHS}
    averaged = {c:sum(Fraction(values[r['id']][c]['edges'],int(r['points']))
                      for r in rows)/len(rows) for c in WIDTHS}
    delta = [values[r['id']][expected]['edges']-values[r['id']][other]['edges'] for r in rows]
    cases = [winners({c:v['edges'] for c,v in values[r['id']].items()}) for r in rows]
    omitted = [sum(delta)-d for d in delta] if len(rows)>1 else []
    return dict(files=len(rows),points=sum(int(r['points']) for r in rows),table_columns=expected,
                table_wins=sum(d>0 for d in delta),ties=delta.count(0),other_wins=sum(d<0 for d in delta),
                E21=summed[21],E23=summed[23],
                mean_edges_per_point21=round(float(averaged[21]),6),
                mean_edges_per_point23=round(float(averaged[23]),6),
                sum_optimum=winners(summed),normalized_optimum=winners(averaged),
                unique_expected=sum(s==[expected] for s in cases),
                tied_expected=sum(expected in s and len(s)>1 for s in cases),
                other_optimum=sum(expected not in s for s in cases),
                drop_one_delta_range=[min(omitted),max(omitted)] if omitted else [])


def calculate(records):
    values = {r['id']:{c:inspect(r['indices'],c) for c in WIDTHS} for r in records}
    report = {}
    for model,expected in [('Z5_2',23),('Z50_2',21)]:
        rows = [r for r in records if r['model']==model]
        if rows:
            report[model] = summarize(rows,values,expected)
            unique = list({r['indices']:r for r in rows}.values())
            report[model]['distinct_masks'] = len(unique)
            if len(unique)!=len(rows):
                report[model]['one_per_mask'] = summarize(unique,values,expected)
    table = [dict(id=r['id'],model=r['model'],points=r['points'],**values[r['id']][c])
             for r in records for c in WIDTHS]
    return report,table


def tests():
    def best(bits):
        return winners({c:inspect(bits,c)['edges'] for c in WIDTHS})
    cases = [best([22])==list(WIDTHS),best([0,1,21,22])==[21],
             best([0,1,23,24])==[23],best([0,22,44,66])==[22],
             inspect([20,21],21)['edges']==0,inspect([20,21],23)['edges']==1,
             inspect([20,21],21)['groups']==2,inspect([0,21,22],21)['largest']==3]
    if not all(cases):
        raise ValueError(cases)


def main():
    tests()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--masks',type=Path,default=HERE/'masks.csv')
    p.add_argument('--out',type=Path)
    args = p.parse_args()
    report,table = calculate(load(args.masks))
    report['sha256'] = hashlib.sha256(args.masks.read_bytes()).hexdigest()
    output = json.dumps(report,indent=2)+'\n'
    if args.out:
        args.out.mkdir(parents=True,exist_ok=False)
        (args.out/'summary.json').write_text(output,encoding='utf8',newline='\n')
        with (args.out/'scores.csv').open('x',encoding='utf8',newline='') as f:
            w = csv.DictWriter(f,fieldnames=list(table[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(table)
    print(output,end='')


if __name__=='__main__':
    main()
