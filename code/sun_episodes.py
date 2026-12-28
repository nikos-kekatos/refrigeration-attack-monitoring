"""Warm episodes in the Sun et al. event streams: LT supply air above -10 C, MT supply air above 5 C.
They are defrost cycles in the baselines (no defrost signal in the data) and the benign look-alikes of
attack A1. Writes results/sun_warm_episodes.json. Run after load_sun.py."""
import glob, json
from pathlib import Path
from events import read_jsonl

THR = {"lt": -10.0, "mt": 5.0}


def episodes(x, thr):
    eps, cur = [], None
    for ts, t in x:
        if t > thr:
            cur = [ts, ts, t] if cur is None else [cur[0], ts, max(cur[2], t)]
        elif cur is not None:
            eps.append(cur); cur = None
    return eps + ([cur] if cur else [])


out = {}
for fn in sorted(glob.glob(str(Path(__file__).resolve().parent.parent / "data/events/sun_*.jsonl"))):
    ev, r = read_jsonl(fn), {}
    for u, thr in THR.items():
        eps = episodes([(e["ts"], e["t_air"]) for e in ev if e["unit"] == u and e["t_air"] is not None], thr)
        r[u] = dict(threshold_C=thr, n=len(eps), start_h=[round(a / 3600, 2) for a, b, m in eps],
                    dur_min=[round((b - a) / 60, 1) for a, b, m in eps], max_C=[round(m, 1) for a, b, m in eps])
    name = Path(fn).stem.replace("sun_", "")
    out[name] = r
    print(f"{name:28s} LT n={r['lt']['n']} dur={r['lt']['dur_min']} max={r['lt']['max_C']} | "
          f"MT n={r['mt']['n']} dur {min(r['mt']['dur_min'])}-{max(r['mt']['dur_min'])} min, max {max(r['mt']['max_C'])} C")
(Path(__file__).resolve().parent.parent / "results/sun_warm_episodes.json").write_text(json.dumps(out, indent=1))
