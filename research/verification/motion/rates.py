"""Independent audit, Python 3.10+, using only local XYZ files and public tables.
Times are in 16 Hz read periods. No code from afnight is imported.
"""
from pathlib import Path
from fractions import Fraction as F
from math import lcm
from itertools import pairwise, product
from hashlib import sha256
from collections import defaultdict, Counter
import csv, json, time

from _inputs import LAB as ROOT, METADATA, OUT, member
R=ROOT/'night-lab'/'examples'/'rates'
REF=ROOT/'night-lab'/'examples'/'reachable-data'
METHODS=['secant','ramp','hold','timed']
CAPS=['0.28','0.56']

def read(path):
    return list(csv.DictReader(path.read_text('utf8').splitlines()))

def tracks():
    files=read(REF/'audit.csv')
    assert len(files)==3
    config=json.loads((REF/'plan.json').read_text('utf8'))
    assert sha256(METADATA.read_bytes()).hexdigest()==config['metadata_sha256']
    source=read(R/'segments.csv')
    recorded={(r['split'],r['run'],int(r['slot'])):int(r['n']) for r in source if r['status']=='ok'}
    assert len(recorded)==len(source)==72
    result={}
    for file in files:
        run=file['run']
        data=member(run,file['member_sha256'])
        assert sha256(data).hexdigest()==file['member_sha256']
        # Never write or print raw IDs or coordinates.
        people=defaultdict(list)
        for line in data.decode('ascii').splitlines():
            person,frame,x,y,z=line.split()
            people[int(person)].append((int(frame),F(x)-90,F(y)+250))
        assert len(people)==int(file['participants'])
        pop=sorted(people)
        for split in ['reference','additional']:
            sample=[pop[k*len(pop)//24] for k in range(1,24,2)]
            pop=[key for key in pop if key not in sample]
            assert len(set(sample))==12
            for slot,ident in enumerate(sample,1):
                tr=sorted(people[ident])
                start=next(i+1 for i,(a,b) in enumerate(pairwise(tr)) if b[2]<=400<a[2])
                stop=next(i for i in range(start,len(tr)) if tr[i][2]<=100)
                assert 8<=stop-start-1<=320
                assert all(a[0]+1==b[0] and (a[1]-b[1])**2+(a[2]-b[2])**2<=625 for a,b in pairwise(tr[start-1:stop+1]))
                seg=(split,run,slot)
                assert recorded.pop(seg)==stop-start
                # units cm
                result[seg]=[(a[1],a[2]) for a in tr[start:stop]]
    assert not recorded
    return result

def clip(dx,radius):
    return min(radius,max(-radius,dx))

def precompute(xy,lag,cap):
    # All but timed are independent of the exposure schedule.
    q=[100/y for x,y in xy]
    changes=[F(0)]+[b-a for a,b in pairwise(q)]
    ramp=[q[0]]
    hold=[q[0]]
    for z,delta in zip(q,changes):
        target=max(F(0),z+delta*(1+lag))
        ramp.append(ramp[-1]+clip(target-ramp[-1],cap))
        hold.append(hold[-1]+clip(z-hold[-1],cap))
    return q,changes,ramp,hold

def timed(pre,lag,cap,T,shift):
    q,change,*_=pre
    arr=[q[0]]
    for i,(z,delta) in enumerate(zip(q,change)):
        # Compute scheduled shot index directly, independent of a read event queue.
        interval=i+lag-shift
        n=max(1,interval//T+1)
        k=min(1,n*T-interval)
        assert 0<k<=1
        goal=max(F(0),z+delta*(lag+k))
        arr.append(arr[-1]+clip(goal-arr[-1],cap))
    return arr

def expose(pre,timed_anchors,t,lag,cap):
    i=(t-lag)//1
    assert i>=0
    fraction=t-lag-i
    assert 0<=fraction<1
    def pos(p):
        return p[i]+clip(p[i+1]-p[i],cap*fraction)
    _,_,r,h=pre
    # Identical endpoints by construction. Secant and ramp can disagree only
    # inside an unsaturated interval and by at most one quarter of one step.
    s=pos(r)
    u=r[i]+(r[i+1]-r[i])*fraction
    assert abs(s-u)<=cap*fraction*(1-fraction)
    return (s,u,pos(h),pos(timed_anchors))

def truth(xy,t):
    j=t//1
    if t==j:return xy[j]
    return tuple(a+(b-a)*(t-j) for a,b in zip(xy[j],xy[j+1]))

def evaluate(points,qset,f_mm,ap):
    # Instead of linearising an inverse-depth bound, compute the two conjugate
    # image distances, then use similar triangles and the diameter f/N.
    x_cm,y_cm=points
    visible=abs(x_cm)*f_mm<=18*y_cm
    ideal=f_mm/(1-F(f_mm,10)/y_cm)
    focus=1/(F(1,f_mm)-qset/1000)
    spot=(focus-ideal)*f_mm/(ideal*ap)
    kind='hits' if abs(spot)<=F(12,1000) else ('near' if spot>0 else 'far')
    return kind,visible

def oracle(events,start,delay,V):
    # Pareto frontier of feasible prefixes. Applying a new shot's interval
    # [l,u] at nonnegative motion time t grows L=max(L,l+Vt), U=min(U,u-Vt).
    # All future feasible points lie between L-Vt and U+Vt. For fixed hit count,
    # discard states dominated simultaneously on L and U. Never merge intervals.
    f=85
    diam=F(12,1000)
    ap=F(9,5)
    cuts=[]
    for t,(_,y) in events:
        r=V*max(F(0),t-delay)
        ideal=f/(1-F(f,10)/y)
        lo_image=ideal*(1-diam*ap/f)
        hi_image=ideal*(1+diam*ap/f)
        lo=max(F(0),1000*(F(1,f)-1/lo_image))
        hi=1000*(F(1,f)-1/hi_image)
        cuts.append((lo+r,hi-r,2*r))
    scale=lcm(start.denominator,*(v.denominator for c in cuts for v in c))
    z=int(start*scale)
    frontier=[[(z,z)]]
    for a,b,r in cuts:
        L,U,D=[int(y*scale) for y in (a,b,r)]
        frontier.append([])
        for k in range(len(frontier)-1,0,-1):
            candidates=set(frontier[k])
            for lo,hi in frontier[k-1]:
                v,w=max(lo,L),min(hi,U)
                if v<=w+D:candidates.add((v,w))
            maxhi=None
            kept=[]
            for v,w in sorted(candidates, key=lambda p:(p[0],-p[1])):
                if maxhi is None or w>maxhi:
                    kept.append((v,w))
                    maxhi=w
            frontier[k]=kept
        if not frontier[-1]:frontier.pop()
    return len(frontier)-1

def count_events(xy,fps,ms,cap,pre,offset=None):
    T=F(16,fps)
    lag=F(ms*16,1000)
    shift=F(offset or 0,16)
    n=(len(xy)-1-(F(15,16) if offset is not None else 0))//T
    next_=timed(pre,lag,cap,T,shift)
    states=[]
    for j in range(1,n+1):
        t=j*T+shift
        states.append((t,truth(xy,t),expose(pre,next_,t,lag,cap)))
    return states

def tally(states,f_mm,ap):
    counts={p:Counter() for p in METHODS}
    hitvectors=[]
    for t,point,positions in states:
        row={}
        for policy,pos in zip(METHODS,positions):
            kind,visible=evaluate(point,pos,f_mm,ap)
            counts[policy].update([kind,'shots'])
            if visible:counts[policy].update([kind+'_in','visible'])
            row[policy]=(kind=='hits')
        hitvectors.append(row)
    return counts,hitvectors

def main():
    tstart=time.monotonic()
    motion=tracks()
    print("Verified sources and",len(motion),"segments",flush=True)
    records={(r['split'],r['run'],int(r['slot']),int(r['fps']),int(r['lag']),r['cap'],int(r['mm']),r['aperture']):r
             for r in read(R/'records.csv') if r['cap'] in CAPS}
    assert len(records)==2304
    phase_expected={(int(r['fps']),int(r['lag']),r['cap'],int(r['shift']),r['policy']):r for r in read(R/'phase.csv')}
    assert len(phase_expected)==512
    checks,omax=0,0
    phase=defaultdict(Counter)
    offline=Counter()
    matrix=defaultdict(Counter)
    head=defaultdict(Counter)
    allowed_methods=['hits','near','far','hits_in','near_in','far_in','shots','visible']
    for idx,(segment,xy) in enumerate(motion.items(),1):
        split,run,slot=segment
        for ms,cap_name in product((30,80),CAPS):
            lag=F(ms*16,1000)
            V=F(cap_name)/16
            pre=precompute(xy,lag,V)
            for fps in (7,8):
                states=count_events(xy,fps,ms,V,pre)
                for f,ap in product((35,85),('4','1.8')):
                    p,h=tally(states,f,F(ap))
                    r=records.pop((*segment,fps,ms,cap_name,f,ap))
                    for pol in METHODS:
                        assert all(p[pol][k]==int(r[j]) for k,j in [('shots','shots'),('visible','visible'),('hits',pol),('hits_in',pol+'_in')])
                    checks+=1
                    if f==85 and ap=='1.8' and split=='additional':
                        events=[(t,point) for t,point,_ in states]
                        top=oracle(events,pre[0][0],lag,V)
                        later=oracle(events,pre[0][0],lag+1,V)
                        assert top==int(r['maximum']) and max(p[pol]['hits'] for pol in METHODS)<=later<=top
                        omax+=1
                        for key,v in [('base',top),('wait',later),('shots',len(h))]:
                            offline[fps,ms,cap_name,key]+=v
                        for j,row in enumerate(h):
                            matrix[fps,ms,cap_name][int(row['secant']),int(row['ramp'])]+=1
                            if j==0:
                                for policy,hit in row.items():
                                    head[fps,ms,cap_name][policy]+=hit
                if split=='additional':
                    for off in range(16):
                        states=count_events(xy,fps,ms,V,pre,off)
                        p,h=tally(states,85,F(9,5))
                        for pol in METHODS:
                            phase[fps,ms,cap_name,off,pol]+=p[pol]
        if idx%12==0:print('Complete',idx,'elapsed',round(time.monotonic()-tstart,2),flush=True)
    assert not records and set(phase_expected)==set(phase)
    for k,expected in phase_expected.items():
        assert all(phase[k][metric]==int(expected[metric]) for metric in allowed_methods),k
        assert F(expected['shift_ms'])==F(k[3]*1000,256)
    print('Records checked:',checks,'maximum rows:',omax,'phase cells:',len(phase))
    for fps,ms,cap in product((7,8),(30,80),CAPS):
        print(fps,ms,cap,'oracle and delayed oracle / total',*[offline[fps,ms,cap,key] for key in ('base','wait','shots')],
              'XY secant/ramp bool',dict(sorted(matrix[fps,ms,cap].items())), 'first shot',dict(head[fps,ms,cap]))
    for f,l in product((7,8),(30,80)):
        diffs=[]
        for j in range(16):
            a,b,c,d=(phase[f,l,k,j,m]['hits'] for k,m in product(CAPS,['secant','ramp']))
            diffs.append((j,a,b,c,d,a-c,b-c))
        print(f,l,'slower secant/ramp wins:',sum(r[5]>0 for r in diffs),sum(r[6]>0 for r in diffs),
              'reversals:',[r for r in diffs if r[5]*r[6]<=0])
    report=dict(checked=checks,maximum_rows=omax,phase_cells=len(phase),
                clock_cases=[dict(fps=fps,delay_ms=ms,cap=cap,
                             **{k:offline[fps,ms,cap,k] for k in ("base","wait","shots")})
                             for fps,ms,cap in product((7,8),(30,80),CAPS)])
    (OUT/"rates.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8",newline="\n")
    print('Elapsed seconds' ,round(time.monotonic()-tstart,2))

if __name__=='__main__':main()
