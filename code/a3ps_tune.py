"""Tuning of the CUSUM-stealthy attacker A3pS (option set 1) on tuning seeds 11-13 only.

For each deficit fraction frac of O2's hidden-heat budget (slack x normaliser) in GRID, run attacks.a3ps(frac)
(all cases of s001 and s002) and the deployed observer with ideal dedicated meters, and record, over the 4 h after
the attack, the attacked cases that O2 flags, the largest O2 CUSUM over the attacked cases, and the time from the
attack to the first true violation per store. A3PS_FRAC = the largest frac on the grid with no O2 alarm on any
attacked case of any tuning seed. Writes results/a3ps_tuning.json. Seeds 1-10 are not used.
"""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import attacks as A

RES = Path(__file__).resolve().parent.parent / "results"
GRID = [0.6, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5]
SEEDS = (11, 12, 13)
LIM = {"dc": 7.0, "fr": -15.0}


def one(args):
    frac, seed = args
    ev, tr, meta = S.run(6, A.HOURS, seed=seed, script=A.a3ps(6, frac=frac))
    v = [x for x in O.run_observer(ev, meta) if x["store"] in ("s001", "s002") and x["unit"].startswith("dc")
         and x["ts"] >= A.T_ATT]
    flagged = sorted({f"{x['store']}/{x['unit']}" for x in v if x["energy_alarm"]})
    gmax = max(x["cusum"] for x in v)
    F = np.array(tr["t_foods"])
    harm = {}
    for s in ("s001", "s002"):
        hk = []
        for i, u in enumerate(meta["units"]):
            if u.startswith(s + "/dc"):
                k = np.where(F[:, i] >= LIM["dc"])[0]
                k = k[(k + 1) * 60 >= A.T_ATT]
                if len(k):
                    hk.append(((k[0] + 1) * 60 - A.T_ATT) / 60)
        harm[s] = round(min(hk), 1) if hk else None
    return frac, seed, dict(flagged=flagged, max_cusum=gmax, ttv_min=harm)


def main():
    jobs = [(f, s) for f in GRID for s in SEEDS]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    out = {}
    for f in GRID:
        rr = {str(s): o for ff, s, o in res if ff == f}
        out[str(f)] = dict(per_seed=rr, flagged_cases=sum(len(o["flagged"]) for o in rr.values()),
                           max_cusum=max(o["max_cusum"] for o in rr.values()))
        print(f, out[str(f)]["flagged_cases"], out[str(f)]["max_cusum"], {s: o["ttv_min"] for s, o in rr.items()})
    ok = [f for f in GRID if out[str(f)]["flagged_cases"] == 0]
    out["_chosen_frac"] = max(ok) if ok else None
    out["_note"] = ("tuning seeds 11-13; 6 stores x 30 h, attack at 26 h on all cases of s001 and s002; O2 with ideal "
                    "dedicated meters (K_R = 0.5, H_R = 1); frac = deficit / (slack x normaliser); chosen = largest "
                    "frac with no O2 alarm on any attacked case; ttv_min = attack to first true violation per store")
    (RES / "a3ps_tuning.json").write_text(json.dumps(out, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    main()
