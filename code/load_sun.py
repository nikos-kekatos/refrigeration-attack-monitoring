"""Convert the Sun et al. (2021) supermarket refrigeration data to the case-study event schema (events.py).

Dataset: Figshare 10.6084/m9.figshare.13232627 (CC BY 4.0), files in data/sun2021 (md5 checked against
Figshare). Facts used (Sun et al., Scientific Data, PMC8159987, and the files):
  * one MT case (open vertical multi-deck, off-cycle defrost) and one LT case (4-door, electric defrost),
    Danfoss AK-CC 550A case controllers; discharge-air setpoints MT 30 F (-1.1 C), LT -6 F (-21 C);
  * temperatures in F, compressor powers in kW; 1 s samples (Fault2: 3 s); Fault2 and Fault3 have
    minute-resolution timestamps, so their rows are spread evenly over the stamped span;
  * data rows have 164 fields; the derived columns of the header (Tsetpt and later) are absent,
    so there is no setpoint signal; the setpoint field is filled with the documented setpoint;
  * missing sensors are coded about -98,600 and become null.
Mapping: MT unit t_air = T-MTCase-Sup, t_ret = T-MTCase-Ret, power = W_MT-COMP1..3 (rack, shared);
LT unit t_air = T-LTcase-Sup, t_ret = T-LTcase-Ret, power = W_LT-COMP1..2. cool_on and mode are null
(no valve or defrost signal in the files).

  python load_sun.py [--every 10]    -> data/events/sun_<file>.jsonl (+ summary json)
"""
import argparse, csv, glob, json, os
from datetime import datetime
from pathlib import Path
from events import tel, write_jsonl

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "sun2021"
DST = ROOT / "data" / "events"
SETPOINT = {"mt": -1.1, "lt": -21.0}


def f2c(x):
    return None if x is None else (x - 32.0) / 1.8


def num(s):
    try:
        v = float(s)
    except ValueError:
        return None
    return None if v < -9000 else v


def parse_ts(s):
    s = " ".join(s.split())
    for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    raise ValueError(s)


def convert(fn, every, store="lab"):
    r = csv.reader(open(fn))
    h = next(r)
    ix = {c: h.index(c) for c in ["T-MTCase-Sup", "T-MTCase-Ret", "T-LTcase-Sup", "T-LTcase-Ret",
                                  "W_MT-COMP1", "W_MT-COMP2", "W_MT-COMP3", "W_LT-COMP1", "W_LT-COMP2"]}
    ev, t0, last, gaps = [], None, None, 0
    rows = list(r)
    minute_stamps = len(" ".join(rows[0][0].split()).split(":")) == 2
    span = (parse_ts(rows[-1][0]) - parse_ts(rows[0][0])).total_seconds() + (59 if minute_stamps else 0)
    for k, row in enumerate(rows):
        t = parse_ts(row[0])
        t0 = t0 or t
        # Fault2/Fault3 carry minute-resolution stamps: spread the rows evenly over the stamped span
        ts = int(k * span / (len(rows) - 1)) if minute_stamps else int((t - t0).total_seconds())
        if last is not None and ts - last > 5 * max(1, every):
            gaps += 1
        if k % every:
            continue
        last = ts
        g = lambda c: num(row[ix[c]])
        pmt = [g(c) for c in ("W_MT-COMP1", "W_MT-COMP2", "W_MT-COMP3")]
        plt_ = [g(c) for c in ("W_LT-COMP1", "W_LT-COMP2")]
        ev.append(tel(ts, store, "mt", f2c(g("T-MTCase-Sup")), f2c(g("T-MTCase-Ret")), SETPOINT["mt"],
                      None, None if None in pmt else sum(pmt)))
        ev.append(tel(ts, store, "lt", f2c(g("T-LTcase-Sup")), f2c(g("T-LTcase-Ret")), SETPOINT["lt"],
                      None, None if None in plt_ else sum(plt_)))
    return ev, gaps, t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=10, help="keep every n-th row (1 = all)")
    a = ap.parse_args()
    DST.mkdir(parents=True, exist_ok=True)
    summary = {}
    for fn in sorted(glob.glob(str(SRC / "*.csv"))):
        name = Path(fn).stem
        ev, gaps, t0 = convert(fn, a.every)
        write_jsonl(DST / f"sun_{name}.jsonl", ev)
        s = {}
        for u in ("mt", "lt"):
            x = [e["t_air"] for e in ev if e["unit"] == u and e["t_air"] is not None]
            s[u] = dict(n=len(x), t_air_min=round(min(x), 2), t_air_max=round(max(x), 2),
                        t_air_median=round(sorted(x)[len(x) // 2], 2))
        summary[name] = dict(date=t0.strftime("%Y-%m-%d"), duration_h=round(ev[-1]["ts"] / 3600, 2),
                             gaps_over_5_samples=gaps, every=a.every, **s)
        print(name, summary[name])
    (DST / "sun_summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
