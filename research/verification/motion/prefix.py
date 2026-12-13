"""Post-hoc short-prefix check of the one transfer-v1 primary condition."""
import transfer as v
from pathlib import Path
import numpy as np
import csv,json,zipfile
from collections import defaultdict
from decimal import Decimal as D

ROOT=v.ROOT
with (Path(__file__).resolve().parent.parent/"results"/"transfer_by_run.csv").open(encoding="utf8") as f:
    expected={r["run"]:r for r in csv.DictReader(f)}
assert len(expected)==25
groups=("available","at_least_12")
sets=defaultdict(list)
# Per track retain only simulated aggregate hit counts by ordinal, never raw XY.
with zipfile.ZipFile(v.archive) as z:
    for ri,item in enumerate(v.meta):
        name=item["run_name"]
        if name not in expected:continue
        raw=z.read(name+".txt")
        assert v.digest(raw)==expected[name]["member_sha256"]
        tracks=v.load_tracks(raw)
        center=D(item["parameter"]["corridor_width [m]"].removesuffix("m"))*50
        for i,ident in enumerate(sorted(tracks)):
            reason,xy=v.crop(tracks[ident],center)
            if reason!="ok":continue
            # From i/fps with i=1..12 only 29 raw samples are ever needed.
            xy=xy[:29]
            truth,mask=v.exposures(xy)
            nt=len(truth)
            assert 1<=nt<=12
            positions=v.prediction(v.measured(xy,ri,i),nt)
            k=12*1.8/85**2
            ref=truth[:,None,None,None]
            hits=((positions>=(ref-k)/(1-.085*k))&(positions<=(ref+k)/(1+.085*k))).sum(axis=-1)
            row=np.zeros((12,10),np.int64)
            shots=row[:nt]
            shots[:,0]=1
            shots[:,1]=mask
            shots[:,2]=hits[:,0,0]
            shots[:,3]=hits[:,0,4]
            shots[:,4]=hits[:,1,0]
            shots[:,5]=hits[:,1,4]
            shots[:,6:10]=shots[:,2:6]*mask[:,None]
            sets[name].append(row)
        first=np.sum(sets[name],axis=0)[0]
        assert first[0]==int(expected[name]["ok"])
        for j,method in enumerate(("secant_28","lead4_28","secant_56","lead4_56"),2):
            assert first[j]==int(expected[name][method+"_first"])
        print(ri,name,len(sets[name]),flush=True)

def tally(x):
    return [int((x>0).sum()),int((x==0).sum()),int((x<0).sum())]
def pct(d,n):
    return round(100*int(d)/int(n)/64,8)
out=[]
for cohort in groups:
    blocks=[]
    for name,data in sets.items():
        block=np.stack(data)
        if cohort==groups[1]:
            block=block[block[:,11,0]==1]
        if len(block):blocks.append(block)
    counts=np.concatenate(blocks)
    track=counts.cumsum(axis=1)
    byrun=np.stack([b.sum(axis=0).cumsum(axis=0) for b in blocks])
    total=track.sum(axis=0)
    for j in range(12):
        nm=counts[:,j].sum(axis=0)
        n,inside,base,slow,fast,common,ibase,islow,ifast,icommon=map(int,total[j])
        win,tie,loss=tally(track[:,j,3]-track[:,j,4])
        rw,rt,rl=tally(byrun[:,j,3]-byrun[:,j,4])
        mslow=slow-fast
        out.append(dict(scope=cohort,k=j+1,runs=len(blocks),segments=len(track),shots=n,appearing=int(nm[0]),
              visible=inside,base=base,slow=slow,fast=fast,same=common,
              baseline_pp=pct(base-fast,n),gap=mslow,pp=pct(mslow,n),same_pp=pct(slow-common,n),
              gap_in=islow-ifast,in_pp=pct(islow-ifast,inside),same_in_pp=pct(islow-icommon,inside),
              kth_gap=int(nm[3]-nm[4]),kth_pp=pct(nm[3]-nm[4],nm[0]),
              wins=win,ties=tie,losses=loss,runs_up=rw,runs_tied=rt,runs_down=rl))
assert out[0]["gap"]==sum(int(r["lead4_28_first"])-int(r["secant_56_first"]) for r in expected.values())
with (ROOT/"prefix.csv").open("w",encoding="utf8",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=list(out[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(out)
for r in out:
    print(*(r[k] for k in "scope k segments shots pp same_pp in_pp kth_pp wins ties losses runs_up runs_tied runs_down".split()))


assert (ROOT/"prefix.csv").read_text("utf8")==(v.EX/"transfer-prefix"/"prefix.csv").read_text("utf8")
print("Verified all 24 prefix rows.")
