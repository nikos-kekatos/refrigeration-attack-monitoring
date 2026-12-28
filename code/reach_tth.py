"""Lower bound on the time to temperature-limit violation (TTV), the TTV bound (option group 6).

Model (Shafiei et al. 2013, Eqs. 1-2): C_a dT_a/dt = U_l (T_in - T_a) + U_f (T_f - T_a) - k_m M_r (T_a - T_e) + Q_d,
C_f dT_f/dt = U_f (T_a - T_f). Box: U_l in [0.9, 1.1] x nominal, T_in in [21.5, 27.5] C, Q_d in [0, Q_max]
(1 kW room heater; 0 for off-cycle display cases), U_f and C_a nominal; C_f nominal ('lower') or in
[0.5, 2] x nominal ('lower_cf'). Upper field, taken pointwise:
  g_a = max(U_l^- (T_in^+ - T_a), U_l^+ (T_in^+ - T_a)) + U_f (T_f - T_a) + Q_max,
  g_f = U_f (T_a - T_f) / C_f^-  if T_a > T_f, else U_f (T_a - T_f) / C_f^+   (for the C_f box).
g is Lipschitz and quasi-monotone, the refrigeration term is non-positive while T_a >= T_e, so by the
comparison theorem for quasi-monotone systems (Walter 1970; Smith 1995) the food temperature of the upper
system bounds every trajectory from above, for any valve behaviour; its crossing time is a lower bound on the
TTV. No upper bound is computed: residual refrigeration can only delay a crossing.
Integration: scipy solve_ivp (RK45, rtol = atol = 1e-10, max_step 5 s) with a terminal event at the limit;
the crossing time is rounded DOWN to 0.1 min .
Initial bound x0+ (empirical, tuning seeds only): per unit, the maxima of air and food temperature over normal
operation including scheduled defrost on tuning seeds 11-20 (6 stores x 30 h each, after the 6 h warm-up), plus
a margin set by a leave-one-seed-out rule on the same seeds: the largest amount by which one tuning seed exceeds
the maxima of the other nine, over all units, separately for air and food. The evaluation seeds 1-10 are
checked afterwards (results/envelope_check.json) and were not used to set x0+ or the margin.
Writes results/reach_tth.json and results/envelope_check.json.
"""
import json
import os
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from scipy.integrate import solve_ivp
from plant import DISPLAY_CASES, FREEZING_ROOMS
import sim_store as S

RES = Path(__file__).resolve().parent.parent / "results"
LIMIT = {"dc": 7.0, "fr": -15.0}
T_IN_HI = 27.5
F_UA = (0.9, 1.1)
F_CF = (0.5, 2.0)
TUNING_SEEDS = tuple(range(11, 21))
EVAL_SEEDS = tuple(range(1, 11))


def crossing(ta, tf, ul, uf, ca, cf, q, limit, cf_box=None, horizon=96 * 3600):
    """First time the food temperature of the upper comparison system reaches the limit (s, rounded down to
    6 s), or None within the horizon."""
    if tf >= limit:
        return 0.0
    cf_lo, cf_hi = cf_box if cf_box else (cf, cf)

    def rhs(t, x):
        a, f = x
        d = T_IN_HI - a
        qa = max(ul[0] * d, ul[1] * d) + uf * (f - a) + q
        qf = uf * (a - f)
        return [qa / ca, qf / (cf_lo if qf > 0 else cf_hi)]

    ev = lambda t, x: x[1] - limit
    ev.terminal, ev.direction = True, 1
    sol = solve_ivp(rhs, (0, horizon), [ta, tf], events=ev, rtol=1e-10, atol=1e-10, max_step=5.0)
    if not len(sol.t_events[0]):
        return None
    return math.floor(sol.t_events[0][0] / 6.0) * 6.0


def maxima(seed):
    ev, tr, meta = S.run(6, 30, tel_period=60, seed=seed)
    T = np.array(tr["t_air"])[360:]
    F = np.array(tr["t_foods"])[360:]
    out = {}
    for j, x in enumerate(meta["units"]):
        u = x.split("/")[1]
        a, f = out.get(u, (-1e9, -1e9))
        out[u] = (max(a, float(T[:, j].max())), max(f, float(F[:, j].max())))
    return seed, out


def main():
    suf = f"_{os.environ['COLDCHAIN_INSTALL']}" if os.environ.get("COLDCHAIN_INSTALL") else ""
    with ProcessPoolExecutor(4) as ex:
        mx = dict(ex.map(maxima, TUNING_SEEDS + EVAL_SEEDS))
    units = list(mx[TUNING_SEEDS[0]])
    tun = lambda u, k, seeds: max(mx[s][u][k] for s in seeds)
    # leave-one-seed-out margin on the tuning seeds
    marg = [0.0, 0.0]
    for k in (0, 1):
        for j in TUNING_SEEDS:
            rest = [s for s in TUNING_SEEDS if s != j]
            marg[k] = max(marg[k], max(mx[j][u][k] - tun(u, k, rest) for u in units))
    marg = [round(m, 3) for m in marg]
    env = {u: (tun(u, 0, TUNING_SEEDS) + marg[0], tun(u, 1, TUNING_SEEDS) + marg[1]) for u in units}
    check = {u: dict(max_air_excess=round(tun(u, 0, EVAL_SEEDS) - env[u][0], 3),
                     max_food_excess=round(tun(u, 1, EVAL_SEEDS) - env[u][1], 3)) for u in units}
    check["_note"] = ("evaluation seeds 1-10 against the initial bound x0+ (tuning maxima + margin); positive = "
                      "outside; computed after x0+ was fixed")
    params = {f"dc{i}": ("dc", p) for i, p in enumerate(DISPLAY_CASES, 1)}
    params.update({f"fr{i}": ("fr", p) for i, p in enumerate(FREEZING_ROOMS, 1)})
    res = {}
    for u, (kind, p) in params.items():
        ul = (F_UA[0] * p[0], F_UA[1] * p[0])
        uf, ca = p[1], p[2] * 1e5
        cf = p[3] * (1e5 if kind == "dc" else 1e6)
        ta, tf = env[u]
        q = S.LT_DEFROST["heat"] if kind == "fr" else 0.0
        lo = crossing(ta, tf, ul, uf, ca, cf, q, LIMIT[kind])
        lo_cf = crossing(ta, tf, ul, uf, ca, cf, q, LIMIT[kind], cf_box=(F_CF[0] * cf, F_CF[1] * cf))
        # sensitivity of the bound to the margin (no margin, half, full, double)
        sens = {}
        for m in (0.0, 0.5, 1.0, 2.0):
            a0 = tun(u, 0, TUNING_SEEDS) + m * marg[0]
            f0 = tun(u, 1, TUNING_SEEDS) + m * marg[1]
            c = crossing(a0, f0, ul, uf, ca, cf, q, LIMIT[kind])
            sens[str(m)] = None if c is None else round(c / 60, 1)
        res[u] = dict(kind=kind, x0_upper=dict(air=round(ta, 2), food=round(tf, 2)),
                      ttv_lower_bound_min=None if lo is None else round(lo / 60, 1),
                      ttv_lower_bound_cf_box_min=None if lo_cf is None else round(lo_cf / 60, 1),
                      bound_vs_margin_factor=sens)
        print(u, res[u])
    res["_meta"] = dict(tuning_seeds=list(TUNING_SEEDS), margin_air_C=marg[0], margin_food_C=marg[1],
                        T_in_hi=T_IN_HI, U_l_factor=F_UA, C_f_box=F_CF, horizon_h=96,
                        note="lower bound on the TTV for any valve behaviour, conditional on the model, nominal "
                             "U_f/C_a (C_f nominal or in the box), and the empirical initial bound; rounded down")
    (RES / f"reach_tth{suf}.json").write_text(json.dumps(res, indent=1))
    (RES / f"envelope_check{suf}.json").write_text(json.dumps(check, indent=1))
    print("margin", marg, "eval excess max air/food",
          max(v["max_air_excess"] for k, v in check.items() if not k.startswith("_")),
          max(v["max_food_excess"] for k, v in check.items() if not k.startswith("_")))


if __name__ == "__main__":
    main()
