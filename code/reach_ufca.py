"""the TTV bound with U_f and C_a in the parameter box (option set 3; writes
results/reach_tth_ufca.json; results/reach_tth.json is not touched).

Box: U_l in [0.9, 1.1] x nominal, T_in <= 27.5 C, Q_d in [0, Q_max] as in reach_tth.py, plus U_f in [1 - w, 1 + w] x
nominal and C_a in [1 - w, 1 + w] x nominal, for w in WIDTHS; C_f nominal ('lower') or in [0.5, 2] x nominal
('lower_cf'). Upper field, taken pointwise (the same pointwise-maximum construction as for U_l, T_in, Q_d and C_f):
  h_a = max(U_l^- d, U_l^+ d) + max(U_f^- (T_f - T_a), U_f^+ (T_f - T_a)) + Q_max,   d = T_in^+ - T_a,
  g_a = h_a / C_a^-  if h_a > 0, else h_a / C_a^+,
  g_f = max(U_f^- (T_a - T_f), U_f^+ (T_a - T_f)) / C_f^-  if T_a > T_f, else the same / C_f^+.
g_a is non-decreasing in T_f (h_a is, and h -> h / C_a^-(h > 0), h / C_a^+ (h <= 0) is non-decreasing), g_f is
non-decreasing in T_a, and g is Lipschitz (piecewise linear, continuous at the switching surfaces), so the comparison
argument of the TTV bound is unchanged. The refrigeration term stays non-positive while T_a >= T_e.
Initial bound x0+: the unrounded x0+ of reach_tth.py, recomputed with the same procedure as reach_heater.x0_exact
(tuning seeds 11-20, leave-one-seed-out margin; 10 simulations, 4 workers), and checked against the rounded
x0_upper of results/reach_tth.json.
Integration as in reach_tth.py (RK45, rtol = atol = 1e-10, max step 5 s, crossing rounded down to 6 s, then to
0.1 min). Check: with w = 0 the bounds must equal reach_tth.json exactly (key _check_w0_equals_reach_tth).
"""
import json, math
from pathlib import Path
from scipy.integrate import solve_ivp
from plant import DISPLAY_CASES, FREEZING_ROOMS
import sim_store as S
from concurrent.futures import ProcessPoolExecutor
from reach_tth import maxima, TUNING_SEEDS

RES = Path(__file__).resolve().parent.parent / "results"
LIMIT = {"dc": 7.0, "fr": -15.0}
T_IN_HI = 27.5
F_UA = (0.9, 1.1)
F_CF = (0.5, 2.0)
WIDTHS = (0.0, 0.1, 0.2, 0.3)
HORIZON = 96 * 3600


def crossing(ta, tf, ul, uf, ca, cf, q, limit):
    """ul, uf, ca, cf: (lo, hi) intervals. First crossing time (s, rounded down to 6 s) or None."""
    if tf >= limit:
        return 0.0

    def rhs(t, x):
        a, f = x
        d = T_IN_HI - a
        ha = max(ul[0] * d, ul[1] * d) + max(uf[0] * (f - a), uf[1] * (f - a)) + q
        ga = ha / (ca[0] if ha > 0 else ca[1])
        qf = max(uf[0] * (a - f), uf[1] * (a - f))
        return [ga, qf / (cf[0] if qf > 0 else cf[1])]

    ev = lambda t, x: x[1] - limit
    ev.terminal, ev.direction = True, 1
    sol = solve_ivp(rhs, (0, HORIZON), [ta, tf], events=ev, rtol=1e-10, atol=1e-10, max_step=5.0)
    if not len(sol.t_events[0]):
        return None
    return math.floor(sol.t_events[0][0] / 6.0) * 6.0


def x0_exact():
    """Unrounded x0+ per unit, as reach_tth.main / reach_heater.x0_exact compute it (tuning seeds only)."""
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


def mn(x):
    return None if x is None else round(x / 60, 1)


def main():
    base = json.loads((RES / "reach_tth.json").read_text())
    params = {f"dc{i}": ("dc", p) for i, p in enumerate(DISPLAY_CASES, 1)}
    params.update({f"fr{i}": ("fr", p) for i, p in enumerate(FREEZING_ROOMS, 1)})
    res, check = {}, True
    env = x0_exact()
    for u, (kind, p) in params.items():
        ul = (F_UA[0] * p[0], F_UA[1] * p[0])
        uf0, ca0 = p[1], p[2] * 1e5
        cf0 = p[3] * (1e5 if kind == "dc" else 1e6)
        ta, tf = env[u]
        assert dict(air=round(ta, 2), food=round(tf, 2)) == base[u]["x0_upper"], (u, ta, tf, base[u]["x0_upper"])
        q = S.LT_DEFROST["heat"] if kind == "fr" else 0.0
        row = dict(kind=kind, x0_upper=base[u]["x0_upper"])
        for w in WIDTHS:
            uf, ca = ((1 - w) * uf0, (1 + w) * uf0), ((1 - w) * ca0, (1 + w) * ca0)
            lo = mn(crossing(ta, tf, ul, uf, ca, (cf0, cf0), q, LIMIT[kind]))
            lo_cf = mn(crossing(ta, tf, ul, uf, ca, (F_CF[0] * cf0, F_CF[1] * cf0), q, LIMIT[kind]))
            row[f"w{w}"] = dict(ttv_lower_bound_min=lo, ttv_lower_bound_cf_box_min=lo_cf)
        if (row["w0.0"]["ttv_lower_bound_min"] != base[u]["ttv_lower_bound_min"]
                or row["w0.0"]["ttv_lower_bound_cf_box_min"] != base[u]["ttv_lower_bound_cf_box_min"]):
            check = False
        res[u] = row
        print(u, {k: v for k, v in row.items() if k.startswith("w")}, flush=True)
    for w in WIDTHS:
        k = f"w{w}"
        vals = {u: res[u][k]["ttv_lower_bound_min"] for u in params}
        vals_cf = {u: res[u][k]["ttv_lower_bound_cf_box_min"] for u in params}
        res.setdefault("_min_over_units", {})[k] = dict(
            lower=min(v for v in vals.values() if v is not None), lower_unit=min(vals, key=lambda u: vals[u] or 1e9),
            lower_cf=min(v for v in vals_cf.values() if v is not None),
            lower_cf_unit=min(vals_cf, key=lambda u: vals_cf[u] or 1e9))
    res["_check_w0_equals_reach_tth"] = check
    res["_meta"] = dict(widths=list(WIDTHS), U_f_box="[1-w, 1+w] x nominal", C_a_box="[1-w, 1+w] x nominal",
                        U_l_factor=F_UA, T_in_hi=T_IN_HI, C_f_box=F_CF, x0="unrounded x0+ of reach_tth.py (tuning seeds 11-20), equal to reach_tth.json x0_upper after rounding",
                        note="w0.0 = reach_tth.json (U_f, C_a nominal); w0.2 = the +/-20 % box of the sensitivity study")
    (RES / "reach_tth_ufca.json").write_text(json.dumps(res, indent=1))
    print("check w0 == reach_tth.json:", check, res["_min_over_units"])


if __name__ == "__main__":
    main()
