"""Causal observer for synthetic and replaceable, timestamped focus/overlay inputs."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from itertools import tee
from random import Random

from . import robust_model as prior

sim = prior.sim
CFG = sim.Config(sigma=.0015)
EXPERTS = (20,60,360)


@dataclass(frozen=True)
class Cue:
    captured_ms: int
    ready_ms: int
    box_x: float
    same: float | None
    human: float | None
    request_x: float | None
    confidence: float


@dataclass(frozen=True)
class Gate:
    threshold: float
    memory_ms: int


@dataclass(frozen=True)
class Step:
    sample_ms: int
    ready_ms: int
    arrival_ms: int
    jump_ms: int | None
    choices: tuple


def experts(samples):
    """Three frozen estimators advance together. None may consume the next input."""
    inputs = tee(samples,4)
    banks = [prior.commands(tape,CFG,prior.Rule("H12",12,2.4,wait))
             for tape,wait in zip(inputs[1:],EXPERTS)]
    last = epoch = None
    for t,q in inputs[0]:
        if q is not None:
            if last and prior.jump(last,t,q,CFG.sigma):
                epoch = t
            last = (t,q)
        if last is not None:
            choices = tuple(next(it) for it in banks)
            if any(c.sample_ms != t for c in choices):
                raise RuntimeError("Misaligned estimator clocks")
            c = choices[1]
            yield Step(t,c.ready_ms,c.arrival_ms,epoch,tuple(n.target for n in choices))


def vote(c, mode):
    """Coordinates are fractions of frame width. The reference starts at x=0.5."""
    center = max(0., min(1., (.18-abs(c.box_x-.5))/.12))
    quality = max(0., 2*c.confidence-1)
    if mode == "box":
        return quality*(2*center-1)
    alignment = 0 if c.request_x is None else 1-2*min(1.,abs(c.request_x-c.box_x)/.20)
    if mode == "request":
        return quality*alignment
    same = center if c.same is None else .7*c.same+.3*center
    # For a different person and no observable operator command, abstain.
    human = 1 if c.human is None else c.human
    fast_minus_slow = same - (1-same)*(1-human)
    if mode == "fusion":
        fast_minus_slow += (1-same)*human*alignment
    elif mode != "video":
        raise ValueError("unknown input mode")
    return quality*fast_minus_slow


class Observer:
    """Only the current range decision and *already delivered* overlay samples."""
    def __init__(self, gate, mode):
        self.gate = gate
        self.mode = mode
        self.recent = deque()
        self.previous = -1

    def choose(self, step, delivered):
        now = step.ready_ms
        if now <= self.previous:
            raise ValueError("Out-of-order range timestamp")
        for c in delivered:
            if not self.previous < c.ready_ms <= now or c.captured_ms > c.ready_ms:
                raise ValueError("Late or future cue")
            if self.recent and c.ready_ms < self.recent[-1].ready_ms:
                raise ValueError("Out-of-order cue")
            self.recent.append(c)
        self.previous = now
        while self.recent and self.recent[0].ready_ms < now-self.gate.memory_ms:
            self.recent.popleft()
        if self.mode == "baseline" or step.jump_ms is None or step.sample_ms-step.jump_ms > 500:
            return 1,0.
        values = [vote(c,self.mode) for c in self.recent
                  if step.jump_ms <= c.captured_ms and now-c.captured_ms <= 360]
        v = sum(values)/len(values) if values else 0.
        return (0 if v >= self.gate.threshold else 2 if v <= -self.gate.threshold else 1),v


def decisions(steps, cues, gate, mode):
    """A delivery queue is outside the policy and releases packets in ready-time order."""
    i = 0
    agent = Observer(gate,mode)
    for step in steps:
        start = i
        while i < len(cues) and cues[i].ready_ms <= step.ready_ms:
            i += 1
        index,weight = agent.choose(step,cues[start:i])
        yield step,index,weight


def trace(plan):
    plant = sim.Plant(1/3.8)
    target = plant.q
    states = []
    for t in range(sim.DURATION_MS):
        states.append(plant.q)
        target = plan.get(t,target)
        plant.step(t,target,CFG)
    return states


@dataclass(frozen=True)
class World:
    key: str
    seed: int
    event: int
    duration: int
    slow: int
    offset: float
    x_b: float
    truth: tuple
    other: tuple
    samples: tuple
    blocks: tuple
    cue_phase: int

    @property
    def family(self):
        return self.key.split("_")[0] if "_" in self.key else "control"

    @property
    def action_ms(self):
        if self.family in ("return","object"):
            return self.event+self.duration
        return self.event+self.slow if self.family=="slow" else self.event

    def on_b(self,t):
        return t >= self.event and (self.family in ("fast","slow") or
                                    self.family in ("object","return") and t < self.event+self.duration)

    def requested_b(self,t):
        return self.family in ("fast","slow") and t >= self.action_ms


def world(plan,split,key,seed):
    grid = plan[split]
    rng = Random(seed)
    j = grid["seeds"].index(seed)
    event = rng.randint(*grid["event_ms"])
    duration = grid["duration_ms"][j%len(grid["duration_ms"])]
    slow = grid["slow_ms"][(j+j//4)%len(grid["slow_ms"])]
    offset = grid["offset_q"][(j+j//len(grid["duration_ms"]))%len(grid["offset_q"])]
    if key.endswith("far"):
        offset = -offset
    x_b = .5+rng.choice((-1,1))*rng.uniform(.18,.31)
    v_a, v_b = rng.uniform(.65,1.22),rng.uniform(-.45,.55)
    accel = rng.uniform(-.42,.42) if split != "train" else 0.
    af, cue = rng.randrange(20),rng.randrange(40)
    blocks = tuple(split=="stress" and rng.random()<.32 for _ in range(10))
    shell = World(key,seed,event,duration,slow,offset,x_b,(),(),(),blocks,cue)
    a = []
    for t in range(sim.DURATION_MS):
        u = min(t,2*event-t) if key=="reverse" and t > event else t
        a.append(1/(3.8-v_a*max(0,u-200)/1000-.5*accel*(max(0,u-680)/1000)**2))
    d_b = 1/(a[event]+offset)
    truth, other, samples = [],[],[]
    rng = Random(seed+100000)
    for t,x in enumerate(a):
        y = 1/(d_b-v_b*(t-event)/1000)
        is_new = shell.requested_b(t)
        truth.append(y if is_new else x)
        other.append(x if is_new else y)
        if t%20 == af:
            reading = (y if shell.on_b(t) else x)+rng.gauss(0,CFG.sigma)
            lost = rng.random() < (.42 if blocks[t//200] else plan["fixed"]["range_loss"])
            samples.append((t,None if lost else reading))
    return World(key,seed,event,duration,slow,offset,x_b,tuple(truth),tuple(other),
                 tuple(samples),blocks,cue)


def packets(plan,w,p,lag,neutral=False):
    """Build video, unrelated-placebo and unrelated-request tapes with matched costs."""
    rng = Random(w.seed+200000)
    fake = Random(w.seed+300000)
    # Independent 160 ms pseudo-tracks. They never obtain the true world or its timing.
    unrelated = [tuple(fake.random()<.5 for _ in range(4)) for _ in range(13)]
    actual, placebo, fake_request = [],[],[]
    for t in range(w.cue_phase,sim.DURATION_MS,plan["fixed"]["cue_period_ms"]):
        lost = rng.random()<plan["fixed"]["cue_loss"]
        flips = [rng.random()>=p for _ in range(4)]
        dx,dq = rng.gauss(0,.023),rng.gauss(0,.025)
        if lost:
            continue
        sees_b = w.on_b(t)
        flags = [sees_b,not sees_b,not (sees_b and w.family=="object"),w.requested_b(t)]
        observed = [x!=y for x,y in zip(flags,flips)]
        conf = p
        if w.blocks[t//200]:
            # Common-mode track capture, insensitive to the observed range.
            observed = (True,False,True,not w.requested_b(t))
            conf = .50 if neutral else .98
        def packet(bits):
            box,same,human,requested = bits
            x = (w.x_b if box else .5)+dx
            req = (w.x_b if requested else .5)+dq
            return Cue(t,t+lag,max(0.,min(1.,x)),.95 if same else .05,
                       .95 if human else .05,max(0.,min(1.,req)),conf)
        fake_bits = unrelated[t//160]
        actual.append(packet(observed))
        placebo.append(packet(fake_bits))
        fake_request.append(packet((*observed[:3],fake_bits[3])))
    return tuple(actual),tuple(placebo),tuple(fake_request)


def documented_tape(cues,mode):
    if mode in ("fake_request","placebo"):
        return cues[2 if mode=="fake_request" else 1],"fusion"
    return cues[0],mode
