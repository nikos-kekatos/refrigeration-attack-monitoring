"""Checks for sim_store.py (work package 3).

1. Equivalence: with defrost disabled, no store variation and no commands, the vectorised fleet reproduces
   plant.Unit.step for one store (max |dT_air| over 6 h).
2. Defrost realism: warm episodes of at least 5 min (display cases above 5.5 C, i.e. 1.5 C above the
   cut-in; freezing rooms above -10 C) compared with the Sun et al. data (results/sun_warm_episodes.json).
3. Food safety under normal operation: food temperatures stay below 7 C (cases) and -15 C (rooms).
Writes results/sim_checks.json.
"""
import json
from pathlib import Path
import numpy as np
import sim_store as S
from plant import make_store

RES = Path(__file__).resolve().parent.parent / "results"


def equivalence(hours=6):
    f = S.Fleet(1, seed=1)
    f.ua_load = np.array([u.ua_load for u in make_store()])
    f.indoor_base[:] = 26.0
    f.indoor_phase[:] = -np.pi / 2  # sin term starts at -1; removed below
    f.df_dur[:] = 0
    f.setpoint[:] = np.where(f.kind == "fr", -19.5, 3.5)  # plant.py bands
    units = make_store()
    for u in units:
        u.t_air, u.t_foods = (3.5, 3.5) if u.name.startswith("dc") else (-19.5, -19.5)
    f.t_air[:] = [u.t_air for u in units]
    f.t_foods[:] = f.t_air
    err = 0.0
    for n in range(int(hours * 3600)):
        f.indoor_base[:] = 26.0 - np.sin(2 * np.pi * f.t / 86400 + f.indoor_phase[0])
        f.step()
        for u in units:
            u.step(1.0, t_indoor=26.0)
        err = max(err, float(np.max(np.abs(f.t_air - np.array([u.t_air for u in units])))))
    return err


def episodes(x, thr, dt, min_len=5):
    """Warm episodes longer than min_len samples (hysteresis overshoots are shorter)."""
    out, cur = [], None
    for k, t in enumerate(x):
        if t > thr:
            cur = k if cur is None else cur
        elif cur is not None:
            if k - cur >= min_len:
                out.append((k - cur) * dt / 60)
            cur = None
    return out


def main():
    res = {"equivalence_max_abs_dT_air_C_6h": equivalence()}
    ev, truth, meta = S.run(3, 24, tel_period=10, seed=1)
    T = np.array(truth["t_air"])
    F = np.array(truth["t_foods"])
    kind = np.array(meta["kind"])
    dc = [episodes(T[:, i], 5.5, 60) for i in np.where(kind == "dc")[0]]
    fr = [episodes(T[:, i], -10.0, 60) for i in np.where(kind == "fr")[0]]
    flat = lambda L: [x for l in L for x in l]
    sun = json.loads((RES / "sun_warm_episodes.json").read_text())
    base = [k for k in sun if k.startswith("Baseline")]
    res["warm_episodes"] = dict(
        sim_dc_per_unit_day=float(np.mean([len(l) for l in dc])), sim_dc_dur_min=[round(min(flat(dc)), 1), round(max(flat(dc)), 1)] if flat(dc) else None,
        sim_fr_per_unit_day=float(np.mean([len(l) for l in fr])), sim_fr_dur_min=[round(min(flat(fr)), 1), round(max(flat(fr)), 1)] if flat(fr) else None,
        sun_mt_per_day=[sun[k]["mt"]["n"] for k in base], sun_mt_dur_min=[min(min(sun[k]["mt"]["dur_min"]) for k in base), max(max(sun[k]["mt"]["dur_min"]) for k in base)],
        sun_lt_dur_min=[min(sun[k]["lt"]["dur_min"][0] for k in base), max(sun[k]["lt"]["dur_min"][0] for k in base)])
    res["food_max_C"] = dict(dc=float(F[:, kind == "dc"].max()), fr=float(F[:, kind == "fr"].max()))
    res["air_range_C"] = dict(dc=[float(T[:, kind == "dc"].min()), float(T[:, kind == "dc"].max())],
                              fr=[float(T[:, kind == "fr"].min()), float(T[:, kind == "fr"].max())])
    res["events"] = dict(total=len(ev), by_kind={k: sum(e["kind"] == k for e in ev) for k in ("tel", "cmd", "session")})
    (RES / "sim_checks.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
