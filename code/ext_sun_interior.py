"""First-order product equation (Eq. food) on the 80 case-interior channels T-101..T-516 of Sun et al.
The files do not document these channels. tau and an offset b of dT/dt = (Tair + b - T)/tau are fitted on
BaselineTestA with Tair = supply air (the medium-temperature return-air sensor reads about 35 C on BaselineTestE, a sensor fault), then T is simulated from its first value on the other days.
  python code/ext_sun_interior.py -> results/ext_sun_interior.json"""
import csv, json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parent.parent; S = R / "data" / "sun2021"
CH = [f"T-{a}{b:02d}" for a in range(1, 6) for b in range(1, 17)]
AIR = dict(mt=("T-MTCase-Sup", "T-MTCase-Ret"), lt=("T-LTcase-Sup", "T-LTcase-Ret"))
TAU = np.unique(np.round(np.geomspace(1, 1500, 90), 2))            # minutes
def load(name):
    """one value a minute (row order; about 1 s samples)"""
    with open(S / f"{name}.csv") as f:
        r = csv.reader(f); h = next(r); ix = [h.index(c) for c in CH + list(AIR["mt"] + AIR["lt"])]
        X = [[float(x[i]) if x[i] else np.nan for i in ix] for k, x in enumerate(r) if k % 60 == 0]
    X = np.array(X); X[X < -900] = np.nan
    return (X - 32) / 1.8
def sim(air, t0, tau, b=0.0):
    y = np.empty(len(air)); y[0] = t0; k = 1 - np.exp(-1 / tau)
    for i in range(1, len(air)): y[i] = y[i - 1] + k * (air[i - 1] + b - y[i - 1])
    return y
def fill(x):
    i = np.arange(len(x)); ok = ~np.isnan(x); return np.interp(i, i[ok], x[ok]) if ok.sum() > 10 else None
if __name__ == "__main__":
    names = ["BaselineTestA", "BaselineTestB", "BaselineTestC", "BaselineTestD", "BaselineTestE"]
    with ProcessPoolExecutor(4) as p: X = dict(zip(names, p.map(load, names)))
    A = X["BaselineTestA"]; out = {"minutes": {n: len(x) for n, x in X.items()}, "channels": {}}
    for j, c in enumerate(CH):
        ta = fill(A[:, j])
        if ta is None or ta.mean() > 12: continue
        kind = "lt" if ta.mean() < -10 else "mt"; o = 80 + (0 if kind == "mt" else 2)
        air = lambda x: fill(x[:, o])
        a = air(A); best = None
        for tau in TAU:
            u = sim(a, 0, tau); v = 1 - np.exp(-np.arange(len(a)) / tau); w = np.exp(-np.arange(len(a)) / tau)
            b = float(np.dot(v, ta - u - ta[0] * w) / np.dot(v, v)); e = float(np.sqrt(np.mean((ta - u - ta[0] * w - b * v) ** 2)))
            if best is None or e < best[0]: best = (e, float(tau), b)
        rec = dict(case=kind, tau_min=best[1], offset=round(best[2], 2), rmse_fit=round(best[0], 3), sd=round(float(ta.std()), 2), test={})
        for n in names[1:]:
            t, ar = fill(X[n][:, j]), air(X[n])
            if t is None or ar is None: continue
            e = sim(ar, t[0], best[1], best[2]) - t
            rec["test"][n] = dict(rmse=round(float(np.sqrt(np.mean(e**2))), 3), max=round(float(abs(e).max()), 2), rmse_const=round(float(np.sqrt(np.mean((t - t[0]) ** 2))), 3), range=round(float(np.ptp(t)), 2))
        out["channels"][c] = rec
    for k in ("mt", "lt"):
        C = [r for r in out["channels"].values() if r["case"] == k]; T = [t for r in C for t in r["test"].values()]
        q = lambda v: [round(float(x), 2) for x in np.percentile(v, [0, 25, 50, 75, 100])]
        out[k] = dict(n=len(C), tau_min=q([r["tau_min"] for r in C]), offset=q([r["offset"] for r in C]), rmse_fit=q([r["rmse_fit"] for r in C]), tests=len(T),
                      rmse_test=q([t["rmse"] for t in T]), rmse_const=q([t["rmse_const"] for t in T]), max_err=q([t["max"] for t in T]), better_than_const=sum(t["rmse"] < t["rmse_const"] for t in T))
    json.dump(out, open(R / "results" / "ext_sun_interior.json", "w"), indent=1); print({k: out[k] for k in ("minutes", "mt", "lt")})
