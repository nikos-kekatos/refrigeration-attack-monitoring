"""rt4, robustness study: energy-residual slacks under the daily efficiency (COP) cycle (2026-11-16).

  python m2_cycle.py tune   tuning seeds 11-13, 6 stores x 30 h of normal operation, with the daily +/-15 % COP cycle on
                            every meter (unit_cop_amp = rack_cop_amp = 0.15, the option of realmeter_eval.py) and, for
                            reference, without it. For each residual the rule (rack_tune.py, realmeter_eval.py):
                            the smallest slack K on GRID whose largest normal CUSUM stays below 0.1 (H = 1). Residuals:
                              O2      deployed per-unit residual, idealised dedicated meters; its 5-min block residuals as
                                      the observer computes them (gated blocks r = 0); CUSUM from the first block after the
                                      6 h warm-up, as deployed (key 'O2'), and from 12 h as in realmeter_eval.py ('O2_from12h');
                              O2cal   calibrated per-unit residual, realistic dedicated meters (UNIT_CAL), after the 6-12 h
                                      calibration;
                              O2R     rack residual, after the 6-12 h calibration (rack meters; the same with ideal and
                                      realistic dedicated meters, checked).
                            The block residuals do not depend on K, so every K of GRID is evaluated on the same runs.
                            Writes ../results/m2_tuning_rt4.json (with the hidden-heat budgets slack x normaliser of dc3
                            and dc4 at the old and the retuned slacks).
  python m2_cycle.py fa     evaluation seeds 1-10, normal operation, with the cycle: false-alarm blocks, episodes (maximal
                            runs of consecutive alarm blocks per unit or rack) and units, for O2 and O2R (ideal meters) and
                            O2cal and O2R (realistic meters), at the old slacks (K_R = 0.5, K_U = 0.7, K_RR = 0.15) and the
                            retuned ones; the old-slack counts reproduce results/sens_realmeter.json. Writes
                            ../results/m2_fa_rt4.json.
"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import attacks as A

RES = Path(__file__).resolve().parent.parent / "results"
GRID = [0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.7, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0]
CYC = {"unit_cop_amp": 0.15, "rack_cop_amp": 0.15}
COND = {"ideal": ({}, False), "real": ({"unit_meter_real": True}, True),
        "ideal+cycle": (dict(CYC), False), "real+cycle": (dict(CYC, unit_meter_real=True), True)}
OLD = dict(K_R=0.5, K_U=0.7, K_RR=0.15)


def series(cond, seed):
    """Residual series per unit (O2 or O2cal) and per rack (O2R): {key: [(ts, r), ...]}."""
    kw, cal = COND[cond]
    O.UNIT_CAL = cal
    ev, tr, meta = S.run(6, 30, seed=seed, plant_kw=kw or None)
    uc, rk = [], []
    v = O.run_observer(ev, meta, rack=rk, unit=uc)
    unit = {}
    if cal:
        for x in uc:
            unit.setdefault(f'{x["store"]}/{x["unit"]}', []).append((x["ts"], x["residual"]))
    else:
        for x in v:
            # the observer leaves O2's CUSUM unchanged on gated blocks (scheduled-defrost window or < 10 samples),
            # which report r = 0 exactly; they are skipped here so that the recomputed CUSUM equals the observer's
            if x["ts"] % O.BLOCK == 0 and x["residual"] != 0.0:
                unit.setdefault(f'{x["store"]}/{x["unit"]}', []).append((x["ts"], x["residual"]))
    rack = {}
    for x in rk:
        rack.setdefault(f'{x["store"]}/{x["rack"]}', []).append((x["ts"], x["residual"]))
    return unit, rack


def cusum(rows, k, sign, t_from=0):
    """rows: {key: [(ts, r)]}; sign -1: g = max(0, g - r - k) (per-unit residuals), +1: g = max(0, g + r - k) (O2R).
    Returns largest CUSUM, alarm blocks (ts, key), all blocks counted from t_from."""
    gmax, al = 0.0, []
    for key, rs in rows.items():
        g = 0.0
        for ts, r in rs:
            if ts < t_from:
                continue
            g = max(0.0, g + sign * r - k)
            gmax = max(gmax, g)
            if g > 1.0:
                al.append((key, ts))
    return round(gmax, 3), al


def episodes(al):
    n, last = 0, {}
    for key, ts in sorted(al):
        if last.get(key) != ts - O.BLOCK:
            n += 1
        last[key] = ts
    return n


def tune_one(args):
    cond, seed = args
    return cond, seed, series(cond, seed)


def rule(tab):
    ok = [K for K in GRID if tab[str(K)]["max_cusum"] < 0.1]
    return min(ok) if ok else None


def budgets(K_R, K_U, K_RR):
    old = (A.ATTACKER_SLACKS,)
    A.ATTACKER_SLACKS = dict(K_R=K_R, K_U=K_U, K_RR=K_RR)
    out = {u: {k: round(v, 1) for k, v in A.residual_budgets(u).items()} for u in ("dc3", "dc4")}
    A.ATTACKER_SLACKS = old[0]
    return out


def tune():
    jobs = [(c, s) for c in COND for s in (11, 12, 13)]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(tune_one, jobs))
    out = {}
    for cond in COND:
        rr = [r for c, s, r in res if c == cond]
        unit = {f"{i}:{k}": v for i, r in enumerate(rr) for k, v in r[0].items()}
        rack = {f"{i}:{k}": v for i, r in enumerate(rr) for k, v in r[1].items()}
        d = {}
        if COND[cond][1]:
            d["O2cal"] = {str(K): dict(zip(("max_cusum", "alarm_blocks"), (lambda g, a: (g, len(a)))(*cusum(unit, K, -1)))) for K in GRID}
        else:
            d["O2"] = {str(K): dict(zip(("max_cusum", "alarm_blocks"), (lambda g, a: (g, len(a)))(*cusum(unit, K, -1)))) for K in GRID}
            d["O2_from12h"] = {str(K): dict(zip(("max_cusum", "alarm_blocks"), (lambda g, a: (g, len(a)))(*cusum(unit, K, -1, O.CAL[1])))) for K in GRID}
        d["O2R"] = {str(K): dict(zip(("max_cusum", "alarm_blocks"), (lambda g, a: (g, len(a)))(*cusum(rack, K, +1)))) for K in GRID}
        for k in list(d):
            d[k]["_rule_K"] = rule(d[k])
        out[cond] = d
        print(cond, {k: d[k]["_rule_K"] for k in d}, flush=True)
    rack_same = all(json.dumps(r1[1]) == json.dumps(r2[1]) for c1, s1, r1 in res for c2, s2, r2 in res
                    if c1 == "ideal+cycle" and c2 == "real+cycle" and s1 == s2)
    ch = dict(K_R=out["ideal+cycle"]["O2"]["_rule_K"], K_U=out["real+cycle"]["O2cal"]["_rule_K"],
              K_RR=out["ideal+cycle"]["O2R"]["_rule_K"])
    out["_rack_residual_same_ideal_vs_real_meters"] = rack_same
    out["_chosen_cycle"] = ch
    out["_constant_rule"] = dict(K_R=out["ideal"]["O2"]["_rule_K"], K_U=out["real"]["O2cal"]["_rule_K"],
                                 K_RR=out["ideal"]["O2R"]["_rule_K"])
    out["_deployed_constant"] = OLD
    if all(v is not None for v in ch.values()):
        out["_budgets_W"] = dict(old=budgets(**OLD), cycle_retuned=budgets(**ch))
    out["_note"] = ("H = 1.0; tuning seeds 11-13; 6 stores x 30 h normal operation; cycle = daily +/-15 % COP cycle on the "
                    "dedicated and rack meters; rule: smallest K on GRID with largest normal CUSUM < 0.1. The deployed O2 "
                    "slack K_R = 0.5 was not set by this rule (the rule gives the 'ideal' row).")
    (RES / "m2_tuning_rt4.json").write_text(json.dumps(out, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def fa_one(args):
    cond, seed = args
    return cond, seed, series(cond, seed)


def fa():
    tun = json.loads((RES / "m2_tuning_rt4.json").read_text())["_chosen_cycle"]
    jobs = [(c, s) for c in ("ideal+cycle", "real+cycle") for s in range(1, 11)]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(fa_one, jobs))
    out = {}
    for cond in ("ideal+cycle", "real+cycle"):
        kname = "K_U" if COND[cond][1] else "K_R"
        rr = [(s, r) for c, s, r in res if c == cond]
        for label, ks in (("old", OLD), ("retuned", tun)):
            ub = [(f"{s}:{k}", ts) for s, r in rr for k, ts in cusum(r[0], ks[kname], -1)[1]]
            rb = [(f"{s}:{k}", ts) for s, r in rr for k, ts in cusum(r[1], ks["K_RR"], +1)[1]]
            out[f"{cond}, {label} slacks"] = dict(unit_residual=("O2cal" if COND[cond][1] else "O2") + f" (K = {ks[kname]})",
                                                  rack_K=ks["K_RR"], fa_unit_blocks=len(ub), fa_unit_episodes=episodes(ub),
                                                  fa_units=len({k for k, _ in ub}), fa_rack_blocks=len(rb),
                                                  fa_rack_episodes=episodes(rb), seeds=len(rr))
            print(cond, label, out[f"{cond}, {label} slacks"], flush=True)
    out["_note"] = ("evaluation seeds 1-10, normal operation (1,440 store-hours after the warm-up), cycle on every meter; "
                    "per-unit blocks counted from the warm-up (O2) or from the end of the calibration (O2cal), rack "
                    "blocks after the calibration; the old-slack rows should equal results/sens_realmeter.json")
    (RES / "m2_fa_rt4.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"tune": tune, "fa": fa}[sys.argv[1]]()
