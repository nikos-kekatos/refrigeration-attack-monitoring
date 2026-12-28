"""Store attacks of the main scenarios whose first alarm of the full hierarchy misses the static deadline, by outcome and scenario
(stored runs, no simulation). python deadline_misses.py -> ../results/deadline_misses.json"""
import json
from collections import defaultdict
import attacks as A, evaluate as E
b = {u: v["ttv_lower_bound_min"] for u, v in json.loads((E.RES / "reach_tth.json").read_text()).items() if u[0] != "_"}
MAIN = "A1 A1r A1s A2a A2b A2c3 A2c6 A2cK A3 A3n A3n1 A3m A3r A3p A3pR A4c A4g A4w A5 A6 A6s".split()
P = defaultdict(lambda: defaultdict(int)); T = defaultdict(int)
for r in json.loads((E.RES / "eval_runs.json").read_text()):
    if r["scenario"] not in MAIN: continue
    for s, t0 in r["start"].items():
        hs, h = r["hs"].get(s, t0), r["harm"].get(s); f = E.first(r["alarms"], t0, s, E.STACKS["full"])
        d = None if f is None else max(f[0], hs); dl = 60 * min(b[u] for u in r["units"][s] if b.get(u))
        k = "met" if d is not None and d - hs < dl else "missed, no violation" if h is None else "missed, before violation" if d is not None and d < h else "missed, no alarm" if d is None else "missed, after violation"
        T[k] += 1; P[r["scenario"]][k] += 1
out = dict(total=dict(T), n=sum(T.values()), scenarios={k: dict(v) for k, v in P.items()})
(E.RES / "deadline_misses.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=0))
