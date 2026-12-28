"""Robustness of the store-gateway observer.

Conditions: nominal; observer COP x0.8 and x1.2 (plant unchanged); actual food mass x0.5 and x2 (observer
keeps the nominal model); sensor bias +0.5 C; reading quantisation 0.1 C; rack-meter realism : a daily cycle of the rack COP of +/-15 % (in phase with the store indoor
temperature, sim_store indoor_phase; the effective COP rises when the store is warmer) and an auxiliary step of
+0.3 kW on both racks from 08:00 to 22:00 (lights, anti-sweat heaters), neither seen in calibration as such. For each condition and seeds 1-3:
  * false alarms in normal operation (6 stores x 30 h, after the 6 h warm-up): O-PUNSAT/O-UNSAT verdict
    minutes and O-ENERGY alarm minutes, and the number of units with any such alarm;
  * A3n (noisy falsification + valve held closed, 14 cases): cases (units) detected by O-ENERGY and median
    delay; stores (of 2) detected by the rack residual O-RACK;
  * A1 (fleet forced defrost): per harmed store, margin = first true temperature-limit violation minus the
    first O-PUNSAT/UNSAT of that store, over all harmed stores with an alarm (negative = late); stores whose
    violation is at or before the alarm, and stores never alarmed, are counted (the earlier version
    took the minimum over the timely stores only).
  * normal operation: rack-residual alarm blocks, and (option group 7) alarm episodes = maximal runs of consecutive
    alarm blocks per store and rack (fa_rack_episodes).
Writes results/sens_observer.json.
option group 7: --ambient emits the gateway's store-temperature sensor (sim_store emit_ambient) and turns on the O2R
ambient correction (observer.RACK_AMBIENT); writes results/sens_observer_ambient.json instead.
option set 3 (2026-11-15): conditions 'U_f x0.8', 'U_f x1.2', 'C_a x0.8', 'C_a x1.2': the observer's product-air
conductance U_f or air heat capacity C_a is the nominal value times the factor (observer.UF_SCALE / CA_SCALE), the
plant keeps the nominal value (observer parameter mismatch against the plant; it also enters O3's predicted time to
harm). Every condition, the nominal one included, already has the per-store U_l x U(0.9, 1.1) and store-temperature
(22.5-25.5 C plus a daily +/-1 C sine against the observer's 24 C) mismatch of sim_store.py.
--only C1 C2 ... runs only the named conditions and merges them into the existing output file (the other conditions
are kept as stored; the output keeps the order of COND).
"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import attacks as A

RES = Path(__file__).resolve().parent.parent / "results"
COND = {"nominal": ({}, 1.0), "COP x0.8": ({}, 0.8), "COP x1.2": ({}, 1.2),
        "food mass x0.5": ({"mcp_foods_scale": 0.5}, 1.0), "food mass x2": ({"mcp_foods_scale": 2.0}, 1.0),
        "bias +0.5 C": ({"bias": 0.5}, 1.0), "quantisation 0.1 C": ({"quant": 0.1}, 1.0),
        "rack COP daily +/-15 %": ({"rack_cop_amp": 0.15}, 1.0), "rack aux step +0.3 kW": ({"aux_step_kw": 0.3}, 1.0),
        "U_f x0.8": ({}, 1.0), "U_f x1.2": ({}, 1.0), "C_a x0.8": ({}, 1.0), "C_a x1.2": ({}, 1.0)}
OBS_SCALE = {"U_f x0.8": (0.8, 1.0), "U_f x1.2": (1.2, 1.0), "C_a x0.8": (1.0, 0.8), "C_a x1.2": (1.0, 1.2)}  # (U_f, C_a)
LIM = {"dc": 7.0, "fr": -15.0}
AMBIENT = "--ambient" in sys.argv


def episodes(rk):
    """Maximal runs of consecutive alarm blocks per (store, rack)."""
    n, last = 0, {}
    for x in sorted(rk, key=lambda x: (x["store"], x["rack"], x["ts"])):
        if not x["alarm"]:
            continue
        key = (x["store"], x["rack"])
        if last.get(key) != x["ts"] - O.BLOCK:
            n += 1
        last[key] = x["ts"]
    return n


def one(args):
    cond, seed = args
    kw, cop = COND[cond]
    O.COP_SCALE = cop
    O.UF_SCALE, O.CA_SCALE = OBS_SCALE.get(cond, (1.0, 1.0))
    if AMBIENT:
        kw = dict(kw, emit_ambient=True)
        O.RACK_AMBIENT = True
    out = {}
    ev, tr, meta = S.run(6, 30, seed=seed, plant_kw=kw)
    rk = []
    v = [x for x in O.run_observer(ev, meta, rack=rk) if x["ts"] >= 6 * 3600]
    out["fa_rack_blocks"] = sum(x["alarm"] for x in rk)
    out["fa_rack_episodes"] = episodes(rk)
    out["fa_verdict_min"] = sum(x["verdict"] in ("PUNSAT", "UNSAT") for x in v)
    out["fa_energy_min"] = sum(x["energy_alarm"] for x in v)
    out["fa_units"] = len({(x["store"], x["unit"]) for x in v if x["energy_alarm"] or x["verdict"] in ("PUNSAT", "UNSAT")})
    ev, tr, meta = S.run(6, 30, seed=seed, script=A.a3n(6), plant_kw=kw)
    rk = []
    v = O.run_observer(ev, meta, rack=rk)
    out["a3n_rack_stores"] = len({x["store"] for x in rk if x["alarm"] and x["ts"] >= A.T_ATT and x["store"] in ("s001", "s002")})
    d = {}
    for x in v:
        if x["energy_alarm"] and x["ts"] >= A.T_ATT and x["unit"].startswith("dc") and x["store"] in ("s001", "s002"):
            d.setdefault((x["store"], x["unit"]), (x["ts"] - A.T_ATT) / 60)
    out["a3n_detected"] = len(d)
    out["a3n_delays"] = sorted(d.values())
    ev, tr, meta = S.run(6, 30, seed=seed, script=A.a1(6), plant_kw=kw)
    v = O.run_observer(ev, meta)
    F = np.array(tr["t_foods"]); lim = np.array([LIM[k] for k in meta["kind"]])
    margins, late, never = [], 0, 0
    for s in meta["stores"]:
        idx = [i for i, u in enumerate(meta["units"]) if u.startswith(s + "/")]
        hk = [np.where(F[:, i] >= lim[i])[0] for i in idx]
        hk = [k[(k + 1) * 60 >= A.T_ATT] for k in hk]
        hk = [int((k[0] + 1) * 60) for k in hk if len(k)]
        if not hk:
            continue
        harm = min(hk)
        al = [x["ts"] for x in v if x["store"] == s and x["ts"] >= A.T_ATT and x["verdict"] in ("PUNSAT", "UNSAT")]
        if not al:
            late += 1; never += 1
            continue
        margins.append((harm - min(al)) / 60)
        late += harm <= min(al)
    out["a1_harmed"] = len(margins) + never
    out["a1_min_margin"] = min(margins) if margins else None
    out["a1_violation_at_or_before_alarm"] = late
    out["a1_never_alarmed"] = never
    return cond, seed, out


def main():
    only = sys.argv[sys.argv.index("--only") + 1:] if "--only" in sys.argv else None
    only = [c for c in only if not c.startswith("--")] if only else None
    if only:
        bad = [c for c in only if c not in COND]
        if bad:
            raise SystemExit(f"unknown conditions {bad}")
    conds = only or list(COND)
    jobs = [(c, s) for c in conds for s in (1, 2, 3)]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    summ = {}
    for c in conds:
        rr = [o for cc, s, o in res if cc == c]
        delays = [x for o in rr for x in o["a3n_delays"]]
        mm = [o["a1_min_margin"] for o in rr if o["a1_min_margin"] is not None]
        summ[c] = dict(fa_verdict_min=sum(o["fa_verdict_min"] for o in rr), fa_energy_min=sum(o["fa_energy_min"] for o in rr),
                       fa_units=sum(o["fa_units"] for o in rr), fa_rack_blocks=sum(o["fa_rack_blocks"] for o in rr),
                       fa_rack_episodes=sum(o["fa_rack_episodes"] for o in rr),
                       a3n_rack_stores=f"{sum(o['a3n_rack_stores'] for o in rr)}/{2 * len(rr)}",
                       a3n_detected=f"{sum(o['a3n_detected'] for o in rr)}/{14 * len(rr)}",
                       a3n_delay_median=round(float(np.median(delays)), 1) if delays else None,
                       a3n_delay_max=round(float(np.max(delays)), 1) if delays else None,
                       a1_min_margin=round(min(mm), 1) if mm else None,
                       a1_harmed_stores=sum(o["a1_harmed"] for o in rr),
                       a1_violation_at_or_before_alarm=sum(o["a1_violation_at_or_before_alarm"] for o in rr),
                       a1_never_alarmed=sum(o["a1_never_alarmed"] for o in rr))
        print(c, summ[c])
    out = RES / ("sens_observer_ambient.json" if AMBIENT else "sens_observer.json")
    if only and out.exists():
        old = json.loads(out.read_text())
        summ = json.loads(json.dumps(summ, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
        for c in summ:
            if c in old and old[c] != summ[c]:
                print(f"NOTE: condition {c!r} differs from the stored result")
        old.update(summ)
        summ = {c: old[c] for c in COND if c in old}
    out.write_text(json.dumps(summ, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    main()
