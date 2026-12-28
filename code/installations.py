"""Alternative refrigeration installations (plan: ../results/INSTALLATIONS_PLAN_2026-12-25.md).

plant.py loads the tables of the installation named in the environment variable COLDCHAIN_INSTALL (I2 or I3; unset = the
reference installation I1, all defaults unchanged). `python installations.py I2` draws the parameters, applies the
commissioning rule for the case defrost duration on tuning seeds 11-13 and writes ../results/installation_I2.json.
"""
import json, os, subprocess, sys
from pathlib import Path

RES = Path(__file__).resolve().parent.parent / "results"
NAME = os.environ.get("COLDCHAIN_INSTALL") or None
DURATIONS = (40, 35, 30, 25, 20, 15)
PEAK = 6.5


def load(name=NAME):
    return None if name in (None, "I1") else json.loads((RES / f"installation_{name}.json").read_text())


def draw(name, rng, dc_rows, fr_rows):
    import numpy as np
    lu = lambda a, b: float(np.exp(rng.uniform(np.log(a), np.log(b))))
    def unit(p):
        fl = lu(0.7, 1.4)
        f = (fl, lu(0.7, 1.4), lu(0.6, 1.6), lu(0.5, 2.0), float(rng.uniform(0.8, 1.25)), fl * float(rng.uniform(0.9, 1.2)))
        return [round(a * b, 4) for a, b in zip(p, f)]
    if name == "I2":
        ic, ir = range(len(dc_rows)), range(len(fr_rows))
    else:
        ic, ir = rng.integers(0, len(dc_rows), 10), rng.integers(0, len(fr_rows), 2)
    return dict(base_dc=[int(i) + 1 for i in ic], base_fr=[int(i) + 1 for i in ir],
                dc=[unit(dc_rows[i]) for i in ic], fr=[unit(fr_rows[i]) for i in ir])


def peaks(seed):
    import numpy as np
    import sim_store as S
    ev, tr, meta = S.run(6, 30, tel_period=60, seed=seed)
    F = np.array(tr["t_foods"])[360:]
    out = {}
    for j, x in enumerate(meta["units"]):
        u = x.split("/")[1]
        out[u] = max(out.get(u, -1e9), float(F[:, j].max()))
    return out


def main(name):
    import numpy as np
    from plant import DISPLAY_CASES, FREEZING_ROOMS
    assert NAME is None
    path = RES / f"installation_{name}.json"
    assert not path.exists(), f"{path} exists; the draw is made once"
    rng = np.random.default_rng([20261225, int(name[1:])])
    if name == "I4":  # structure changed, parameters of I1
        d = dict(struct=True, base_dc=list(range(1, 8)), base_fr=[1, 2, 3, 4], dc=[list(p) for p in DISPLAY_CASES],
                 fr=[list(p) for p in FREEZING_ROOMS])
    else:
        d = draw(name, rng, DISPLAY_CASES, FREEZING_ROOMS)
    d.update(dict(sp=dict(dc=2.5, fr=-19.5), half_band=1.5, period_dc=4 * 3600, period_fr=24 * 3600, dur_fr=1800) if name in ("I2", "I4")
             else dict(sp=dict(dc=2.0, fr=-20.5), half_band=1.0, period_dc=6 * 3600, period_fr=12 * 3600, dur_fr=1200))
    n = len(d["dc"])
    durs = DURATIONS + (10, 5) if name == "I4" else DURATIONS
    k, d["dur_dc"], d["log"] = [0] * n, [], []
    while True:
        d["dur_dc"] = [durs[i] * 60 for i in k]
        path.write_text(json.dumps(d, indent=1))
        code = ("import json,installations as I\nfrom concurrent.futures import ProcessPoolExecutor\n"
                "if __name__=='__main__':\n with ProcessPoolExecutor(3) as ex: print(json.dumps(list(ex.map(I.peaks,(11,12,13)))))\n")
        tmp = Path(__file__).with_name(f"_peaks_{name}.py")
        tmp.write_text(code)
        r = subprocess.run([sys.executable, str(tmp)], env=dict(os.environ, COLDCHAIN_INSTALL=name), capture_output=True, text=True)
        tmp.unlink()
        if r.returncode:
            path.unlink(); sys.exit(r.stderr)
        P = json.loads(r.stdout.splitlines()[-1])
        pk = {u: round(max(p[u] for p in P), 2) for u in P[0]}
        d["log"].append(dict(durations_min=[x // 60 for x in d["dur_dc"]], peaks=pk))
        print(d["log"][-1], flush=True)
        bad = [i for i in range(n) if pk[f"dc{i + 1}"] > PEAK]
        if not bad:
            break
        for i in bad:
            if k[i] + 1 < len(durs):
                k[i] += 1
            elif name == "I4":
                sys.exit(f"no admissible defrost duration for dc{i + 1}")
            else:  # no admissible duration: redraw this unit from its base row
                new = draw("I2", rng, [DISPLAY_CASES[d["base_dc"][i] - 1]], [FREEZING_ROOMS[0]])["dc"][0]
                d["log"].append(dict(redrawn=f"dc{i + 1}", old=d["dc"][i], new=new))
                d["dc"][i], k[i] = new, 0
    path.write_text(json.dumps(d, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
