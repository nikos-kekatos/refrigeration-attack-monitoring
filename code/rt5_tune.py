"""rt5 tuning on seeds 11-13 (writes results/rt5_tuning.json).

SCH (E2): the model-free schedule rule fires when a unit's out-of-schedule defrost episode (evaluate.sch_episodes) lasts
more than X min. Episodes separated by at most G s are merged (G = 0: as recorded; G = 60: a re-issued defrost, 'run'
then 'defrost' 20 s later, counts as one episode). X is the smallest whole minute for which SCH raises no alarm in the
normal runs and in B1 and B6 (the benign defrosts on dc2), seeds 11-13, i.e. where the observer is silent.
P1 / P1C (E5): with the probe error model, the threshold is the smallest value of the grid 1.00, 1.25, ... C at which the
rule raises no alarm in the normal runs of seeds 11-13 (the rule used for the other thresholds: silent on normal runs).
  python rt5_tune.py sch | p1
"""
import json, math, sys
from pathlib import Path

RES = Path(__file__).resolve().parent.parent / "results"
OUT = RES / "rt5_tuning.json"
GAPS = (0, 60)


def merged(eps, gap):
    out = []
    for a, b in eps:
        if out and a - out[-1][1] <= max(gap, 20):
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


def sch():
    runs = json.loads((RES / "eval_runs_rt5_tune.json").read_text())
    res = {}
    for g in GAPS:
        longest, where = 0, None
        for r in runs:
            for u, eps in r["rt5"]["sch_episodes"].items():
                for a, b in merged(eps, g):
                    if b - a > longest:
                        longest, where = b - a, (r["scenario"], r["seed"], u)
        res[f"G{g}"] = dict(longest_episode_s=longest, longest_at=where, X_min=max(1, math.ceil(longest / 60)))
    res["_runs"] = sorted({(r["scenario"], r["seed"]) for r in runs})
    return res


def p1():
    runs = json.loads((RES / "eval_runs_rt5_p1tune.json").read_text())
    res = {}
    for j, name in ((0, "P1"), (1, "P1C")):
        stat = max(v[j] for r in runs for v in r["rt5"]["p1_stat"].values())
        thr = 1.0
        while thr < stat:
            thr += 0.25
        res[name] = dict(max_firing_threshold_C=round(stat, 3), threshold_C=thr)
    meds = [v[2] for r in runs for v in r["rt5"]["p1_stat"].values()]
    res["calibration_median_C"] = dict(min=min(meds), max=max(meds))
    res["_runs"] = sorted({(r["scenario"], r["seed"]) for r in runs})
    return res


if __name__ == "__main__":
    d = json.loads(OUT.read_text()) if OUT.exists() else {}
    d[sys.argv[1]] = sch() if sys.argv[1] == "sch" else p1()
    OUT.write_text(json.dumps(d, indent=1))
    print(json.dumps(d[sys.argv[1]], indent=1))
