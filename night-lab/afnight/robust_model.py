"""Causal change-point regression and jump confirmation for synthetic q=1/d."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import exp
from random import Random

from . import adaptive as old

sim = old.sim


@dataclass(frozen=True)
class Rule:
    name: str
    history: int = 0
    knot_z: float = 0
    confirm_ms: int = 0


@lru_cache(maxsize=4096)
def design(lags):
    """Residualize candidate hinges against intercept and slope. Time in seconds."""
    x = [t / 1000 for t in lags]  # latest timestamp is zero
    mean = sum(x) / len(x)
    centered = [t - mean for t in x]
    ss = sum(u*u for u in centered)
    weights = tuple(u / ss for u in centered)
    hinges = []
    # Require at least four observations through the knot and one after it.
    for knot in x[max(3, len(x)-6):-1]:
        h = [max(0, t - knot) for t in x]
        avg = sum(h) / len(h)
        tilt = sum(a*b for a,b in zip(h, weights))
        residual = tuple(a - avg - tilt*b for a,b in zip(h, centered))
        hinges.append((residual, sum(z*z for z in residual), -knot-avg+tilt*mean, 1-tilt))
    return mean, ss, weights, hinges


def fit(history, sigma, rule):
    """Return fitted current position and slope (q/s). No future measurements."""
    if len(history) == 1:
        return history[0][1], 0.0
    last = history[-1][0]
    mu, ss, weights, hinges = design(tuple(t-last for t, _ in history))
    y = [q for _, q in history]
    mean = sum(y)/len(y)
    slope = sum(a*b for a,b in zip(y, weights))
    if len(y) < 4:  # weak slope prior during initialization
        slope *= ss / (ss + (sigma/.20)**2)
    q = mean - slope*mu
    if rule.knot_z and hinges:
        best, dq, dv = -1.0, 0.0, 0.0
        for h, norm2, intercept, step in hinges:
            inner = sum(a*b for a,b in zip(y, h))
            denom = norm2 + (sigma / .22)**2
            z2 = inner*inner / (denom * max(1e-18, sigma*sigma))
            if z2 > best:
                best = z2
                dq, dv = intercept*inner/denom, step*inner/denom
        # A soft confidence weight, not a calibrated posterior probability.
        weight = 1 / (1 + exp(min(50.0, (rule.knot_z**2-best)/2)))
        q += weight*dq
        slope += weight*dv
    return q, max(-.40, min(.40, slope))


def jump(last, t, value, sigma):
    return abs(value-last[1]) > .34*(t-last[0])/1000 + max(.006, 5*sigma)


def commands(samples, cfg, rule):
    """Only (timestamp, reading) items arrive here. Each input drives at most one command."""
    if not rule.history:
        baseline = old.Policy("short_2.0", "short", 2.0) if rule.name == "short_2.0" else old.Policy(rule.name)
        yield from old.commands(samples, cfg, baseline)
        return
    active, pending, prior = [], [], None
    q, v = 0.0, 0.0
    for t, value in samples:
        if value is not None:
            valid = not active or not rule.confirm_ms or not jump(active[-1], t, value, cfg.sigma)
            if pending and valid:
                # If the original trajectory is now far away in time, compare both continuations.
                pred = q + v*(t-active[-1][0])/1000
                valid = abs(value-pred) <= abs(value-pending[-1][1])
            if not valid and prior:
                old_points, old_q, old_v = prior
                gap = (t-old_points[-1][0])/1000
                if gap <= .38 and abs(value-old_q-old_v*gap) <= .010+4*cfg.sigma+.08*gap:
                    active, prior, valid = old_points, None, True
            if valid:
                pending = []
                active.append((t, value))
            else:
                if pending and jump(pending[-1], t, value, cfg.sigma):
                    pending = []
                pending.append((t, value))
                if t-pending[0][0] >= rule.confirm_ms:
                    prior = active, q, v
                    active, pending = pending, []
            if not pending:
                active = [(s,x) for s,x in active[-rule.history:] if t-s <= 440]
                q,v = fit(active, cfg.sigma, rule)
        if active:
            last = active[-1][0]
            horizon = cfg.lead_ms + min(cfg.coast_ms, t-last)
            ready = t+cfg.measure_ms
            yield sim.Command(t, last, ready, ready+cfg.command_ms, max(0, q+v*horizon/1000))


def trace(samples, cfg, rule):
    plan = {c.arrival_ms: c.target for c in commands(samples, cfg, rule)}
    plant = sim.Plant(1/3.8)
    target = plant.q
    states = []
    for t in range(sim.DURATION_MS):
        states.append(plant.q)
        target = plan.get(t, target)
        plant.step(t, target, cfg)
    return states


@dataclass(frozen=True)
class Trial:
    scene: str
    profile: int
    speed: float
    seed: int
    cfg: sim.Config
    event: int
    duration: int
    offset: float
    af_phase: int
    shutter_lag: int
    samples: tuple
    shutters: tuple
    truth: tuple

    def primary(self, times):
        if self.scene == "static":
            return times
        if self.scene in ("approach", "accelerate"):
            return [t for t in times if t >= 400]
        n = 5 if self.scene.startswith("switch") else 3
        return [t for t in times if t >= self.event][:n]


def accelerating(speed, limit, seed):
    rng = Random(seed + 100000)
    q, distance, v = [], 3.8, speed
    for t in range(sim.DURATION_MS):
        q.append(1/distance)
        if t < 200:
            continue
        if t % 200 == 0:
            acceleration = rng.uniform(-limit, limit)
        v1 = min(1.65, max(.15, v+acceleration/1000))
        distance -= (v+v1)/2000
        v = v1
    return q


def trial(grid, scene, profile, speed, seed):
    measurement, drive, sigma, missing, lag, ppm, jitter = grid["profiles"][profile]
    cfg = sim.Config(measure_ms=measurement, command_ms=drive, sigma=sigma)
    rng = Random(seed)
    af_phase = rng.randrange(20)
    phase = rng.randrange(143)
    event = rng.randint(*grid["event_ms"])
    speed_b = rng.uniform(-.45, .55)
    index = grid["seeds"].index(seed)
    duration = grid["duration_ms"][index % len(grid["duration_ms"])]
    offsets = grid["offset_q"]
    shift = index//3 if len(offsets) == len(grid["duration_ms"]) else 0
    offset = offsets[(index+shift) % len(offsets)]
    if scene.endswith("far"):
        offset = -offset
    if scene == "static":
        speed = 0.0
    if scene == "accelerate":
        a = accelerating(speed, grid["accel_limit"], seed)
    else:
        a = []
        for t in range(sim.DURATION_MS):
            walk = max(0, t-200)
            if t > event and scene == "stop":
                walk = event - 200
            elif t > event and scene in ("reverse","drop_reverse"):
                walk = event - 200 - (t - event)
            a.append(1/(3.8-speed*walk/1000))
    truth = list(a)
    if scene.endswith(("near","far")):
        start = 1/(a[event]+offset)
        for t in range(event, sim.DURATION_MS):
            b = 1/(start-speed_b*(t-event)/1000)
            if scene.startswith("switch"):
                truth[t] = a[t] = b
            elif t < event+(cfg.sample_ms if scene.startswith("single") else duration):
                a[t] = b
    readings = []
    draws = Random(seed+200000)
    for t in range(af_phase, sim.DURATION_MS, cfg.sample_ms):
        y = a[t] + draws.gauss(0, sigma)
        lost = draws.random() < missing
        if scene == "drop_reverse" and event <= t < event+grid["blind_ms"]:
            lost = True
        readings.append((t, None if lost else y))
    clocks = Random(seed+300000)
    shutters = []
    for d in grid["phase_offsets_ms"]:
        shutters.append(tuple(round((phase+d)%143 + k*1000/sim.FPS*(1+ppm/1e6))
                              + lag + clocks.randint(-jitter,jitter) for k in range(14)))
    return Trial(scene, profile, speed, seed, cfg, event, duration, offset, af_phase,
                 lag, tuple(readings), tuple(shutters), tuple(truth))


def trials(plan, split):
    grid = plan[split]
    for profile in range(len(grid["profiles"])):
        for seed in grid["seeds"]:
            for scene in plan["scenes"]:
                for speed in ([0.0] if scene == "static" else grid["speeds"]):
                    yield trial(grid, scene, profile, speed, seed)
