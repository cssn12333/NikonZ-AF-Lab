"""Independent lead-v1 evaluation, without imports from either AF project.
Uses the independent lag reimplementation for XY gates, superposition, and geometry.
No positions are written.
"""
import verify_lag as prev
from fractions import Fraction as Q
from itertools import product
from collections import Counter,defaultdict
import json,sys
from pathlib import Path
import numpy as np

L=prev.EX/"lead"
table=prev.table
check=prev.obj(L/"check.json")
sources=check["sources"]
for k,v in sources.items():
    assert prev.digest(prev.BASE/"night-lab"/"afnight"/k,True)==v
assert prev.digest(L/"plan.json",True)==check["plan"]=="5c32bc5fdcd99c7531b1e194642ace3dc6eee02ef4938718b5536b6c34bd8b98"
P=prev.obj(L/"plan.json")
assert (P["seed"],P["draws"],P["assumed_lead_ms"])==(62314811,64,31.25)
assert P["tau_ms"]==[0,15.625,31.25,62.5] and P["noise"]==[0,.0015,.004] and P["caps"]==["0.28","0.56"]
segments={(r["run"],int(r["slot"])):int(r["samples"]) for r in table(L/"segments.csv") if r["status"]=="ok"}
assert len(segments)==36
pols=["secant","ramp","fit4","lead2","lead4"]
meters=(.28,.56)
limits=prev.limits
primary=prev.primary

def batch():
    for ri,run in enumerate(prev.runs):
        raw=prev.member(run,prev.hashes[run])
        tracks=defaultdict(list)
        for l in raw.decode("utf8").splitlines():
            i,t,x,y,h=l.split()
            tracks[int(i)].append((int(t),Q(x),Q(y)))
        remain=set(tracks)
        for part in ("reference","additional","lag","lead"):
            current=sorted(remain)
            picked=[current[int(Q((j*2+1)*len(current),24))] for j in range(12)]
            assert len(set(picked))==12 and not (set(picked)-remain)
            remain.difference_update(picked)
            for slot,t in enumerate(picked,1):
                xy=prev.crop(sorted(tracks[t]))
                if part in ("reference","additional"):
                    assert len(xy)==prev.prior[run,part,slot]
                elif part=="lag":
                    assert len(xy)==prev.segments[run,slot]
                else:
                    assert len(xy)==segments[run,slot]
                    yield ri,slot,xy
        assert len(tracks)-len(remain)==48

def measurements(xy,ri,slot):
    noise=np.random.Generator(np.random.PCG64([62314811,ri,slot])).standard_normal((len(xy),64))
    depth=np.array([float(1/y) for x,y in xy])[:,None]
    noise[0,:]=0
    return np.maximum(0,np.column_stack((depth,depth+noise*.0015,depth+noise*.004)))

def weights(n,delay):
    # Each row maps a past-only window of n columns to a forecast.
    # Fit against actual seconds ending at 0; closed-form centered weights are not used.
    t=np.arange(1-n,1,dtype=float)/16
    slopes=np.array([[1,1/16+delay/1000],[1,1/16+delay/1000+1/32]])
    design=np.stack((np.ones(n),t),axis=1)
    if n<2: return np.ones((2,1)),np.ones((2,1))
    all_points=slopes @ np.linalg.lstsq(design,np.eye(n),rcond=None)[0]
    pair=slopes @ np.linalg.inv(design[-2:])
    assert np.allclose(all_points@design,slopes,atol=1e-14,rtol=0)
    assert np.allclose(pair@design[-2:],slopes,atol=1e-14,rtol=0)
    return pair,all_points

def pulses(z,delay):
    x=np.full((2,5,z.shape[1]),z[0,0])
    output=[]
    pre={n:weights(n,delay) for n in range(1,5)}
    for step in range(len(z)):
        v=z[max(0,step-3):step+1]
        w2,w4=pre[len(v)]
        u,w=w2@v[-2:]
        a,b=w4@v
        goal=np.maximum(0,np.stack((u,u,a,w,b)))
        dx=np.clip(goal-x,-limits/16,limits/16)
        velocity=dx*16
        length=np.full_like(velocity,1/16)
        velocity[:,0]=np.sign(dx[:,0])*limits[:,0]
        length[:,0]=np.abs(dx[:,0])/limits[:,0]
        assert np.max(np.abs(velocity*length-dx))<1e-14
        assert np.max(np.abs(velocity)-limits)<1e-14
        if step==0:assert not dx.any()
        output.append((Q(step,16)+Q(delay,1000),velocity,length))
        x+=dx
    return output

def solve():
    results={}
    draws={}
    margin=1e100
    for ri,slot,xy in batch():
        run=prev.runs[ri]
        z=measurements(xy,ri,slot)
        for delay in (30,80):
            schedule=pulses(z,delay)
            for fps in (7,8):
                path=prev.trajectory(schedule,z[0,0],len(z),fps)
                for mm,ap in product((35,85),(4,1.8)):
                    data,visible,gap=prev.result(path,xy,fps,mm,ap)
                    margin=min(margin,gap)
                    if (fps,delay,mm,ap)==primary[:4]:
                        draws[run,slot]=data[2,:,:,1:65,0].copy()
                    for idx,sd in enumerate((0,.0015,.004)):
                        ns=1 if not sd else 64
                        summary=data[:,:,:,prev.draw_slice[idx],:].sum(axis=-2)
                        for it,tau in enumerate((0,15.625,31.25,62.5)):
                            cfg=fps,delay,mm,ap,tau,sd
                            for ic,c in enumerate(meters):
                                row={"shots":len(path),"visible":visible,"draws":ns}
                                for ip,p in enumerate(pols):
                                    row[p]=int(summary[it,ic,ip,0])
                                    row[p+"_in"]=int(summary[it,ic,ip,3])
                                results[cfg,run,slot,c]=row
        if slot in (1,12):print(run,slot,len(results),flush=True)
    return results,draws,margin

def summary(a):
    return dict(n=int(a.size),wins=int((a>0).sum()),ties=int((a==0).sum()),losses=int((a<0).sum()),
                low=float(a.min()),high=float(a.max()),mean=float(a.mean()))
def compare(data,draws):
    checked=set()
    for r in table(L/"records.csv.gz"):
        k=(prev.quick(r),r["run"],int(r["slot"]),float(r["cap"]))
        assert k not in checked
        checked.add(k)
        assert all(int(r[var])==n for var,n in data[k].items()),k
    assert checked==set(data) and len(data)==13824==check["rows"]
    grids=set()
    primary_table={}
    for r in table(L/"grid.csv"):
        k,c,p=prev.quick(r),float(r["cap"]),r["method"]
        assert (k,c,p) not in grids
        grids.add((k,c,p))
        inp=[data[k,run,slot,c] for run,slot in segments]
        sums={v:sum(j[v] for j in inp) for v in inp[0]}
        ratio=sums[p]/inp[0]["draws"]
        assert (sums[p],sums[p+"_in"],sums["shots"],sums["visible"],inp[0]["draws"])==tuple(int(r[v]) for v in ["hits","hits_in","shots","visible","draws"])
        assert abs(ratio-float(r["mean_hits"]))<=5.00001e-7
        assert abs(ratio*100/sums["shots"]-float(r["hit_pct"]))<=5.00001e-7
        if k==primary:
            primary_table[p+"_"+str(c)]=dict(hits=sums[p],in_hits=sums[p+"_in"],pct=100*ratio/sums["shots"])
    assert len(grids)==1920
    pairs=set()
    main=[]
    conditions=Counter()
    sigma=Counter()
    tau=Counter()
    lead4_both=[]
    near_misses=Counter()
    for r in table(L/"pairs.csv"):
        k,run=prev.quick(r),r["run"]
        assert (k,run) not in pairs
        pairs.add((k,run))
        assert run=="pooled" or k==primary and run in prev.runs
        sel=[(u,s) for u,s in segments if u==run or run=="pooled"]
        def get(cap,field):return np.array([data[k,u,s,cap][field] for u,s in sel])
        old,slow=get(.28,"secant"),get(.28,"lead4")
        fast,alt=get(.56,"secant"),get(.56,"lead4")
        delta=slow-fast
        vis=get(.28,"lead4_in")-get(.56,"secant_in")
        n=get(.28,"shots")
        inside=get(.28,"visible")
        count=get(.28,"draws")[0]
        dif=delta.sum()/count
        pct=dif*100/n.sum()
        even=(100*delta/n/count).mean()
        result={key:int(n1) for key,n1 in dict(shots=n.sum(),draws=count,visible=inside.sum(),visible_gap=vis.sum(),
             wins=(delta>0).sum(),ties=(delta==0).sum(),losses=(delta<0).sum(),baseline=old.sum(),lead4=slow.sum(),
             fast_secant=fast.sum(),fast_lead4=alt.sum()).items()}
        assert all(int(r[key])==v for key,v in result.items())
        for key,x in (("mean_gap",dif),("pooled_pp",pct),("equal_pp",even)):
            assert abs(float(r[key])-x)<=5.00001e-7
        tests=dict(start_losing=old.sum()<fast.sum(),end_winning=slow.sum()>fast.sum(),equal=even>0,
                   segment=np.sign(delta).sum()>0,inside=vis.sum()>0)
        passed=all(tests.values())
        assert str(passed)==r["conditional_reversal"]
        if run=="pooled":
            conditions["pass"]+=int(passed)
            conditions["positive"]+=int(dif>0)
            conditions["baseline_inferior"]+=int(tests["start_losing"])
            sigma[k[-1]]+=int(passed)
            tau[k[-2]]+=int(passed)
            lead4_both.append((slow-alt).sum()/count)
            if dif>0 and not passed:
                near_misses[",".join(name for name,v in tests.items() if not v)]+=1
        if k==primary:
            result.update(run=run,pp=float(pct),equal_pp=float(even),avg=float(dif),
                          visible_pp=float(vis.sum()*100/count/inside.sum()),reversal=passed,
                          vs_fast_lead4=summary((slow-alt)/count))
            main.append(result)
    assert len(pairs)==195
    values=np.array(list(draws.values()))
    pooled=values.sum(axis=0)
    rows=list(table(L/"draws.csv"))
    assert len(rows)==64
    for j,r in enumerate(rows):
        assert int(r["draw"])==j+1
        for a,c in enumerate(meters):
            for b,p in enumerate(pols):
                assert int(r[p+"_"+str(c)])==pooled[a,b,j]
    gap=values[:,0,4]-values[:,1,0]
    both=values[:,0,4]-values[:,1,4]
    return dict(n_records=len(data),n_grid=len(grids),n_pairs=len(pairs),n_draws=len(rows),
             main_table=primary_table,primary=main,by_segment_draw=summary(gap),by_draw=summary(gap.sum(axis=0)),
             by_segment=summary(gap.mean(axis=1)),by_draw_same_lead4=summary(both.sum(axis=0)),
             positive_but_failed=dict(near_misses),grid_tallies=dict(conditions),pass_by_noise=dict(sigma),
             pass_by_tau=dict(tau),same_lead4_192=summary(np.array(lead4_both)))
def counterexamples():
    ref={}
    for row in table(L/"stop.csv"):
        key=(row["kind"],float(row["cap"]),row["method"],int(row["after_shot"]))
        assert key not in ref
        ref[key]=(float(row["defocus_um"]),int(row["hit"]))
    assert len(ref)==210
    blocks={}
    prefix=None
    for kind,trend in (("continue",1),("stop",0),("reverse",-1)):
        def u(t):return .25+.2*t if t<=1 else .45+trend*.2*(t-1)
        z=np.array([u(j/16) for j in range(33)])[:,None]
        path=prev.trajectory(pulses(z,30),z[0,0],len(z),7)
        if prefix is None:prefix=path[:7]
        else:assert np.array_equal(prefix,path[:7])
        assert len(path)==14
        for i,c in enumerate(meters):
            for k,p in enumerate(pols):
                flags=[]
                for j in range(1,8):
                    target=u(1+j/7)
                    actual=path[6+j,2,i,k,0]
                    image_plane=1/(1/85-actual/1000)
                    conjugate=1/(1/85-target/1000)
                    diameter=(image_plane/conjugate-1)*1000*85/1.8
                    hit=int(abs(diameter)<=12)
                    amount,archived=ref[kind,c,p,j]
                    assert abs(diameter-amount)<5.001e-7 and hit==archived
                    flags.append(hit)
                blocks[kind+"_"+p+"_"+str(c)]=[sum(flags[:3]),sum(flags)]
    return blocks

if __name__=="__main__":
    assert __debug__
    stop=counterexamples()
    data,draws,margin=solve()
    result=compare(data,draws)
    result.update(stop=stop,min_margin_um=margin,python=sys.version,numpy=np.__version__,plan_lf_sha256=check["plan"],
         reviewed_sources_lf_sha256=dict(sources,**{"lead_stats.py":prev.digest(prev.BASE/"night-lab"/"afnight"/"lead_stats.py",True)}),
         file_sha256={p.name:prev.digest(p) for p in L.iterdir() if p.suffix in (".csv",".gz",".json")})
    out=json.dumps(result,ensure_ascii=False,indent=2)
    (prev.ROOT/"lead_audit.json").write_text(out+"\n",encoding="utf8",newline="\n")
    print(out)
