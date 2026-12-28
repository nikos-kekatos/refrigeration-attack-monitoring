"""TTV lower bound for display cases with an electric defrost heater (option set 1).

Same machinery as reach_tth.py (reach_tth.crossing: upper comparison system, RK45 rtol = atol = 1e-10, max_step
5 s, rounded down to 6 s; same box U_l +/-10 %, T_in^+ = 27.5 C, C_f nominal or in [0.5, 2] x nominal) and the
same initial bounds x0+ (results/reach_tth.json x0_upper), with Q_d^+ > 0 for the cases. The initial bounds stay
valid because the heater is assumed to run only during a (forced) defrost in the simulation option
sim_store.case_heater_w; scheduled case defrosts stay off-cycle, so normal operation is unchanged.
Heater power Q_d^+ (no typical display-case heater power is given in lit/ or references.bib):
  * 1,000 W (main): the room heater of the model (sim_store.LT_DEFROST, an assumption of the case study); it lies
    below the largest resistive load that the defrost-heater relay of the cited controller can switch, DO2 of the
    Danfoss EET series, 5 A resistive at 230 V = 1,150 W (lit/danfoss_BC320944106159en-000402.pdf, Table 2,
    "Relay ratings", and the wiring diagrams "Def. Heater ... DO2"; references.bib danfoss2026eet);
  * 500 W and 1,150 W: sensitivity (half the main value; the relay limit as the conservative maximum).
Initial state (option set 2): the unrounded x0+ of reach_tth.py, recomputed here with the same procedure
(reach_tth.maxima on the tuning seeds 11-20 and the same leave-one-seed-out margin), so that the 0-kW column
reproduces reach_tth.json exactly (checked: offcycle_recomputed_min == ttv_lower_bound_offcycle_min for every case;
the script stops otherwise). Before round 2 it started from x0_upper + 0.005 C (reach_tth.json rounds x0+ to
0.01 C), which put dc7 at 724.2 min instead of 726.1. Rooms are copied unchanged. Writes results/reach_tth_heater.json with the structure of reach_tth.json
(ttv_lower_bound_min = the 1,000-W bound), so evaluate.py --reach reach_tth_heater.json can use it; reach_tth.json
is not changed.
"""
import json
from pathlib import Path
from plant import DISPLAY_CASES
from concurrent.futures import ProcessPoolExecutor
from reach_tth import crossing, maxima, LIMIT, F_UA, F_CF, TUNING_SEEDS

RES = Path(__file__).resolve().parent.parent / "results"
Q_MAIN = 1000.0
Q_SENS = (500.0, 1150.0)


def x0_exact():
    """Unrounded initial bounds x0+ per unit, exactly as reach_tth.main computes them (tuning seeds only)."""
    with ProcessPoolExecutor(4) as ex:
        mx = dict(ex.map(maxima, TUNING_SEEDS))
    units = list(mx[TUNING_SEEDS[0]])
    tun = lambda u, k, seeds: max(mx[s][u][k] for s in seeds)
    marg = [0.0, 0.0]
    for k in (0, 1):
        for j in TUNING_SEEDS:
            rest = [s for s in TUNING_SEEDS if s != j]
            marg[k] = max(marg[k], max(mx[j][u][k] - tun(u, k, rest) for u in units))
    marg = [round(m, 3) for m in marg]
    return {u: (tun(u, 0, TUNING_SEEDS) + marg[0], tun(u, 1, TUNING_SEEDS) + marg[1]) for u in units}


def main():
    base = json.loads((RES / "reach_tth.json").read_text())
    env = x0_exact()
    out = {}
    for u, row in base.items():
        if u.startswith("_"):
            continue
        if row["kind"] != "dc":
            out[u] = dict(row)
            continue
        p = DISPLAY_CASES[int(u[2:]) - 1]
        ul, uf, ca, cf = (F_UA[0] * p[0], F_UA[1] * p[0]), p[1], p[2] * 1e5, p[3] * 1e5
        ta, tf = env[u]
        assert dict(air=round(ta, 2), food=round(tf, 2)) == row["x0_upper"], (u, ta, tf, row["x0_upper"])
        val = lambda q, box=None: (lambda c: None if c is None else round(c / 60, 1))(
            crossing(ta, tf, ul, uf, ca, cf, q, LIMIT["dc"], cf_box=box))
        chk = val(0.0)
        out[u] = dict(kind="dc", x0_upper=row["x0_upper"], heater_W=Q_MAIN,
                      ttv_lower_bound_min=val(Q_MAIN),
                      ttv_lower_bound_cf_box_min=val(Q_MAIN, (F_CF[0] * cf, F_CF[1] * cf)),
                      ttv_lower_bound_by_heater_min={str(int(q)): val(q) for q in (0.0,) + Q_SENS + (Q_MAIN,)},
                      ttv_lower_bound_offcycle_min=row["ttv_lower_bound_min"],
                      offcycle_recomputed_min=chk)
        assert chk == row["ttv_lower_bound_min"], (u, chk, row["ttv_lower_bound_min"])
        print(u, out[u])
    out["_meta"] = dict(base["_meta"], heater_W_cases=Q_MAIN, heater_sensitivity_W=list(Q_SENS),
                        heater_source="1 kW = model room heater (assumption); <= 1.15 kW = Danfoss EET DO2 relay rating "
                                      "5 A resistive at 230 V (danfoss2026eet)",
                        note=base["_meta"]["note"] + "; cases with an electric defrost heater Q_d^+ (heater on during "
                             "defrost only, so x0+ of reach_tth.json still applies); integration starts from the unrounded x0+ of "
                             "reach_tth.py (recomputed with the same procedure), so the 0-kW column equals reach_tth.json; "
                             "offcycle_recomputed_min checks it")
    (RES / "reach_tth_heater.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
