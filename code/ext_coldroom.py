"""Rules D3 and D5, position spread and door openings on the cold-room recordings
(Zenodo 10.5281/zenodo.15130001, CC BY 4.0; nine DHT22 loggers, 5 s, 0.1 C resolution).
SENSOR01 and SENSOR02 are left out of the totals: their readings jump to room temperature at the logged
"Products out" times, so they travelled with the products. The room is evaluated from 3 September.
  python code/ext_coldroom.py -> results/ext_coldroom.json"""
import io, json, zipfile
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parent.parent
D = R / "data_external" / "coldroom_15130001"
z = zipfile.ZipFile(D / "Preprocessed.zip"); S = {}
out = {"sensors": {}}
for n in sorted(z.namelist()):
    d = pd.read_csv(io.BytesIO(z.read(n)), sep=";")
    d.index = pd.to_datetime(d.Date + " " + d.Time, format="%d.%m.%Y %H:%M:%S", errors="coerce")
    d = d[d.index.notna()]; t = pd.to_numeric(d.Temperature, errors="coerce").dropna(); t = t[~t.index.duplicated()].sort_index()
    s = n[:8]; S[s] = t
    g = t.index.to_series().diff().dt.total_seconds()
    # D3: runs of identical values lasting at least 20 min; no gap over 60 s inside a run
    def runs(x):
        k = ((x != x.shift()) | (x.index.to_series().diff().dt.total_seconds() > 60)).cumsum()
        a = x.index.to_series().groupby(k.values); L = (a.last() - a.first()).dt.total_seconds() / 60
        return L
    L = runs(t); hrs = (t.index[-1] - t.index[0]).total_seconds() / 3600
    out["sensors"][s] = dict(n=len(t), hours=round(hrs, 1), t_med=round(float(t.median()), 2),
        gaps_over_60s=int((g > 60).sum()), max_gap_min=round(float(g.max()) / 60, 1),
        d3_episodes_20min=int((L >= 20).sum()), longest_identical_min=round(float(L.max()), 1),
        d3_episodes_60min=int((L >= 60).sum()))
FIX = [s for s in S if s not in ("SENSOR01", "SENSOR02")]
q = [out["sensors"][s] for s in FIX]
out["fixed"] = dict(loggers=len(FIX), hours=round(sum(x["hours"] for x in q), 1), d3_20min=sum(x["d3_episodes_20min"] for x in q),
    longest_identical_min=max(x["longest_identical_min"] for x in q), gaps_over_60s=sum(x["gaps_over_60s"] for x in q))
S = {s: S[s] for s in FIX}
M = pd.DataFrame({s: t.resample("5min").mean() for s, t in S.items()})
fix = M.loc["2024-09-03":"2024-09-10"]
sp = (fix.max(axis=1) - fix.min(axis=1))[fix.notna().sum(axis=1) >= 4]
out["spread_5min_C"] = dict(n=len(sp), median=round(float(sp.median()), 2), p95=round(float(sp.quantile(.95)), 2), max=round(float(sp.max()), 2))
a = pd.read_csv(D / "experiment_actions.csv", sep=";"); o = a[a.Action == "Door opened"]
o = o.assign(s=pd.to_datetime(o.Date + " " + o["Start Time"]), e=pd.to_datetime(o.Date + " " + o["End Time"]))
dur = (o.e - o.s).dt.total_seconds() / 60
rise = {}
for s, t in S.items():
    r = []
    for b, e in zip(o.s, o.e):
        p, q = t[b - pd.Timedelta("5min"):b], t[b:e + pd.Timedelta("5min")]
        if len(p) > 20 and len(q) > 20: r.append(float(q.max() - p.median()))
    if r: rise[s] = dict(n=len(r), median=round(float(np.median(r)), 2), max=round(max(r), 2))
out["door"] = dict(n=len(o), median_min=float(dur.median()), max_min=float(dur.max()), rise_C=rise)
L4 = fix[["SENSOR04","SENSOR06","SENSOR07","SENSOR08"]].dropna(); d4 = L4.max(axis=1) - L4.min(axis=1)
out["spread_4_loggers_C"] = dict(n=len(d4), median=round(float(d4.median()), 2), max=round(float(d4.max()), 2), offset_from_mean={c: round(float((L4[c] - L4.mean(axis=1)).mean()), 2) for c in L4})
json.dump(out, open(R / "results" / "ext_coldroom.json", "w"), indent=1); print({k: v for k, v in out.items() if k != "sensors"})
