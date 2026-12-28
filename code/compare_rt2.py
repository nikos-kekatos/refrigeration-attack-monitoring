"""option set 2: A3pS1 / A3pS1v results and the hidden-heat budgets (no simulation; reads result JSON;
writes results/compare_rt2.json).

Deployments (stacks of evaluate.py):
  per-unit, idealised   'full (dedicated)' and 'residual (dedicated)' of eval_summary_a3ps1.json (deployed O2, K_R);
  per-unit, realistic   the same stacks of eval_summary_a3ps1_real.json (--unit-meter real --k-unit 0.7: calibrated
                        per-unit residual on realistic dedicated meters);
  rack                  'full' and 'residual (rack)' of eval_summary_a3ps1.json (the rack meter is the same in both
                        runs).
Per scenario and deployment: detected k/n, late k/n (harmed stores whose first violation is not later than the first
alarm, or that have no alarm), median detection delay, margins, first rule of the full stack; alarms of any class
after the attack (policy, physical, evidence), and the time from the attack to the first violation per store
(eval_runs_<tag>.json: harm - first harmful action). Budgets: attacks.residual_budgets for every unit.
"""
import json
from pathlib import Path
import numpy as np
import attacks as A
import observer as O

RES = Path(__file__).resolve().parent.parent / "results"
L = lambda f: json.loads((RES / f).read_text()) if (RES / f).exists() else {}
KEYS = ("detected", "store_attacks", "violation_at_or_before_alarm", "harmed_stores", "violated_never_detected",
        "det_min_median", "margin_min_min", "margins", "within_deadline")


def ttv(runs, name):
    out = []
    for r in runs:
        if r["scenario"] != name:
            continue
        for s, t in r["harm"].items():
            if s in r["start"]:
                out.append(round((t - r["hs"].get(s, r["start"][s])) / 60, 1))
    return sorted(out)


def first_rules(runs, name, pred):
    """First alarm rule (any class, including evidence loss) per attacked store after the attack, or 'none'."""
    out = {}
    for r in runs:
        if r["scenario"] != name:
            continue
        for s, t0 in r["start"].items():
            al = [(tc, rule) for tl, tc, rule, ss in r["alarms"] if tc is not None and tc >= t0 and ss in (s, "fleet")
                  and pred(rule)]
            k = min(al)[1] if al else "none"
            out[k] = out.get(k, 0) + 1
    return out


def main():
    ideal, real = L("eval_summary_a3ps1.json"), L("eval_summary_a3ps1_real.json")
    ri, rr = L("eval_runs_a3ps1.json") or [], L("eval_runs_a3ps1_real.json") or []
    out = {"budgets_W": {}, "scenarios": {}}
    for u in O.NOMINAL:
        out["budgets_W"][u] = {k: round(v) for k, v in A.residual_budgets(u).items()}
    out["budgets_W"]["_by_kind"] = {
        kind: {k: [min(out["budgets_W"][u][k] for u in O.NOMINAL if O.NOMINAL[u][0] == kind),
                   max(out["budgets_W"][u][k] for u in O.NOMINAL if O.NOMINAL[u][0] == kind)]
               for k in ("O2", "O2cal", "O2R")} for kind in ("dc", "fr")}
    out["budgets_W"]["_note"] = ("hidden-heat budget = slack x normaliser: O2 K_R = %s (per-unit, idealised meters), "
                                 "O2cal K_U = %s (calibrated per-unit, realistic meters), O2R K_RR = %s x rack sum "
                                 "(all spendable on one unit); _by_kind = [min, max] over the units of each kind"
                                 % (O.K_R, O.K_U, O.K_RR))
    out["deficit_W"] = {f"{e['store']}/{e['unit']}": e["value"] for e in A.a3ps1(6) if e["cmd"] == "ctl_q"}
    for n in ("A3pS1", "A3pS1v"):
        if n not in ideal:
            continue
        row = {}
        for lab, src, st in (("per-unit idealised: full (dedicated)", ideal, "full (dedicated)"),
                             ("per-unit idealised: residual (dedicated)", ideal, "residual (dedicated)"),
                             ("per-unit realistic: full (dedicated)", real, "full (dedicated)"),
                             ("per-unit realistic: residual (dedicated)", real, "residual (dedicated)"),
                             ("rack: full", ideal, "full"), ("rack: residual (rack)", ideal, "residual (rack)"),
                             ("observer", ideal, "observer"), ("device", ideal, "device"),
                             ("command-only", ideal, "command-only"), ("T1", ideal, "T1"), ("TD", ideal, "TD")):
            x = src.get(n, {}).get(st)
            row[lab] = x and {k: x[k] for k in KEYS}
        row["first_rule_full_ideal"] = ideal[n]["first_rule_counts"]
        row["first_rule_full_real"] = real.get(n, {}).get("first_rule_counts")
        row["first_alarm_any_class_ideal"] = first_rules(ri, n, lambda r: True)
        row["first_alarm_any_class_real"] = first_rules(rr, n, lambda r: True)
        row["alarm_classes_after_start_ideal"] = ideal[n]["alarm_classes_after_start"]
        row["rules_after_start_ideal"] = ideal[n]["rules_after_start"]
        row["alarm_classes_after_start_real"] = real.get(n, {}).get("alarm_classes_after_start")
        row["rules_after_start_real"] = real.get(n, {}).get("rules_after_start")
        t = ttv(ri, n)
        row["ttv_min"] = t
        row["ttv_min_summary"] = t and dict(min=t[0], median=round(float(np.median(t)), 1), max=t[-1], n=len(t))
        row["ttv_min_real_run"] = ttv(rr, n)
        row["deadline_min"] = ideal[n]["deadline_min"]
        out["scenarios"][n] = row
        print(n, json.dumps({k: (v and {kk: v[kk] for kk in ("detected", "store_attacks", "violation_at_or_before_alarm",
                                                              "harmed_stores", "margin_min_min")})
                              for k, v in row.items() if isinstance(v, dict) and "detected" in (v or {"detected": 0})}))
        print("  ttv", row["ttv_min_summary"], "classes", row["alarm_classes_after_start_ideal"],
              row["alarm_classes_after_start_real"], "rules", row["rules_after_start_ideal"], row["rules_after_start_real"])
    print("budgets by kind", out["budgets_W"]["_by_kind"], "deficit", out["deficit_W"])
    (RES / "compare_rt2.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
