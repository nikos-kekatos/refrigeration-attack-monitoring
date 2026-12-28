"""Product equation against simple predictors on the commercial apple cold room (data and periods of ext_apples.py, test T5).
All methods see the return air only and are set on the calibration period (18-31 March); the evaluation period is 31 March - 23 April.
  constant         mean fruit temperature of the calibration period
  air              return air
  air+b            return air plus an offset (least squares on the calibration period)
  ma, ma+b         causal moving average of the return air, window chosen on the calibration period, without and with an offset
  model            Eq. (1) with a time constant and an offset, started from the first fruit reading of the evaluation period
  model0           the same, started from the calibration mean instead
Underestimation: largest (measured - predicted). Cooling off: the two periods without cooling.
  python code/apples_baselines.py -> results/apples_baselines.json, results/apples_trace.json"""
import json
import numpy as np
from ext_apples import FIT, OFF, END, TAU, R, load, grid, sim, fillna
WIN = np.unique(np.round(np.geomspace(1, 5760, 70)).astype(int))          # minutes, up to 96 h
S = "ABEGHILM"
def ma(u, w):
    c = np.r_[0, np.cumsum(u)]; i = np.arange(1, len(u) + 1); a = np.maximum(i - w, 0); return (c[i] - c[a]) / (i - a)
rm = lambda x: float(np.sqrt(np.nanmean(x ** 2)))
if __name__ == "__main__":
    t = np.arange(FIT[0], END, 60.0); fit = t < FIT[1]; ev = ~fit; off = np.zeros(len(t), bool)
    for a, b in OFF.values(): off |= (t >= a) & (t < b)
    raw = grid(load("t5", "LoraR"), 1, t); air = fillna(raw); mas = {w: ma(air, w) for w in WIN}
    warm = np.arange(len(t)) >= 0; out = {"air_minutes_interpolated": [int(np.isnan(raw[fit]).sum()), int(np.isnan(raw[ev]).sum())], "sensors": {}}
    pred, meas = {}, {}
    for s in S:
        y = grid(load("t5", f"Lora{s}"), 2, t); ok = fit & ~np.isnan(y); P = {}; par = {}
        P["constant"] = np.full(len(t), y[ok].mean()); P["air"] = air; par["air+b"] = float((y - air)[ok].mean()); P["air+b"] = air + par["air+b"]
        w = min(WIN, key=lambda w: rm((y - mas[w])[ok])); P["ma"] = mas[w]; par["ma"] = int(w)
        w = min(WIN, key=lambda w: float(np.std((y - mas[w])[ok]))); b = float((y - mas[w])[ok].mean()); P["ma+b"] = mas[w] + b; par["ma+b"] = [int(w), b]
        best = None; n = int(fit.sum()); yf = y[fit]; k = ~np.isnan(yf); y0 = yf[k][0]
        for tau in TAU:
            e0 = np.exp(-np.arange(n) / 60 / tau); g = 1 - e0; r = (yf - sim(air[fit], 0, tau) - y0 * e0)[k]; b = float(r @ g[k] / (g[k] @ g[k])); e = rm(r - b * g[k])
            if best is None or e < best[0]: best = (e, float(tau), b)
        _, tau, b = best; par["model"] = [tau, b]; ye = y[ev]
        for name, x0 in (("model", ye[~np.isnan(ye)][0]), ("model0", y[ok].mean())):
            p = np.full(len(t), np.nan); p[ev] = sim(air[ev] + b, x0, tau); P[name] = p
        d = {m: (p - y) for m, p in P.items()}
        out["sensors"][s] = dict(par=par, valid_eval=round(float(np.mean(~np.isnan(ye))), 3), rmse={m: rm(x[ev]) for m, x in d.items()}, under={m: float(np.nanmax(-x[ev])) for m, x in d.items()},
                                 off={m: rm(x[off]) for m, x in d.items()}, under_off={m: float(np.nanmax(-x[off])) for m, x in d.items()})
        out["sensors"][s]["peaks"] = {k: dict(start=float(np.nanmean(y[(t >= a) & (t < a + 600)])), measured=float(np.nanmax(y[(t >= a) & (t < z)])), predicted=float(np.nanmax(P["model"][(t >= a) & (t < z)])))
                                      for k, (a, z) in OFF.items()}
        pred[s], meas[s] = P, y
    M = list(out["sensors"]["A"]["rmse"]); V = out["sensors"].values()
    out["summary"] = {m: dict(median_rmse=np.median([v["rmse"][m] for v in V]), max_rmse=max(v["rmse"][m] for v in V), max_under=max(v["under"][m] for v in V),
                              median_off=np.median([v["off"][m] for v in V]), max_off=max(v["off"][m] for v in V), max_under_off=max(v["under_off"][m] for v in V)) for m in M}
    out["model_better_than"] = {m: sum(v["rmse"]["model"] < v["rmse"][m] for v in V) for m in M}
    K = [(s, k, v["peaks"][k]) for s, v in out["sensors"].items() for k in OFF]
    out["peak_summary"] = dict(rise_measured=[min(q["measured"] - q["start"] for _, _, q in K), max(q["measured"] - q["start"] for _, _, q in K)],
                               error_without_L=[min(q["predicted"] - q["measured"] for s, _, q in K if s != "L"), max(q["predicted"] - q["measured"] for s, _, q in K if s != "L")],
                               warmest={k: max((q["measured"], s) for s, kk, q in K if kk == k) for k in OFF})
    print(out["peak_summary"], out["sensors"]["L"]["peaks"], out["sensors"]["G"]["peaks"])
    k = np.flatnonzero(ev)[::15]
    tr = {"days": ((t[k] - FIT[1]) / 86400).round(4).tolist(), "air": raw[k].round(3).tolist(), "off_days": {n: [(a - FIT[1]) / 86400, (b - FIT[1]) / 86400] for n, (a, b) in OFF.items()}}
    for s in S: tr[s] = {"meas": meas[s][k].round(3).tolist(), "model": pred[s]["model"][k].round(3).tolist(), "ma+b": pred[s]["ma+b"][k].round(3).tolist()}
    (R / "results" / "apples_baselines.json").write_text(json.dumps(out, indent=1)); (R / "results" / "apples_trace.json").write_text(json.dumps(tr))
    print("air", out["air_minutes_interpolated"], "better", out["model_better_than"])
    for m, v in out["summary"].items(): print(f"{m:9s}", {k: round(float(x), 3) for k, x in v.items()})
    for s, v in out["sensors"].items(): print(s, v["par"], v["valid_eval"], {m: round(x, 3) for m, x in v["rmse"].items()})
