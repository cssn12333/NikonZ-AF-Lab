"""Aggregate protected checkpoints and test the original decision rule."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from statistics import mean
from collections import defaultdict, Counter
import numpy as np
from .reblur_bench import CFG, SHAPES, FLAVORS, stamp, rows_from
from .tri_bench import write_csv


def classify_table(all_rows):
    """Aggregate within groups only after all draws have been reconciled."""
    partition=defaultdict(list)
    for item in all_rows:
        for key in ('all',item['split']):
            partition[key,item['profile']].append(item)
    summaries=[]
    per_group=[]
    for (scope,name),cases in sorted(partition.items()):
        n=len(cases)
        if not n:raise ValueError(scope)
        counts=Counter(v['shape'] for v in cases)
        if not counts.keys()<=set(SHAPES):raise ValueError(counts)
        groups=defaultdict(list)
        for row in cases:groups[row['group']].append(row)
        rates={}
        for s in SHAPES:
            rates[s+'_pct']=round(100*counts[s]/n,4)
            rates[s+'_group_pct']=round(100*mean(mean(v['shape']==s for v in g) for g in groups.values()),4)
        errors=[float(v['error']) for v in cases if v['error']!='']
        extra=dict(unregistered=n-len(errors),
                   median_px=round(float(np.median(errors)),4) if errors else None,
                   p90_px=round(float(np.quantile(errors,.90)),4) if errors else None)
        for m in ('fixed_drop','aligned_drop','scaled_drop'):
            extra[m]=sum(v[m]=='1' for v in cases)
            extra[m+'_pct']=round(100*extra[m]/n,4)
            extra[m+'_unavailable']=sum(v[m]=='' for v in cases)
        summaries.append(dict(scope=scope,profile=name,images=len({r['image'] for r in cases}),
                       groups=len(groups),n=n,**{s:counts[s] for s in SHAPES},**rates,**extra))
        if scope=='all':
            for key,g in sorted(groups.items()):
                c=Counter(r['shape'] for r in g)
                per_group.append(dict(group=key,split=g[0]['split'],profile=name,n=len(g),
                                     **{s:c[s] for s in SHAPES},
                                     **{m:sum(v[m]=='1' for v in g)
                                        for m in ('fixed_drop','aligned_drop','scaled_drop')}))
    return summaries,per_group


def decisions(table):
    by={r['profile']:r for r in table if r['scope']=='all'}
    unchanged=['unchanged','gain','jpeg']
    checks=[]
    def check(key,subset,k,threshold,minimum=False):
        n=sum(by[s]['n'] for s in subset)
        hits=sum(by[s][k] for s in subset)
        ok=(100*hits>=threshold*n if minimum else 100*hits<=threshold*n)
        checks.append(dict(name=key,hits=hits,total=n,pct=round(100*hits/n,5),
                           goal=('>=' if minimum else '<=')+str(threshold)+'%',passed=ok))
    check('round on round',['round'],'round',70,True)
    check('round on line',['line'],'round',10)
    check('line on line',['line'],'line',60,True)
    check('round on pooled null',unchanged,'round',10)
    for name in [*unchanged,'round','line']:
        check('unknown on '+name,[name],'unknown',25)
    return dict(criteria=checks,passed=sum(v['passed'] for v in checks),
                n=len(checks),all_pass=all(v['passed'] for v in checks))


def audit(run,out):
    if out.exists():raise FileExistsError(out)
    if json.loads((run/'frozen.json').read_text('utf8'))!=stamp():
        raise ValueError("Frozen source mismatch")
    values=[]
    parts=sorted((run/'parts').glob('*.csv.gz'))
    if len(parts)!=189:raise ValueError("Incomplete results")
    index=[]
    for file in parts:
        contents=list(rows_from(file))
        if (any(r['image']+'.csv.gz'!=file.name for r in contents)
                or [(int(v['rep']),v['profile']) for v in contents]!=[
                    (i,p) for i in range(CFG['repeats']) for p in FLAVORS]):
            raise ValueError(file)
        values.extend(contents)
        by=defaultdict(list)
        for q in contents:by[q['profile']].append(q)
        for name,rows in sorted(by.items()):
            counts=Counter(r['shape'] for r in rows)
            r=rows[0]
            index.append(dict(image=r['image'],group=r['group'],split=r['split'],profile=name,n=len(rows),
                              **{s:counts[s] for s in SHAPES},
                              **{k:sum(q[k]=='1' for q in rows) for k in ('fixed_drop','aligned_drop','scaled_drop')}))
    tab,groups=classify_table(values)
    report=decisions(tab)
    labels=Counter((q['profile'],q['reason']) for q in values)
    causes=[dict(profile=p,reason=r,n=c) for (p,r),c in sorted(labels.items())]
    report.update(exposures=len(values),synthetic_interventions=True,baseline_photos=len(parts),
                  duplicate_psf_semantics='Same numeric operator under either story. Zero separation by construction.')
    out.mkdir(parents=True)
    for name,rows in [('summary',tab),('groups',groups),('reasons',causes),('per_image',index)]:
        write_csv(out/(name+'.csv'),rows)
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n','utf8',newline='\n')
    (out/'frozen.json').write_bytes((run/'frozen.json').read_bytes())
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    result=audit(a.run,a.out)
    print('gates',result['passed'],result['n'],'exposures',result['exposures'])


if __name__=='__main__':main()
