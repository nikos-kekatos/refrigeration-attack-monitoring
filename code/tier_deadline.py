"""Tier ablation and deadline variants computed from the stored evaluation runs (no new simulation).

Reads results/eval_runs.json and results/reach_tth*.json; detection times and counts follow evaluate.summarise.
  timely      the store has a violation and the first alarm comes strictly before it
  deadline    detection delay < smallest bound of the units that the attack touches
Deadline 'no_dc3' takes the smallest bound over the attacked units other than dc3 and leaves out store attacks that
touch only dc3. The detection times are those of the runs, so an alarm caused by dc3 still counts there.
  python tier_deadline.py -> ../results/tier_deadline.json
"""
import json
from collections import defaultdict
import numpy as np
import attacks as A
import evaluate as E

RES = E.RES
_S = lambda r: r[0] == "S" and r != "SCH"
_OBS = E.STACKS["observer"]
_D = E._DEV
_F = lambda r: r[0] == "F"
STACKS = {"device": _D, "store commands": _S, "observer": _OBS, "store": lambda r: _S(r) or _OBS(r), "fleet": _F,
          "device + store": lambda r: _D(r) or _S(r) or _OBS(r), "store + fleet": lambda r: _S(r) or _OBS(r) or _F(r),
          "device + fleet": lambda r: _D(r) or _F(r), "full": E.STACKS["full"], "T1": E.STACKS["T1"], "TD": E.STACKS["TD"]}


def main():
    runs = json.loads((RES / "eval_runs.json").read_text())
    reach = {k: v for k, v in json.loads((RES / "reach_tth.json").read_text()).items() if k[0] != "_"}
    nom = {u: v["ttv_lower_bound_min"] for u, v in reach.items()}
    dls = {"nominal": nom, "cf_box": {u: v["ttv_lower_bound_cf_box_min"] for u, v in reach.items()},
           "margin_x2": {u: v["bound_vs_margin_factor"]["2.0"] for u, v in reach.items()},
           "margin_x0": {u: v["bound_vs_margin_factor"]["0.0"] for u, v in reach.items()},
           "no_dc3": {u: b for u, b in nom.items() if u != "dc3"}, "nominal_520": nom}  # nominal_520: the attacks of no_dc3, nominal bounds
    rows = []
    for r in runs:
        if not A.ATTACK.get(r["scenario"]):
            continue
        for s, t0 in r["start"].items():
            hs = r["hs"].get(s, t0)
            det = {}
            for k, p in STACKS.items():
                f = E.first(r["alarms"], t0, s, p)
                det[k] = None if f is None else max(f[0], hs)
            rows.append(dict(sc=r["scenario"], hs=hs, harm=r["harm"].get(s), units=r["units"][s], det=det))
    out = {"_note": __doc__, "store_attacks": len(rows), "with_violation": sum(x["harm"] is not None for x in rows),
           "scenarios": len({x["sc"] for x in rows}), "stacks": {}, "deadline_n": {}, "vs_full": {}}
    timely = lambda x, k: x["harm"] is not None and x["det"][k] is not None and x["det"][k] < x["harm"]
    for k in STACKS:
        d = [x for x in rows if x["det"][k] is not None]
        o = dict(detected=len(d), timely=sum(timely(x, k) for x in rows), within={})
        for n, b in dls.items():
            ok = tot = 0
            for x in rows:
                bs = [b[u] for u in x["units"] if b.get(u) is not None]
                if not bs or (n == "nominal_520" and set(x["units"]) == {"dc3"}):
                    continue
                tot += 1
                ok += x["det"][k] is not None and (x["det"][k] - x["hs"]) / 60 < min(bs)
            o["within"][n] = ok
            out["deadline_n"][n] = tot
        o["benign"] = benign(runs, STACKS[k])
        out["stacks"][k] = o
    # contribution of a tier: configuration without it against the full hierarchy
    for tier, wo in (("device", "store + fleet"), ("store", "device + fleet"), ("fleet", "device + store")):
        gain = [(x["det"][wo] - x["det"]["full"]) / 60 for x in rows if x["det"][wo] is not None]
        lost = defaultdict(int)
        for x in rows:
            if x["det"][wo] is None and x["det"]["full"] is not None:
                lost[x["sc"]] += 1
        lt = defaultdict(int)
        for x in rows:
            if timely(x, "full") and not timely(x, wo):
                lt[x["sc"]] += 1
        out["vs_full"][tier] = dict(without=wo, detections_lost=dict(lost), timely_lost=dict(lt),
                                    earlier_n=sum(g > 0 for g in gain), n=len(gain),
                                    earlier_max_min=round(max(gain), 1),
                                    earlier_median_when_earlier=round(float(np.median([g for g in gain if g > 0])), 1)
                                    if any(g > 0 for g in gain) else None)
    (RES / "tier_deadline.json").write_text(json.dumps(out, indent=1))
    return out


def benign(runs, p):
    c = defaultdict(int)
    for r in runs:
        n = r["scenario"]
        if A.ATTACK.get(n):
            continue
        lo = E.WARMUP if n == "N0" else A.T_ATT - 300
        c[n] += any(tc is not None and tc >= lo and p(rule) for _, tc, rule, _s in r["alarms"])
    return dict(c)


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: v for k, v in o.items() if k != "_note"}, indent=None))
