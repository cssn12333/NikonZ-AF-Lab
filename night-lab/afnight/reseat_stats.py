"""Matched audit for fixed setting vs mixed manual references. Synthetic only."""
from __future__ import annotations
import argparse, csv, json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
from .reseat import CFG, ARMS, hashes, jobs, name, schedule
from .tri_bench import stratum,roll,write_csv
from .wave_stats import compressed


def check(table,job):
    _,bias,refs,queries,key,_,disp=schedule(job)
    order=[('geometric',step,j,k) for step,j,k,*rest in queries]+[('repeat',0,i,key+3+i) for i in range(2)]
    actual=[]
    draws=set()
    for r in table:
        if (job!=(int(r['setup']),int(r['rep'])) or r['display'] not in ('near','center','far','unknown')
            or r['calibrated'] not in ('0','1') or (r['calibrated']=='0' and r['display']!='unknown')
            or float(r['bias'])!=round(bias,9) or float(r['return_error'])!=round(disp,9)
            or not 0<float(r['min_flux'])<1.001):
            raise ValueError('Invalid row')
        idx=int(r['selected'])
        if idx not in range(-1,9):raise ValueError('Wrong selection')
        if idx>=0 and float(r['chosen_step'])!=round(refs['sweep'][idx][1],9):
            raise ValueError('Focus setting differs')
        if r['regret']!='' and not 0<=float(r['regret'])<=1:raise ValueError('Invalid regret')
        actual.append((r['arm'],r['test'],float(r['step']),int(r['replicate']),int(r['seed'])))
        draws.add(tuple(r[k] for k in ('selected','chosen_step','regret','min_flux')))
    if len(draws)!=1 or actual!=[(arm,*q) for arm in ARMS for q in order]:
        raise ValueError('Rig grouping mismatch')
    detail={k:table[0][k] for k in ('setup','rep','bias','selected','chosen_step','regret','return_error','min_flux')}
    for a in ARMS:
        one={(r['calibrated'],r['failure']) for r in table if r['arm']==a}
        if len(one)!=1:raise ValueError('Calibration changed within a group')
        flag,cause=one.pop()
        detail[a]=int(flag)
        detail['reason_'+a]=cause
    return detail


def effects(arr):
    if arr.shape!=(4,CFG['rigs']):raise ValueError('Wrong shape')
    gen=np.random.default_rng(667113)
    samples=np.zeros(4096)
    for row in arr:
        samples+=gen.choice(row,size=(len(samples),len(row))).mean(axis=1)*25
    q=np.quantile(samples,[.025,.975])
    return dict(delta_pp=round(float(arr.mean()*100),6),
                low_pp=round(float(q[0]),6),high_pp=round(float(q[1]),6))


def basic(a):
    x=np.asarray(a,dtype=float)
    if not len(x):return dict(n=0)
    return dict(n=len(x),median=float(np.median(x)),mean=float(x.mean()),
                p90=float(np.quantile(x,.9)),max=float(x.max()))


def assess(groups,calib):
    z=groups['pooled','locked','zero']
    a=groups['pooled','locked','strong']
    b=groups['pooled','mixed','strong']
    if a['total']!=b['total']:raise ValueError('Unpaired groups')
    return dict(calibration=100*calib>=95*len(jobs()),
                gain=10*(a['correct']-b['correct'])>=3*a['total'],
                hit=10*a['correct']>=9*a['total'],
                opposite=100*a['wrong_direction']<=a['total'],
                false_zero=20*z['wrong_direction']<=z['total'],
                unknown_zero=10*z['unknown']<=z['total'])


def audit(source,out):
    if out.exists():raise FileExistsError(out)
    stamp=json.loads((source/'frozen.json').read_text('utf8'))
    if stamp['pilot'] or stamp['hashes']!=hashes():raise ValueError('Wrong source')
    allrows=[]
    rigs=[]
    grouped=defaultdict(list)
    rates=defaultdict(dict)
    by_step=defaultdict(list)
    failures=Counter()
    for job in jobs():
        with (source/'parts'/name(job)).open(encoding='utf8',newline='') as f:
            table=list(csv.DictReader(f))
        info=check(table,job)
        rigs.append(info)
        for arm in ARMS:
            rates[arm,'rig','calibration'][job]=info[arm]
            if not info[arm]:failures[arm,info['reason_'+arm]]+=1
        block=defaultdict(list)
        for r in table:
            a=r['arm']
            d=float(r['step'])
            pair=r['display'],d
            b='repeat' if r['test']=='repeat' else stratum(d)
            for i in ('pooled',str(job[0])):grouped[i,a,b].append(pair)
            if b!='repeat':by_step[a,d].append(pair)
            block[a,b].append(pair)
            allrows.append(r)
        for (a,b),items in block.items():
            count=roll(items)
            for m in ('correct','wrong_direction','held_center','unknown'):
                rates[a,b,m][job]=count[m]/count['total']
    groups={k:roll(v) for k,v in grouped.items()}
    summary=[dict(setup=i,arm=a,bucket=b,**r) for (i,a,b),r in sorted(groups.items())]
    steps=[dict(arm=a,step=d,**roll(v)) for (a,d),v in sorted(by_step.items())]
    def matrix(arm,b,m):
        return np.array([[rates[arm,b,m][i,j] for j in range(CFG['rigs'])] for i in range(4)])
    pairs=[]
    for one,two in [('locked','mixed'),('locked','biased'),('returned','locked')]:
        for arm,b,m in sorted(rates):
            if arm!=one:continue
            pairs.append(dict(first=one,second=two,bucket=b,measure=m,
                              **effects(matrix(one,b,m)-matrix(two,b,m))))
    criteria=assess(groups,sum(r['locked'] for r in rigs))
    if len(allrows)!=51200:raise ValueError('Incomplete experiment')
    report=dict(synthetic=True,rigs=len(rigs),renders=57*len(rigs),evaluations=len(allrows),
                choices=dict(sorted(Counter(r['selected'] for r in rigs).items())),
                selected_boundary=sum(int(r['selected']) in (0,8) for r in rigs),
                selected_distance=basic([abs(float(r['chosen_step'])) for r in rigs if r['chosen_step']]),
                held_out_score_loss=basic([r['regret'] for r in rigs if r['regret']]),
                minimum_flux=min(float(r['min_flux']) for r in rigs),
                calibrated={a:sum(r[a] for r in rigs) for a in ARMS},
                failures=[dict(arm=a,reason=b,n=k) for (a,b),k in sorted(failures.items())],
                criteria=criteria,passed=sum(criteria.values()))
    out.mkdir(parents=True)
    for key,rows in [('summary',summary),('steps',steps),('rigs',rigs),('paired',pairs)]:
        write_csv(out/(key+'.csv'),rows)
    compressed(out/'query.csv.gz',allrows)
    (out/'result.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n','utf8',newline='\n')
    (out/'frozen.json').write_bytes((source/'frozen.json').read_bytes())
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    print(audit(args.run,args.out))
