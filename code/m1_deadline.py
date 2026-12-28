"""rt4, robustness study: detection deadlines from the state at attack start (2026-11-16).

For every attacked store of the stored evaluation runs, the TTV lower bound (reach_tth.crossing, nominal
C_f, the box of reach_tth.py, horizon 8 h) is recomputed per attacked unit from the unit's state at the first harmful action hs of
the store, instead of from the warmest state of a normal day (x0+ of reach_tth.json). Two initial states:
  true      the plant's air and product temperature at the last full minute t_m <= hs (truth series); the bound is
            crossing(state at t_m) - (hs - t_m);
  observer  what the store gateway's observer has at hs: its last verdict before or at hs (time t_v), with its food
            estimate and the reported air temperature of the same time stamp; the bound is crossing - (hs - t_v), so a
            telemetry gap before hs (A4c, A4g: controllers or gateway silent from hs - 5 min) is charged to the bound.
            The observer runs on the telemetry the gateway receives (silenced units and gateway outages removed).
The store deadline is the minimum over the units the attack touches (evaluate.py's rule), and deadline compliance
is recomputed per detection stack with evaluate.first and the same detection times as evaluate.summarise.
States are not stored in eval_runs*.json, so they are re-simulated. The plant before hs does not depend on the attack
script (tamper and command actions start at hs; silencing and outages do not act on the plant, and the reported-reading
noise draws do not depend on the script), so one normal run per seed gives the true state of every scenario; this is
checked on seed 1 for every scenario (truth rows before the earliest hs, and the observer state of every attacked unit
computed from the scenario's own run), key _check_seed1.
  python m1_deadline.py            -> ../results/m1_deadline_rt4.json
"""
import json, math, sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import attacks as A
import evaluate as E
from reach_tth import crossing, F_UA, F_CF, LIMIT
from plant import DISPLAY_CASES, FREEZING_ROOMS

RES = Path(__file__).resolve().parent.parent / "results"
STACKS = ("full", "observer", "T1", "TD", "device", "command-only")
FILES = {"main": "eval_runs.json", "valve": "eval_runs_valve.json", "a3ps": "eval_runs_a3ps.json",
         "a3ps1": "eval_runs_a3ps1.json"}
PAR = {f"dc{i}": ("dc", p) for i, p in enumerate(DISPLAY_CASES, 1)}
PAR.update({f"fr{i}": ("fr", p) for i, p in enumerate(FREEZING_ROOMS, 1)})


HORIZON_S = 8 * 3600  # every detection of the evaluated runs comes within 8 h of hs (runs end at 30 h, hs >= 22 h), so a
                      # bound beyond 8 h cannot change compliance; such bounds are reported as None (> 480 min)


def bound_min(u, ta, tf, cf_box=False):
    kind, p = PAR[u]
    ul = (F_UA[0] * p[0], F_UA[1] * p[0])
    cf = p[3] * (1e5 if kind == "dc" else 1e6)
    q = S.LT_DEFROST["heat"] if kind == "fr" else 0.0
    c = crossing(ta, tf, ul, p[1], p[2] * 1e5, cf, q, LIMIT[kind], cf_box=(F_CF[0] * cf, F_CF[1] * cf) if cf_box else None,
                 horizon=HORIZON_S)
    return None if c is None else c / 60.0


def _bound_job(x):
    return bound_min(*x)


def gaps(script):
    """Per store, intervals in which the gateway receives no telemetry of a unit: (store, unit or 'all', a, b)."""
    end = A.HOURS * 3600
    out = []
    for act in ("silence", "gateway_down"):
        for s, ivs in E.intervals(script, act, end).items():
            # a silenced controller still sends the sample of the second the silence starts (telemetry is emitted
            # before the action of that second); a gateway outage drops it (evaluate.inside: a <= t < b)
            out += [(s, a + 1 if act == "silence" else a, b) for a, b in ivs]
    return out


def obs_state(events, meta, gap_ivs, wanted):
    """wanted: {(store, unit): hs}. Observer on the received telemetry; returns {(store, unit): (t_v, air, food)}."""
    drop = lambda e: any(e["store"] == s and a <= e["ts"] < b for s, a, b in gap_ivs)
    ev = [e for e in events if not drop(e)] if gap_ivs else events
    air = {(e["store"], e["unit"], e["ts"]): e["t_air"] for e in ev if e["kind"] == "tel" and e["ts"] % 60 == 0}
    last = {}
    for v in O.run_observer(ev, meta):
        k = (v["store"], v["unit"])
        if k in wanted and v["ts"] <= wanted[k]:
            last[k] = (v["ts"], air.get((v["store"], v["unit"], v["ts"])), v["food_est"])
    return last


def scen_script(name, seed):
    return E.scenario(name, seed)


def seed_job(args):
    seed, wanted_by_scen = args
    ev, tr, meta = S.run(6, A.HOURS, seed=seed)
    T, Fd = np.array(tr["t_air"]), np.array(tr["t_foods"])
    col = {u: i for i, u in enumerate(meta["units"])}
    out = {}
    base_wanted = {}
    for name, wanted in wanted_by_scen.items():
        gp = gaps(scen_script(name, seed))
        if gp:
            out[("obs", name)] = obs_state(ev, meta, gp, wanted)
        else:
            base_wanted.update({(k, name): v for k, v in wanted.items()})
    # one observer run serves all scenarios without gaps (hs may differ per scenario: keep the history per unit)
    if base_wanted:
        keys = {k for k, _ in base_wanted}
        air = {(e["store"], e["unit"], e["ts"]): e["t_air"] for e in ev if e["kind"] == "tel" and e["ts"] % 60 == 0
               and (e["store"], e["unit"]) in keys}
        hist = defaultdict(list)
        for v in O.run_observer(ev, meta):
            k = (v["store"], v["unit"])
            if k in keys:
                hist[k].append((v["ts"], v["food_est"]))
        for (k, name), hs in base_wanted.items():
            h = [x for x in hist[k] if x[0] <= hs]
            if h:
                out.setdefault(("obs", name), {})[k] = (h[-1][0], air.get((k[0], k[1], h[-1][0])), h[-1][1])
    true = {}
    for name, wanted in wanted_by_scen.items():
        for (s, u), hs in wanted.items():
            j = int(hs // 60) - 1
            true[(name, s, u)] = ((j + 1) * 60, float(T[j, col[f"{s}/{u}"]]), float(Fd[j, col[f"{s}/{u}"]]))
    return seed, true, {k[1]: v for k, v in out.items()}


def check_job(args):
    """Seed 1, one scenario: truth before the earliest hs and observer state at hs from the scenario's own run."""
    name, wanted, ref_obs = args
    script = scen_script(name, 1)
    ev, tr, meta = S.run(6, A.HOURS, seed=1, script=script)
    ev0, tr0, _ = S.run(6, A.HOURS, seed=1)
    j = int(min(wanted.values()) // 60) - 1
    truth_same = (tr["t_air"][:j + 1] == tr0["t_air"][:j + 1]) and (tr["t_foods"][:j + 1] == tr0["t_foods"][:j + 1])
    gw = E.intervals(script, "gateway_down", A.HOURS * 3600)
    seen = [e for e in ev if not E.inside(e["ts"], gw.get(e["store"], []))]
    own = obs_state(seen, meta, [], wanted)
    obs_same = all(tuple(own.get(k, (None,) * 3)) == tuple(ref_obs.get(k, (None,) * 3)) for k in wanted)
    return name, dict(truth_rows_compared=j + 1, truth_identical=bool(truth_same), observer_state_identical=bool(obs_same),
                      units=len(wanted))


def main():
    runs = {grp: json.loads((RES / f).read_text()) for grp, f in FILES.items()}
    reach = json.loads((RES / "reach_tth.json").read_text())
    static = {u: v["ttv_lower_bound_min"] for u, v in reach.items() if not u.startswith("_")}
    wanted = defaultdict(lambda: defaultdict(dict))   # seed -> scenario -> {(s, u): hs}
    for grp, rr in runs.items():
        for r in rr:
            if r["scenario"] == "N0" or not A.ATTACK[r["scenario"]]:
                continue
            for s in r["start"]:
                hs = r["hs"].get(s, r["start"][s])
                for u in r["units"][s]:
                    wanted[r["seed"]][r["scenario"]][(s, u)] = hs
    jobs = [(seed, dict(w)) for seed, w in sorted(wanted.items())]
    cache = RES / "m1_states_rt4.pkl"
    import pickle
    if cache.exists():
        res = pickle.loads(cache.read_bytes())
    else:
        with ProcessPoolExecutor(4) as ex:
            res = list(ex.map(seed_job, jobs))
        cache.write_bytes(pickle.dumps(res))
    true, obs = {}, {}
    for seed, t, o in res:
        for (name, s, u), v in t.items():
            true[(seed, name, s, u)] = v
        for name, d in o.items():
            for (s, u), v in d.items():
                obs[(seed, name, s, u)] = v
    # seed-1 check on every scenario
    chk = [(name, w, {k: obs.get((1, name) + k) for k in w}) for name, w in wanted[1].items()]
    ccache = RES / "m1_check_rt4.json"
    if ccache.exists():
        check = json.loads(ccache.read_text())
    else:
        with ProcessPoolExecutor(4) as ex:
            check = dict(ex.map(check_job, chk))
        ccache.write_text(json.dumps(check))
    # per-unit bounds (distinct initial states computed once, in parallel; nominal C_f only)
    keys = list(true)
    st = set()
    for key in keys:
        st.add((key[3], true[key][1], true[key][2]))
        ob = obs.get(key)
        if ob is not None and ob[1] is not None:
            st.add((key[3], ob[1], ob[2]))
    st = sorted(st)
    with ProcessPoolExecutor(4) as ex:
        bvals = dict(zip(st, ex.map(_bound_job, st, chunksize=64)))
    ub = {}
    for key in keys:
        seed, name, s, u = key
        tm, ta, tf = true[key]
        hs = wanted[seed][name][(s, u)]
        bt = bvals[(u, ta, tf)]
        ob = obs.get(key)
        if ob is None or ob[1] is None:
            bo = None
        else:
            b = bvals[(u, ob[1], ob[2])]
            bo = None if b is None else b - (hs - ob[0]) / 60
        ub[key] = dict(true=None if bt is None else bt - (hs - tm) / 60, true_cf=None, obs=bo, obs_cf=None,
                       state_true=(round(ta, 3), round(tf, 3)), state_obs=None if ob is None else (ob[1], ob[2]),
                       obs_age_s=None if ob is None else hs - ob[0])
    fl = lambda x: None if x is None else math.floor(x * 10) / 10
    out = {"_note": __doc__.split("\n\n")[0], "_check_seed1": check,
           "_check_all_identical": all(v["truth_identical"] and v["observer_state_identical"] for v in check.values())}
    unit_rows = []
    for grp, rr in runs.items():
        G = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
        dls = defaultdict(lambda: defaultdict(list))
        for r in rr:
            name = r["scenario"]
            if name == "N0" or not A.ATTACK[name]:
                continue
            for s, t0s in r["start"].items():
                units = r["units"][s]
                d_stat = min(static[u] for u in units if static.get(u))
                arg_stat = min((u for u in units if static.get(u)), key=lambda u: static[u])
                k = lambda u: (r["seed"], name, s, u)
                tt = {u: ub[k(u)]["true"] for u in units if ub[k(u)]["true"] is not None}
                oo = {u: ub[k(u)]["obs"] for u in units if ub[k(u)]["obs"] is not None}
                d_true = fl(min(tt.values())) if tt else math.inf   # rounded down to 0.1 min, as reach_tth.json
                d_obs = fl(min(oo.values())) if oo else math.inf
                arg_true = min(tt, key=tt.get) if tt else None
                arg_obs = min(oo, key=oo.get) if oo else None
                for u in units:
                    x = ub[k(u)]
                    unit_rows.append(dict(group=grp, scenario=name, seed=r["seed"], store=s, unit=u, static=static[u],
                                          true=fl(x["true"]), obs=fl(x["obs"]), true_cf=fl(x["true_cf"]), obs_cf=fl(x["obs_cf"]),
                                          state_true=x["state_true"], state_obs=x["state_obs"], obs_age_s=x["obs_age_s"]))
                dls[name]["static"].append(d_stat); dls[name]["true"].append(fl(d_true) if d_true < math.inf else None)
                dls[name]["obs"].append(fl(d_obs) if d_obs < math.inf else None)
                dls[name]["setter_true"].append(arg_true); dls[name]["setter_obs"].append(arg_obs)
                hs = r["hs"].get(s, t0s)
                for st in STACKS:
                    f = E.first(r["alarms"], t0s, s, E.STACKS[st])
                    g = G[name][st]
                    g["store_attacks"] += 1
                    if f is None:
                        g["missed"] += 1
                        continue
                    det = max(f[0], hs) - hs
                    g["detected"] += 1
                    g["within_static"] += det < 60 * d_stat
                    g["within_true"] += det < 60 * d_true
                    g["within_obs"] += det < 60 * d_obs
                    if arg_stat != "dc3":
                        g["n_static_not_dc3"] += 1; g["within_static_not_dc3"] += det < 60 * d_stat
                    if arg_true != "dc3":
                        g["n_true_not_dc3"] += 1; g["within_true_not_dc3"] += det < 60 * d_true
                    if s in r["harm"]:
                        g["harmed_detected"] += 1
                        g["harmed_detected_within_true"] += det < 60 * d_true
        grp_out = {}
        for name in G:
            d = dls[name]
            v = lambda L: [x for x in L if x is not None]
            grp_out[name] = dict(stacks={st: dict(G[name][st]) for st in STACKS},
                                 deadline_static_min=sorted(set(d["static"])),
                                 deadline_true_min=dict(min=min(v(d["true"]), default=None), median=float(np.median(v(d["true"]))) if v(d["true"]) else None,
                                                        max=max(v(d["true"]), default=None), n_inf=sum(x is None for x in d["true"])),
                                 deadline_obs_min=dict(min=min(v(d["obs"]), default=None), median=float(np.median(v(d["obs"]))) if v(d["obs"]) else None,
                                                       max=max(v(d["obs"]), default=None), n_inf=sum(x is None for x in d["obs"])),
                                 deadline_setter_true=dict(sorted(defaultdict(int, {u: d["setter_true"].count(u) for u in set(d["setter_true"])}).items(), key=lambda x: str(x[0]))),
                                 deadline_setter_obs=dict(sorted(defaultdict(int, {u: d["setter_obs"].count(u) for u in set(d["setter_obs"])}).items(), key=lambda x: str(x[0]))))
        tot = {st: defaultdict(int) for st in STACKS}
        for name in G:
            for st in STACKS:
                for kk, vv in G[name][st].items():
                    tot[st][kk] += vv
        grp_out["_total"] = {st: dict(tot[st]) for st in STACKS}
        out[grp] = grp_out
    rows = [x for x in unit_rows if x["true"] is not None and x["obs"] is not None]
    diff = [x["obs"] - x["true"] for x in rows]
    out["_unit_bounds_summary"] = dict(n=len(unit_rows), n_finite_both=len(rows),
                                       obs_above_true=sum(d > 0 for d in diff), obs_above_true_max_min=max(diff) if diff else None,
                                       obs_minus_true_median=float(np.median(diff)) if diff else None,
                                       true_below_static=sum(1 for x in unit_rows if x["true"] is not None and x["true"] < x["static"]))
    out["_unit_bounds"] = unit_rows
    (RES / "m1_deadline_rt4.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v for k, v in out.items() if k != "_unit_bounds"}, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
