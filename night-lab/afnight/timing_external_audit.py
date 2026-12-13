"""Post hoc diagnostics only. Compare a one-transition bracket with the chart's first hit."""

from . import timing_external as te


def classify(columns, band):
    """Only retain labels unchanged across shifts and all tested ink positions."""
    if any(int(p["clipped"]) for p in columns):
        return "?"
    if all(float(p["farthest_pct"]) <= band for p in columns):
        return "H"
    # A median between two raster rows may be closer than the nearest actual pixel.
    if all(min(float(p["nearest_pct"]), abs(float(p["error_pct"]))) > band for p in columns):
        return "M"
    return "?"


def check(hits, strict, indices):
    """Work in integer grid indices until output. No timing jitter or sampling gaps."""
    first, pair, relapse = te.outcome(hits, indices)
    left = max((i for i in indices if first is None or i < first), default=0)
    dense = next((i for i, hit in enumerate(hits) if hit), None)
    # With exact sample times the bracket coincides with timing.trial's (L,U].
    missed = dense is not None and dense <= left
    quiet = first is not None and first < indices[-1] and not relapse
    sample = "".join(strict[i] for i in indices)
    # Require every sampled point to be certain, at least one follow-up, and
    # no visible relapse. A single definite dense witness then suffices.
    complete = "?" not in sample and "HM" not in sample and "HH" in sample
    early_hit = complete and "H" in strict[:left]
    later_loss = complete and pair is not None and "M" in strict[pair + 1:]
    return dict(
        labels="".join("H" if hits[i] else "M" for i in indices),
        strict_labels=sample,
        dense_first_ms="" if dense is None else dense / 4,
        left_ms=left / 4, right_ms="inf" if first is None else first / 4,
        bracket_miss=int(missed), quiet_followup=int(quiet),
        quiet_miss=int(quiet and missed), strict_followup=int(complete),
        strict_miss=int(early_hit), strict_pair_early=int(later_loss),
    )


def audit(rows):
    curves = te.group_curves(rows)
    totals, cases = [], []
    metrics = ("bracket_miss", "quiet_followup", "quiet_miss", "strict_followup",
               "strict_miss", "strict_pair_early")
    for band in te.BANDS:
        for step in te.PERIODS:
            samples = []
            for (start, end, shift), pts in curves.items():
                if shift:
                    continue
                hits = te.track(pts, band, "center")
                shifts = [curves[start, end, s] for s in te.SHIFTS]
                strict = "".join(classify(cols, band) for cols in zip(*shifts))
                for phase in range(step * 4):
                    indices = range(phase, len(hits), step * 4)
                    samples.append(dict(start_ma=start, end_ma=end, band_pct=band, step_ms=step,
                                        phase_ms=phase / 4, **check(hits, strict, indices)))
            totals.append(dict(band_pct=band, step_ms=step, n=len(samples),
                               **{m: sum(x[m] for x in samples) for m in metrics}))
            if band == 10:
                cases.extend(samples)
    return totals, cases
