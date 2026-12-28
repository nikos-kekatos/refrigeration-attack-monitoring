"""Results on the other installations and start times (plan: ../results/INSTALLATIONS_PLAN_2026-12-25.md).
Counts follow tier_deadline.py. The stack 'full without D2' leaves out the cooling-response rule, which raises false alarms
under disturbances. python compare_inst.py [part ...] -> ../results/compare_inst.json
"""
import json, sys
from collections import defaultdict
import numpy as np
import attacks as A
import evaluate as E
import tier_deadline as T

RES = E.RES
PARTS = {"I1": ("eval_runs.json", "reach_tth.json"), "I2": ("eval_runs_inst_I2.json", "reach_tth_I2.json"),
         "I3": ("eval_runs_inst_I3.json", "reach_tth_I3.json"), "I2u": ("eval_runs_inst_I2u.json", "reach_tth_I2.json"),
         "I4": ("eval_runs_inst_I4.json", "reach_tth_I4.json"),
         "onset": ("eval_runs_inst_onset.json", "reach_tth.json"), "onset_dist": ("eval_runs_inst_onset_dist.json", "reach_tth.json"),
         "dist26": ("eval_runs_inst_dist26.json", "reach_tth.json")}
ST = dict(T.STACKS, **{"full (dedicated)": E.STACKS["full (dedicated)"],
                       "full without D2": lambda r: r != "D2" and E.STACKS["full"](r)})


def one(part):
    runs = json.loads((RES / PARTS[part][0]).read_text())
    b = {u: v["ttv_lower_bound_min"] for u, v in json.loads((RES / PARTS[part][1]).read_text()).items() if u[0] != "_"}
    bc = {u: v["ttv_lower_bound_cf_box_min"] for u, v in json.loads((RES / PARTS[part][1]).read_text()).items() if u[0] != "_"}
    out = {"runs": len(runs), "stacks": {}, "scenarios": {}, "benign": {}}
    att = [r for r in runs if A.ATTACK.get(r["scenario"])]
    for k, p in ST.items():
        tot = defaultdict(int); per = defaultdict(lambda: defaultdict(int)); marg = defaultdict(list)
        for r in att:
            for s, t0 in r["start"].items():
                hs = r["hs"].get(s, t0); h = r["harm"].get(s); f = E.first(r["alarms"], t0, s, p)
                d = None if f is None else max(f[0], hs)
                dl = min(b[u] for u in r["units"][s] if b.get(u) is not None)
                v = dict(n=1, violation=h is not None, detected=d is not None, timely=h is not None and d is not None and d < h,
                         deadline=d is not None and (d - hs) / 60 < dl)
                # violation earlier than the lower bound of the attacked units (nominal, and with the C_f box)
                if h is not None:
                    v["before_bound"] = (h - hs) / 60 < dl
                    v["before_bound_cf"] = (h - hs) / 60 < min(bc[u] for u in r["units"][s] if bc.get(u) is not None)
                for q, x in v.items():
                    tot[q] += int(x); per[r["scenario"]][q] += int(x)
                if h is not None and d is not None:
                    marg[r["scenario"]].append((h - d) / 60)
        out["stacks"][k] = dict(tot)
        if k in ("full", "full (dedicated)", "full without D2"):
            out["scenarios"][k] = {c: dict(v, margin_min=round(min(marg[c]), 1) if marg[c] else None) for c, v in per.items()}
    for c in sorted({r["scenario"] for r in runs if not A.ATTACK.get(r["scenario"])}):
        lo = E.WARMUP if c == "N0" else 26 * 3600 - 300
        rr = [r for r in runs if r["scenario"] == c]
        by = defaultdict(int); rs = 0; stores = set()
        for i, r in enumerate(rr):
            al = {(rule, s) for _t, tc, rule, s in r["alarms"] if tc is not None and tc >= lo and E.CLASS(rule) != "evidence" and rule[0] != "T"}
            rs += bool(al)
            for rule, s in al:
                by[rule] += 1; stores.add((i, s))
        out["benign"][c] = dict(runs=len(rr), runs_with_alarm=rs, store_runs_with_alarm=len(stores), store_runs_by_rule=dict(by),
                                violations=sum(bool(r["harm"]) for r in rr))
    return out


if __name__ == "__main__":
    f = RES / "compare_inst.json"
    res = {p: one(p) for p in (sys.argv[1:] or PARTS) if (RES / PARTS[p][0]).exists()}
    f.write_text(json.dumps(res, indent=1))
    for p, o in res.items():
        print("#", p, o["runs"]); [print("  ", k, v) for k, v in o["stacks"].items()]
        print("   not all timely:", {c: v for c, v in o["scenarios"]["full"].items() if v["timely"] < v["violation"]})
        print("   benign", o["benign"])
