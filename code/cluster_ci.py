"""Seed-level (cluster) bootstrap intervals for headline store counts.

Stores of one run share the seed and the attack timing, so store outcomes are not independent. We compute each
count per seed with evaluate.summarise, resample the ten evaluation seeds with replacement (10,000 draws, fixed
RNG seed 0) and report the 2.5 and 97.5 percentiles of the pooled proportion. Reads results/eval_runs.json and
results/reach_tth.json; writes results/cluster_ci.json. Changes no other output."""
import json, numpy as np
import evaluate as E

runs = json.load(open("../results/eval_runs.json"))
reach = json.load(open("../results/reach_tth.json"))
ITEMS = [("A1", "T1", "violation_at_or_before_alarm"), ("A1", "observer", "within_deadline"),
         ("A1", "full", "within_deadline"), ("A2b", "T1", "violation_at_or_before_alarm"),
         ("A3n1", "full", "violation_at_or_before_alarm"), ("A3pR", "full", "violation_at_or_before_alarm"),
         ("A3n1", "full (dedicated)", "violation_at_or_before_alarm"), ("A3pR", "full (dedicated)", "violation_at_or_before_alarm")]
seeds = sorted({r["seed"] for r in runs if r["scenario"] != "N0"})
out = {"_meta": {"seeds": seeds, "draws": 10000, "rng_seed": 0, "method": "percentile bootstrap over seeds"}}
rng = np.random.default_rng(0)
idx = rng.integers(0, len(seeds), size=(10000, len(seeds)))
for scen, stack, key in ITEMS:
    num, den = [], []
    for sd in seeds:
        rr = [r for r in runs if r["scenario"] == scen and r["seed"] == sd]
        row = E.summarise(rr, reach)[scen][stack]
        num.append(row[key]); den.append(row["store_attacks"])
    num, den = np.array(num), np.array(den)
    p = num[idx].sum(1) / den[idx].sum(1)
    out[f"{scen}|{stack}|{key}"] = dict(count=int(num.sum()), n=int(den.sum()), per_seed=num.tolist(),
                                        ci95=[round(float(np.percentile(p, 2.5)), 2), round(float(np.percentile(p, 97.5)), 2)])
json.dump(out, open("../results/cluster_ci.json", "w"), indent=1)
for k, v in out.items():
    if k != "_meta":
        print(k, v["count"], "/", v["n"], v["ci95"], v["per_seed"])
