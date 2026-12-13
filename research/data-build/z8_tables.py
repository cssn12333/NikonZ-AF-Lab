"""Aggregate Z8 observations, grouped fits and prospective-review simulations."""

from statistics import mean, median

from verify import read, read_json, require, select


def matched(pairs):
    """Pair-weighted and burst-weighted proportions have different denominators."""
    result = []
    for subset in dict.fromkeys(r["subset"] for r in pairs):
        cases = select(pairs, subset=subset)
        require(len(cases) == 4, "four mixed bursts expected")
        active = [r for r in cases if int(r["pairs"])]
        row = dict(subset=subset, bursts=len(active))
        for field in "pairs zero_rows one_rows higher_one ties later_one".split():
            row[field] = sum(int(r[field]) for r in cases)
        for field in ("higher_one", "later_one"):
            row[field + "_pct"] = round(row[field] * 100 / row["pairs"], 6) if active else ""
            fractions = [int(r[field]) / int(r["pairs"]) for r in active]
            row[field + "_equal_burst_pct"] = round(100 * mean(fractions), 6) if active else ""
        result.append(row)
    r = select(result, subset="distance")[0]
    require((r["pairs"], r["higher_one"], r["later_one"], r["zero_rows"] + r["one_rows"])
            == (389, 384, 385, 87), "distance-matched controls")
    require(select(result, subset="equal")[0]["pairs"] == 0, "fixed-position controls")
    return result


def build(lab, emit):
    def publish(name, title, rows, model=False):
        emit("z8/" + name, title, "公开样本建模" if model else "公开样本汇总", rows)

    night = lab / "night-lab/examples"
    controls = night / "z8-confounds"
    flags = read(controls / "flags.csv")
    require(sum(int(r["n"]) for r in flags) == 1651, "Z8 sample size")
    require(sum(int(r["usable"]) for r in flags) == 1617, "Z8 usable frames")
    publish("flags", "末次对焦结果、保持位与实验状态交叉计数", flags)
    publish("matched", "同趟内末次对焦结果不同的配对及拍摄先后对照",
            matched(read(controls / "pairs.csv")))
    repeats = read(controls / "repeat.csv")
    summary = []
    for key in ("first", "full"):
        ratios = [float(r[key + "_ratio"]) for r in repeats]
        summary.append(dict(
            selection=key, groups=len(repeats), frames_in_groups=sum(int(r["n"]) for r in repeats),
            ge2=sum(int(r[key + "_2x"]) for r in repeats),
            median_ratio=median(ratios), max_ratio=max(ratios),
        ))
    publish("repeat", "固定标志、框、曝光及两种位置码的组内波动", summary)

    report = read_json(lab / "af-lab/examples/z8/summary.json")
    require(report["revision"] == "3e77842768520eded453d0a0907fa7e2c874fd68", "Z8 source revision")
    contrasts = []
    for subset, counts in report["box_contrast"].items():
        low, high = counts["leave_one_burst_range"]
        fields = "comparable_bursts higher tied lower".split()
        contrasts.append(dict(
            subset=subset, **counts["pooled"], **{k: counts[k] for k in fields},
            equal_burst_pp=round(counts["mean_diff"] * 100, 4),
            loo_min_pp=round(low * 100, 4), loo_max_pp=round(high * 100, 4),
        ))
    publish("box-contrast", "鸟靶相邻帧镜位码变化与两倍分数波动", contrasts)
    publish("position-bins", "同框相邻帧按距离码和镜位码差分层", [
        dict(distance=scope, step=step, **z, ge2_pct=round(100 * z["ge2"] / z["n"], 6))
        for scope, bins in report["step_bins"].items() for step, z in bins.items()
    ])
    publish("reversals", "最小码差阈值与镜位换向折算的往返率", [
        dict(sample=scope, min_step=k, **row)
        for scope in ("eligible", "60") for k, row in report["rate_" + scope].items()
    ])
    publish("harmonic", "镜位码 1 至 8 Hz 频率扫描与 5 至 7 Hz 频带检验", [
        dict(method=method, **row) for method, row in report["harmonic"].items()
    ])
    subsets = {
        "all", "even", "odd", "fps_bin_10", "fps_bin_20", "fps_bin_60",
        "scene_Clean_Bird_Target", "scene_Foreground_Occluded",
    }
    direction = [r for r in read(night / "z8-direction/sensitivity.csv") if r["subset"] in subsets]
    main = select(direction, subset="all", ratio="2", cutoff="10", outcome="any")
    require(sum(int(r["high_y"]) + int(r["low_y"]) for r in main) == 55, "twofold events")
    publish("direction", "同距离码子集按升降方向、步长与波动阈值复核", direction)

    fits = night / "z8_prediction"
    publish("clock", "名义连拍帧率、记录间隔与 AF 序号增量分布", read(fits / "clock.csv"))
    splits = {"group", "burst", "forward", "only20", "lambda1", "lambda100", "threshold"}
    for name, title in (
        ("metrics", "两类次帧事件的折外预测表现"),
        ("gains", "预测模型两两比较及删除单趟后的变化范围"),
    ):
        rows = [r for r in read(fits / (name + ".csv")) if r["split"] in splits]
        publish(name, title, rows, model=True)
    publish("calibration", "按条件组留出预测的概率分箱校准", read(fits / "calibration.csv"), model=True)

    def project(filename, fields):
        rows = select(read(night / "z8-policy" / filename), scope="all")
        return [{k: r[k] for k in fields.split()} for r in rows]

    policies = project("policy.csv", "split policy origins pairs triples proposed no_candidate "
                       "actions drops ge no_second checked V P U1 U5")
    main = select(policies, split="group", policy="phase_onset")[0]
    require([int(main[k]) for k in "actions drops ge checked V P".split()] ==
            [175, 29, 69, 173, 6, 42], "phase alert actions")
    publish("review", "假想延后复查的收益与错过局部高点的代价", policies, model=True)
    series = project("sensitivity.csv", "split policy triples percent low high difference")
    publish("review-thresholds", "对称高低点门槛的敏感性对照", series, model=True)
