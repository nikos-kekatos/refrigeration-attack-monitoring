"""option group 7: O2R with and without the store-temperature efficiency correction (observer.RACK_AMBIENT).

For seeds 1-10 and the plant conditions 'nominal' and 'rack COP daily +/-15 %', simulate 6 stores x 30 h with the
gateway's store-temperature sensor emitted (sim_store emit_ambient; the plant and every other stream are
unchanged) for N0 (no attack), A3n, A3n1 and A3pR, and run the rack residual twice (correction off / on):
  N0      rack alarm blocks and episodes after calibration;
  attacks per attacked store (s001, s002): first O-RACK alarm after the attack start, first product-limit
          violation of the store (truth), margin = violation - alarm (min), late = violation at or before the
          alarm or no alarm.
Writes results/rack_ambient_eval.json.
  python rack_ambient_eval.py [--jobs 4]
"""
import argparse, json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import attacks as A
from sens_observer import episodes

RES = Path(__file__).resolve().parent.parent / "results"
LIM = {"dc": 7.0, "fr": -15.0}
COND = {"nominal": {}, "rack COP daily +/-15 %": {"rack_cop_amp": 0.15}}
SCEN = {"N0": lambda n: [], "A3n": A.a3n, "A3n1": A.a3n1, "A3pR": A.a3pr}


def one(args):
    cond, name, seed = args
    ev, tr, meta = S.run(6, 30, seed=seed, script=SCEN[name](6), plant_kw=dict(COND[cond], emit_ambient=True))
    F = np.array(tr["t_foods"]); lim = np.array([LIM[k] for k in meta["kind"]])
    harm = {}
    for i, u in enumerate(meta["units"]):
        s = u.split("/")[0]
        k = np.where(F[:, i] >= lim[i])[0]
        k = k[(k + 1) * 60 >= A.T_ATT]
        if len(k):
            harm[s] = min(harm.get(s, 1e18), int((k[0] + 1) * 60))
    out = {}
    for corr in (False, True):
        O.RACK_AMBIENT = corr
        rk = []
        O.run_observer(ev, meta, rack=rk)
        o = dict(blocks=int(sum(x["alarm"] for x in rk)), episodes=episodes(rk))
        if name != "N0":
            st = {}
            for s in ("s001", "s002"):
                al = [x["ts"] for x in rk if x["store"] == s and x["alarm"] and x["ts"] >= A.T_ATT]
                fa = min(al) if al else None
                h = harm.get(s)
                st[s] = dict(alarm_min=None if fa is None else (fa - A.T_ATT) / 60,
                             harm_min=None if h is None else (h - A.T_ATT) / 60,
                             margin_min=None if (fa is None or h is None) else (h - fa) / 60,
                             late=bool(h is not None and (fa is None or h <= fa)))
            o["stores"] = st
            o["blocks_before_attack"] = int(sum(x["alarm"] for x in rk if x["ts"] < A.T_ATT))
        out["on" if corr else "off"] = o
    return cond, name, seed, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(1, 11)))
    a = ap.parse_args()
    jobs = [(c, n, s) for c in COND for n in SCEN for s in a.seeds]
    with ProcessPoolExecutor(a.jobs) as ex:
        res = list(ex.map(one, jobs))
    summ = {"_runs": [dict(cond=c, scenario=n, seed=s, **o) for c, n, s, o in res]}
    for c in COND:
        for n in SCEN:
            for mode in ("off", "on"):
                rr = [o[mode] for cc, nn, s, o in res if cc == c and nn == n]
                row = dict(runs=len(rr), alarm_blocks=sum(o["blocks"] for o in rr),
                           alarm_episodes=sum(o["episodes"] for o in rr))
                if n != "N0":
                    st = [v for o in rr for v in o["stores"].values()]
                    det = [v for v in st if v["alarm_min"] is not None]
                    mg = [v["margin_min"] for v in st if v["margin_min"] is not None]
                    row.update(store_attacks=len(st), detected=len(det),
                               harmed=sum(v["harm_min"] is not None for v in st),
                               violation_at_or_before_alarm=sum(v["late"] for v in st),
                               delay_median=round(float(np.median([v["alarm_min"] for v in det])), 1) if det else None,
                               margin_min=round(min(mg), 1) if mg else None,
                               margin_median=round(float(np.median(mg)), 1) if mg else None,
                               blocks_before_attack=sum(o["blocks_before_attack"] for o in rr))
                summ[f"{c} | {n} | {mode}"] = row
                print(c, n, mode, row)
    (RES / "rack_ambient_eval.json").write_text(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
