"""针对固定 IMX708 输入的离线算术复核。仅覆盖首次进入对比度搜索及以前。"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "examples/libcamera"
REV = "9fe1678b8ad5fbae875942b55b58ade23014194c"
FIXED = {
    "cases.csv": "e5c411ced0bce39a9141a3af83dfc934a411e4149615ce2eacd5454ee5efdad3",
    "sources.csv": "6deb7ef19688a34cf79fa26a45fecd0a5a7d677b101298ee5d57feb0fc632e7b",
    "upstream.csv": "4d9a05720e3df4b5917a222e6732cbd9aa49efa0874da503a8eaed1ba6818950",
}


@dataclass(frozen=True)
class Settings:
    gain: float
    limit: float
    loss: int
    stable: int
    budget: int
    settle: int
    coarse: float


SPEED = {
    "normal": Settings(-.016, 1.5, 6, 10, 20, 5, 1.0),
    "fast": Settings(-.020, 2.0, 4, 8, 16, 4, 1.25),
}
SKIP = 5


def read(name):
    path = DATA / name
    if name in FIXED and sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != FIXED[name]:
        raise ValueError(f"固定表格内容有变化 {name}")
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def check_source(root):
    """可选。只读指定 Git 工作树中的九个文件，要求原始 LF 字节。"""
    for file in read("sources.csv"):
        raw = (root / file["path"]).read_bytes()
        if file["commit"] != REV or sha256(raw).hexdigest() != file["sha256"]:
            raise ValueError(file["path"])
    cfg = json.loads((root / "src/ipa/rpi/vc4/data/imx708.json").read_text("utf8"))
    tuning, = [d["rpi.af"] for d in cfg["algorithms"] if "rpi.af" in d]
    base = [tuning[key] for key in ("skip_frames", "conf_thresh", "conf_clip", "conf_epsilon", "check_for_ir")]
    if base != [SKIP, 16, 512, 8, False] or tuning["ranges"]["normal"] != dict(min=0, max=12, default=1):
        raise ValueError("输入条件与复算约定不符")
    for name, spec in SPEED.items():
        row = tuning["speeds"][name]
        fields = ("pdaf_gain", "max_slew", "dropout_frames", "retrigger_delay",
                  "pdaf_frames", "step_frames", "step_coarse")
        if (Settings(*(row[k] for k in fields)) != spec
                or (row["pdaf_squelch"], row["retrigger_ratio"]) != (.125, .8)):
            raise ValueError(name)


@dataclass(frozen=True)
class Input:
    phase: int
    confidence: int
    cells: int
    contrast: int
    red: int

    def aggregate(self):
        """中央 32 格中只有 cells 格非空，且它们的相位、置信度相同。"""
        if not (0 <= self.cells <= 32 and -1 <= self.confidence <= 2047 and -1024 <= self.phase <= 1023):
            raise ValueError("超出构造输入范围")
        if self.confidence < 0 and self.cells:
            raise ValueError("无网格时不能提供单元")
        strength = min(self.confidence, 512) - 8 if self.confidence >= 16 else 0
        signal = self.cells * strength / 32
        return (float(self.phase), signal) if signal >= 1 else (0., 0.)

    @property
    def scene(self):
        return (self.contrast, self.red, 100, 100)


def cases():
    groups = {}
    for row in read("cases.csv"):
        setup = row["mode"], row["speed"]
        name = row["case"]
        meta, items = groups.setdefault(name, (setup, []))
        n = int(row["count"])
        if meta != setup or setup[0] not in {"auto", "continuous"} or n <= 0:
            raise ValueError(name)
        packet = Input(*(int(row[k]) for k in ("cell_phase", "cell_conf", "cells", "contrast", "red")))
        items.extend([packet] * n)
    return groups


def changed(a, b):
    return any(1 + min(x, y) < .8 * max(x, y) for x, y in zip(a, b, strict=True))


def proposal(s, phase, quality, budget):
    """返回未限幅的修正和剩余次数。None 表示连续模式。"""
    v = s.gain * phase
    if budget is None:
        v *= quality / (quality + 8)
        return v * min(1., (v / .125) ** 2), None
    # 该版本在尾段作无符号整数除法，余量小于分母时因子为零。
    if budget < s.settle:
        return 0., budget - 1
    return v, (s.settle if abs(v) < .125 else budget) - 1


def record(name, mode, speed, items):
    """独立按最后一次有效输入和最近变化的序号计算。仅支持随附测试域。"""
    spec = SPEED[speed]
    auto = mode == "auto"
    budget = spec.budget if auto else None
    state, verdict = "Pdaf", "Scanning"
    q, phase_last = 1., 0.
    reference = (0, 0, 0, 0)
    good_at, change_at = SKIP, None
    run = dropped = stability = 0
    for i, item in enumerate(items, 1):
        if state != "Pdaf":
            raise ValueError("示例须在首次离开相位反馈环时截止")
        old = q
        phase, quality = item.aggregate()
        if i > SKIP:
            run = run + 1 if phase * phase_last > 0 else 0
            phase_last = phase
            valid = quality >= 8
            if valid:
                good_at, change_at, reference = i, None, item.scene
            dropped = i - good_at
            long_gap = dropped >= spec.loss
            if long_gap and not auto and changed(reference, item.scene):
                change_at, reference = i, item.scene
            stability = 0 if change_at is None else i - change_at + 1
            if long_gap and (auto or stability >= spec.stable):
                if not auto and q > 2 * spec.coarse:
                    raise ValueError("此复算仅覆盖从远端开始的对比度搜索")
                q = max(0., old - spec.limit)
                state, verdict, budget = "Coarse2", "Scanning", spec.settle
            elif valid and (auto or run >= 3):
                v, budget = proposal(spec, phase, quality, budget)
                correction = max(-spec.limit, min(spec.limit, v))
                q = min(12., max(0., old + correction))
                verdict = "Focused"
                if abs(v) > spec.limit:
                    verdict = "Failed" if (old == 12. and v > 0 or old == 0. and v < 0) else "Scanning"
                if auto and budget < 0:
                    budget, state = 0, "Idle"
        reported = "Scanning" if auto and state != "Idle" else verdict
        yield dict(case=name, call=str(i), phase=f"{phase:.9f}", confidence=f"{quality:.9f}",
                   same=str(run), low=str(dropped), change=str(stability), steps=str(budget or 0),
                   scan=state, internal=verdict, reported=reported,
                   before_D=f"{old:.9f}" if i > 1 else "", command_D=f"{q:.9f}")


def replay():
    return [r for name, (meta, items) in cases().items() for r in record(name, *meta, items)]


def exposures(rows):
    """另外设定曝光时刻和主体位置。评分不会反向影响输入或控制。"""
    for name, world, lag in (("stale", "still", 1), ("stale", "still", 3),
                             ("stale", "approach", 1), ("stale", "approach", 3),
                             ("zero", "still", 1), ("auto_tail", "step", 1)):
        requests = {}
        for row in rows:
            if row["case"] != name:
                continue
            t = int(row["call"])
            requests[t] = float(row["command_D"])
            if t < (9 if name == "stale" else 6):
                continue
            actual = requests[t - lag]
            truth = 1.0 if name == "zero" or (name == "auto_tail" and t == 6) else 1.5
            if world == "approach":
                truth += .025 * (t - 9)
            yield dict(case=name, world=world, lag=str(lag), call=str(t), reported=row["reported"],
                       command_D=row["command_D"], simulated_D=f"{actual:.6f}", target_D=f"{truth:.6f}",
                       abs_error_D=f"{abs(truth - actual):.6f}")


def save(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, help="可选，核对本地已检出的固定源码")
    p.add_argument("--out", type=Path, help="可选，将两份复算表写入新目录")
    args = p.parse_args()
    if args.source:
        check_source(args.source)
    rows = replay()
    for expected, got in zip(read("upstream.csv"), rows, strict=True):
        if expected != got:
            raise ValueError((expected, got))
    derived = list(exposures(rows))
    if derived != read("exposure.csv"):
        raise ValueError("曝光假设表与复算结果不同")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        save(args.out / "replay.csv", rows)
        save(args.out / "exposure.csv", derived)
    print(f"{len(cases())} 组、{len(rows)} 次调用与上游隔离输出相符。另核对 {len(derived)} 条假设曝光。")


if __name__ == "__main__":
    main()
