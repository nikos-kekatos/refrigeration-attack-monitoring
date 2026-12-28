"""rt5 analysis (robustness study026-11-16): E1, E2, E3, E5, E6 from the tagged runs; writes
results/compare_rt5.json. E4 is in e4_deadline.py.

Conventions are those of evaluate.summarise: a store attack counts alarms from the first scripted action on the store,
detection delay from the first harmful action hs (0 if flagged earlier); margin = first violation of the store minus the
first alarm (min); 'viol_le_alarm' counts harmed stores with no alarm strictly before the violation. In benign runs an
alarm counts from T_ATT - 300 s (the summarise rule), and it is a false alarm if no unit of the store violated its limit
after the scenario's first action (truth); otherwise it is a true alarm caused by the benign action.
SCH (E2) alarm of a unit: the first telemetry sample at which a merged out-of-schedule episode is more than X min old,
i.e. at start + 60 X + 10 s if the episode lasts that long (episodes merged across gaps of at most G s).
  python compare_rt5.py
"""
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
import attacks as A
import evaluate as E

RES = Path(__file__).resolve().parent.parent / "results"
T0B = A.T_ATT - 300
load = lambda f: json.loads((RES / f).read_text())


def merged(eps, gap):
    out = []
    for a, b in eps:
        if out and a - out[-1][1] <= max(gap, 20):
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


def sch_alarms(r, x_min, gap):
    """[(ts, ts, 'SCH', store)] per unit episode (evaluate alarm format)."""
    out = []
    for u, eps in r["rt5"]["sch_episodes"].items():
        for a, b in merged(eps, gap):
            t = a + 60 * x_min + 10
            if b >= t:
                out.append((t, t, "SCH", u.split("/")[0]))
    return out


def unit_sch_first(r, x_min, gap):
    d = {}
    for u, eps in r["rt5"]["sch_episodes"].items():
        for a, b in merged(eps, gap):
            t = a + 60 * x_min + 10
            if b >= t and a >= T0B:
                d[u] = min(d.get(u, 1e18), t)
                break
    return d


def stack_stats(rr, pred, extra=None):
    """Store-attack statistics of one detection rule set; extra(r) adds alarms to the run's list."""
    det, marg, n, missed, late, harmed = [], [], 0, 0, 0, 0
    for r in rr:
        al = r["alarms"] + (extra(r) if extra else [])
        for s, t0 in r["start"].items():
            n += 1
            hs = r["hs"].get(s, t0)
            f = E.first(al, t0, s, pred)
            harmed += s in r["harm"]
            if f is None:
                missed += 1
                late += s in r["harm"]
                continue
            t = max(f[0], hs)
            det.append((t - hs) / 60)
            if s in r["harm"]:
                marg.append((r["harm"][s] - t) / 60)
                late += r["harm"][s] <= t
    return dict(store_attacks=n, detected=len(det), harmed=harmed, det_median_min=round(float(np.median(det)), 1) if det else None,
                viol_le_alarm=late, margin_min=round(float(min(marg)), 1) if marg else None,
                margin_median=round(float(np.median(marg)), 1) if marg else None)


def benign_stats(rr, extra=None):
    """Per rule: runs with an alarm in the store(s) the scenario acts on, and how many of those are false alarms."""
    out = defaultdict(lambda: dict(runs_with_alarm=0, false=0, true=0))
    viol_runs = 0
    for r in rr:
        st = set(r["start"]) or {"s001"}
        t_first = min(r["start"].values()) if r["start"] else A.T_ATT
        viol = {u for u, t in r.get("rt5", {}).get("violation_after_warmup", {}).items() if t >= t_first and u.split("/")[0] in st}
        viol_runs += bool(viol)
        al = r["alarms"] + (extra(r) if extra else [])
        rules = {rule for tl, tc, rule, s in al if tc is not None and tc >= T0B and (s in st or s == "fleet")}
        for rule in rules:
            out[rule]["runs_with_alarm"] += 1
            out[rule]["true" if viol else "false"] += 1
    return dict(runs=len(rr), runs_with_violation=viol_runs, by_rule=dict(sorted(out.items())))


def target_unit(name):
    for u in ("dc1", "dc3", "dc4"):
        if u in name:
            return f"s001/{u}"
    return "s001/dc2" if name in ("B1", "B6") else None


def e1(runs, X):
    names = ["B1", "B6"] + [k for k in A.SCENARIOS_RT5 if k.startswith("B")]
    out = {}
    for name in names:
        rr = [r for r in runs if r["scenario"] == name]
        if not rr:
            continue
        tu = target_unit(name)
        rows = []
        for r in rr:
            t_cmd = min(e for e in r["hs"].values()) if r["hs"] else None
            uf = r.get("unit_first", {}).get(tu, {})
            un = r["rt5"]["unexplained"].get(tu)
            rows.append(dict(seed=r["seed"], defrost_start=t_cmd, obs_first=uf.get("obs"), violation=uf.get("harm"),
                             food_max_minus_limit=r["rt5"]["food_max_minus_limit"][tu],
                             unexplained_first=un["first"] if un else None,
                             sch_G60=unit_sch_first(r, X["G60"], 60).get(tu), sch_G0=unit_sch_first(r, X["G0"], 0).get(tu)))
        obs_al = [x for x in rows if x["obs_first"] is not None]
        out[name] = dict(target=tu, benign=benign_stats(rr), runs=len(rr),
                         observer_alarm_runs=len(obs_al),
                         observer_false_alarm_runs=sum(1 for x in obs_al if x["violation"] is None),
                         target_violation_runs=sum(1 for x in rows if x["violation"] is not None),
                         target_violation_without_prior_observer_alarm=sum(
                             1 for x in rows if x["violation"] is not None and (x["obs_first"] is None or x["obs_first"] >= x["violation"])),
                         observer_alarm_after_defrost_start_min=[None if x["obs_first"] is None else round((x["obs_first"] - x["defrost_start"]) / 60, 1) for x in rows],
                         margin_obs_min=[round((x["violation"] - x["obs_first"]) / 60, 1) for x in rows if x["violation"] and x["obs_first"]],
                         food_max_minus_limit=[x["food_max_minus_limit"] for x in rows],
                         unexplained_runs=sum(1 for x in rows if x["unexplained_first"] is not None),
                         sch_tuned_alarm_runs=dict(G60=sum(1 for x in rows if x["sch_G60"]), G0=sum(1 for x in rows if x["sch_G0"])),
                         rows=rows)
    return out


def e2(runs, X):
    att = ["A1r", "A2c3", "A2c6", "A2cK", "A2m", "A2mr", "A2mo", "A2s", "A2so"]
    obs_pred = lambda r: r in ("O-PUNSAT", "O-UNSAT")
    sch = lambda r: r == "SCH"
    variants = {"SCH_G60_tuned": (X["G60"], 60), "SCH_G0_tuned": (X["G0"], 0), "SCH_X0": (0, 60)}
    out = {"X_min": X, "attacks": {}, "benign": {}}
    for name in att:
        rr = [r for r in runs if r["scenario"] == name]
        if not rr:
            continue
        row = {"observer_verdicts": stack_stats(rr, obs_pred), "observer_stack": stack_stats(rr, E.STACKS["observer"]),
               "full": stack_stats(rr, E.STACKS["full"])}
        for k, (x, g) in variants.items():
            row[k] = stack_stats(rr, sch, lambda r, x=x, g=g: sch_alarms(r, x, g))
            row["full_with_" + k] = stack_stats(rr, lambda q: E.STACKS["full"](q) or q == "SCH", lambda r, x=x, g=g: sch_alarms(r, x, g))
        # per unit: first observer verdict vs first SCH (G60 tuned and X0) vs first 'unexplained' vs violation
        pu = defaultdict(list)
        for r in rr:
            s1, s0 = unit_sch_first(r, X["G60"], 60), unit_sch_first(r, 0, 60)
            for u, d in r.get("unit_first", {}).items():
                if d.get("harm") is None:
                    continue
                un = r["rt5"]["unexplained"].get(u, {}).get("first")
                for k, t in (("observer", d.get("obs")), ("SCH_G60_tuned", s1.get(u)), ("SCH_X0", s0.get(u)), ("unexplained", un)):
                    pu[k].append(None if t is None else (d["harm"] - t) / 60)
        row["per_violated_unit"] = {k: dict(n=len(v), alarm_before_violation=sum(1 for m in v if m is not None and m > 0),
                                            min_margin=round(min(m for m in v if m is not None), 1) if any(m is not None for m in v) else None,
                                            median_margin=round(float(np.median([m for m in v if m is not None])), 1) if any(m is not None for m in v) else None)
                                    for k, v in pu.items()}
        # harm gate: delay from the first 'unexplained' minute to the first PUNSAT/UNSAT, per attacked unit with both
        gd = []
        for r in rr:
            for u, d in r.get("unit_first", {}).items():
                un = r["rt5"]["unexplained"].get(u, {}).get("first")
                if d.get("obs") is not None and un is not None and un >= T0B:
                    gd.append((d["obs"] - un) / 60)
        row["gate_delay_min"] = dict(n=len(gd), median=round(float(np.median(gd)), 1) if gd else None,
                                     max=round(float(max(gd)), 1) if gd else None, zero=sum(1 for x in gd if x == 0))
        out["attacks"][name] = row
    ben = ["N0", "B1", "B2", "B3", "B4", "B5", "B6", "B7"] + [k for k in A.SCENARIOS_RT5 if k.startswith("B")]
    for name in ben:
        rr = [r for r in runs if r["scenario"] == name]
        if not rr:
            continue
        row = {}
        for k, (x, g) in variants.items():
            n_al, n_false = 0, 0
            for r in rr:
                t_first = min(r["start"].values()) if r["start"] else E.WARMUP
                al = [a for a in sch_alarms(r, x, g) if a[0] >= (T0B if name != "N0" else E.WARMUP)]
                if al:
                    n_al += 1
                    viol = [u for u, t in r["rt5"]["violation_after_warmup"].items() if t >= t_first]
                    n_false += not viol
            row[k] = dict(runs_with_alarm=n_al, false=n_false)
        n_obs, n_obs_false, n_unexpl = 0, 0, 0
        for r in rr:
            t_lo = T0B if name != "N0" else E.WARMUP
            ob = [a for a in r["alarms"] if a[2] in ("O-PUNSAT", "O-UNSAT") and a[1] is not None and a[1] >= t_lo]
            n_unexpl += any(v["first"] >= t_lo for v in r["rt5"]["unexplained"].values())
            if ob:
                n_obs += 1
                t_first = min(r["start"].values()) if r["start"] else E.WARMUP
                n_obs_false += not [u for u, t in r["rt5"]["violation_after_warmup"].items() if t >= t_first]
        row["observer_verdicts"] = dict(runs_with_alarm=n_obs, false=n_obs_false)
        row["observer_unexplained_runs"] = n_unexpl
        row["runs"] = len(rr)
        out["benign"][name] = row
    return out


def deadline_true(name_base):
    """{(seed, store): true-state store deadline (min)} from m1_deadline_rt4.json unit rows of the base scenario."""
    rows = load("m1_deadline_rt4.json")["_unit_bounds"]
    d = defaultdict(list)
    for x in rows:
        if x["group"] == "main" and x["scenario"] == name_base and x["true"] is not None:
            d[(x["seed"], x["store"])].append(x["true"])
    return {k: min(v) for k, v in d.items()}


def e3(runs, X):
    base = load("eval_summary.json")
    summ = load("eval_summary_rt5_e3.json")
    out = {}
    for name in [k for k in A.SCENARIOS_RT5 if k.endswith("d")]:
        rr = [r for r in runs if r["scenario"] == name]
        if not rr:
            continue
        b = name[:-1]
        dl = deadline_true(b)
        row = {"first_rule_counts_full": summ[name]["first_rule_counts"], "deadline_static_min": summ[name]["deadline_min"],
               "rules_after_start": summ[name]["rules_after_start"]}
        stacks = dict(E.STACKS)
        for st in ("full", "device", "command-only", "observer", "TD", "T1", "residual (rack)"):
            s = summ[name][st]
            row[st] = dict(detected=s["detected"], store_attacks=s["store_attacks"], within_static=s["within_deadline"],
                           harmed=s["harmed_stores"], viol_le_alarm=s["violation_at_or_before_alarm"],
                           margin_min=s["margin_min_min"], det_median_min=s["det_min_median"])
            # true-state deadline compliance (same plant and timing as the base scenario)
            w, n = 0, 0
            for r in rr:
                for sto, t0 in r["start"].items():
                    f = E.first(r["alarms"], t0, sto, stacks[st])
                    if f is None or (r["seed"], sto) not in dl:
                        continue
                    hs = r["hs"].get(sto, t0)
                    n += 1
                    w += max(f[0], hs) - hs <= 60 * dl[(r["seed"], sto)]
            row[st]["within_true_state"] = w
            bs = base[b][st]
            row[st]["base_gateway_mediated"] = dict(detected=bs["detected"], within_static=bs["within_deadline"],
                                                    viol_le_alarm=bs["violation_at_or_before_alarm"], margin_min=bs["margin_min_min"])
        for k, (x, g) in {"SCH_G60_tuned": (X["G60"], 60), "SCH_X0": (0, 60)}.items():
            row[k] = stack_stats(rr, lambda q: q == "SCH", lambda r, x=x, g=g: sch_alarms(r, x, g))
            row["full_with_" + k] = stack_stats(rr, lambda q: E.STACKS["full"](q) or q == "SCH", lambda r, x=x, g=g: sch_alarms(r, x, g))
        row["base_first_rule_counts_full"] = base[b]["first_rule_counts"]
        row["true_state_deadline_min"] = dict(min=min(dl.values()), max=max(dl.values())) if dl else None
        out[name] = row
    return out


def e5(runs):
    summ = load("eval_summary_rt5_e5.json")
    ideal = load("eval_summary_cm_check.json")
    out = {"thresholds": load("rt5_tuning.json")["p1"], "attacks": {}, "benign": {}}
    p1, p1c = (lambda q: q == "P1"), (lambda q: q == "P1C")
    for name in ("A3pS1", "A3pS1v", "A3pS", "A3pR", "A3n1", "A3n1v"):
        rr = [r for r in runs if r["scenario"] == name]
        if not rr:
            continue
        row = {"P1_retuned": stack_stats(rr, p1), "P1C_calibrated": stack_stats(rr, p1c),
               "full_plus_P1": stack_stats(rr, lambda q: E.STACKS["full"](q) or q == "P1"),
               "full_plus_P1C": stack_stats(rr, lambda q: E.STACKS["full"](q) or q == "P1C"),
               "full": stack_stats(rr, E.STACKS["full"])}
        if name in ideal:
            s = ideal[name]["probe check"]
            row["P1_ideal_probe_cm_check"] = dict(detected=s["detected"], store_attacks=s["store_attacks"],
                                                  viol_le_alarm=s["violation_at_or_before_alarm"], margin_min=s["margin_min_min"],
                                                  det_median_min=s["det_min_median"])
        out["attacks"][name] = row
    n0 = [r for r in runs if r["scenario"] == "N0"]
    fa = lambda rule: [(a, r["seed"]) for r in n0 for a in r["alarms"] if a[2] == rule and a[1] is not None and a[1] >= E.WARMUP]
    out["N0"] = dict(runs=len(n0), P1_alarms=len(fa("P1")), P1C_alarms=len(fa("P1C")), by_rule=summ["N0"]["by_rule"],
                     ideal_probe_cm_check_by_rule=ideal["N0"]["by_rule"],
                     p1_stat_max_eval=dict(P1=max(v[0] for r in n0 for v in r["rt5"]["p1_stat"].values()),
                                           P1C=max(v[1] for r in n0 for v in r["rt5"]["p1_stat"].values())))
    for name in ("B1", "B2", "B3", "B4", "B5", "B6", "B7"):
        rr = [r for r in runs if r["scenario"] == name]
        out["benign"][name] = benign_stats(rr)
    return out


def e6(tag, runs):
    summ = load(f"eval_summary_{tag}.json")
    base = load("eval_summary.json")
    m3 = load("eval_summary_rt4_m3.json")
    out = {"N0": None, "attacks": {}, "benign": {}}
    n0 = [r for r in runs if r["scenario"] == "N0"]
    if n0:
        viol = [(r["seed"], u) for r in n0 for u in r["rt5"]["violation_after_warmup"]]
        unexpl = sum(1 for r in n0 for v in r["rt5"]["unexplained"].values() if v["first"] >= E.WARMUP)
        al = [a for r in n0 for a in r["alarms"] if a[1] is not None and a[1] >= E.WARMUP]
        per_run = defaultdict(set)
        for r in n0:
            for a in r["alarms"]:
                if a[1] is not None and a[1] >= E.WARMUP:
                    per_run[a[2]].add((r["seed"], a[3]))
        out["N0"] = dict(summary=summ["N0"], units_violating=len(viol), violating_units=viol,
                         stores_with_violation=len({(s, u.split("/")[0]) for s, u in viol}),
                         store_runs_with_alarm_by_rule={k: len(v) for k, v in sorted(per_run.items())},
                         unexplained_units=unexpl,
                         food_max_minus_limit_max=dict(dc=max(v for r in n0 for u, v in r["rt5"]["food_max_minus_limit"].items() if "/dc" in u),
                                                       fr=max(v for r in n0 for u, v in r["rt5"]["food_max_minus_limit"].items() if "/fr" in u)))
        # false alarms: alarms of a store-run without a violation in that store
        vs = {(s, u.split("/")[0]) for s, u in viol}
        out["N0"]["false_alarm_store_runs_by_rule"] = {k: sum(1 for x in v if x not in vs) for k, v in sorted(per_run.items())}
    for name in [k for k in summ if k not in ("N0", "_meta")]:
        if not summ[name]["attack"]:
            out["benign"][name] = dict(rules_after_start=summ[name]["rules_after_start"],
                                       matched_rules_after_start=base[name]["rules_after_start"],
                                       benign=benign_stats([r for r in runs if r["scenario"] == name]))
            continue
        ref = m3 if name in m3 else base
        row = {}
        for st in ("full", "observer", "device", "command-only", "residual (rack)", "residual (dedicated)", "TD", "T1"):
            a, b = summ[name][st], ref[name][st]
            row[st] = {k: dict(detected=x["detected"], store_attacks=x["store_attacks"], harmed=x["harmed_stores"],
                               viol_le_alarm=x["violation_at_or_before_alarm"], margin_min=x["margin_min_min"],
                               det_median_min=x["det_min_median"],
                               margin_median=round(float(np.median(x["margins"])), 1) if x["margins"] else None)
                       for k, x in (("disturbed", a), ("matched", b))}
        rr = [r for r in runs if r["scenario"] == name]
        vu = [(d.get("obs"), d["harm"]) for r in rr for u, d in r.get("unit_first", {}).items() if d.get("harm") is not None]
        row["per_violated_unit_observer"] = dict(n=len(vu), without_prior_alarm=sum(1 for o, h in vu if o is None or o >= h),
                                                 min_margin=round(min((h - o) / 60 for o, h in vu if o is not None), 1) if any(o is not None for o, h in vu) else None)
        row["first_rule_counts"] = dict(disturbed=summ[name]["first_rule_counts"], matched=ref[name]["first_rule_counts"])
        out["attacks"][name] = row
    return out


def main():
    X = {k[1:]: v["X_min"] for k, v in load("rt5_tuning.json")["sch"].items() if k.startswith("G")}
    X = {"G0": X["0"], "G60": X["60"]}
    out = {"_note": __doc__.split("\n\n")[0], "sch_X_min": X}
    r12 = load("eval_runs_rt5_e12.json")
    out["E1"] = e1(r12, X)
    out["E2"] = e2(r12 + (load("eval_runs_rt5_e3.json") if (RES / "eval_runs_rt5_e3.json").exists() else []), X)
    if (RES / "eval_runs_rt5_e3.json").exists():
        out["E3"] = e3(load("eval_runs_rt5_e3.json"), X)
    if (RES / "eval_runs_rt5_e5.json").exists():
        out["E5"] = e5(load("eval_runs_rt5_e5.json"))
    for tag in ("rt5_e6m", "rt5_e6h"):
        if (RES / f"eval_runs_{tag}.json").exists():
            out["E6_" + tag[-3:]] = e6(tag, load(f"eval_runs_{tag}.json"))
    (RES / "compare_rt5.json").write_text(json.dumps(out, indent=1, default=str))
    print("written compare_rt5.json")


if __name__ == "__main__":
    main()
