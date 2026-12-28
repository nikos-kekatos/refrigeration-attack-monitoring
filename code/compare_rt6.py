"""rt6 analysis (robustness study026-11-17); writes results/compare_rt6.json.

R1  D2 retuned under the moderate disturbances. The runs (eval_runs_rt6_r1.json: disturbed, seeds 1-10; eval_runs_rt6_r1m.json:
    matched model, if present) carry the D2 alarms of every threshold variant (rt6_d2). For a variant, the run's D2 alarms
    are replaced by the variant's (delivered as evaluate.run_one delivers device alarms) and evaluate.summarise is rerun.
    Variants: 'untuned' = W10_d0 (the deployed D2), and the choices of rt6_tuning.json (chosen_W, chosen_d).
    False alarms: N0 alarms after the warm-up (summarise rule); in B1-B7, D2 alarms after the warm-up outside store s001 of
    B2, B3 and B7 (the rt6_tune.py rule), and the s001 runs of B2, B3, B7 with a D2 alarm after the scenario starts.
R2  planned-end harm gate (observer.PLANNED_END), from eval_runs_rt6_r2.json (seeds 1-10). The run's own observer verdicts
    are the deployed observer; key rt6.pe holds the second pass. SCH X = 0 (G60) as in compare_rt5. Conventions of
    compare_rt5: store-attack counters (detected, viol_le_alarm, median delay, smallest store margin); per violated unit
    the first verdict (or SCH) alarm against the unit's first violation; benign runs: runs with an alarm from T_ATT - 300 s
    (any store) and how many of them have no violation after the first action (false).
  python compare_rt6.py
"""
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
import attacks as A
import evaluate as E
from compare_rt5 import stack_stats, sch_alarms, unit_sch_first, T0B

RES = Path(__file__).resolve().parent.parent / "results"
load = lambda f: json.loads((RES / f).read_text())
END = A.HOURS * 3600
R1_ATT = ["A3", "A3n", "A3r", "A3p", "A3n1", "A3pR", "A3m", "A3n1v", "A3pRv"]
R1_BEN = ["B1", "B2", "B3", "B4", "B5", "B6", "B7"]
EXCL = {"B2", "B3", "B7"}
R1_STACKS = ("full", "device", "full (dedicated)")
_scripts = {}


def script(name, seed):
    if (name, seed) not in _scripts:
        _scripts[(name, seed)] = E.scenario(name, seed)
    return _scripts[(name, seed)]


def swap_d2(r, key):
    sc = script(r["scenario"], r["seed"])
    gw, wan = E.intervals(sc, "gateway_down", END), E.intervals(sc, "wan_down", END)
    al = [a for a in r["alarms"] if a[2] != "D2"]
    new = {(t, "D2", u.split("/")[0]) for u, g in r["rt6"]["d2_grid"].items() for t in g.get(key, [])}
    for t, rule, s in sorted(new):
        g, w = E.inside(t, gw.get(s, [])), E.inside(t, wan.get(s, []))
        x = g if g is not None else w
        al.append((t, t if x is None else (x if x <= END else None), rule, s))
    return dict(r, alarms=al)


def d2_consistency(runs):
    """Runs whose grid variant W10_d0 differs from the run's own (deployed) D2 alarm times."""
    bad = []
    for r in runs:
        own = sorted({(a[0], a[3]) for a in r["alarms"] if a[2] == "D2"})
        g = sorted({(t, u.split("/")[0]) for u, x in r["rt6"]["d2_grid"].items() for t in x.get("W10_d0", [])})
        if own != g:
            bad.append((r["scenario"], r["seed"]))
    return bad


def pick(s):
    return dict(detected=s["detected"], store_attacks=s["store_attacks"], harmed=s["harmed_stores"],
                viol_le_alarm=s["violation_at_or_before_alarm"], margin_min=s["margin_min_min"], det_median_min=s["det_min_median"])


def r1_variant(runs, key, reach):
    mod = [swap_d2(r, key) for r in runs]
    summ = E.summarise(mod, reach)
    out = {"attacks": {}, "benign": {}}
    if summ.get("N0"):
        n0 = [r for r in mod if r["scenario"] == "N0"]
        sr = defaultdict(set)
        for r in n0:
            for a in r["alarms"]:
                if a[1] is not None and a[1] >= E.WARMUP:
                    sr[a[2]].add((r["seed"], a[3]))
        out["N0"] = dict(alarms=summ["N0"]["alarms"], by_rule=summ["N0"]["by_rule"],
                         store_runs_with_alarm_by_rule={k: len(v) for k, v in sorted(sr.items())},
                         units_violating=sum(len(r["rt5"]["violation_after_warmup"]) for r in n0))
    for name in R1_ATT:
        if name in summ:
            out["attacks"][name] = {st: pick(summ[name][st]) for st in R1_STACKS}
            out["attacks"][name]["first_rule_counts_full"] = summ[name]["first_rule_counts"]
    for name in R1_BEN:
        rr = [r for r in mod if r["scenario"] == name]
        if not rr:
            continue
        fa = [(r["seed"], a[3]) for r in rr for a in r["alarms"] if a[2] == "D2" and a[1] is not None
              and a[1] >= E.WARMUP and not (name in EXCL and a[3] == "s001")]
        row = dict(runs=len(rr), false_D2_alarms=len(fa), false_D2_store_runs=len(set(fa)))
        if name in EXCL:
            row["s001_runs_with_D2_after_start"] = sum(
                1 for r in rr if any(a[2] == "D2" and a[3] == "s001" and a[1] is not None and a[1] >= T0B for a in r["alarms"]))
        out["benign"][name] = row
    return out


def r1(reach):
    tun = load("rt6_tuning.json")
    keys = {"untuned": "W10_d0"}
    for k, f in (("chosen_W", "fewest_W"), ("chosen_d", "fewest_d")):
        keys[k if tun.get(k) else f + "_no_zero_in_grid"] = tun[k] or tun[f]
    out = {"tuning": {k: tun[k] for k in ("rule", "grid_W_min", "grid_d_C", "chosen_W", "chosen_d", "fewest_W", "fewest_d", "eval_keys")},
           "tuning_grid_false_alarms": {k: dict(false_alarms=v["false_alarms"], false_store_runs=v["false_store_runs"],
                                                excluded_s001_runs_with_D2=v["excluded_s001_runs_with_D2"])
                                        for k, v in tun["grid"].items()},
           "variants": keys}
    for tag, label in (("rt6_r1", "disturbed"), ("rt6_r1m", "matched_model")):
        if not (RES / f"eval_runs_{tag}.json").exists():
            continue
        runs = load(f"eval_runs_{tag}.json")
        out[label] = {"d2_grid_W10_d0_mismatch_runs": d2_consistency(runs)}
        for v, key in keys.items():
            out[label][v] = r1_variant(runs, key, reach)
    # matched-model reference with the deployed D2 (stored evaluations)
    base, valve = load("eval_summary.json"), load("eval_summary_valve.json")
    ref = {}
    for name in R1_ATT:
        src = base if name in base else valve if name in valve else None
        if src is not None:
            ref[name] = {st: pick(src[name][st]) for st in R1_STACKS}
            ref[name]["file"] = "eval_summary.json" if src is base else "eval_summary_valve.json"
    out["matched_stored"] = dict(attacks=ref, N0=base["N0"])
    # RT5 untuned disturbed margins (confirmation)
    e6 = load("eval_summary_rt5_e6m.json")
    out["rt5_e6m_stored"] = {n: {st: pick(e6[n][st]) for st in R1_STACKS} for n in ("A3", "A3n", "A3p", "A3n1", "A3pR") if n in e6}
    out["rt5_e6m_stored"]["N0"] = e6["N0"]
    return out


# ---------------------------------------------------------------------------------------------------------------- R2
OBS = lambda q: q in ("O-PUNSAT", "O-UNSAT")


def pe_run(r):
    al = [a for a in r["alarms"] if not OBS(a[2])] + [(t, t, v, s) for t, v, s, u in r["rt6"]["pe"]["alarms"]]
    return dict(r, alarms=al)


def per_unit(rr, which):
    m = []
    for r in rr:
        s0 = unit_sch_first(r, 0, 60) if which == "SCH_X0" else None
        for u, d in r.get("unit_first", {}).items():
            if d.get("harm") is None:
                continue
            t = (d.get("obs") if which == "observer" else r["rt6"]["pe"]["unit_first"].get(u) if which == "planned_end"
                 else s0.get(u))
            m.append(None if t is None else (d["harm"] - t) / 60)
    v = [x for x in m if x is not None]
    return dict(violated_units=len(m), alarm_before_violation=sum(1 for x in v if x > 0),
                min_margin=round(min(v), 1) if v else None, median_margin=round(float(np.median(v)), 1) if v else None)


def gate_delay(rr, which):
    """Per attacked unit: first verdict alarm minus the first 'unexplained' minute (deployed observer's)."""
    g = []
    for r in rr:
        for u, d in r.get("unit_first", {}).items():
            un = r["rt5"]["unexplained"].get(u, {}).get("first")
            t = d.get("obs") if which == "observer" else r["rt6"]["pe"]["unit_first"].get(u)
            if t is not None and un is not None and un >= T0B:
                g.append((t - un) / 60)
    return dict(n=len(g), median=round(float(np.median(g)), 1) if g else None, max=round(float(max(g)), 1) if g else None)


def benign_row(rr, name):
    t_lo = T0B if name != "N0" else E.WARMUP
    row = {}
    for k in ("observer", "planned_end", "SCH_X0"):
        n_al = n_false = 0
        delays = []
        for r in rr:
            if k == "SCH_X0":
                al = [a for a in sch_alarms(r, 0, 60) if a[0] >= t_lo]
            else:
                al = [a for a in (r if k == "observer" else pe_run(r))["alarms"] if OBS(a[2]) and a[1] is not None and a[1] >= t_lo]
            if al:
                n_al += 1
                t_first = min(r["start"].values()) if r["start"] else E.WARMUP
                n_false += not [u for u, t in r["rt5"]["violation_after_warmup"].items() if t >= t_first]
                if r["hs"]:
                    delays.append((min(a[0] for a in al) - min(r["hs"].values())) / 60)
        row[k] = dict(runs_with_alarm=n_al, false=n_false,
                      median_delay_after_defrost_start_min=round(float(np.median(delays)), 1) if delays else None)
    row["runs"] = len(rr)
    row["runs_with_target_violation"] = sum(
        1 for r in rr if [u for u, t in r["rt5"]["violation_after_warmup"].items()
                          if t >= (min(r["start"].values()) if r["start"] else E.WARMUP)])
    return row


def r2():
    runs = load("eval_runs_rt6_r2.json")
    c5 = load("compare_rt5.json")
    out = {"attacks": {}, "benign": {}, "consistency_with_rt5": {}}
    names = list(dict.fromkeys(r["scenario"] for r in runs))
    for name in names:
        rr = [r for r in runs if r["scenario"] == name]
        if A.ATTACK.get(name):
            row = {"observer": stack_stats(rr, OBS), "planned_end": stack_stats([pe_run(r) for r in rr], OBS),
                   "SCH_X0": stack_stats(rr, lambda q: q == "SCH", lambda r: sch_alarms(r, 0, 60)),
                   "full": stack_stats(rr, E.STACKS["full"]), "full_planned_end": stack_stats([pe_run(r) for r in rr], E.STACKS["full"])}
            row["per_violated_unit"] = {k: per_unit(rr, k) for k in ("observer", "planned_end", "SCH_X0")}
            row["gate_delay_min"] = {k: gate_delay(rr, k) for k in ("observer", "planned_end")}
            out["attacks"][name] = row
            ref = c5["E2"]["attacks"].get(name)
            if ref:
                out["consistency_with_rt5"][name] = dict(observer=ref["observer_verdicts"] == row["observer"],
                                                         SCH_X0=ref["SCH_X0"] == row["SCH_X0"])
        else:
            out["benign"][name] = benign_row(rr, name)
            ref = c5["E2"]["benign"].get(name)
            if ref:
                out["consistency_with_rt5"][name] = dict(
                    observer=ref["observer_verdicts"] == {k: out["benign"][name]["observer"][k] for k in ("runs_with_alarm", "false")},
                    SCH_X0=ref["SCH_X0"] == {k: out["benign"][name]["SCH_X0"][k] for k in ("runs_with_alarm", "false")})
    e1 = [n for n in out["benign"] if n not in ("B1", "B4", "B6")]
    out["E1_totals"] = {k: dict(runs_with_alarm=sum(out["benign"][n][k]["runs_with_alarm"] for n in e1),
                                false=sum(out["benign"][n][k]["false"] for n in e1)) for k in ("observer", "planned_end", "SCH_X0")}
    out["E1_totals"]["runs"] = sum(out["benign"][n]["runs"] for n in e1)
    out["E1_totals"]["scenarios"] = e1
    return out


def main():
    reach = load("reach_tth.json")
    out = {"_note": __doc__.split("\n\n")[0]}
    if (RES / "eval_runs_rt6_r1.json").exists():
        out["R1"] = r1(reach)
    if (RES / "eval_runs_rt6_r2.json").exists():
        out["R2"] = r2()
    (RES / "compare_rt6.json").write_text(json.dumps(out, indent=1, default=str))
    print("written compare_rt6.json")


if __name__ == "__main__":
    main()
