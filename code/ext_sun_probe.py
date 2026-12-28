"""Probe check P1 on two sensors at almost the same place in the laboratory medium-temperature case (Sun et al.):
probe = T-315 (undocumented; chosen because it follows the supply air, correlation 0.99 on BaselineTestA),
reported = T-MTCase-Sup. P1 alarms when probe - reported > threshold for 5 min.
  python code/ext_sun_probe.py -> results/ext_sun_probe.json"""
import csv, json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parent.parent; S = R / "data" / "sun2021"
F = [f"BaselineTest{c}" for c in "ABCDE"] + ["Fault1_DisplayCaseDoorOpen", "Fault3_EvapValveFailure", "Fault4_MTEvapFanFailure", "Fault5_CondAPBlock", "Fault6_MTEvapAPBlock"]
def go(n):
    with open(S / f"{n}.csv") as f:
        r = csv.reader(f); h = next(r); i, j = h.index("T-315"), h.index("T-MTCase-Sup")
        rows = [(x[0], x[i], x[j]) for x in r]
    step = 86400 / len(rows)                                      # each file covers one day
    d = np.array([(float(a) - float(b)) / 1.8 if a and b and float(a) > -900 and float(b) > -900 else np.nan for _, a, b in rows])
    w = int(10 / step); d = d[: len(d) // w * w].reshape(-1, w).mean(1)   # 10-s means
    al = {}
    for thr in (0.5, 1.0, 1.5, 2.0, 3.0):
        run = ep = 0
        for v in d:
            run = run + 1 if v > thr else 0; ep += run == 31
        al[thr] = ep
    m = np.array([d[k:k + 31].min() for k in range(len(d) - 31)])
    return n, dict(mean=round(float(np.nanmean(d)), 2), sd=round(float(np.nanstd(d)), 2), max=round(float(np.nanmax(d)), 2), max_5min=round(float(np.nanmax(m)), 2), alarms=al)
if __name__ == "__main__":
    with ProcessPoolExecutor(4) as p: out = dict(p.map(go, F))
    json.dump(out, open(R / "results" / "ext_sun_probe.json", "w"), indent=1)
    for k, v in out.items(): print(k, v)
