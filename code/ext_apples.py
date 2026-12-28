"""Product equation, stuck-reading rule and probe check on a commercial apple cold room
(Jedermann et al., Mendeley Data 10.17632/h4sghvyjyt.2, CC BY 4.0), test T5 (17 March - 23 April 2025, 102 bins).
dT/dt = (Tair + b - T)/tau is fitted on 18-31 March (before cooling is switched off) and then simulated without
correction from its first value to 23 April, over two periods with cooling off. Tair is the return or supply air of
the room (what a controller measures) or the air inside the same bin.
  python code/ext_apples.py -> results/ext_apples.json"""
import json
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parent.parent; D = R / "data_external" / "apples_h4sghvyjyt"
FIT = (1742317200, 1743438600)                                    # 18 March 18:00 CET - cooling off
OFF = {"off1": (1743438600, 1743490800), "off2": (1744052400, 1744114500)}   # _Events.txt, seconds UTC
END = 1745406000; TAU = np.geomspace(0.05, 400, 70)               # hours
def load(t, s):
    a = np.genfromtxt(D / t / f"{t}.{s}.txt", delimiter="\t", skip_header=2, usecols=(1, 2, 3), invalid_raise=False)
    a = a[~np.isnan(a[:, 0])]; return a[np.argsort(a[:, 0], kind="stable")]
def grid(a, col, t):
    ok = ~np.isnan(a[:, col]); x, y = a[ok, 0], a[ok, col]; v = np.interp(t, x, y)
    i = np.clip(np.searchsorted(x, t), 1, len(x) - 1); v[(x[i] - x[i - 1] > 7200) | (t < x[0]) | (t > x[-1])] = np.nan
    return v
def sim(u, y0, tau, h=1 / 60):
    k = 1 - np.exp(-h / tau); y = np.empty(len(u)); y[0] = y0
    for i in range(1, len(u)): y[i] = y[i - 1] + k * (u[i - 1] - y[i - 1])
    return y
def fillna(v):
    i = np.arange(len(v)); ok = ~np.isnan(v); return np.interp(i, i[ok], v[ok])
def rms(x): return round(float(np.sqrt(np.nanmean(x ** 2))), 3)
def episodes(a, dur=1200):
    k = np.r_[0, np.cumsum((np.diff(a[:, 1]) != 0) | (np.diff(a[:, 0]) > 300))]; n = 0; m = 0
    for g in np.split(np.arange(len(a)), np.flatnonzero(np.diff(k)) + 1):
        d = a[g[-1], 0] - a[g[0], 0]; m = max(m, d); n += d >= dur
    return int(n), round(m / 60, 1)
if __name__ == "__main__":
    S = {s: load("t5", s) for s in ("LoraR", "LoraS")}; P = {f"Lora{c}": load("t5", f"Lora{c}") for c in "ABEGHILM"}
    tf, tt = np.arange(*FIT, 60.0), np.arange(FIT[1], END, 60.0); out = {"product": {}, "off": {}, "air": {}}
    for s, a in P.items():
        yf, yt = grid(a, 2, tf), grid(a, 2, tt); rec = {"sd_fit": round(float(np.nanstd(yf)), 3)}
        for name, src in (("return", S["LoraR"]), ("supply", S["LoraS"]), ("bin", a)):
            uf, ut = fillna(grid(src, 1, tf)), fillna(grid(src, 1, tt)); ok = ~np.isnan(yf); y0 = yf[ok][0]; best = None
            for tau in TAU:
                e0 = np.exp(-np.arange(len(tf)) / 60 / tau); g = 1 - e0; r = (yf - sim(uf, 0, tau) - y0 * e0)[ok]
                b = float(r @ g[ok] / (g[ok] @ g[ok])); e = float(np.sqrt(np.mean((r - b * g[ok]) ** 2)))
                if best is None or e < best[0]: best = (e, tau, b)
            e, tau, b = best; p = sim(ut + b, yt[~np.isnan(yt)][0], tau); d = p - yt
            rec[name] = dict(tau_h=round(float(tau), 2), offset=round(b, 2), rmse_fit=round(e, 3), rmse_test=rms(d), max_err=round(float(np.nanmax(abs(d))), 2),
                bias=round(float(np.nanmean(d)), 2), rmse_const=rms(yt - yt[~np.isnan(yt)][0]),
                off={k: dict(rise_pred=round(float(p[(tt >= x) & (tt < z)][-1] - p[(tt >= x) & (tt < z)][0]), 2),
                     rise_meas=round(float(np.nanmean(yt[(tt >= z - 600) & (tt < z)]) - np.nanmean(yt[(tt >= x) & (tt < x + 600)])), 2)) for k, (x, z) in OFF.items()})
        out["product"][s] = rec
    for k, (x, z) in OFF.items():
        q = {}
        for s, a in S.items():
            v = grid(a, 1, tt); w = np.arange(x - 86400, x, 60.0); b0 = np.nanmean(grid(a, 1, w)); q[s] = dict(mean_24h_before=round(float(b0), 2), max_during=round(float(np.nanmax(v[(tt >= x) & (tt < z)])), 2), last=round(float(np.nanmean(v[(tt >= z - 600) & (tt < z)])), 2))
        out["off"][k] = dict(hours=round((z - x) / 3600, 1), **q)
    r, s = grid(S["LoraR"], 1, np.r_[tf, tt]), grid(S["LoraS"], 1, np.r_[tf, tt]); d = r - s
    out["air"] = dict(return_minus_supply=dict(median=round(float(np.nanmedian(d)), 2), p5=round(float(np.nanpercentile(d, 5)), 2), p95=round(float(np.nanpercentile(d, 95)), 2)))
    for t, L in dict(t2="S", t3="RS", t4="RS", t5="RS").items():
        for c in L:
            a = load(t, f"Lora{c}"); a = a[~np.isnan(a[:, 1])]; n, m = episodes(a); out["air"][f"{t}.{c}"] = dict(hours=round((a[-1, 0] - a[0, 0]) / 3600), d3=n, longest_min=m)
    q = lambda v: [round(float(x), 3) for x in (min(v), np.median(v), max(v))]; V = out["product"].values()
    out["summary"] = {n: dict(rmse_test=q([v[n]["rmse_test"] for v in V]), rmse_const=q([v[n]["rmse_const"] for v in V]), max_err=q([v[n]["max_err"] for v in V]), tau_h=q([v[n]["tau_h"] for v in V]),
        rise_err=q([v[n]["off"][k]["rise_pred"] - v[n]["off"][k]["rise_meas"] for v in V for k in OFF])) for n in ("return", "supply", "bin")}
    out["summary"]["rise_meas"] = {k: q([v["return"]["off"][k]["rise_meas"] for v in V]) for k in OFF}
    json.dump(out, open(R / "results" / "ext_apples.json", "w"), indent=1)
    print(json.dumps(out["summary"], indent=0)); print(out["off"]); print(out["product"]["LoraG"])
