"""Why the rack residual fails on one installation: fitted gain, load variation in the calibration window and largest CUSUM per rack.
  COLDCHAIN_INSTALL=I4 python rack_fit_check.py I4 -> ../results/rack_fit_I4.json"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import evaluate as E, observer as O, sim_store as S
KRR = (0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5)

def one(seed):
    ev, _t, meta = S.run(E.N_STORES, 30, seed=seed); rack = []; O.run_observer(ev, meta, rack=rack); d = {}
    for x in rack: d.setdefault((x["store"], x["rack"]), []).append(x)
    out = []
    for (s, k), v in d.items():
        r = [x["residual"] for x in v if x["ts"] >= O.CAL[1]]; pk = {}
        for q in KRR:
            g = m = 0.0
            for x in r: g = max(0.0, g + x - q); m = max(m, g)
            pk[str(q)] = round(float(m), 3)
        out.append(dict(seed=seed, store=s, rack=k, gain=float(v[0]["gain"]), peak=pk))
    return out

if __name__ == "__main__":
    name = sys.argv[1]; res = {}
    with ProcessPoolExecutor(4) as ex: rows = [x for o in ex.map(one, [*range(1, 11), *range(21, 26), *range(31, 51)]) for x in o]
    for k in ("mt", "lt"):
        for lab, sel in (("calibration", lambda s: 21 <= s <= 25), ("evaluation", lambda s: s < 21 or s > 25)):
            q = [x for x in rows if x["rack"] == k and sel(x["seed"])]; g = [x["gain"] for x in q]
            res[f"{k} {lab}"] = dict(n=len(q), gain=[round(min(g), 3), round(float(np.median(g)), 3), round(max(g), 3)], gain_below_half=sum(x < 0.5 for x in g),
                                     peak={s: max(x["peak"][s] for x in q) for s in q[0]["peak"]}, runs_cusum_above_1={s: sum(x["peak"][s] > 1 for x in q) for s in q[0]["peak"]},
                                     alarmed_gain_max_at_1p5=max([x["gain"] for x in q if x["peak"]["1.5"] > 1], default=None))
    json.dump(dict(summary=res, rows=rows), open(E.RES / f"rack_fit_{name}.json", "w"), indent=1)
    for k, v in res.items(): print(k, json.dumps(v))
