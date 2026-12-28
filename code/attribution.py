"""Alarms that the attack did not cause (no simulation). Every attacked run is compared with the attack-free run of the same
condition and seed, which has the same alarms until the attack starts (checked here).

An alarm of a rule at a store at time t is attributed to the attack only if the attack-free run raises no alarm of this rule at
this store from ACTIVE s before the attack until t. This leaves out alarms in progress at the start of the attack and alarms that
normal operation would have raised by then. It is conservative, because a rule is identified per store and not per unit.
'active only' leaves out only the rules in alarm in the ACTIVE s before the attack.
python attribution.py -> ../results/attribution.json
"""
import json
from collections import defaultdict
import attacks as A, compare_inst as C, evaluate as E

ACTIVE = 600  # s, window of the cooling-response rule and two blocks of the energy residuals
N0 = {"onset": "eval_runs_inst_onset_n0.json", "onset_dist": "eval_runs_inst_onset_dist_n0.json"}
ST = {"rack": E.STACKS["full"], "unit": E.STACKS["full (dedicated)"], "device": C.T.STACKS["device"], "store": C.T.STACKS["store"]}


WINDOWS = (0, 300, 600, 1800)  # s, sensitivity of the window


def main(name="attribution.json"):
    out = {"_note": __doc__}
    for p, (fr, fb) in C.PARTS.items():
        runs = json.loads((C.RES / fr).read_text())
        if p in N0 and not (C.RES / N0[p]).exists(): print("missing", N0[p]); continue
        ben = {r["seed"]: r for r in (json.loads((C.RES / N0[p]).read_text()) if p in N0 else runs) if r["scenario"] == "N0"}
        b = {u: v["ttv_lower_bound_min"] for u, v in json.loads((C.RES / fb).read_text()).items() if u[0] != "_"}
        T = {k: defaultdict(int) for k in ST}; per = {k: defaultdict(lambda: [0, 0, 0]) for k in ST}; same = n = 0; rules = defaultdict(int)
        for r in runs:
            if not A.ATTACK.get(r["scenario"]): continue
            tw = ben[r["seed"]]; t00 = min(r["start"].values())
            cut = lambda q: sorted(map(tuple, (a for a in q["alarms"] if a[0] < t00)))
            n += 1; same += cut(r) == cut(tw)
            bt = defaultdict(list)
            for tl, _c, rule, s in tw["alarms"]: bt[rule, s].append(tl)
            for s, t0 in r["start"].items():
                hs, h = r["hs"].get(s, t0), r["harm"].get(s)
                dl = min(b[u] for u in r["units"][s] if b.get(u) is not None)
                for k, q in ST.items():
                    al = [a for a in r["alarms"] if a[1] is not None and a[1] >= t0 and a[3] in (s, "fleet") and q(a[2])]
                    act = {x for x, L in bt.items() if any(t0 - ACTIVE <= t < t0 for t in L)}
                    F = {"all": al, "active only": [a for a in al if (a[2], a[3]) not in act],
                         "attributed": [a for a in al if not any(t0 - ACTIVE <= t <= a[0] for t in bt.get((a[2], a[3]), ()))]}
                    for w in WINDOWS:
                        L = [a for a in al if not any(t0 - w <= t <= a[0] for t in bt.get((a[2], a[3]), ()))]
                        f = min(L, key=lambda a: a[1], default=None); T[k][f"window {w // 60} min timely"] += h is not None and f is not None and max(f[1], hs) < h
                    for m, L in F.items():
                        f = min(L, key=lambda a: a[1], default=None); d = None if f is None else max(f[1], hs)
                        T[k][m + " detected"] += d is not None
                        ok = h is not None and d is not None and d < h; T[k][m + " timely"] += ok
                        T[k][m + " deadline"] += d is not None and (d - hs) / 60 <= dl
                        T[k][m + " deadline strict"] += d is not None and (d - hs) / 60 < dl
                        if m == "attributed": per[k][r["scenario"]][1] += ok
                        if m == "all": per[k][r["scenario"]][0] += ok; per[k][r["scenario"]][2] += h is not None
                        if m == "all" and k == "rack" and f and (f[2], f[3]) in act: rules[f[2]] += 1
        fa = {k: len({(i, a[3]) for i, r in ben.items() for a in r["alarms"] if a[1] is not None and a[1] >= E.WARMUP
                      and E.CLASS(a[2]) != "evidence" and q(a[2])}) for k, q in ST.items()}
        out[p] = dict(attack_runs=n, same_before_attack=same, counts={k: dict(v) for k, v in T.items()}, first_alarm_rule_active=dict(rules),
                      normal_store_runs_with_alarm=fa, scenarios_all_attributed_violation={k: {c: v for c, v in w.items() if v[2]} for k, w in per.items()})
        print(p, f"same {same}/{n}", "false", fa["rack"], fa["unit"], "active first", dict(rules))
        for k in ("rack", "unit"): print("   ", k, {m: [T[k][m + " " + x] for x in ("detected", "timely", "deadline", "deadline strict")] for m in ("all", "active only", "attributed")})
        print("    windows", {k: [T[k][f"window {w // 60} min timely"] for w in WINDOWS] for k in ("rack", "unit")})
        print("    changed", {c: v for c, v in per["rack"].items() if v[0] != v[1]}, "| unit", {c: v for c, v in per["unit"].items() if v[0] != v[1]})
    (C.RES / name).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
