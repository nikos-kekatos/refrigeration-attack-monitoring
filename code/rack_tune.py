"""Tuning of the rack-residual CUSUM (O2R, option group 6) on seeds 11-13, separate from the evaluation seeds.

For each slack K in a grid and H = 1, the largest CUSUM value over normal operation (6 stores x 30 h, both
racks, after calibration) and the number of rack alarms. K_RR is the smallest K whose largest normal CUSUM stays below
0.1 H (so no normal alarm, with a tenfold margin to the alarm level). Writes results/rack_tuning.json.
"""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sim_store as S
import observer as O

RES = Path(__file__).resolve().parent.parent / "results"
GRID = [0.05, 0.1, 0.15, 0.2, 0.3, 0.5]


def one(seed):
    ev, tr, meta = S.run(6, 30, seed=seed)
    rk = []
    O.run_observer(ev, meta, rack=rk)
    return [(x["store"], x["rack"], x["ts"], x["residual"]) for x in rk]


def main():
    with ProcessPoolExecutor(3) as ex:
        rows = [r for rr in ex.map(one, (11, 12, 13)) for r in rr]
    out = {}
    for K in GRID:
        gmax, alarms = 0.0, 0
        # rows come per seed, store and rack in time order; restart the CUSUM when ts goes back
        g, last = 0.0, None
        for s, rack, ts, r in rows:
            if last is None or ts <= last:
                g = 0.0
            g = max(0.0, g + r - K)
            gmax = max(gmax, g)
            alarms += g > 1.0
            last = ts
        out[str(K)] = dict(max_cusum=round(float(gmax), 3), alarm_blocks=int(alarms))
        print(K, out[str(K)])
    ok = [K for K in GRID if out[str(K)]["max_cusum"] < 0.1]
    out["_chosen_K"] = min(ok) if ok else None
    out["_note"] = "H = 1.0; seeds 11-13; 6 stores x 2 racks x 30 h; residual blocks of 5 min after the 6-12 h calibration"
    (RES / "rack_tuning.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
