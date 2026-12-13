"""Publish aggregated model results. No individual pedestrian tracks are needed."""

from fractions import Fraction

from verify import near, read, read_json, require


def numbers(row, fields):
    return [int(row[k]) for k in fields.split()]


def comparison(batch, window, noise, shots, draws, hits, expected):
    runs, segments = {"Hermes": (25, 5010), "BaSiGo": (5, 384)}[batch]
    sec28, lead28, sec56, lead56 = hits
    n = shots * draws

    def pp(difference):
        return round(100 * difference / n, 9)

    near(expected, pp(lead28 - sec56), 1e-7)
    return dict(
        batch=batch, window=window, noise=noise, runs=runs, segments=segments, shots=shots,
        draws=draws, total=n, sec28=sec28, lead28=lead28, sec56=sec56, lead56=lead56,
        baseline_pp=pp(sec28 - sec56), cross_pp=pp(lead28 - sec56), same_pp=pp(lead28 - lead56),
    )


def motion(folder, emit):
    def move(name, title, rows):
        emit("motion/" + name, title, "运动轨迹仿真", rows)

    grid = read(folder / "transfer/sensitivity.csv")
    prefix = read(folder / "transfer-prefix/prefix.csv")
    site = read_json(folder / "transfer-site/summary.json")["counts"]
    comparisons = []
    require(len(grid) == 192, "motion grid")
    for r in grid:
        hits = numbers(r, "old slow fast both")
        draws, shots = numbers(r, "draws shots")
        near(r["gain_pp"], 100 * (hits[1] - hits[2]) / (shots * draws))
        if (numbers(r, "fps delay mm") == [7, 30, 85] and r["aperture"] == "1.8"
                and r["tau_ms"] == "31.25" and r["noise"] != "exact"):
            comparisons.append(comparison("Hermes", "all", r["noise"], shots, draws, hits, r["gain_pp"]))
    for r in prefix:
        hits = numbers(r, "base slow fast same")
        shots = int(r["shots"])
        near(r["pp"], 100 * (hits[1] - hits[2]) / (64 * shots))
        near(r["kth_pp"], 100 * int(r["kth_gap"]) / (64 * int(r["appearing"])))
        if r["scope"] == "available" and r["k"] in ("1", "3"):
            window = {"1": "first", "3": "first3"}[r["k"]]
            comparisons.append(comparison("Hermes", window, "iid", shots, 64, hits, r["pp"]))
    for window, items in site.items():
        for noise, r in items.items():
            if window != "all" and noise != "iid":
                continue
            hits = numbers(r, "sec28 lead28 sec56 lead56")
            comparisons.append(comparison("BaSiGo", window, noise, int(r["shots"]), 64, hits, r["cross_pp"]))
    require(len(comparisons) == 8, "motion comparisons")
    comparisons.sort(key=lambda r: (r["window"], r["noise"], r["batch"]))
    move("compare", "两批行人运动下的限速与预测对照", comparisons)
    move("grid", "Hermes 的 192 种拍摄与噪声条件", grid)
    move("algorithms", "Hermes 的五种指令与预测方法", read(folder / "lead-noise/transfer.csv"))
    opening = read(folder / "lead-noise/opening.csv")
    for r in opening:
        near(r["margin_pp"], 100 * (int(r["slow_lead4"]) - int(r["fast_secant"])) / int(r["total"]))
    move("opening", "Hermes 的首张与后续曝光分开计分", opening)
    move("prefix", "Hermes 的短连拍累计与单张差异", prefix)
    warmup = read(folder / "warmup/summary.csv")
    for r in warmup:
        near(r["cross_pp"], 100 * (int(r["lead28"]) - int(r["sec56"])) / (64 * int(r["shots"])))
    move("warmup", "Hermes 的固定曝光时刻与跟踪预热", warmup)


def build(lab, emit):
    folder = lab / "night-lab/examples"
    motion(folder, emit)

    def model(name, title, rows):
        emit("model/" + name, title, "合成模型", rows)

    for name, title in (
        ("weights", "外推权重与曲率系数"),
        ("variance", "不同自相关下的预测方差与偏差"),
        ("comparison", "二点与四点的噪声比和等误差边界"),
        ("simulation", "解析预测误差的独立数值核对"),
        ("stop", "突然停止后的外推偏差"),
    ):
        rows = read(folder / "lead-noise" / (name + ".csv"))
        for r in rows:
            if name == "weights":
                near(sum(float(r["w" + str(i)] or "0") for i in range(4)), 1)
            if name == "variance":
                near(float(r["rmse"])**2, float(r["bias"])**2 + float(r["target_sd"])**2, 1e-9)
        model(name, title, rows)

    correlation = read(folder / "telemetry/correlation.csv")
    for row in correlation:
        for field, value in row.items():
            if "/" in value:
                row[field] = f"{float(Fraction(value)):.10f}"
    model("correlation", "两套测距与控制组合的相关序列", correlation)
    model("response", "静止目标下一阶响应与测量相关的混淆", read(folder / "telemetry/ar.csv"))
    baseline = read(lab / "af-lab/examples/sim/summary.csv")
    for r in baseline:
        near(r["hit_pct"], 100 * int(r["hits"]) / int(r["visible"]))
    model("baseline", "七种场景与六种控制方法基线", baseline)

    for name, title in (
        ("adaptive", "急停和反向时的短窗口留出检验"),
        ("robust", "误锁与换目标时的稳健策略留出检验"),
    ):
        rows = []
        for r in read(folder / name / "summary.csv"):
            if r["window"] not in ("primary", "first", "next_two"):
                continue
            if r["policy"] not in ("cv5", "hold", "half", "once", "short_2.0", "robust"):
                continue
            if name == "robust":
                names = {"miss_near": "near_miss", "miss_far": "far_miss", "pct": "hit_pct"}
                r = {names.get(k, k): v for k, v in r.items()}
            n = int(r["n"])
            near(r["hit_pct"], 100 * int(r["hits"]) / n)
            near(r["delta_pp"], 100 * (int(r["wins_vs_cv5"]) - int(r["losses_vs_cv5"])) / n)
            rows.append(r)
        model(name, title, rows)

    for name, title in (
        ("wave", "三卡衍射仿真与参考偏移"),
        ("witness", "三卡标定和单侧异常对照"),
        ("spacing", "三卡间距和附加运动模糊对照"),
    ):
        rows = []
        for r in read(folder / name / "summary.csv"):
            if r.pop("setup", "pooled") != "pooled":
                continue
            near(r["correct_pct"], 100 * int(r["correct"]) / int(r["total"]), 0.0001)
            rows.append(r)
        model(name, title, rows)
