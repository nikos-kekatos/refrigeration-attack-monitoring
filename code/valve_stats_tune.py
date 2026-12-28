"""Thresholds of the reported-valve statistics rule V1 (option set 3, 2026-11-15; writes
results/valve_stats_tuning.json).

V1 (device monitoring node, on the controller's reported valve state cool_on): a unit whose nominal hysteresis
control regularly shows reported open runs of 10 min or more must keep showing them. The gap of a unit at time t is
t minus the last time stamp at which a reported open run had lasted 600 s or more (measured from the 6-h warm-up if
there was none). V1 alarms when the gap exceeds the unit's threshold.
Thresholds come from the tuning seeds 11-13 only (normal operation, 6 stores x 30 h, scheduled defrost included,
gap measured from the warm-up): per unit name, G = the largest gap over all stores and tuning seeds; the rule is
active for the unit if G <= CAP (6 h), and the threshold is ceil(FACTOR x G) in minutes, FACTOR = 1.25. Units whose
nominal control does not regularly produce 10-min open runs (G > CAP: dc5, fr1, fr2, fr3 on the tuning seeds) are
not monitored by V1. The evaluation seeds 1-10 are not used.
"""
import json, math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sim_store as S

RES = Path(__file__).resolve().parent.parent / "results"
SEEDS = (11, 12, 13)
WARMUP = 6 * 3600
LONG = 600
CAP = 6 * 3600
FACTOR = 1.25


def gaps(events, t_from=WARMUP):
    """Largest V1 gap (s) per (store, unit) over the events from t_from."""
    st, out = {}, {}
    for e in events:
        if e["kind"] != "tel" or e.get("cool_on") is None:
            continue
        k, ts = (e["store"], e["unit"]), e["ts"]
        s = st.setdefault(k, [None, None])  # open since, last long time stamp
        if e["cool_on"]:
            s[0] = ts if s[0] is None else s[0]
            if ts - s[0] >= LONG:
                s[1] = ts
        else:
            s[0] = None
        if ts >= t_from:
            out[k] = max(out.get(k, 0), ts - max(s[1] if s[1] is not None else t_from, t_from))
    return out


def one(seed):
    ev, tr, meta = S.run(6, 30, seed=seed)
    return seed, {f"{s}/{u}": g for (s, u), g in gaps(ev).items()}


def main():
    with ProcessPoolExecutor(3) as ex:
        res = dict(ex.map(one, SEEDS))
    by = {}
    for seed, g in res.items():
        for k, v in g.items():
            u = k.split("/")[1]
            by[u] = max(by.get(u, 0), v)
    out = {u: dict(max_gap_min=round(g / 60, 1), active=g <= CAP,
                   threshold_min=math.ceil(FACTOR * g / 60) if g <= CAP else None) for u, g in sorted(by.items())}
    out["_meta"] = dict(tuning_seeds=list(SEEDS), long_open_run_s=LONG, cap_h=CAP / 3600, factor=FACTOR,
                        note="V1 threshold per unit name = ceil(factor x largest gap on the tuning seeds) min; "
                             "inactive if the largest gap exceeds the cap")
    (RES / "valve_stats_tuning.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
