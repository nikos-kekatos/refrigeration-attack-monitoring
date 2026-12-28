"""rt6 R1 tuning of rule D2 under the moderate disturbances, seeds 11-13 (writes results/rt6_tuning.json).

Runs: results/eval_runs_rt6_d2tune.json (evaluate.py --scenarios N0 B1 .. B7 --seeds 11 12 13 --disturb moderate --d2-grid).
A D2 alarm (episode start after the 6-h warm-up, any time in the run) is false unless it is in store s001 of B2 (heavy load),
B3 (stuck valve) or B7 (power cut): there the scenario itself makes the cooling ineffective and the deployed D2 fires in
the matched-model evaluation in 10 of 10 runs (eval_runs.json); those alarms are reported but do not constrain the choice.
Rule (as for the other thresholds): per grid of rt6_d2 (window W with d = 0; margin d with W = 10 min), the smallest value
with no false alarm on the tuning runs. If no value of a grid qualifies, the value with the fewest false alarms
is evaluated instead (fewest_W, fewest_d) and reported as such. eval_keys lists the variants of the evaluation runs.
  python rt6_tune.py
"""
import json
from collections import defaultdict
from pathlib import Path
import rt6_d2 as G

RES = Path(__file__).resolve().parent.parent / "results"
WARMUP = 6 * 3600
EXCLUDED = {("B2", "s001"), ("B3", "s001"), ("B7", "s001")}


def count(runs, key):
    fa, fa_sr, by_scen, kept = 0, set(), defaultdict(int), defaultdict(set)
    for r in runs:
        for u, g in r["rt6"]["d2_grid"].items():
            s = u.split("/")[0]
            ts = [t for t in g.get(key, []) if t >= WARMUP]
            if not ts:
                continue
            if (r["scenario"], s) in EXCLUDED:
                kept[r["scenario"]].add(r["seed"])
                continue
            fa += len(ts)
            fa_sr.add((r["scenario"], r["seed"], s))
            by_scen[r["scenario"]] += len(ts)
    return dict(false_alarms=fa, false_store_runs=len(fa_sr), by_scenario=dict(sorted(by_scen.items())),
                excluded_s001_runs_with_D2={k: len(v) for k, v in sorted(kept.items())})


def main():
    runs = json.loads((RES / "eval_runs_rt6_d2tune.json").read_text())
    grid = {G.key(w, d): count(runs, G.key(w, d)) for w, d in G.VARIANTS}
    pick = lambda keys: next((k for k in keys if grid[k]["false_alarms"] == 0), None)
    out = dict(rule="smallest value of each grid with no false D2 alarm on N0, B1-B7, seeds 11-13, moderate disturbances "
                    "(s001 of B2, B3, B7 excluded)",
               grid_W_min=list(G.GRID_W), grid_d_C=list(G.GRID_D),
               chosen_W=pick([G.key(w, 0.0) for w in G.GRID_W]),
               chosen_d=pick([G.key(10, d) for d in G.GRID_D]),
               fewest_W=min([G.key(w, 0.0) for w in G.GRID_W], key=lambda k: grid[k]["false_alarms"]),
               fewest_d=min([G.key(10, d) for d in G.GRID_D], key=lambda k: grid[k]["false_alarms"]),
               runs=sorted({(r["scenario"], r["seed"]) for r in runs}), grid=grid)
    out["eval_keys"] = list(dict.fromkeys(["W10_d0", out["chosen_W"] or out["fewest_W"], out["chosen_d"] or out["fewest_d"]]))
    (RES / "rt6_tuning.json").write_text(json.dumps(out, indent=1))
    print("chosen W:", out["chosen_W"], "chosen d:", out["chosen_d"])
    for k, v in grid.items():
        print(k, v["false_alarms"], v["false_store_runs"], v["excluded_s001_runs_with_D2"])


if __name__ == "__main__":
    main()
