"""因果测距、可逐步替换的缺测续推方式及配对合成运动。"""
from __future__ import annotations

from dataclasses import dataclass
from math import expm1, sqrt
from pathlib import Path
from random import Random
import json

from . import robust_model as prior

sim = prior.sim
RULE = prior.Rule("H12_Z2.4_C60", 12, 2.4, 60)
PLAN = Path(__file__).resolve().parents[1] / "examples/dropout/protocol.json"
DESIGN = json.loads(PLAN.read_text("utf8"))


@dataclass(frozen=True)
class Policy:
    name: str
    tau: float = 0.
    scale: float = 0.


@dataclass(frozen=True)
class State:
    t: int
    last: int
    reading: float
    estimate: float
    slope: float
    uncertainty: float


def observer(samples, cfg, *, guard=True):
    """给定顺序送达的测距，只在收到当前样本或缺测后产生状态。"""
    active = []
    previous = -1
    for t,value in samples:
        if t <= previous:
            raise ValueError("测距时钟未递增")
        previous = t
        if value is not None and (not active or not guard or not prior.jump(active[-1],t,value,cfg.sigma)):
            active.append((t,value))
            active = [(u,z) for u,z in active[-RULE.history:] if t-u <= 440]
            q,v = prior.fit(active,cfg.sigma,RULE)
            if len(active) > 1:
                middle = sum(u for u,_ in active)/len(active)
                sigma = 1000*cfg.sigma/sqrt(sum((u-middle)**2 for u,_ in active))
            else:
                sigma = float("inf")
        if active:
            yield State(t,*active[-1],q,v,sigma)


def extra(age, sigma, policy):
    """从最后有效指令起额外提前的毫秒数。"""
    if age == 0 or policy.name in ("last","hold"):
        return 0.
    if policy.name == "linear":
        return age
    if policy.name in ("cap","plain"):
        return min(age,120)
    if policy.tau <= 0:
        raise ValueError("缩短时间参数无效")
    tau = policy.tau / (1+(sigma/policy.scale)**2) if policy.scale else policy.tau
    return -tau*expm1(-age/tau) if tau else 0.


def commands(states,cfg,policy):
    for state in states:
        t=state.t
        age=t-state.last
        h=cfg.lead_ms+extra(age,state.uncertainty,policy)
        q = state.reading if policy.name=="last" and age else state.estimate+state.slope*h/1000
        ready=t+cfg.measure_ms
        yield sim.Command(t,state.last,ready,ready+cfg.command_ms,max(q,0.))


def instructions(samples,cfg,policy):
    if policy.name=="legacy":
        yield from prior.commands(samples,cfg,RULE)
    else:
        yield from commands(observer(samples,cfg,guard=policy.name!="plain"),cfg,policy)


def trace(plan,cfg):
    """位置先读后动，命令到达本毫秒时不发生瞬移。"""
    table={c.arrival_ms:c.target for c in plan}
    plant=sim.Plant(1/3.8)
    target=plant.q
    result=[]
    for t in range(sim.DURATION_MS):
        result.append(plant.q)
        target=table.get(t,target)
        plant.step(t,target,cfg)
    return result


def trajectories(w,policies):
    states=tuple(observer(w.samples,w.cfg))
    tracks={}
    cache={}
    for p in policies:
        plans=(instructions(w.samples,w.cfg,p) if p.name in ("plain","legacy")
               else commands(states,w.cfg,p))
        tape=tuple(plans)
        if tape not in cache:
            cache[tape]=trace(tape,w.cfg)
        tracks[p.name]=cache[tape]
    return tracks


@dataclass(frozen=True)
class Case:
    seed: int
    profile: int
    speed: float
    cfg: sim.Config
    event: int
    duration: int
    fault: str
    motion: str
    offset: float
    samples: tuple
    truth: tuple
    phases: tuple

    def windows(self):
        clear=[]
        onset=[]
        inside=[]
        end=self.event+self.duration
        for times in self.phases:
            early=[t for t in times if t>=self.event][:3]
            late=[t for t in times if t>=end][:2]
            clear.extend(late)
            onset.extend(early)
            inside.extend(t for t in times if self.event<=t<end)
        if len(clear)!=8 or len(onset)!=12:
            raise ValueError("曝光窗口截断")
        return dict(clear=clear,first=clear[::2],onset=onset,inside=inside)


def generate(split,seed,profile,fault,duration,motion):
    grid=DESIGN[split]
    if (fault=="clean" and duration!=0 or fault!="clean" and
            (fault not in DESIGN["fault"] or duration not in grid["duration_ms"])):
        raise ValueError("未预设的异常")
    measure,drive,sigma,loss,lag=grid["profiles"][profile]
    cfg=sim.Config(measure_ms=measure,command_ms=drive,sigma=sigma)
    rng=Random(seed)
    speed=rng.uniform(*grid["speed_m_s"])
    event=rng.randint(*grid["event_ms"])
    offset=rng.uniform(*grid["background_q"])
    af=rng.randrange(20)
    phase=rng.randrange(143)
    factor={"continue":1,"stop":0,"reverse":-1}[motion]
    truth=[]
    for t in range(sim.DURATION_MS):
        walk=max(0,min(t,event)-200)+factor*max(0,t-event)
        truth.append(1/(3.8-speed*walk/1000))
    bg=truth[event]-offset
    samples=[]
    sensor=Random(seed+1000000)
    for t in range(af,sim.DURATION_MS,cfg.sample_ms):
        gap=event<=t<event+duration
        q=bg if gap and fault=="background" else truth[t]
        y=q+sensor.gauss(0,sigma)
        lost=sensor.random()<loss or gap and fault=="missing"
        samples.append((t,None if lost else y))
    clock=Random(seed+2000000)
    phases=[]
    for delta in (0,36,72,108):
        times=[t+lag+clock.randint(-3,3) for t in sim.exposure_times((phase+delta)%143)]
        phases.append(tuple(t for t in times if t<sim.DURATION_MS))
    return Case(seed,profile,speed,cfg,event,duration,fault,motion,offset,tuple(samples),tuple(truth),tuple(phases))


def cases(split):
    g=DESIGN[split]
    for seed in range(g["start_seed"],g["start_seed"]+g["seeds"]):
        for profile in range(len(g["profiles"])):
            for f,d in [("clean",0),*((k,x) for k in DESIGN["fault"] for x in g["duration_ms"])]:
                yield tuple(generate(split,seed,profile,f,d,m) for m in DESIGN["motion"])


def earliest(trio):
    """三种真值下，观测首次不同所能产生的最早命令抵达时刻。"""
    cfg=trio[0].cfg
    for group in zip(*(w.samples for w in trio),strict=True):
        if len({s for s,_ in group})!=1:
            raise ValueError("时钟不一致")
        if len({v for _,v in group})>1:
            return group[0][0]+cfg.measure_ms+cfg.command_ms
    return sim.DURATION_MS


def lower_bound(trio,arrival,t):
    """三种运动在该次曝光至少失误几次。忽略加速度和制动。"""
    cfg=trio[0].cfg
    width=2*(cfg.tolerance+sim.EPS)+2*cfg.vmax*max(0,t-arrival)/1000
    a,b,c=sorted(w.truth[t] for w in trio)
    return 0 if c-a<=width else 1 if min(b-a,c-b)<=width else 2
