"""Realistic dedicated meters and the calibrated per-unit residual (option set 1).

  python realmeter_eval.py tune   slack K_U of the calibrated per-unit residual on tuning seeds 11-13, with the rule
                                  used for K_RR (rack_tune.py): the smallest K on GRID whose largest per-unit CUSUM
                                  over normal operation (6 stores x 30 h, 11 units, after the 6-12 h calibration)
                                  stays below 0.1 H. The same statistic is reported for the calibrated residual on
                                  ideal meters and for the deployed (uncalibrated) O2 on ideal meters, for reference.
                                  Writes results/unit_tuning_realmeter.json.
  python realmeter_eval.py sens   seeds 1-10, normal operation, four meter conditions:
                                    ideal         ideal dedicated meters, deployed O2 (K_R = 0.5);
                                    ideal+cycle   the same with a daily +/-15 % COP cycle on every meter (dedicated and
                                                  rack, rack_cop_amp = unit_cop_amp = 0.15);
                                    real          realistic dedicated meters, calibrated per-unit residual (K_U);
                                    real+cycle    the same with the COP cycle on every meter;
                                  false-alarm blocks, episodes (maximal runs of consecutive alarm blocks per unit, or per
                                  rack for O2R) and units with any alarm, for the per-unit residual and for O2R; and,
                                  on seeds 1-3 as in sens_observer.py, A3n cases (of 14) detected by the per-unit
                                  residual with the median delay. Writes results/sens_realmeter.json.
O2 blocks of the deployed observer are its 5-min block updates (minute ts with ts % 300 == 0) with CUSUM > H.
"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import attacks as A

RES = Path(__file__).resolve().parent.parent / "results"
GRID = [0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.7, 1.0]
COND = {"ideal": ({}, False), "ideal+cycle": ({"unit_cop_amp": 0.15, "rack_cop_amp": 0.15}, False),
        "real": ({"unit_meter_real": True}, True),
        "real+cycle": ({"unit_meter_real": True, "unit_cop_amp": 0.15, "rack_cop_amp": 0.15}, True)}


def cusum_max(rows, k):
    """rows: per unit, residual r in time order; CUSUM on -r with slack k."""
    gmax, n = 0.0, 0
    for rs in rows:
        g = 0.0
        for r in rs:
            g = max(0.0, g - r - k)
            gmax = max(gmax, g)
            n += g > 1.0
    return round(gmax, 3), n


def tune_one(args):
    seed, real = args
    O.UNIT_CAL = True
    ev, tr, meta = S.run(6, 30, seed=seed, plant_kw={"unit_meter_real": True} if real else None)
    uc = []
    v = O.run_observer(ev, meta, unit=uc)
    cal = {}
    for x in uc:
        cal.setdefault((x["store"], x["unit"]), []).append(x["residual"])
    raw = {}
    if not real:  # deployed O2 on ideal meters: per-block residual (gated blocks give r = 0)
        for x in v:
            if x["ts"] % O.BLOCK == 0 and x["ts"] >= O.CAL[1]:
                raw.setdefault((x["store"], x["unit"]), []).append(x["residual"])
    gains = [x["gain"] for x in uc]
    return seed, real, list(cal.values()), list(raw.values()), (min(gains), max(gains)) if gains else None


def tune():
    jobs = [(s, r) for s in (11, 12, 13) for r in (True, False)]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(tune_one, jobs))
    out = {}
    for name, sel in (("calibrated, realistic meters", lambda r: r[1] and r[2]),
                      ("calibrated, ideal meters", lambda r: (not r[1]) and r[2]),
                      ("deployed O2 (uncalibrated), ideal meters", lambda r: (not r[1]) and r[3])):
        rows = [u for r in res for u in ((r[2] if "calibrated," in name else r[3]) if sel(r) else [])]
        tab = {}
        for K in GRID:
            g, n = cusum_max(rows, K)
            tab[str(K)] = dict(max_cusum=g, alarm_blocks=n)
        ok = [K for K in GRID if tab[str(K)]["max_cusum"] < 0.1]
        tab["_rule_K"] = min(ok) if ok else None
        out[name] = tab
        print(name, tab)
    out["_fitted_gain_range_realistic"] = [min(r[4][0] for r in res if r[1]), max(r[4][1] for r in res if r[1])]
    out["_chosen_K_U"] = out["calibrated, realistic meters"]["_rule_K"]
    out["_note"] = ("H = 1.0; tuning seeds 11-13; 6 stores x 11 units x 30 h; residual blocks of 5 min after the 6-12 h "
                    "calibration, scheduled-defrost blocks skipped; K = smallest grid value whose largest normal CUSUM "
                    "stays below 0.1 (the K_RR rule of rack_tune.py). The deployed O2 uses K_R = 0.5 (not tuned by "
                    "this rule); its row is for reference only.")
    (RES / "unit_tuning_realmeter.json").write_text(json.dumps(out, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def episodes(keys_ts):
    n, last = 0, {}
    for key, ts in sorted(keys_ts):
        if last.get(key) != ts - O.BLOCK:
            n += 1
        last[key] = ts
    return n


def sens_one(args):
    cond, seed, scen = args
    kw, cal = COND[cond]
    O.UNIT_CAL = cal
    sc = A.a3n(6) if scen == "A3n" else []
    ev, tr, meta = S.run(6, 30, seed=seed, script=sc, plant_kw=kw or None)
    uc, rk = [], []
    v = O.run_observer(ev, meta, rack=rk, unit=uc)
    if cal:
        ub = [((x["store"], x["unit"]), x["ts"]) for x in uc if x["alarm"]]
    else:
        ub = [((x["store"], x["unit"]), x["ts"]) for x in v if x["ts"] % O.BLOCK == 0 and x["energy_alarm"]
              and x["ts"] >= 6 * 3600]
    rb = [((x["store"], x["rack"]), x["ts"]) for x in rk if x["alarm"]]
    if scen == "N0":
        return cond, seed, scen, dict(unit_blocks=len(ub), unit_episodes=episodes(ub), units=len({k for k, _ in ub}),
                                      rack_blocks=len(rb), rack_episodes=episodes(rb))
    d = {}
    for (s, u), ts in sorted(ub, key=lambda x: x[1]):
        if ts >= A.T_ATT and s in ("s001", "s002") and u.startswith("dc"):
            d.setdefault((s, u), (ts - A.T_ATT) / 60)
    return cond, seed, scen, dict(a3n_detected=len(d), delays=sorted(d.values()))


def sens():
    jobs = [(c, s, "N0") for c in COND for s in range(1, 11)] + [(c, s, "A3n") for c in COND for s in (1, 2, 3)]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(sens_one, jobs))
    out = {}
    for c in COND:
        n0 = [o for cc, s, sc, o in res if cc == c and sc == "N0"]
        a = [o for cc, s, sc, o in res if cc == c and sc == "A3n"]
        dl = [x for o in a for x in o["delays"]]
        out[c] = dict(unit_residual="calibrated per-unit (K_U = %s)" % O.K_U if COND[c][1] else "deployed O2 (K_R = 0.5)",
                      fa_unit_blocks=sum(o["unit_blocks"] for o in n0), fa_unit_episodes=sum(o["unit_episodes"] for o in n0),
                      fa_units=sum(o["units"] for o in n0), fa_rack_blocks=sum(o["rack_blocks"] for o in n0),
                      fa_rack_episodes=sum(o["rack_episodes"] for o in n0), n0_seeds=len(n0),
                      a3n_detected=f"{sum(o['a3n_detected'] for o in a)}/{14 * len(a)}",
                      a3n_delay_median=round(float(np.median(dl)), 1) if dl else None,
                      a3n_delay_max=round(float(np.max(dl)), 1) if dl else None, a3n_seeds=len(a))
        print(c, out[c])
    out["_note"] = ("normal operation over seeds 1-10 (1,440 store-hours after warm-up); A3n over seeds 1-3; cycle = "
                    "daily +/-15 % COP cycle on the dedicated and the rack meters (phase of the store indoor temperature)")
    (RES / "sens_realmeter.json").write_text(json.dumps(out, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    {"tune": tune, "sens": sens}[sys.argv[1]]()
