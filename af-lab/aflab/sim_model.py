"""Synthetic focus experiment. Time in ms, distance in m, q in inverse metres."""
from dataclasses import dataclass
from math import copysign, isfinite
from random import Random


SCENES = ("static", "approach", "stop", "reverse", "occluded", "distractor", "switch")
POLICIES = ("hold", "fit5", "cv2", "cv5", "guard5", "future")
DURATION_MS = 2000
EXPOSURE_PHASES_MS = (17, 53, 89, 125)
FPS = 7
EPS = 1e-12


@dataclass(frozen=True)
class Config:
    sample_ms: int = 20
    measure_ms: int = 20
    command_ms: int = 10
    tau_ms: int = 20
    reverse_ms: int = 6
    coast_ms: int = 120
    vmax: float = 0.28   # m^-1 s^-1
    amax: float = 6.0    # m^-1 s^-2
    guard_rate: float = 0.35  # m^-1 s^-1; subject motion prior, independent of motor
    sigma: float = 0.001  # m^-1
    tolerance: float = 0.004  # m^-1

    def __post_init__(self):
        for name in ("sample_ms", "measure_ms", "command_ms", "tau_ms", "reverse_ms", "coast_ms"):
            value = getattr(self, name)
            if type(value) is not int or value < int(name in ("sample_ms", "tau_ms")):
                raise ValueError(f"invalid {name}: {value}")
        for name in ("vmax", "amax", "guard_rate", "sigma", "tolerance"):
            value = getattr(self, name)
            if not isfinite(value) or value < 0 or (value == 0 and name in ("vmax", "amax")):
                raise ValueError(f"invalid {name}: {value}")

    @property
    def lead_ms(self):
        return self.measure_ms + self.command_ms + self.tau_ms + self.sample_ms / 2


def true_q(scene, t):
    """The subject rests, walks toward the camera at 1 m/s, then may turn."""
    if scene not in SCENES:
        raise ValueError(scene)
    progress = max(0, min(t, DURATION_MS) - 200) / 1000
    if scene == "switch":
        return 1 / (3.8 if t < 1000 else 2.5)
    if scene == "static":
        progress = 0
    elif scene == "stop":
        progress = min(0.8, progress)
    elif scene == "reverse":
        progress = min(progress, 1.6 - progress)
    return 1 / (3.8 - progress)


def hidden(scene, t):
    return scene in ("occluded", "distractor") and 900 <= t < 1180


def observations(scene, cfg, seed):
    """Noise drawn at every sample, including dropouts. Reuse across policies."""
    rng = Random(seed)
    for s in range(0, DURATION_MS, cfg.sample_ms):
        noise = rng.gauss(0, cfg.sigma)
        if hidden(scene, s):
            value = None if scene == "occluded" else 1 / 8 + noise
        else:
            value = true_q(scene, s) + noise
        yield s, value


def predict(history, sample_ms, policy, cfg):
    """Use only the contiguous valid readings already delivered. No scene access."""
    if policy not in POLICIES[:-1]:
        raise ValueError(policy)
    if not history or history[-1][0] > sample_ms:
        raise ValueError("need delivered, non-future observations")
    if policy == "hold" or len(history) == 1:
        return history[-1][1]
    recent = history[-(2 if policy == "cv2" else 5):]
    t_mean = sum(t for t, _ in recent) / len(recent)
    q_mean = sum(q for _, q in recent) / len(recent)
    slope = (sum((t - t_mean) * (q - q_mean) for t, q in recent) /
             sum((t - t_mean) ** 2 for t, _ in recent))
    last_ms = recent[-1][0]
    # fit5 is the same denoising as cv5, with future lead disabled.
    lead = 0 if policy == "fit5" else cfg.lead_ms + min(sample_ms - last_ms, cfg.coast_ms)
    return q_mean + slope * (last_ms + lead - t_mean)


@dataclass(frozen=True)
class Command:
    sample_ms: int
    observed_ms: int | None  # last valid measurement timestamp
    ready_ms: int
    arrival_ms: int
    target: float


def commands(samples, cfg, policy, *, future_q=None):
    """Fixed processing and command latencies preserve arrival order."""
    if policy not in POLICIES or (policy == "future") != (future_q is not None):
        raise ValueError("only the explicitly noncausal reference accepts future_q")
    history = []
    for s, value in samples:
        if policy == "guard5" and history and value is not None:
            # A large jump might be the background. Use neither a hidden flag
            # nor ground truth. The window expands to allow real target changes.
            previous_ms, previous_q = history[-1]
            limit = cfg.guard_rate * (s - previous_ms) / 1000 + 6 * cfg.sigma
            if abs(value - previous_q) > limit:
                value = None
        if value is not None:
            if history and s - history[-1][0] > cfg.sample_ms:
                history.clear()  # never differentiate across a missing segment
            history.append((s, value))
            history = history[-5:]
        if policy == "future":
            target = future_q(s + cfg.lead_ms)
        elif history:
            target = predict(history, s, policy, cfg)
        else:
            continue
        ready = s + cfg.measure_ms
        yield Command(s, history[-1][0] if history else None, ready,
                      ready + cfg.command_ms, max(0.0, target))


@dataclass
class Plant:
    q: float
    v: float = 0.0
    direction: int = 0
    blocked_until: int = 0

    def step(self, t, target, cfg):
        """Advance [t,t+1) by one ms. A read of position never advances time."""
        desired = (target - self.q) * 1000 / cfg.tau_ms
        desired = min(cfg.vmax, max(-cfg.vmax, desired))
        sign = (desired > 0) - (desired < 0)
        if sign and self.direction and sign != self.direction:
            if self.v != 0:
                desired = 0.0  # brake, then change direction from rest
            elif t >= self.blocked_until:
                self.direction = sign
                self.blocked_until = t + cfg.reverse_ms
        elif sign:
            self.direction = sign
        if t < self.blocked_until:
            desired = 0.0
        dv = cfg.amax / 1000
        self.v = desired if abs(desired - self.v) <= dv else self.v + copysign(dv, desired - self.v)
        self.q += self.v / 1000


def exposure_times(phase):
    return [phase + round(i * 1000 / FPS) for i in range(2 * FPS)]


def second_error_floor(q0, q1, elapsed_ms, vmax):
    """Minimum possible |error| after an *exact* initial hit, speed limit only."""
    if elapsed_ms < 0 or vmax < 0:
        raise ValueError("elapsed_ms and vmax must be non-negative")
    return max(0.0, abs(q1 - q0) - elapsed_ms * vmax / 1000)


def _union(intervals):
    merged = []
    for left, right in sorted(intervals):
        if merged and left <= merged[-1][1] + EPS:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return merged


def speed_only_ceiling(initial_q, visible_targets, vmax, tolerance):
    """Exact best visible hit count with arbitrary foreknowledge and speed limit.

    levels[k] is the union of all reachable intervals after exactly k selected
    hits. Skipping a shot imposes no endpoint constraint, including on a hit.
    """
    if vmax < 0 or tolerance < 0:
        raise ValueError("negative speed or tolerance")
    levels = [[(initial_q, initial_q)]]
    previous = 0
    for t, q in visible_targets:
        if t < previous:
            raise ValueError("times must be ordered")
        reach = vmax * (t - previous) / 1000
        previous = t
        updated = [[] for _ in range(len(levels) + 1)]
        for k, intervals in enumerate(levels):
            for a, b in intervals:
                a, b = a - reach, b + reach
                updated[k].append((a, b))
                left, right = max(a, q - tolerance), min(b, q + tolerance)
                if left <= right + EPS:
                    updated[k + 1].append((left, max(left, right)))
        levels = [_union(bounds) for bounds in updated]
    return max(k for k, bounds in enumerate(levels) if bounds)


def simulate(scene, cfg, policy, seed, *, phases=EXPOSURE_PHASES_MS):
    """Yield all exposures. Different shutter phases observe the same run."""
    future = (lambda t: true_q(scene, t)) if policy == "future" else None
    plan = {c.arrival_ms: c for c in commands(
        observations(scene, cfg, seed), cfg, policy, future_q=future)}
    q0 = true_q(scene, 0)
    plant = Plant(q0)
    cmd = None
    events = {}
    for phase in phases:
        times = exposure_times(phase)
        if min(times) < 0 or max(times) >= DURATION_MS:
            raise ValueError("exposure outside simulation window")
        visible = [(t, true_q(scene, t)) for t in times if not hidden(scene, t)]
        ceiling = speed_only_ceiling(q0, visible, cfg.vmax, cfg.tolerance)
        for frame, t in enumerate(times, 1):
            events.setdefault(t, []).append((phase, frame, ceiling))
    for t in range(DURATION_MS):
        cmd = plan.get(t, cmd)
        target = q0 if cmd is None else cmd.target
        # Current command has arrived but cannot move the lens at zero elapsed time.
        for phase, frame, ceiling in events.get(t, ()):
            truth = true_q(scene, t)
            error = plant.q - truth
            if hidden(scene, t):
                status = "hidden"
            elif abs(error) <= cfg.tolerance + EPS:
                status = "hit"
            else:
                status = "near" if error > 0 else "far"
            yield dict(scene=scene, policy=policy, seed=seed, phase_ms=phase, frame=frame,
                       t_ms=t, sample_ms=cmd.sample_ms if cmd else None,
                       observed_ms=cmd.observed_ms if cmd else None,
                       ready_ms=cmd.ready_ms if cmd else None,
                       arrival_ms=cmd.arrival_ms if cmd else None,
                       target_q=target, lens_q=plant.q, true_q=truth,
                       error_q=error, status=status, speed_only_max_hits=ceiling)
        plant.step(t, target, cfg)
