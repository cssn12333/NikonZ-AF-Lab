"""Recount the frozen diffraction challenge. Every displayed rate includes rejects."""
from __future__ import annotations
import argparse, csv, gzip, io, json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
import numpy as np
from .tri_bench import stratum, roll, write_csv
from .wave_run import hashes, jobs, path_for, stimuli, CFG, PROFILES, METHODS

BASE=CFG["grid"]
LABELS=('near','center','far','unknown')
DIRECTIONS=LABELS[:1]+LABELS[2:3]


def load_jobs(source):
    stamp=json.loads((source/'frozen.json').read_text('utf-8'))
    if stamp['hashes']!=hashes():raise ValueError('Source fingerprints differ')
    for job in jobs(stamp['quick']):
        with gzip.open(path_for(source,job),'rt',encoding='utf-8') as fp:
            record=json.load(fp)
        if (tuple(record['job'])!=job or set(record['profiles'])!=set(PROFILES)
                or record['frames']!=96 or sum(record['locator'].values())!=96):
            raise ValueError(f'Bad job {job}')
        expected=[(seed,step) for group,seed,rig,step in stimuli(job) if group=='query']
        for profile in PROFILES:
            values=record['profiles'][profile]
            if [(q['seed'],q['step']) for q in values['query']]!=expected:
                raise ValueError(f'Bad exposures {job} {profile}')
            if len(values['references'])!=9 or any(q[m] not in LABELS
                    for q in values['query'] for m in METHODS):
                raise ValueError(f'Bad reference count or prediction {job} {profile}')
        yield record


def compressed(path,rows):
    memory=io.StringIO(newline='')
    w=csv.DictWriter(memory,fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    path.write_bytes(gzip.compress(memory.getvalue().encode(),compresslevel=9,mtime=0))


def peak(q):
    if any(x['energy'] is None for x in q):return None
    by_step=defaultdict(list)
    for item in q:by_step[item['step']].append(item['energy'])
    means={k:mean(v) for k,v in by_step.items()}
    best=max(means.values())
    tied=[k for k in means if means[k]==best]
    return tied[0] if len(tied)==1 else None


def bootstrap(pairs,n=4096):
    """Resample matched rig draws within each fixed setup, keeping all photographs together."""
    gen=np.random.default_rng(621234)
    setups=defaultdict(list)
    for (setup,rep),value in sorted(pairs.items()):setups[setup].append(value)
    summaries=[]
    for key,values in sorted(setups.items()):
        if not values:raise ValueError(key)
        draws=gen.choice(np.asarray(values,dtype=float),size=(n,len(values)),replace=True)
        summaries.append(draws.mean(axis=1))
    dist=100*np.vstack(summaries).mean(axis=0)
    return dict(n_pairs=len(pairs),delta_pp=round(100*mean(mean(v) for v in setups.values()),4),
                lower_pp=round(float(np.quantile(dist,.025)),4),
                upper_pp=round(float(np.quantile(dist,.975)),4))


def audit_group(totals,p):
    vals=[r for r in totals if r['profile']==p and r['method']=='guarded' and r['bucket']!='weak']
    strong=next(r for r in vals if r['bucket']=='strong')
    zero=next(r for r in vals if r['bucket']=='zero')
    ok=dict(correct=strong['correct']*10>=9*strong['total'],
            opposite=strong['wrong_direction']*100<=strong['total'],
            false_at_zero=zero['wrong_direction']*20<=zero['total'],
            unknown_at_zero=zero['unknown']*10<=zero['total'])
    return dict(profile=p,tests=ok,passed=sum(ok.values()),all_pass=all(ok.values()))


def pairs_for_zero(before,after,method):
    if len(before)!=len(after) or not before:raise ValueError('Unpaired')
    cross=[]
    for x,y in zip(before,after,strict=True):
        if any(x[k]!=y[k] for k in ('seed','step','status','flags','energy','raw')):
            raise ValueError("Query changed in crossover")
        if x['step']==0:cross.append((x[method],y[method]))
    if not cross:raise ValueError('No center cases')
    change=mean(int(b in DIRECTIONS)-int(a in DIRECTIONS) for a,b in cross)
    return cross,change


def recount(source,output):
    output.mkdir(parents=True,exist_ok=False)
    stats=defaultdict(list)
    steps=defaultdict(list)
    setups=defaultdict(list)
    rates=defaultdict(list)
    minflux=defaultdict(lambda:float('inf'))
    observations=Counter()
    rig_counts=Counter()
    calibration=Counter()
    crossovers=Counter()
    loc=defaultdict(Counter)
    store={}
    peaks=Counter()
    shifts=defaultdict(dict)
    queries=[]
    stands=[]
    for item in load_jobs(source):
        i,r,grid=item['job']
        rig_counts[grid]+=1
        minflux[grid]=min(minflux[grid],item['min_flux'])
        observations[grid]+=item['frames']
        loc[grid].update(item['locator'])
        capture=item['profiles']
        if grid==BASE:
            for method in METHODS:
                ab,diff=pairs_for_zero(capture['field']['query'],capture['missed_ref']['query'],method)
                shifts[method][i,r]=diff
                crossovers.update((method,a,b) for a,b in ab)
        for p in PROFILES:
            profile=capture[p]
            data=profile['query']
            if grid==BASE:
                calibration[p]+=int(profile['calibrated'])
                optimum=peak(data)
                peaks[p,optimum]+=1
                stands.append(dict(setup=i,rep=r,profile=p,calibrated=int(profile['calibrated']),
                               center_bias=round(profile['bias'],7),center_energy_peak=optimum))
            for q in data:
                step=q['step']
                if grid==BASE:
                    queries.append(dict(setup=i,rep=r,profile=p,seed=q['seed'],step=step,
                        flags='|'.join(q['flags']),reason=q['reason'],status=q['status'],
                        center_energy=round(q['energy'],9) if q['energy'] is not None else None,
                        index=round(q['index'],8) if q['index'] is not None else None,
                        **{m:q[m] for m in METHODS}))
                for m in METHODS:
                    key=(i,r,p,q['seed'],m)
                    if grid==BASE:
                        b=stratum(step)
                        v=(q[m],step)
                        stats[p,m,b].append(v)
                        setups[i,p,m,b].append(v)
                        steps[p,m,step].append(v)
                        store[key]=q[m]
                    else:
                        rates[p,m].append(q[m]!=store[key])
    totals=[dict(profile=p,method=m,bucket=b,**roll(g)) for (p,m,b),g in sorted(stats.items())]
    grid_rows=[dict(profile=p,method=m,step=t,**roll(g)) for (p,m,t),g in sorted(steps.items())]
    groups=[dict(setup=i,profile=p,method=m,bucket=b,**roll(g))
            for (i,p,m,b),g in sorted(setups.items())]
    stability=[dict(profile=p,method=m,changed=sum(v),total=len(v),
                    pct_changed=round(100*mean(v),5)) for (p,m),v in sorted(rates.items())]
    freq=[dict(method=m,field=a,missed_ref=b,n=crossovers[m,a,b])
          for m in METHODS for a in LABELS for b in LABELS]
    for title,rows in [('summary',totals),('steps',grid_rows),('setups',groups),('stability',stability),
                       ('transitions',freq),('rigs',stands)]:
        write_csv(output/(title+'.csv'),rows)
    compressed(output/'query.csv.gz',queries)
    report=dict(synthetic=True,rigs=rig_counts,frames=observations,minimum_flux=minflux,localization=loc,
                paired_queries=len(queries),calibrated_rigs=calibration,
                criteria=[audit_group(totals,p) for p in ('ideal','aberration')],
                peak_steps={p:{str(step):peaks[p,step] for step in [None,*CFG['steps']]} for p in PROFILES},
                false_zero_change={k:bootstrap(v) for k,v in shifts.items()})
    (output/'result.json').write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n',
                                     'utf-8',newline='\n')
    (output/'frozen.json').write_bytes((source/'frozen.json').read_bytes())
    print("Gates:",report['criteria'])
    print("Matched change in false directions, percentage points:",report['false_zero_change'])
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    recount(a.run,a.out)


if __name__=="__main__":main()
