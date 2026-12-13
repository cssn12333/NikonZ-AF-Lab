"""Independent cross-check via original controller and exact event clock.
The clock is reconstructed. The controller is shared with the primary project.
"""
from pathlib import Path
from fractions import Fraction as F
from zipfile import ZipFile
import hashlib,json,sys,csv,time
from collections import Counter
import numpy as np
from _inputs import LAB, SOURCE, OUT
HERE=LAB/"night-lab"/"examples"/"warmup"
sys.path.insert(0,str(LAB/"night-lab"))
from afnight import transfer as x
from afnight import lead
from afnight import lag
from afnight import reachable_data as d
CLOCK=28000
STEP=1750
PHI={"early":2240,"minus":3125,"nominal":4000,"plus":4875}
CAP=np.array([.28,.28,.56,.56])[:,None]
TICKS=np.asarray([[14000+a+i*4000 for i in range(3)] for a in PHI.values()]).ravel()
methods=["sec28","lead28","sec56","lead56"]
modes=["0","2","4","8","history"]
t0=time.perf_counter()

def evaluate_job(job):
    archive,ri,name,width,expected,sha=job
    with ZipFile(archive) as z:raw=z.read(name+".txt")
    assert hashlib.sha256(raw).hexdigest()==sha
    tracks=d.parse(raw)
    assert len(tracks)==expected
    truth=[]
    mask=[]
    obs=[]
    init=[]
    for ordinal,ident in enumerate(sorted(tracks)):
        why,xy=d.crop(tracks[ident])
        if not xy:continue
        xy=[(a+d.CAM_X-F(width)/2,b) for a,b in xy]
        if len(xy)<17:continue
        measured=x.measure(xy[:17],ri,ordinal)
        obs.append(measured[:,1:65])
        init.append(measured[:,0])
        wanted=[d.label(xy,F(int(t),2)) for t in TICKS]
        truth.append([float(1/b) for a,b in wanted])
        mask.append([85*abs(a)<=18*b for a,b in wanted])
    count=len(obs)
    observations=np.concatenate(obs,axis=1)
    goal=np.array(truth)[:,:,None,None]
    inside=np.array(mask)
    totals={}
    for mode in modes:
        extra=mode=="history"
        start=8 if extra else 8-int(mode)
        q=observations.copy()
        q[start]=np.array(init)[:,start].repeat(64)
        command=np.tile(q[start],(4,1))
        response=command.copy()
        positions=np.full((len(TICKS),4,q.shape[1]),np.nan)
        for i in range(start,15):
            t=i*STEP+840
            history=q[max(start-3*int(extra),i-3):i+1]
            forecast=lead.forecasts(history,1+840/STEP)[[0,4,0,4]]
            diff=forecast-command
            v=np.clip(16*diff,-CAP,CAP)
            v[::2]=np.sign(diff[::2])*CAP[::2]
            stop=np.full_like(v,1/16)
            stop[::2]=np.abs(diff[::2])/CAP[::2]
            for ti,tick in enumerate(TICKS):
                if t<tick<=t+STEP:
                    positions[ti]=lag.follow(command,response,v,stop,(tick-t)/CLOCK,tau=1/32)[1]
            command,response=lag.follow(command,response,v,stop,1/16,tau=1/32)
        assert np.isfinite(positions).all()
        pos=positions.reshape(12,4,count,64).transpose(2,0,1,3)
        blur=(pos-goal)*85**2/(1.8*(1-pos*.085))
        assert np.min(np.abs(np.abs(blur)-12))>1e-9
        hits=(np.abs(blur)<=12).sum(axis=-1)
        for p,phase in enumerate(PHI):
            if phase!="nominal" and extra:continue
            for k in (1,3):
                sl=slice(3*p,3*p+k)
                bytrack=hits[:,sl].sum(axis=1)
                bucket=hits[:,sl][inside[:,sl]].sum(axis=0)
                totals[phase,mode,k]=bytrack
                r=reference[name,phase,mode,k]
                assert (count,0,k*count,int(inside[:,sl].sum()))==tuple(int(r[a]) for a in ["segments","missing","shots","visible"])
                for a,method in enumerate(methods):
                    assert int(r[method])==bytrack[:,a].sum()
                    assert int(r[method+"_in"])==bucket[a]
                for label,other in (("cross",bytrack[:,2]),("same",bytrack[:,3]),("own",totals[phase,"0",k][:,1])):
                    diff=bytrack[:,1]-other
                    expected_s=(int((diff>0).sum()),int((diff==0).sum()),int((diff<0).sum()))
                    assert tuple(int(r[label+"_"+s]) for s in ("wins","ties","losses"))==expected_s
    return len(totals)

with (HERE/"by-run.csv").open(encoding="utf8") as inp:
    reference={(r["run"],r["phase"],r["mode"],int(r["k"])):r for r in csv.DictReader(inp)}
jobs,_=x.setup(SOURCE)
n=0
for job in jobs:
    n+=evaluate_job(job)
    print(job[2],n,round(time.perf_counter()-t0,2),flush=True)
assert n==len(reference)==850
res=dict(matched=n,fields_per_runrow=21,clock=CLOCK,sources={k.__name__:hashlib.sha256(Path(k.__file__).read_text("utf8").encode()).hexdigest() for k in [x,d,lead,lag]},counts_sha256=hashlib.sha256((HERE/"by-run.csv").read_bytes()).hexdigest(),comparison_lf_sha256=hashlib.sha256(Path(__file__).read_text("utf8").encode()).hexdigest())
(OUT/"verified.json").write_text(json.dumps(res,indent=2)+"\n",encoding="utf8",newline="\n")
