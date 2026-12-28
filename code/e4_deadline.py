"""rt5 E4 (robustness study): an online deadline from the observer's state that is a bound (2026-11-16).

m1_deadline.py computes the TTV lower bound from the observer's state at the first harmful action (reported air
temperature and food estimate). That bound exceeded the bound from the true state in 1,059 of 3,124 unit pairs (by at
most 1.5 min). Here the observer's initial state is inflated by a margin before the bound is computed:
    (T_a, T_f)  ->  (T_a + c m_a, T_f + c m_f),
with (m_a, m_f) the largest amounts by which the true air and product temperatures exceeded the observer's reported air
temperature and food estimate, over the unit pairs of the tuning seeds 11-20 (the same scenarios, attacked units and
first harmful actions as the evaluation, scripts generated with the tuning seeds; states from one normal run per seed,
as m1_deadline.py). The bound is monotone in the initial state (comparison system), so c = 1 makes every inflated state
at least the true state componentwise on the tuning pairs, and hence the inflated bound never exceeds the true-state
bound there. The smallest c on the grid 0, 0.05, ..., 1 with no tuning pair above the true-state bound (bounds rounded
down to 0.1 min, the comparison of m1_deadline.py) is chosen. It is then checked on the evaluation seeds 1-10 (states of
results/m1_states_rt4.pkl) and the deadline compliance per stack is recomputed with the inflated observer-state deadline.
The error statistics of the tuning seeds (sensor noise in the reported air, estimator error of the food filter) are
reported as the justification of the margin.
  python e4_deadline.py            -> ../results/e4_deadline_rt5.json
"""
import json, math, pickle
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import attacks as A
import evaluate as E
import m1_deadline as M
from sim_store import SENSOR_SIGMA

RES = Path(__file__).resolve().parent.parent / "results"
TUNING = tuple(range(11, 21))
GRID = [round(0.05 * k, 2) for k in range(0, 21)]
fl = lambda x: None if x is None else math.floor(x * 10) / 10


def script_meta(script):
    """start, units and first harmful action per store, as evaluate.run_one derives them."""
    start, units = {}, defaultdict(set)
    for e in script:
        s = e.get("store")
        if s and e.get("kind", "cmd") == "cmd":
            start[s] = min(start.get(s, 1e18), e["ts"])
            if e.get("cmd") in ("mode", "setpoint", "param", "falsify", "cooling_block", "replay", "silence",
                                "gateway_down", "wan_down", "ctl_sp"):
                units[s] |= set(A.UNITS) if e.get("unit") in (None, "all") else {e["unit"]}
    return start, units, E.harm_start_script(script)


def tuning_wanted(names):
    w = defaultdict(lambda: defaultdict(dict))
    for seed in TUNING:
        for name in names:
            start, units, hs = script_meta(E.scenario(name, seed))
            for s in start:
                for u in units[s]:
                    w[seed][name][(s, u)] = hs.get(s, start[s])
    return w


def _b(x):
    return M.bound_min(*x)


def bounds(states, ex):
    st = sorted(set(states))
    return dict(zip(st, ex.map(_b, st, chunksize=32)))


def pairs_from(res, wanted):
    """[(seed, name, s, u, hs, (tm, ta, tf) true, (tv, ta, tf) obs)] with both states present."""
    out = []
    for seed, t, o in res:
        for (name, s, u), tv in t.items():
            ob = o.get(name, {}).get((s, u))
            if ob is None or ob[1] is None:
                continue
            out.append((seed, name, s, u, wanted[seed][name][(s, u)], tv, ob))
    return out


def main():
    eval_runs = json.loads((RES / "eval_runs.json").read_text())
    names = sorted({r["scenario"] for r in eval_runs if r["scenario"] != "N0" and A.ATTACK[r["scenario"]]})
    tw = tuning_wanted(names)
    cache = RES / "e4_states_tuning_rt5.pkl"
    with ProcessPoolExecutor(4) as ex:
        if cache.exists():
            tres = pickle.loads(cache.read_bytes())
        else:
            tres = list(ex.map(M.seed_job, [(seed, {k: dict(v) for k, v in tw[seed].items()}) for seed in TUNING]))
            cache.write_bytes(pickle.dumps(tres))
        tp = pairs_from(tres, tw)
        # error statistics (true minus observer), justification of the margin
        ea = np.array([p[5][1] - p[6][1] for p in tp]); ef = np.array([p[5][2] - p[6][2] for p in tp])
        m_a, m_f = float(max(ea.max(), 0.0)), float(max(ef.max(), 0.0))
        err = dict(n_pairs=len(tp), sensor_sigma_C=SENSOR_SIGMA,
                   air_true_minus_reported=dict(mean=round(float(ea.mean()), 4), sd=round(float(ea.std()), 4),
                                                max=round(float(ea.max()), 4), min=round(float(ea.min()), 4),
                                                max_over_sigma=round(float(ea.max()) / SENSOR_SIGMA, 2)),
                   food_true_minus_estimate=dict(mean=round(float(ef.mean()), 4), sd=round(float(ef.std()), 4),
                                                 max=round(float(ef.max()), 4), min=round(float(ef.min()), 4)),
                   obs_age_s_max=int(max(p[4] - p[6][0] for p in tp)))
        print("errors", err, flush=True)
        infl = lambda u, ob, c: (u, round(ob[1] + c * m_a, 6), round(ob[2] + c * m_f, 6))
        # tuning: true-state bounds and inflated observer bounds over the grid (computed for all pairs, distinct states)
        tb = bounds([(p[3], p[5][1], p[5][2]) for p in tp], ex)
        tune = {}
        chosen = None
        for c in GRID:
            ob = bounds([infl(p[3], p[6], c) for p in tp], ex)
            above, mx, n = 0, None, 0
            for p in tp:
                bt = tb[(p[3], p[5][1], p[5][2])]
                bo = ob[infl(p[3], p[6], c)]
                if bt is None or bo is None:
                    continue
                bt, bo = fl(bt - (p[4] - p[5][0]) / 60), fl(bo - (p[4] - p[6][0]) / 60)
                n += 1
                if bo > bt:
                    above += 1
                    mx = max(mx or 0, round(bo - bt, 1))
            tune[str(c)] = dict(n_finite_both=n, obs_above_true=above, max_excess_min=mx)
            print("tuning c", c, tune[str(c)], flush=True)
            if above == 0:
                chosen = c
                break
        # evaluation seeds: states of m1_deadline.py
        eres = pickle.loads((RES / "m1_states_rt4.pkl").read_bytes())
        runs = {grp: json.loads((RES / f).read_text()) for grp, f in M.FILES.items()}
        ew = defaultdict(lambda: defaultdict(dict))
        for grp, rr in runs.items():
            for r in rr:
                if r["scenario"] == "N0" or not A.ATTACK[r["scenario"]]:
                    continue
                for s in r["start"]:
                    for u in r["units"][s]:
                        ew[r["seed"]][r["scenario"]][(s, u)] = r["hs"].get(s, r["start"][s])
        true, obs = {}, {}
        for seed, t, o in eres:
            for (name, s, u), v in t.items():
                true[(seed, name, s, u)] = v
            for name, d in o.items():
                for (s, u), v in d.items():
                    obs[(seed, name, s, u)] = v
        keys = list(true)
        ebt = bounds([(k[3], true[k][1], true[k][2]) for k in keys], ex)
        unit_b = {}
        for c in sorted({0.0, chosen}):
            eob = bounds([infl(k[3], obs[k], c) for k in keys if obs.get(k) and obs[k][1] is not None], ex)
            for k in keys:
                hs = ew[k[0]][k[1]][(k[2], k[3])]
                bt = ebt[(k[3], true[k][1], true[k][2])]
                ob = obs.get(k)
                bo = None if (ob is None or ob[1] is None) else eob[infl(k[3], ob, c)]
                unit_b[(c,) + k] = (None if bt is None else bt - (hs - true[k][0]) / 60,
                                    None if bo is None else bo - (hs - ob[0]) / 60)
    # evaluation: overshoot count over the unit rows (as m1_deadline: every group, scenario, store, unit) and compliance
    out = {"_note": __doc__.split("\n\n")[0], "margin_justification_tuning_errors": err,
           "margin_unit_C": dict(m_a=round(m_a, 4), m_f=round(m_f, 4)), "tuning_grid": tune, "chosen_c": chosen,
           "chosen_margin_C": None if chosen is None else dict(air=round(chosen * m_a, 4), food=round(chosen * m_f, 4))}
    for c in sorted({0.0, chosen}):
        rows = []
        G = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
        for grp, rr in runs.items():
            for r in rr:
                name = r["scenario"]
                if name == "N0" or not A.ATTACK[name]:
                    continue
                for s, t0s in r["start"].items():
                    units = r["units"][s]
                    bb = {u: unit_b[(c, r["seed"], name, s, u)] for u in units}
                    for u, (bt, bo) in bb.items():
                        rows.append((fl(bt), fl(bo)))
                    tt = [x[0] for x in bb.values() if x[0] is not None]
                    oo = [x[1] for x in bb.values() if x[1] is not None]
                    d_true = fl(min(tt)) if tt else math.inf
                    d_obs = fl(min(oo)) if oo else math.inf
                    hs = r["hs"].get(s, t0s)
                    for st in M.STACKS:
                        f = E.first(r["alarms"], t0s, s, E.STACKS[st])
                        g = G[grp][st]
                        g["store_attacks"] += 1
                        if f is None:
                            continue
                        det = max(f[0], hs) - hs
                        g["detected"] += 1
                        g["within_true"] += det < 60 * d_true
                        g["within_obs"] += det < 60 * d_obs
                        g["obs_deadline_above_true"] += d_obs > d_true
        fin = [(a, b) for a, b in rows if a is not None and b is not None]
        out[f"eval_c{c}"] = dict(unit_rows=len(rows), n_finite_both=len(fin), obs_above_true=sum(b > a for a, b in fin),
                                 obs_above_true_max_min=round(max([b - a for a, b in fin]), 1) if fin else None,
                                 obs_minus_true_median=float(np.median([b - a for a, b in fin])) if fin else None,
                                 compliance={grp: {st: dict(G[grp][st]) for st in M.STACKS} for grp in G})
        print("eval c", c, {k: v for k, v in out[f"eval_c{c}"].items() if k != "compliance"},
              out[f"eval_c{c}"]["compliance"]["main"], flush=True)
    (RES / "e4_deadline_rt5.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
