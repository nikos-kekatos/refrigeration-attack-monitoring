"""option set 3: countermeasures against A3pS1 and the largest undetected deficit (no simulation; reads result
JSON; writes results/compare_rt3.json).

Countermeasure runs (evaluate.py, seeds 1-10, idealised per-unit meters and rack meters in the same run):
  cm_check  independent air probe + rule P1 (probe minus reported > 1.0 C for 5 min) and rule V1 (reported valve
            statistics), both at the device monitoring node; the observer keeps the reported reading;
  cm_probe  the same plus the observer driven by the probe instead of the reported reading (observer PROBE_AIR).
Baselines without countermeasure: eval_summary.json (A3pR, A3n1, N0), eval_summary_valve.json (A3n1v, A3pRv),
eval_summary_a3ps.json (A3pS), eval_summary_a3ps1.json (A3pS1, A3pS1v), eval_summary_a3ps1_sweep.json (A3pS1d865,
A3pS1vd865). Per scenario and stack: detected k/n stores, late k/n (harmed stores whose first violation is not later
than the first alarm, or never alarmed), never detected, median detection delay, smallest and median margin.
False alarms (N0, ten normal runs of 6 stores x 24 h after the warm-up): alarms per rule, and for P1, V1, O-ENERGY,
O-RACK and O3 alarm blocks (alarm minutes for per-minute outputs, 5-min blocks for O-RACK) and episodes (maximal runs
of consecutive alarm minutes or blocks per store and rule; for P1 and V1 per store and unit).
Deficit sweep (no countermeasure): A3pS1 with d = 750, 865, 1000 W on dc3 (and the replayed-valve variants), idealised
(a3ps1_sweep) and realistic calibrated (a3ps1_sweep_real) per-unit meters; with the 618-W runs of
eval_summary_a3ps1(_real).json.
"""
import json
from pathlib import Path
import numpy as np

RES = Path(__file__).resolve().parent.parent / "results"
L = lambda f: json.loads((RES / f).read_text()) if (RES / f).exists() else {}
SCEN = ["A3pS1", "A3pS1v", "A3pS1d865", "A3pS1vd865", "A3pS", "A3pR", "A3pRv", "A3n1", "A3n1v"]
BASE_FILES = ["eval_summary.json", "eval_summary_valve.json", "eval_summary_a3ps.json", "eval_summary_a3ps1.json",
              "eval_summary_a3ps1_sweep.json"]
BASE_STACKS = ["residual (dedicated)", "residual (rack)", "observer", "full", "full (dedicated)"]
CHECK_STACKS = ["probe check", "valve stats", "full + probe check", "full (dedicated) + probe check",
                "full + valve stats", "full (dedicated) + valve stats"]
PROBE_STACKS = ["observer", "observer (dedicated)", "residual (rack)", "residual (dedicated)", "full",
                "full (dedicated)", "probe check"]


def cell(x):
    if not x:
        return None
    m = x["margins"]
    return dict(detected=f"{x['detected']}/{x['store_attacks']}",
                late=f"{x['violation_at_or_before_alarm']}/{x['harmed_stores']}",
                never=x["violated_never_detected"], det_min_median=x["det_min_median"],
                margin_min=x["margin_min_min"], margin_median=round(float(np.median(m)), 1) if m else None,
                within_deadline=x["within_deadline"])


def episodes(times, gap):
    """Number of maximal runs of time stamps with consecutive differences <= gap."""
    n, last = 0, None
    for t in sorted(times):
        if last is None or t - last > gap:
            n += 1
        last = t
    return n


def false_alarms(runs):
    normal = [r for r in runs if r["scenario"] == "N0"]
    if not normal:
        return None
    by_rule, keyed = {}, {}
    for r in normal:
        for tl, tc, rule, s in r["alarms"]:
            if tc is None or tc < 6 * 3600:
                continue
            by_rule[rule] = by_rule.get(rule, 0) + 1
            keyed.setdefault((r["seed"], s, rule), []).append(tc)
    out = dict(runs=len(normal), alarms_by_rule=dict(sorted(by_rule.items())))
    for rule, gap in (("O-ENERGY", 60), ("O-PUNSAT", 60), ("O-UNSAT", 60), ("O-RACK", 300)):
        ks = [k for k in keyed if k[2] == rule]
        out[rule] = dict(blocks=sum(len(keyed[k]) for k in ks), episodes=sum(episodes(keyed[k], gap) for k in ks))
    for key, rule in (("p1_minutes", "P1"), ("v1_minutes", "V1")):
        if not any(key in r for r in normal):
            continue
        per = {}
        for r in normal:
            for ts, s, u in r.get(key, []):
                per.setdefault((r["seed"], s, u), []).append(ts)
        out[rule] = dict(alarm_minutes=sum(len(v) for v in per.values()),
                         episodes=sum(episodes(v, 60) for v in per.values()), units=len(per))
    return out


def ttv(runs, name):
    return sorted(round((t - r["hs"].get(s, r["start"][s])) / 60, 1) for r in runs if r["scenario"] == name
                  for s, t in r["harm"].items() if s in r["start"])


def main():
    base = {}
    for f in BASE_FILES:
        base.update({k: v for k, v in L(f).items() if not k.startswith("_") and v})
    chk, prb = L("eval_summary_cm_check.json"), L("eval_summary_cm_probe.json")
    out = {"countermeasure": {}, "false_alarms": {}, "deficit_sweep": {}}
    for n in SCEN:
        row = {}
        if n in base:
            row["baseline"] = {st: cell(base[n].get(st)) for st in BASE_STACKS}
        if n in chk:
            row["cm_check"] = {st: cell(chk[n].get(st)) for st in CHECK_STACKS}
            row["cm_check_rules_after_start"] = chk[n]["rules_after_start"]
        if n in prb:
            row["cm_probe"] = {st: cell(prb[n].get(st)) for st in PROBE_STACKS}
            row["cm_probe_first_rule_full"] = prb[n]["first_rule_counts"]
            row["cm_probe_rules_after_start"] = prb[n]["rules_after_start"]
        out["countermeasure"][n] = row
    out["false_alarms"]["baseline (eval_runs.json)"] = false_alarms(L("eval_runs.json") or [])
    out["false_alarms"]["cm_check"] = false_alarms(L("eval_runs_cm_check.json") or [])
    out["false_alarms"]["cm_probe"] = false_alarms(L("eval_runs_cm_probe.json") or [])
    out["false_alarms"]["_N0_summary"] = {k: (L(f).get("N0") or {}) for k, f in
                                          (("baseline", "eval_summary.json"), ("cm_check", "eval_summary_cm_check.json"),
                                           ("cm_probe", "eval_summary_cm_probe.json"))}
    # deficit sweep without countermeasure
    ideal = dict(L("eval_summary_a3ps1.json"), **L("eval_summary_a3ps1_sweep.json"))
    real = dict(L("eval_summary_a3ps1_real.json"), **L("eval_summary_a3ps1_sweep_real.json"))
    runs_i = (L("eval_runs_a3ps1.json") or []) + (L("eval_runs_a3ps1_sweep.json") or [])
    for valve in ("", "v"):
        for d, name in ((618, f"A3pS1{valve}"), (750, f"A3pS1{valve}d750"), (865, f"A3pS1{valve}d865"),
                        (1000, f"A3pS1{valve}d1000")):
            if name not in ideal:
                continue
            t = ttv(runs_i, name)
            out["deficit_sweep"][name] = dict(
                deficit_W=d,
                ideal_residual=cell(ideal[name].get("residual (dedicated)")),
                ideal_full_dedicated=cell(ideal[name].get("full (dedicated)")),
                rack_residual=cell(ideal[name].get("residual (rack)")),
                rack_full=cell(ideal[name].get("full")),
                real_residual=cell(real.get(name, {}).get("residual (dedicated)")),
                real_full_dedicated=cell(real.get(name, {}).get("full (dedicated)")),
                ttv_min=dict(min=t[0], median=round(float(np.median(t)), 1), max=t[-1], n=len(t)) if t else None)
    und = {}
    for dep, key in (("per-unit idealised (O2)", "ideal_residual"), ("per-unit realistic calibrated (O2cal)", "real_residual"),
                     ("rack (O2R)", "rack_residual")):
        for valve in ("", "v"):
            ds = [v["deficit_W"] for k, v in out["deficit_sweep"].items()
                  if (k.startswith("A3pS1v") == (valve == "v")) and v[key] and v[key]["detected"].startswith("0/")]
            und[f"{dep}{' (valve replayed)' if valve else ''}"] = max(ds) if ds else None
    out["deficit_sweep"]["_largest_tested_deficit_with_0_detections_W"] = und
    out["_note"] = ("cm_check = probe + P1 + V1 with the observer on the reported reading; cm_probe = the same with the "
                    "observer driven by the probe; P1: probe - reported > 1.0 C for 5 min; V1 thresholds "
                    "results/valve_stats_tuning.json; detected k/n stores, late k/n harmed stores")
    (RES / "compare_rt3.json").write_text(json.dumps(out, indent=1))
    for n, row in out["countermeasure"].items():
        print(n, json.dumps({g: {st: (c and (c["detected"], c["late"], c["margin_min"])) for st, c in v.items()}
                             for g, v in row.items() if isinstance(v, dict) and g in ("baseline", "cm_check", "cm_probe")}))
    print(json.dumps(out["false_alarms"], indent=0)[:3000])
    print(json.dumps(und))


if __name__ == "__main__":
    main()
