"""Reconcile full paired jobs with the registered synthetic spacing protocol."""
from __future__ import annotations
from pathlib import Path
from collections import Counter,defaultdict
import csv,argparse,json
import numpy as np
from .spacing import CFG, GAPS, BLURS, PARAM, PATHS, REPS, jobs, name, hashes, schedule
from .tri_bench import roll, write_csv
from .wave_stats import compressed

METHODS=('display','guarded')
CLASSES=('near','center','far','unknown')


def bucket(x):return 'strong' if abs(x)>=2 else ('small' if x else 'zero')


def eligible(strong,zero):
    return dict(hit_pass=strong['correct']*10>=9*strong['total'],
                opposite_pass=strong['wrong_direction']*100<=strong['total'],
                false_pass=zero['wrong_direction']*20<=zero['total'],
                reject_pass=zero['unknown']*10<=zero['total'])


def verify(table,job):
    settings,motion,rep=job
    _,_,q=schedule(job)
    expected=[(g,t,j,s,b) for g in GAPS for t,j,s,_ in q for b in BLURS]
    actual=[]
    info=defaultdict(set)
    for row in table:
        if (tuple(int(row[k]) for k in ('setup','motion','rep'))!=job or
                any(row[m] not in CLASSES for m in METHODS)
                or row['display'] not in ('unknown',row['guarded']) or
                row['cal'] not in ('1','0') or not 0<float(row['flux'])<1.001):
            raise ValueError('Malformed case')
        values=(float(row['gap']),int(row['demand']),int(row['sample']),int(row['seed']),float(row['rms']))
        actual.append(values)
        info[values[0]].add((row['cal'],row['flux']))
    if actual!=expected or any(len(v)!=1 for v in info.values()):raise ValueError('Pair identities changed')
    return {g:next(iter(v)) for g,v in info.items()}


def footprint(data):
    if len(data)!=len(PARAM)*len(PATHS)*REPS:raise ValueError('Paired grid incomplete')
    arr=np.array([[[data[i,k,r] for r in range(REPS)] for k in PATHS]
                   for i in range(len(PARAM))],dtype=float)
    return arr


def intervals(arr):
    """Resample rig replicates, same random stream for each matched contrast."""
    if arr.shape!=(len(PARAM),len(PATHS),REPS):raise ValueError('Wrong group size')
    rng=np.random.default_rng(CFG['boot_seed'])
    run=np.zeros(4096)
    for v in arr.reshape(-1,REPS):
        run+=rng.choice(v,size=(4096,REPS)).mean(axis=1)
    run*=100/(len(PARAM)*len(PATHS))
    return dict(delta_pp=round(float(100*arr.mean()),5),
                lower_pp=round(float(np.quantile(run,.025)),5),
                upper_pp=round(float(np.quantile(run,.975)),5))


def crossover(paired):
    results=[]
    paths=[]
    for stress in BLURS:
        for metric in ('correct2','correct4','false0','unknown0'):
            nominal=footprint(paired[4.,stress,metric])
            for gap in (2.,6.):
                delta=footprint(paired[gap,stress,metric])-nominal
                results.append(dict(gap=gap,rms=stress,metric=metric,**intervals(delta)))
                for j,k in enumerate(PATHS):
                    paths.append(dict(gap=gap,rms=stress,metric=metric,motion=k,
                                     delta_pp=round(float(100*delta[:,j].mean()),5)))
    return results,paths


def analyze(source,output):
    freeze=json.loads((source/'frozen.json').read_text('utf8'))
    if freeze['pilot'] or freeze['hashes']!=hashes():raise ValueError('Source changed or pilot only')
    if output.exists():raise FileExistsError(output)
    bucketed=defaultdict(list)
    finest=defaultdict(list)
    paired=defaultdict(dict)
    refused=Counter()
    checks=defaultdict(list)
    count=0
    all_rows=[]
    for job in jobs():
        i,k,r=job
        with (source/'parts'/name(job)).open(encoding='utf8',newline='') as fp:
            data=list(csv.DictReader(fp))
        for gap,(cal,flux) in verify(data,job).items():
            checks[i,gap].append((int(cal),float(flux)))
        within=defaultdict(list)
        for row in data:
            count+=1
            all_rows.append(row)
            gap,rms,d=float(row['gap']),float(row['rms']),int(row['demand'])
            for method in METHODS:
                pair=row[method],d
                for setup in ('pooled',str(i)):
                    bucketed[method,setup,gap,rms,bucket(d)].append(pair)
                finest[method,gap,rms,d].append(pair)
            decision=row['display']
            if decision=='unknown':
                reason=row['reason']
                cause=reason if reason!='ok' else (row['flags'] or 'reference_quality')
                refused[gap,rms,cause]+=1
            if abs(d) in (2,4):
                within[gap,rms,'correct'+str(abs(d))].append(decision==('near' if d>0 else 'far'))
            if not d:
                within[gap,rms,'false0'].append(decision in ('near','far'))
                within[gap,rms,'unknown0'].append(decision=='unknown')
        for cond,vals in within.items():paired[cond][job]=sum(vals)/len(vals)
    totals={key:roll(g) for key,g in bucketed.items()}
    tab=[dict(method=m,setup=i,gap=g,rms=b,bucket=t,**res)
         for (m,i,g,b,t),res in sorted(totals.items())]
    opt=[dict(setup=i,f_mm=PARAM[i][0],aperture=PARAM[i][1],distance_m=PARAM[i][2],gap=gap,
              rigs=len(rows),calibrated=sum(c for c,_ in rows),min_psf_fraction=min(f for _,f in rows),
              below_98pct=sum(int(f<.98) for _,f in rows)) for (i,gap),rows in sorted(checks.items())]
    limits=[]
    for (method,setup,g,rms,t),a in sorted(totals.items()):
        if t!='strong':continue
        z=totals[method,setup,g,rms,'zero']
        tests=eligible(a,z)
        limits.append(dict(method=method,setup=setup,gap=g,rms=rms,
                           hit=a['correct_pct'],opposite=a['wrong_direction_pct'],
                           unknown=a['unknown_pct'],false0=z['wrong_direction_pct'],unknown0=z['unknown_pct'],
                           **tests,passed=sum(tests.values()),all_pass=all(tests.values())))
    curves=[dict(method=m,gap=g,rms=r,demand=d,**roll(v)) for (m,g,r,d),v in sorted(finest.items())]
    reject=[dict(gap=g,rms=m,reason=a,n=n) for (g,m,a),n in sorted(refused.items())]
    difference,paths=crossover(paired)
    summary=dict(experiment=CFG['id'],synthetic=True,blocks=len(jobs()),total_decisions=count,
                 manual_references=len(jobs())*len(GAPS)*9,
                 unique_query_renders=count//len(BLURS),
                 presets=PARAM,minimum_psf_energy=min(a['min_psf_fraction'] for a in opt),
                 gates=[a for a in limits if a['setup']=='pooled' and a['method']=='display'])
    if count!=107520 or sum(x['n'] for x in reject)!=sum(y['display']=='unknown' for y in all_rows):
        raise ValueError('Incomplete reconciliation')
    output.mkdir(parents=True)
    for title,values in [('summary',tab),('gates',limits),('demand',curves),('paired',difference),
                         ('paths',paths),('calibration',opt),('refusals',reject)]:
        if values:write_csv(output/(title+'.csv'),values)
    compressed(output/'query.csv.gz',all_rows)
    (output/'frozen.json').write_bytes((source/'frozen.json').read_bytes())
    (output/'result.json').write_text(json.dumps(summary,indent=2)+'\n','utf8',newline='\n')
    return summary


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    report=analyze(a.run,a.out)
    print(report['total_decisions'],'queries',sum(row['all_pass'] for row in report['gates']),'of 12 pooled cells pass')


if __name__=='__main__':main()
