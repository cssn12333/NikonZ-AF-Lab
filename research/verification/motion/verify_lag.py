"""Independent check of all lag-v1 counts with ramp-response superposition.
No afnight imports. Tested with NumPy 2.5.1.
Writes only JSON statistics in the output directory. No XY or person IDs are exported.
"""
from pathlib import Path
import sys, os, csv, gzip, hashlib, json, itertools, collections
from fractions import Fraction as Q
for k in ("MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[k]="1"
import numpy as np
from _inputs import LAB as BASE, OUT as ROOT, METADATA, member
EX=BASE/"night-lab"/"examples"
L=EX/"lag"

def digest(f,lf=False):
    data=f.read_text("utf8").encode("utf8") if lf else f.read_bytes()
    return hashlib.sha256(data).hexdigest()
def table(f):
    with (gzip.open(f,"rt",encoding="utf8") if f.name.endswith(".gz") else f.open(encoding="utf8")) as inp:
        yield from csv.DictReader(inp)
def obj(f):
    return json.loads(f.read_text("utf8"))
check=obj(L/"check.json")
sources=check["sources"]
for k,v in sources.items():
    assert digest(BASE/"night-lab"/"afnight"/k,True)==v,k
assert digest(L/"plan.json",True)==check["plan_hash"]=="0f68ce1adb2e95c2d4881028c76e286487b075395fa65b2ad0bf719165744eac"
assert digest(METADATA)==obj(EX/"reachable-data"/"plan.json")["metadata_sha256"]
P=obj(L/"plan.json")
assert P["seed"]==98453861 and P["noisy_draws"]==64
assert P["tau_ms"]==[0,15.625,31.25,62.5] and P["noise_sd"]==[0,.0015,.004] and P["cap"]==["0.28","0.56"]
runs=("uo-060-180-180","uo-180-180-180","uo-180-180-095")
assert obj(EX/"reachable-data"/"plan.json")["runs"]==list(runs)
hashes={r["run"]:r["member_sha256"] for r in table(EX/"reachable-data"/"audit.csv")}
pols=("ramp","secant","timed","hold")
limits=np.array([.28,.56])[:,None,None]
draw_slice=(slice(0,1),slice(1,65),slice(65,129))
counts="hit near far hit_in near_in far_in".split()
setting="fps delay mm aperture tau_ms sd".split()
primary=(7,30,85,1.8,31.25,.0015)
quick=lambda a:tuple(float(a[k]) for k in setting)
segments={(r["run"],int(r["slot"])):int(r["samples"]) for r in table(L/"segments.csv") if r["status"]=="ok"}
prior={(r["run"],r["split"],int(r["slot"])):int(r["n"]) for r in table(EX/"rates"/"segments.csv") if r["status"]=="ok"}
assert len(segments)==36 and len(prior)==72
def crop(v):
    s=next(i for i in range(1,len(v)) if v[i-1][2]>150>=v[i][2])
    e=next(i for i in range(s+1,len(v)) if v[i][2]<=-150)
    for j in range(s,e+1):
        t,x,y=v[j]
        a,b,c=v[j-1]
        assert t==a+1 and (x-b)**2+(y-c)**2<=625
    assert 8<=e-s-1<=320
    return [((x-90)/100,(y+250)/100) for _,x,y in v[s:e]]
def tracks():
    for run_index,run in enumerate(runs):
        raw=member(run,hashes[run])
        tracks=collections.defaultdict(list)
        for l in raw.decode("utf8").splitlines():
            i,t,x,y,z=l.split()
            tracks[int(i)].append((int(t),Q(x),Q(y)))
        pts=sorted(tracks)
        used=set()
        for part in ("reference","additional","lag"):
            use=[pts[j*len(pts)//24] for j in range(1,24,2)]
            assert len(set(use))==12 and used.isdisjoint(use)
            used.update(use)
            pts=[t for t in pts if t not in used]
            for slot,i in enumerate(use,1):
                xy=crop(sorted(tracks[i]))
                if part!="lag":
                    assert len(xy)==prior[run,part,slot]
                    continue
                assert len(xy)==segments[run,slot]
                yield run_index,slot,xy
        assert len(used)==36

def measurement(ri,slot,xy):
    # One paired 64-draw noise field, used unchanged across all four schedules.
    noise=np.random.Generator(np.random.PCG64([98453861,ri,slot])).standard_normal((len(xy),64))
    depth=np.array([float(1/y) for _,y in xy])
    z=np.tile(depth[:,None],(1,129))
    z[1:,1:65]+=.0015*noise[1:]
    z[1:,65:]+=.004*noise[1:]
    return np.clip(z,0,None)

def pulses(z,fps,delay):
    # All velocities from adjacent past samples; schedule is publicly known.
    # Each velocity pulse starts when its own reading arrives. No true XY here.
    init=z[0,0]
    x=np.full((2,4,129),init)
    out=[]
    for i in range(len(z)):
        t=Q(i,16)+Q(delay,1000)
        d=z[i]-z[max(0,i-1)]
        next_shot=Q(int(t*fps)+1,fps)
        horizon=float(min(t+Q(1,16),next_shot)*16-i)
        forward=z[i]+float(1+Q(16*delay,1000))*d
        timed=z[i]+horizon*d
        targets=np.maximum(np.array((forward,forward,timed,z[i])),0)
        distance=targets-x
        displacement=np.clip(distance,-limits/16,limits/16)
        velocity=np.sign(distance)*limits
        duration=np.abs(displacement)/limits
        velocity[:,0]=16*displacement[:,0]
        duration[:,0]=1/16
        assert np.max(abs(velocity)-limits)<=1e-13
        assert np.max(abs(displacement-duration*velocity))<=1e-13
        out.append((t,velocity,duration))
        x+=displacement
    return out

def trajectory(pulses,init,npts,fps):
    # A finite velocity pulse is the difference of two ramps. Add responses
    # over the entire past at each exposure, without stepping a lag state.
    t=[a for a,b,c in pulses]
    v=np.stack([b for a,b,c in pulses])
    stop=np.stack([c for a,b,c in pulses])
    output=[]
    for j in range(1,(npts-1)*fps//16+1):
        photo=Q(j,fps)
        s=np.array([float(photo-a) for a in t if a<photo])[:,None,None,None]
        n=len(s)
        b=np.maximum(s-stop[:n],0)
        states=[]
        for tau in (0,1/64,1/32,1/16):
            # G(t)=t - tau*(1-exp(-t/tau)) for nonnegative time.
            response=s-b
            if tau:
                response=response+tau*(np.exp(-s/tau)-np.exp(-b/tau))
            states.append(init+(v[:n]*response).sum(axis=0))
        output.append(np.stack(states))
    a=np.stack(output)
    assert np.all(a>=0)
    assert np.max(np.abs(np.diff(a,axis=0))*fps-limits)<1e-12
    return a

def label(xy,j,fps):
    k,r=divmod(j*16,fps)
    if not r:
        return xy[k]
    return tuple((a*(fps-r)+b*r)/fps for a,b in zip(xy[k],xy[k+1]))
def result(path,xy,fps,f,ap):
    positions=[label(xy,j,fps) for j in range(1,len(path)+1)]
    visible=np.array([f*abs(x)<=18*y for x,y in positions])
    z=np.array([float(y) for x,y in positions])[:,None,None,None,None]
    # Gaussian image distance for a thin lens focused at inverse distance q.
    sensor=1/(1/f-path/1000)
    scene=1/(1/f-1/(1000*z))
    assert sensor.min()>0 and scene.min()>0
    diameter=1000*(f/ap)*((sensor-scene)/scene)
    hits=abs(diameter)<=12
    near=diameter>12
    far=diameter< -12
    marg=float(np.min(abs(abs(diameter)-12)))
    return np.stack([c.sum(axis=0) for c in (hits,near,far,hits[visible],near[visible],far[visible])],axis=-1),int(visible.sum()),marg

def recompute():
    records={}
    bydraw={}
    worst=1e100
    for ri,slot,xy in tracks():
        run=runs[ri]
        z=measurement(ri,slot,xy)
        for fps,delay in itertools.product((7,8),(30,80)):
            path=trajectory(pulses(z,fps,delay),z[0,0],len(z),fps)
            for f,ap in itertools.product((35,85),(4,1.8)):
                data,visible,gap=result(path,xy,fps,f,ap)
                worst=min(worst,gap)
                if (fps,delay,f,ap)==primary[:4]:
                    bydraw[run,slot]=data[2,:,:,1:65,0].copy()
                for idx,sigma in enumerate((0,.0015,.004)):
                    table=data[:,:,:,draw_slice[idx],:].sum(axis=-2)
                    for i,tau in enumerate([0,15.625,31.25,62.5]):
                        cfg=fps,delay,f,ap,tau,sigma
                        for j,cap in enumerate([.28,.56]):
                            for k,policy in enumerate(pols):
                                row=(len(path),visible,64 if idx else 1,*map(int,table[i,j,k]))
                                assert sum(row[3:6])==row[0]*row[2] and sum(row[6:9])==row[1]*row[2]
                                records[cfg,run,slot,policy,cap]=row
        if slot in (1,12):
            print(run,slot,len(records),flush=True)
    return records,bydraw,worst
def check_all(records,bydraw):
    # Recompute all written cells from independent outcomes, including masks.
    assert len(records)==55296==check["rows"]
    keys=set()
    for r in table(L/"records.csv.gz"):
        k=quick(r),r["run"],int(r["slot"]),r["policy"],float(r["cap"])
        assert k not in keys
        keys.add(k)
        written=tuple(int(r[c]) for c in ("shots","visible","draws",*counts))
        assert written==records[k],(k,written,records[k])
    assert keys==set(records)
    grids=set()
    for r in table(L/"grid.csv"):
        conf,p,c=quick(r),r["policy"],float(r["cap"])
        assert (conf,p,c) not in grids
        grids.add((conf,p,c))
        rows=[records[conf,ru,sl,p,c] for ru,sl in segments]
        sums=[sum(a) for a in zip(*rows)]
        sums[2]=rows[0][2]
        assert sums==[int(r[a]) for a in ("exposures","visible","draws",*counts)]
        assert abs(float(r["mean_hits"])-sums[3]/sums[2])<=5.0001e-7
        assert abs(float(r["hit_pct"])-100*sums[3]/sums[0]/sums[2])<=5.0001e-7
    assert len(grids)==1536
    pair_keys=set()
    main=[]
    settings=collections.Counter()
    strata={0:[],1:[]}
    for r in table(L/"pairs.csv"):
        cfg,run,p,q=quick(r),r["run"],r["slow"],r["fast"]
        assert (cfg,run,p,q) not in pair_keys
        assert (p,q) in (("ramp","ramp"),("ramp","secant"),("secant","secant"),("ramp","timed"))
        assert run=="pooled" or (cfg==primary and run in runs)
        pair_keys.add((cfg,run,p,q))
        selected=[(u,s) for u,s in segments if u==run or run=="pooled"]
        x=np.array([records[cfg,u,s,p,.28] for u,s in selected])
        y=np.array([records[cfg,u,s,q,.56] for u,s in selected])
        assert (x[:,:3]==y[:,:3]).all()
        n=x[0,2]
        delta=x[:,3]-y[:,3]
        m=x[:,0].sum()
        tot=dict(exposures=m,draws=n,slow_hits=x[:,3].sum(),fast_hits=y[:,3].sum(),
                 visible=x[:,1].sum(),slow_in=x[:,6].sum(),fast_in=y[:,6].sum(),
                 wins=(delta>0).sum(),ties=(delta==0).sum(),losses=(delta<0).sum())
        metrics=dict(mean_gap=delta.sum()/n,pp=100*delta.sum()/(n*m),
                     equal_pp=(100*delta/(x[:,0]*n)).mean())
        assert all(int(r[k])==v for k,v in tot.items())
        assert all(abs(float(r[k])-v)<=5.0001e-7 for k,v in metrics.items())
        if cfg==primary and (p,q)==("ramp","secant"):
            vals={k:int(v) for k,v in tot.items()}
            vals.update({k:float(v) for k,v in metrics.items()})
            vals.update(run=run,inside_pp=100*(vals["slow_in"]-vals["fast_in"])/(n*vals["visible"]),
                        min_gap=float(delta.min()/n),max_gap=float(delta.max()/n))
            main.append(vals)
        if run=="pooled" and (p,q)==("ramp","secant"):
            settings[str(int(np.sign(delta.sum())))]+=1
            strata[int(cfg[4]>0)].append([metrics["pp"],metrics["equal_pp"],100*(tot["slow_in"]-tot["fast_in"])/(tot["visible"]*n),tot["wins"],tot["losses"]])
    assert len(pair_keys)==780 and len(main)==4
    scores=np.stack(list(bydraw.values()))
    first=scores.sum(axis=0)
    rows=list(table(L/"draws.csv"))
    assert len(rows)==64
    for k,row in enumerate(rows):
        assert int(row["draw"])==k+1
        for j,c in enumerate([.28,.56]):
            for z,p in enumerate(pols[:3]):
                assert int(row[p+"_"+str(c)])==first[j,z,k]
    delta=scores[:,0,0,:]-scores[:,1,1,:]
    def breakdown(a):
        return dict(n=int(a.size),wins=int(np.sum(a>0)),ties=int(np.sum(a==0)),losses=int(np.sum(a<0)),
                    min=float(a.min()),max=float(a.max()))
    sensitivity={}
    for key,values in strata.items():
        array=np.asarray(values)
        sensitivity["positive_tau" if key else "zero_tau"]={name:breakdown(vec) for name,vec in zip(("pooled_pp","equal_pp","inside_pp"),array[:,:3].T)}
        sensitivity["positive_tau" if key else "zero_tau"].update(settings_with_segment_win=int((array[:,3]>0).sum()),all_36_loss=int((array[:,4]==36).sum()))
    return dict(sensitivity=sensitivity,records=len(records),grids=len(grids),pairs=len(pair_keys),verified_draw_rows=len(rows),
                primary=main,by_segment=breakdown(delta.mean(axis=1)),by_draw=breakdown(delta.sum(axis=0)),
                by_segment_draw=breakdown(delta),settings_sign=dict(settings),
                mc_sd_difference=float(delta.sum(axis=0).std(ddof=1)),
                segments_with_any_win=int(np.sum(np.any(delta>0,axis=1))),
                segments_with_all_losses=int(np.sum(np.all(delta<0,axis=1))))
if __name__=="__main__":
    assert __debug__
    records,draws,margin=recompute()
    summary=check_all(records,draws)
    summary.update(min_margin_um=margin,python=sys.version,numpy=np.__version__,plan_lf_sha256=digest(L/"plan.json",True),
                  reviewed_sources_lf_sha256=dict(sources,**{"lag_stats.py":digest(BASE/"night-lab"/"afnight"/"lag_stats.py",True)}),
                  file_sha256={k.name:digest(k) for k in L.iterdir() if k.suffix in (".csv",".gz",".json")})
    out=json.dumps(summary,ensure_ascii=False,indent=2)
    (ROOT/"audit.json").write_text(out+"\n",encoding="utf8",newline="\n")
    print(out)
