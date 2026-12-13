"""Independent, single-thread, primary-only 25-run transfer-v1 recount.
No AF project imports. Runs against the existing local metadata and ZIP, with no extraction.
Outputs only run-level results, aggregate audit and file digests in the new output directory.
"""
import os
for k in ("MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[k]="1"
from pathlib import Path
from collections import defaultdict,Counter
import csv,hashlib,json,re,sys,zipfile,time
from decimal import Decimal as D
from fractions import Fraction as Q
from itertools import pairwise
import numpy as np

from _inputs import LAB, OUT as ROOT, SOURCE, METADATA
EX=LAB/"night-lab"/"examples"
PROTO=EX/"transfer"
def digest(data):return hashlib.sha256(data).hexdigest()
def lf(file):return digest(file.read_text("utf8").encode("utf8"))
def obj(file):return json.loads(file.read_bytes())
plan=obj(PROTO/"plan.json")
availability=obj(PROTO/"availability.json")
earlier=obj(EX/"reachable-data"/"plan.json")
archive=SOURCE/"2009unidirectional_open_trajectories_txt.zip"
metadata=METADATA
assert lf(PROTO/"plan.json")=="80393b084f73db1c24bcf08c200d4e402a996e9fbd4dec2485abb85bbe4a60c8"
assert archive.stat().st_size==17837801 and digest(archive.read_bytes())==availability["sha256"]=="dd57948f026440d1c0f0aa947e7ec474861c6a549d235d394fa1a6d8deb05a31"
assert digest(metadata.read_bytes())==earlier["metadata_sha256"]=="34b4992ff11c631da957ff97215b1247912d2cbeb98097c325c7e8124a09b781"
assert plan["seed"]==77103259 and plan["sd"]==.0015 and plan["replicates"]==64
meta=obj(metadata)["experiment"]["run"]
exclusions=set(earlier["runs"]+[earlier["pilot_excluded"]])
assert exclusions=={"uo-050-180-180","uo-060-180-180","uo-180-180-180","uo-180-180-095"}
assert len(meta)==len(set(r["run_name"] for r in meta))==32
names=["secant","ramp","fit4","lead2","lead4"]
limits=np.array([.28,.56])
tau=1/32
period=1/16
delay=.03
runs={}
mins=[1e100,1e100]
reasons=["ok","no_entry","no_exit","gap_or_duplicate","jump","duration"]

def load_tracks(txt):
    tracks=defaultdict(list)
    for line in txt.decode("ascii").splitlines():
        i,f,x,y,_=line.split()
        tracks[int(i)].append((int(f),D(x),D(y)))
    return tracks

def crop(track,center):
    rows=sorted(track)
    entries=[j for j in range(1,len(rows)) if rows[j][2]<=150<rows[j-1][2]]
    if not entries:return "no_entry",None
    j=entries[0]
    exits=[k for k in range(j,len(rows)) if rows[k][2]<=-150]
    if not exits:return "no_exit",None
    k=exits[0]
    span=rows[j-1:k+1]
    if any(b[0]-a[0]!=1 for a,b in pairwise(span)):return "gap_or_duplicate",None
    if any((b[1]-a[1])**2+(b[2]-a[2])**2>625 for a,b in pairwise(span)):return "jump",None
    if not 8<=k-j-1<=320:return "duration",None
    return "ok",[(x-center,y+250) for _,x,y in rows[j:k]]

def exposures(xy):
    depth=[]
    visible=[]
    for j in range(1,(len(xy)-1)*7//16+1):
        k,r=divmod(16*j,7)
        x,y=xy[k]
        u,v=xy[k+1] if r else xy[k]
        sx=(7-r)*x+r*u
        sy=(7-r)*y+r*v
        depth.append(float(D(700)/sy))
        visible.append(85*abs(sx)<=18*sy)
    return np.array(depth),np.array(visible)

def weights(n):
    # Fit in seconds. Read i is available at i/16+30ms, extrapolate from
    # its capture time to arrival of read i+1, plus fixed lead in the lead arms.
    times=np.arange(1-n,1,dtype=float)*period
    A=np.column_stack((np.ones(n),times))
    prediction=np.array([[1,delay+period],[1,delay+period+1/32]])
    w=prediction @ np.linalg.lstsq(A,np.eye(n),rcond=None)[0]
    assert np.max(abs(w @ A-prediction))<1e-14
    return w
W={n:weights(n) for n in (2,3,4)}

def measured(xy,ri,index):
    depth=np.array([float(D(100)/y) for x,y in xy])
    eps=np.random.Generator(np.random.PCG64([77103259,ri,index])).standard_normal((len(xy),64))
    eps[0]=0
    return np.maximum(0.,depth[:,None]+.0015*eps)

def command_displacements(z):
    # Four ramp policies (secant has the identical endpoint to the first one).
    n=z.shape[0]
    targets=np.empty((n,4,64))
    targets[0]=z[0]
    for j in range(1,n):
        past=z[max(0,j-3):j+1]
        targets[j,0],targets[j,2]=W[2] @ past[-2:]
        targets[j,1],targets[j,3]=W[len(past)] @ past
    targets=np.maximum(targets,0)
    x=np.full((2,4,64),z[0,0])
    delta=np.empty((n,2,4,64))
    step=(limits*period)[:,None,None]
    for i,target in enumerate(targets):
        delta[i]=np.clip(target-x,-step,step)
        x+=delta[i]
    assert not delta[0].any() and np.all(abs(delta)<=step)
    return delta

def G(s):
    # Exact causal unit ramp response, with nonnegative arguments only.
    return s+tau*np.expm1(-s/tau)

def prediction(z,nshots):
    dx=command_displacements(z)
    # Superposition of full-width velocity pulses for every ramp algorithm.
    age=np.maximum(0.,np.arange(1,nshots+1)[:,None]/7-np.arange(len(z))[None,:]/16-delay)
    basis=(G(age)-G(np.maximum(0.,age-period)))/period
    path=np.empty((nshots,2,5,64))
    path[:,:,1:]=(basis @ dx.reshape(len(z),-1)).reshape(nshots,2,4,64)
    # Secant moves at the cap, stops early on reaching the same endpoint as ramp.
    sec=dx[:,:,0]
    velocity=np.sign(sec)*limits[None,:,None]
    travel=np.abs(sec)/limits[None,:,None]
    # Bounded batches to avoid large arrays on long trajectories.
    for i in range(0,nshots,12):
        offset=age[i:i+12,:,None,None]
        post=np.maximum(offset-travel[None,:,:,:],0)
        path[i:i+12,:,0]=np.sum((G(offset)-G(post))*velocity[None,:,:,:],axis=1)
    path+=z[0,0]
    assert np.isfinite(path).all() and path.min()>=0
    assert np.all(np.abs(np.diff(path,axis=0))*7<=limits[:,None,None]+1e-11)
    return path

def score(xy,ri,index):
    truth,in_frame=exposures(xy)
    z=measured(xy,ri,index)
    positions=prediction(z,len(truth))
    assert np.min(1/85-positions/1000)>0
    # Image-plane blur diameter and a second check via the allowable inverse-depth interval.
    sensor=1/(1/85-positions/1000)
    scene=1/(1/85-truth[:,None,None,None]/1000)
    error=(1000*85/1.8)*np.abs(sensor/scene-1)
    hit=error<=12
    q=truth[:,None,None,None]
    k=12*1.8/85**2
    lo=(q-k)/(1-.085*k)
    hi=(q+k)/(1+.085*k)
    assert np.array_equal(hit,(positions>=lo)&(positions<=hi))
    mins[0]=min(mins[0],float(np.abs(error-12).min()))
    mins[1]=min(mins[1],float(z.min()))
    return len(truth),int(in_frame.sum()),np.stack((hit.sum(axis=0),hit[in_frame].sum(axis=0),hit[0]))

def percent(num,den):
    return float(Q(int(num)*100,int(den)))

def run(raw,ri,item):
    name=item["run_name"]
    width=item["parameter"]["corridor_width [m]"]
    assert re.fullmatch(r"(1\.8|2\.4|3)m?",width)
    value=width.removesuffix("m")
    center=D(50)*D(value)
    assert int(name[7:10])==2*center
    assert "0 4, 0 -4" in item["wkt_geometry"] and f"({value} 4, {value} -4" in item["wkt_geometry"]
    tracks=load_tracks(raw)
    assert len(tracks)==item["number_participants"]
    status=Counter()
    total=np.zeros((3,2,5,64),np.int64)
    shots=visible=0
    equal=Q(0)
    delta_list=[]
    delta_same=[]
    for i,ident in enumerate(sorted(tracks)):
        reason,xy=crop(tracks[ident],center)
        status[reason]+=1
        if reason!="ok":continue
        n,v,hits=score(xy,ri,i)
        total+=hits
        shots+=n
        visible+=v
        diff=int((hits[0,0,4]-hits[0,1,0]).sum())
        delta_list.append(diff)
        delta_same.append(int((hits[0,0,4]-hits[0,1,4]).sum()))
        equal+=Q(100*diff,n*64)
    assert sum(status.values())==item["number_participants"] and len(delta_list)==status["ok"]
    counts=total.sum(axis=-1)
    assert np.min(counts)>=0 and np.all(counts[0]>=counts[1]) and np.all(counts[0]>=counts[2])
    assert all(counts[i].max()<=cap*64 for i,cap in enumerate((shots,visible,status["ok"])))
    assert (counts[0]-counts[1]).max()<=(shots-visible)*64
    assert (counts[0]-counts[2]).max()<=(shots-status["ok"])*64
    row=dict(source_index=ri,run=name,status=item["status"],width_raw=width,center_m=float(center/100),
             member_sha256=digest(raw),declared=len(tracks),**{k:status[k] for k in reasons},
             shots=shots,visible=visible)
    for c,cap in enumerate(("28","56")):
        for p,policy in enumerate(names):
            for m,kind in enumerate(("","_in","_first")):
                row[policy+"_"+cap+kind]=int(counts[m,c,p])
    for arr,prefix in ((np.array(delta_list),""),(np.array(delta_same),"matched_")):
        row.update({prefix+"wins":int((arr>0).sum()),prefix+"ties":int((arr==0).sum()),prefix+"losses":int((arr<0).sum())})
    a,b,c,d=row["secant_28"],row["lead4_28"],row["secant_56"],row["lead4_56"]
    inside=row["lead4_28_in"]-row["secant_56_in"]
    assert b-c==sum(delta_list) and b-d==sum(delta_same)
    row.update(gap=b-c,pp=percent(b-c,shots*64),eq_pp=float(equal/status["ok"]),in_gap=inside,
               in_pp=percent(inside,visible*64),reversal=bool(a<c<b),pos_only=bool(b>c),
               positive_equal=equal>0,positive_inside=bool(inside>0),
               reversal_and_both=bool(a<c<b and equal>0 and inside>0),matched_pp=percent(b-d,shots*64))
    runs[name]=(row,equal,total)
    return row
def signed_dist(x):
    return dict(above=int((x>0).sum()),equal=int((x==0).sum()),below=int((x<0).sum()),
                min=int(x.min()),max=int(x.max()))
def aggregate(names_subset,planned):
    subset=[runs[k] for k in names_subset]
    rows=[k[0] for k in subset]
    uniform=sum(k[1] for k in subset)
    bydraw=sum(k[2] for k in subset)
    def total(k):return sum(r[k] for r in rows)
    n=total("shots")
    f=total("visible")
    nseg=total("ok")
    denom=64*n
    res=dict(runs=len(subset),planned=planned,declared=total("declared"),
             **{k:total(k) for k in reasons},shots=n,visible=f,simulated=denom)
    for k in ("wins","ties","losses","matched_wins","matched_ties","matched_losses"):
        res[k]=total(k)
    for c,cap in enumerate(("28","56")):
        for p,policy in enumerate(names):
            key=policy+"_"+cap
            hit,inside,first=(int(x) for x in bydraw[:,:,p,:][:,c].sum(axis=-1))
            res[key]=dict(hits=hit,inside=inside,first=first,pct=percent(hit,denom),
                     inside_pct=percent(inside,64*f),first_pct=percent(first,nseg*64),
                     later_pct=percent(hit-first,64*(n-nseg)))
            assert hit==total(key) and inside==total(key+"_in") and first==total(key+"_first")
    wins=total("reversal")
    leg1=bydraw[0,0,0]-bydraw[0,1,0]
    leg2=bydraw[0,0,4]-bydraw[0,1,0]
    leg3=bydraw[0,0,4]-bydraw[0,1,4]
    assert total("gap")==leg2.sum()
    orig=int(leg1.sum())
    gain=int(leg2.sum())
    same=int(leg3.sum())
    res.update(reversals=wins,reversal_bounds=[wins,wins+planned-len(subset)],
               required_majority=planned//2+1,run_positive=total("pos_only"),
               run_reversed_positive_equal_and_mask=total("reversal_and_both"),
               run_positive_equal=total("positive_equal"),run_positive_mask=total("positive_inside"),
               run_same_positive=sum(r["matched_pp"]>0 for r in rows),
               run_same_ties=sum(r["matched_pp"]==0 for r in rows),
               baseline_gap=orig,baseline_pp=percent(orig,denom),
               added_hits=gain,mean_added=gain/64,pooled_pp=percent(gain,denom),
               trajectory_eq_pp=float(uniform/nseg),run_eq_pp=sum(r["pp"] for r in rows)/len(rows),
               in_gap=total("in_gap"),in_pp=percent(total("in_gap"),64*f),
               same_policy_gap=same,same_policy_pp=percent(same,denom),
               draws_primary=signed_dist(leg2),draws_same=signed_dist(leg3),
               observed_checks=[orig<0,gain>0,uniform>0,total("in_gap")>0,wins>planned//2])
    first_gap=total("lead4_28_first")-total("secant_56_first")
    res.update(first_gap=first_gap,later_gap=gain-first_gap,first_pp=percent(first_gap,64*nseg),
                  later_pp=percent(gain-first_gap,64*(n-nseg)))
    return res

def run_all():
    assert __debug__
    start=time.perf_counter()
    rows=[]
    with zipfile.ZipFile(archive,"r") as z:
        inventory=z.namelist()
        assert len(set(inventory))==len(inventory)==29
        declared={k["run_name"]+".txt" for k in meta}
        assert set(inventory)<=declared
        missing={n[:-4] for n in declared.difference(inventory)}
        assert missing==set(availability["missing"]) and missing.isdisjoint(exclusions)
        assert len(meta)-len(exclusions)==28
        omitted=[dict(source_index=i,run=v["run_name"],declared=v["number_participants"],status=v["status"]) for i,v in enumerate(meta) if v["run_name"] in missing]
        print("missing",omitted,flush=True)
        for index,item in enumerate(meta):
            name=item["run_name"]
            if name in exclusions or name in missing:continue
            row=run(z.read(name+".txt"),index,item)
            rows.append(row)
            print(len(rows),name,"valid",row["ok"],"shots",row["shots"],"pp",round(row["pp"],5),"pass",row["reversal"],"elapsed",round(time.perf_counter()-start,2),flush=True)
    assert len(rows)==25 and sum(v["declared"] for v in rows)==5014
    with (ROOT/"by_run.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    summary={"metadata_sha256":digest(metadata.read_bytes()),"zip_sha256":digest(archive.read_bytes()),
             "plan_lf_sha256":lf(PROTO/"plan.json"),"availability_lf_sha256":lf(PROTO/"availability.json"),
             "review_code_lf_sha256":lf(Path(__file__)),"python":sys.version,"numpy":np.__version__,
             "missing":omitted,"min_distance_to_cutoff_um":mins[0],"minimum_reading":mins[1],
             "all_available":aggregate(list(runs),28),
             "exclude_data_revised":aggregate([r["run"] for r in rows if r["status"]!="data revised"],27)}
    (ROOT/"summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
    with (PROTO/"primary.csv").open(encoding="utf8") as f:
        reference={r["run"]:r for r in csv.DictReader(f)}
    fields={"shots":"shots","visible":"visible","old":"secant_28",
            "slow":"lead4_28","fast":"secant_56","both":"lead4_56",
            "slow_in":"lead4_28_in","fast_in":"secant_56_in",
            "first_slow":"lead4_28_first","first_fast":"secant_56_first"}
    for row in rows:
        ref=reference.pop(row["run"])
        assert int(ref["draws"])==64 and ref["reversal"]==str(row["reversal"])
        for key,field in fields.items():
            assert int(ref[key])==row[field],(row["run"],key)
        assert abs(float(ref["pp"])-row["pp"])<1e-8
    assert not reference
    print("Verified 25 runs against transfer/primary.csv")

if __name__=="__main__": run_all()
