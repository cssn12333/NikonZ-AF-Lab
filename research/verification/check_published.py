"""Compare the independent aggregate outputs to the released project tables (no downloads)."""
import csv
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
EXAMPLES = HERE.parents[1] / "night-lab/examples"


def table(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf8", newline="") as stream:
        yield from csv.DictReader(stream)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def check():
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    independent = list(table(RESULTS / "transfer_by_run.csv"))
    main = {r["run"]: r for r in table(EXAMPLES / "transfer/primary.csv")}
    assert len(independent) == len(main) == 25
    for r in independent:
        reference = main.pop(r["run"])
        for k, col in [("old","secant_28"),("slow","lead4_28"),("fast","secant_56"),
                       ("both","lead4_56"),("first_slow","lead4_28_first"),("first_fast","secant_56_first"),
                       ("slow_in","lead4_28_in"),("fast_in","secant_56_in"),("shots","shots"),("visible","visible")]:
            assert reference[k] == r[col], (r["run"], k)
        assert abs(float(r["pp"]) - 100*int(r["gap"])/(int(r["shots"])*64)) < 1e-10
    assert not main
    total = lambda k: sum(int(r[k]) for r in independent)
    baseline = read(EXAMPLES / "transfer/summary.json")["full"]
    assert total("ok") == baseline["trajectories"] == 5010
    assert total("shots") == baseline["shots"] == 157103
    gain = 100*(total("lead4_28") - total("secant_56")) / (64*total("shots"))
    assert abs(gain - baseline["gain_pp"]) < 1e-8
    print(f"Transfer: 25 runs, {gain:+.6f} pp")

    for scenario, keys in [("lag",["records","grids","pairs","verified_draw_rows"]),
                           ("lead",["n_records","n_grid","n_pairs","n_draws"])]:
        report = read(RESULTS / (scenario + ".json"))
        for key, name in zip(keys, ["records.csv.gz", "grid.csv", "pairs.csv", "draws.csv"]):
            assert report[key] == sum(1 for _ in table(EXAMPLES / scenario / name)), key
        print(scenario, report[keys[0]], "records")
    rates = read(RESULTS / "rates.json")
    assert rates["checked"] == sum(1 for row in table(EXAMPLES / "rates/records.csv") if row["cap"] in {"0.28", "0.56"})
    warmup = read(RESULTS / "warmup.json")
    assert warmup["matched"] == sum(1 for _ in table(EXAMPLES / "warmup/by-run.csv"))
    print("Rates:", rates["checked"], "records. Warmup:", warmup["matched"], "comparisons.")

    forest = read(RESULTS / "forest.json")
    for r in table(EXAMPLES / "forest/guidance.csv"):
        if r["scope"] not in {"hard","ordinary"}:
            continue
        c = forest.pop(r["scope"])
        for k, col in [("supported","supported"), ("hit4","labelled_eye_hit_4px"),
                       ("eye_labelled_images","labelled_eye_frames"), ("selected_eye_unassessed","eye_selected_unassessed"),
                       ("selected_eye_miss","labelled_eye_selected_miss_4px"), ("hit_exact_box","same_rect")]:
            assert c[k] == int(r[col]), k
        print("Forest", r["scope"], c["hit4"], "hits within 4 pixels")
    assert not forest


if __name__ == "__main__":
    check()
