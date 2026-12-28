"""rt4 (robustness study): collect the numbers of the rt4 runs next to their dc3 / constant-COP / default
counterparts into ../results/compare_rt4.json (every entry names its source file and key)."""
import json
from pathlib import Path
import numpy as np

RES = Path(__file__).resolve().parent.parent / "results"
KEYS = ("store_attacks", "detected", "det_min_median", "det_min_max", "within_deadline", "harmed_stores",
        "violation_at_or_before_alarm", "violated_never_detected", "margin_min_min")
ST_M1 = ("full", "full (dedicated)", "observer", "observer (dedicated)", "residual (rack)", "residual (dedicated)",
         "device", "command-only", "T1", "TD")
ST_M2 = ("residual (rack)", "residual (dedicated)", "observer", "observer (dedicated)", "full", "full (dedicated)")
ST_M3 = ("full", "full (dedicated)", "observer", "residual (rack)", "device", "store-cmd", "fleet", "command-only",
         "T1", "TD")


def load(tag):
    p = RES / (f"eval_summary_{tag}.json" if tag else "eval_summary.json")
    return json.loads(p.read_text()) if p.exists() else None


def row(summ, name, stacks, file):
    if summ is None or summ.get(name) is None:
        return None
    r = summ[name]
    out = dict(source=f"{file}[{name}]", deadline_min=r.get("deadline_min"), first_rule_counts=r.get("first_rule_counts"))
    for st in stacks:
        if st in r:
            out[st] = {k: r[st][k] for k in KEYS}
    return out


def first_src(name, cands):
    for tag in cands:
        s = load(tag)
        if s is not None and s.get(name) is not None:
            return s, (f"eval_summary_{tag}.json" if tag else "eval_summary.json")
    return None, None


def main():
    out = {}
    # M1(b): dc4 vs dc3
    m1b = {}
    for meter, tag4, cands3 in (("ideal", "rt4_dc4", ("", "valve", "a3ps1")), ("real", "rt4_dc4_real", ("realmeter", "a3ps1_real"))):
        s4 = load(tag4)
        if s4 is None:
            continue
        for name in [k for k in s4 if not k.startswith("_") and k != "N0" and s4[k]]:
            s3, f3 = first_src(name, cands3)
            m1b[f"{meter}:{name}"] = dict(dc4=row(s4, name, ST_M1, f"eval_summary_{tag4}.json"),
                                         dc3=row(s3, name, ST_M1, f3) if s3 else None)
    out["M1b_dc4_vs_dc3"] = m1b
    # M2: cycle + retuned slacks vs constant COP
    m2 = {}
    for meter, tagc, taga, cands in (("ideal", "rt4_m2_ideal", "rt4_m2_ideal_adapt", ("", "valve", "a3ps", "a3ps1")),
                                     ("real", "rt4_m2_real", "rt4_m2_real_adapt", ("realmeter", "a3ps1_real", "rt4_m2_real_const"))):
        sc, sa = load(tagc), load(taga)
        if sc is None:
            continue
        for name in [k for k in sc if not k.startswith("_") and k != "N0" and sc[k]]:
            s0, f0 = first_src(name, cands)
            m2[f"{meter}:{name}"] = dict(constant=row(s0, name, ST_M2, f0) if s0 else None,
                                        cycle_attacker_old_slacks=row(sc, name, ST_M2, f"eval_summary_{tagc}.json"),
                                        cycle_attacker_retuned_slacks=row(sa, name, ST_M2, f"eval_summary_{taga}.json") if sa else None)
        m2[f"{meter}:N0"] = dict(cycle=dict(source=f"eval_summary_{tagc}.json[N0]", **(sc.get("N0") or {})),
                                 constant=dict(source=("eval_summary.json[N0]" if meter == "ideal" else "eval_summary_realmeter.json[N0]"),
                                               **((load("") if meter == "ideal" else load("realmeter")).get("N0") or {})))
        m2[f"{meter}:_options"] = sc["_meta"]["options"]
    out["M2_cycle"] = m2
    # M3: observer-aware and staged attackers, with per-unit observer alarm vs violation
    s = load("rt4_m3")
    if s is not None:
        m3 = {name: row(s, name, ST_M3, "eval_summary_rt4_m3.json") for name in s if not name.startswith("_") and s[name]}
        m3["A2cK (default run, for comparison)"] = row(load(""), "A2cK", ST_M3, "eval_summary.json")
        runs = json.loads((RES / "eval_runs_rt4_m3.json").read_text())
        units = {}
        for r in runs:
            for u, d in r.get("unit_first", {}).items():
                if not u.startswith("s001/dc") or d["harm"] is None:
                    continue
                units.setdefault(r["scenario"], []).append(dict(seed=r["seed"], unit=u, obs=d["obs"], harm=d["harm"],
                                                                margin_min=None if d["obs"] is None else (d["harm"] - d["obs"]) / 60))
        per = {}
        for name, L in units.items():
            m = [x["margin_min"] for x in L if x["margin_min"] is not None]
            per[name] = dict(source="eval_runs_rt4_m3.json[unit_first]", violated_units=len(L),
                             violated_without_prior_observer_alarm=sum(1 for x in L if x["obs"] is None or x["obs"] >= x["harm"]),
                             observer_margin_min_min=min(m) if m else None,
                             observer_margin_min_median=float(np.median(m)) if m else None, units=L)
        m3["_per_unit_observer_vs_violation"] = per
        out["M3"] = m3
    (RES / "compare_rt4.json").write_text(json.dumps(out, indent=1))
    print("written", list(out))


if __name__ == "__main__":
    main()
