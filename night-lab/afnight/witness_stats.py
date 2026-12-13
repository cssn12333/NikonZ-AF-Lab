"""Count all synthetic witness runs and matched contrasts, including abstentions."""
from __future__ import annotations
import argparse, csv, json
from collections import defaultdict
from pathlib import Path
from statistics import median
import numpy as np
from .witness import jobs, name, stimuli, fingerprint, CFG, CALS, CONDITIONS, require_two
from .tri_bench import stratum, roll, write_csv
from .wave_stats import compressed

LABELS=('near','far','center','unknown')
RULES=CFG['rules']


def checked(table,job):
    _,bias,refs,queries=stimuli(job)
    expected=[(cal,d,j,s,condition,a,round(g,7),round(b,7))
              for cal in CALS for d,j,s,a,g,b in queries for condition in CONDITIONS]
    actual=[]
    bycal=defaultdict(set)
    paired=defaultdict(set)
    for r in table:
        c=r['cal']
        s=int(r['seed'])
        cond=r['condition']
        lab=r['display']
        alt=r['reciprocal']
        if (job!=(int(r['setup']),int(r['rep'])) or float(r['bias'])!=round(bias,7)
            or not 0<float(r['flux'])<1.001 or lab not in LABELS or alt not in LABELS
            or (alt!=lab and not (lab in ('near','far') and alt=='unknown'))
            or r['cal_ok'] not in ('0','1') or (r['cal_ok']=='0' and lab!='unknown')):
            raise ValueError('Invalid score')
        if lab in ('near','far'):
            ratios=(float(r['left']),float(r['right']))
            if (min(abs(v-u) for v in ratios for u in (1.08,1/1.08))>1e-7
                and alt!=require_two(lab,ratios)):raise ValueError('Evidence differs')
        actual.append((c,float(r['step']),int(r['sample']),s,cond,int(r['side']),
                       float(r['gain']),float(r['sigma'])))
        bycal[c].add((r['picked'],r['mf_mid'],r['cal_ok']))
        paired[s,cond].add((r['flags'],r['flux']))
    if (expected!=actual or any(len(v)!=1 for v in bycal.values())
             or any(len(v)!=1 for v in paired.values())):raise ValueError('Unmatched interventions')
    reference=[]
    for c in CALS:
        picked,mid,ok=next(iter(bycal[c]))
        ids=[int(i) for i in picked.split(',') if i!='']
        valid={seed:t for kind,t,seed in refs[c]}
        if (len(ids)>3 or len(ids)!=len(set(ids)) or not set(ids)<=set(valid)
            or c!='sweep' and len(ids)!=3
            or (len(ids)<3 and (mid or ok=='1'))
            or (len(ids)==3 and round(median(valid[m] for m in ids),7)!=float(mid))):
            raise ValueError('Bad central selection')
        reference.append(dict(setup=job[0],rep=job[1],cal=c,cal_ok=int(ok),picked=picked,
                              bias=round(bias,7),mf_mid=mid,abs_mid=abs(float(mid)) if mid else ''))
    return reference


def interval(d):
    if d.shape!=(len(CFG['setups']),CFG['rigs']):raise ValueError('Unbalanced strata')
    rng=np.random.default_rng(821233)
    delta=np.zeros(4096)
    for setup in d:
        delta+=rng.choice(setup,size=(4096,len(setup))).mean(axis=1)
    bound=np.quantile(100*delta/len(d),[.025,.975])
    return dict(delta_pp=round(float(100*d.mean()),6),
                low_pp=round(float(bound[0]),6),high_pp=round(float(bound[1]),6))


def tests(index):
    def get(key,cond,bucket,col):
        c,m=key
        row=index['pooled',c,m,cond,bucket]
        return row[col]/row['total']
    def hit(x,p):return get(x,p,'strong','correct')
    def false(x,p):return get(x,p,'zero','wrong_direction')
    def unknown(x,p):return get(x,p,'zero','unknown')
    s,b=('sweep','display'),('biased','display')
    t,d=('centered','reciprocal'),('centered','display')
    a='clean'
    j='joint'
    return {
        'sweep':dict(reduce_false=false(b,a)-false(s,a)>=.2,raise_hit=hit(s,a)-hit(b,a)>=.05,
                     min_hit=hit(s,a)>=.90,rare_reverse=get(s,a,'strong','wrong_direction')<=.01,
                     low_unknown=unknown(s,a)<=.10),
        'reciprocal':dict(reduce_false=false(d,j)-false(t,j)>=.20,low_false=false(t,j)<=.05,
                          low_unknown=unknown(t,j)<=.1,clean_loss=hit(d,a)-hit(t,a)<=.05,
                          joint_loss=hit(d,j)-hit(t,j)<=.05)}


def analyze(source,dest):
    if dest.exists():raise FileExistsError(dest)
    stamp=json.loads((source/'frozen.json').read_text('utf8'))
    if stamp['pilot'] or stamp['hashes']!=fingerprint():raise ValueError('Need full frozen inputs')
    outcomes=defaultdict(list)
    cells=defaultdict(list)
    effects=defaultdict(dict)
    allrows=[]
    centers=[]
    for job in jobs():
        with (source/'parts'/name(job)).open('r',encoding='utf8',newline='') as f:
            table=list(csv.DictReader(f))
        centers.extend(checked(table,job))
        allrows.extend(table)
        block=defaultdict(list)
        for row in table:
            d=float(row['step'])
            for rule in RULES:
                c,p=row['cal'],row['condition']
                pair=(row[rule],d)
                for i in ('pooled',str(job[0])):
                    outcomes[i,c,rule,p,stratum(d)].append(pair)
                cells[c,rule,p,d].append(pair)
                block[c,rule,p,stratum(d)].append(pair)
        for (c,m,p,b),v in block.items():
            counts=roll(v)
            for k in ('correct','wrong_direction','unknown'):
                effects[c,m,p,b,k][job]=counts[k]/counts['total']
    if len(allrows)!=69120 or len(centers)!=768:raise ValueError('Incomplete design')
    index={k:roll(v) for k,v in outcomes.items()}
    rows=[dict(setup=i,cal=c,rule=m,condition=p,bucket=b,**v) for (i,c,m,p,b),v in sorted(index.items())]
    steps=[dict(cal=c,rule=m,condition=p,step=d,**roll(v)) for (c,m,p,d),v in sorted(cells.items())]
    def mat(k):
        return np.array([[effects[k][i,j] for j in range(CFG['rigs'])]
                        for i in range(len(CFG['setups']))])
    contrasts=[]
    for label,one,two in [('sweep_minus_biased',('sweep','display'),('biased','display')),
                          ('reciprocal_minus_display',('centered','reciprocal'),('centered','display'))]:
        for p in CONDITIONS:
            for b in ('zero','strong','weak'):
                for item in ('correct','wrong_direction','unknown'):
                    key=(p,b,item)
                    contrasts.append(dict(contrast=label,condition=p,bucket=b,measure=item,
                                          **interval(mat(one+key)-mat(two+key))))

    stats={}
    for c in CALS:
        r=[v for v in centers if v['cal']==c]
        values=[v['abs_mid'] for v in r if v['abs_mid']!='']
        stats[c]=dict(sets=len(r),calibrated=sum(v['cal_ok'] for v in r),
                      full_triples=len(values),median_absolute_step=median(values) if values else None)
    summary=dict(synthetic=True,jobs=len(jobs()),central=stats,criteria=tests(index),
                 min_flux=min(float(v['flux']) for v in allrows),
                 rendered_queries=len(jobs())*18,rendered_references=len(jobs())*21,
                 tested_images=len(jobs())*18*len(CONDITIONS),paired_rows=len(allrows))
    dest.mkdir(parents=True)
    for key,table in [('summary',rows),('steps',steps),('references',centers),('paired',contrasts)]:
        write_csv(dest/(key+'.csv'),table)
    compressed(dest/'query.csv.gz',allrows)
    (dest/'frozen.json').write_bytes((source/'frozen.json').read_bytes())
    (dest/'result.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n','utf8',newline='\n')
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(analyze(a.run,a.out),indent=2))


if __name__=='__main__':main()
