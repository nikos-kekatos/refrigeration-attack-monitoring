"""Violation time per unit against the lower bound of that unit on the plant with a different structure (I4unit).
python unit_bound_check.py -> ../results/unit_bound_I4.json"""
import json
from collections import Counter
import evaluate as E

b = json.loads((E.RES / "reach_tth_I4.json").read_text())
c, ratio = Counter(), []
for r in json.loads((E.RES / "eval_runs_inst_I4unit.json").read_text()):
    for u, v in r["unit_first"].items():
        s, x = u.split("/")
        if v["harm"] is None or s not in r["hs"] or x not in r["units"][s]:
            continue
        t = (v["harm"] - r["hs"][s]) / 60
        c["violations"] += 1
        for k, q in (("before_nominal", "ttv_lower_bound_min"), ("before_cf_box", "ttv_lower_bound_cf_box_min")):
            c[k] += t < b[x][q]
        # temperatures are recorded once a minute, so the crossing can be up to 1 min earlier than the recorded time
        c['within_1min_of_nominal'] += t - 1 < b[x]['ttv_lower_bound_min']
        ratio.append((round(t / b[x]["ttv_lower_bound_min"], 2), r["scenario"], r["seed"], u, round(t, 1)))
out = dict(violations=c["violations"], before_nominal=c["before_nominal"], before_cf_box=c["before_cf_box"], within_1min_of_nominal=c["within_1min_of_nominal"], tightest=sorted(ratio)[:5])
(E.RES / "unit_bound_I4.json").write_text(json.dumps(out, indent=1))
print(out)
