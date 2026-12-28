"""rt6 R1 : rule D2 with other thresholds, evaluated in one RTLola pass per unit.

D2 (specs/l1_case.lola, l1_room.lola): the valve is reported open outside the scheduled defrost window for the whole last
W = 10 min (cool_frac > 0.99, more than W/10 - 5 samples) and the air is not colder than W ago (t_now >= t_W).
Variant (W, d): the same with window W min and condition t_now >= t_W + d, i.e. the air must be at least d C warmer than
W ago. (10, 0) is the deployed D2. One generated spec per unit kind holds one trigger per variant; the specs are written
to a temporary directory (specs/ is not touched). The trigger lines are merged into episodes as run_l1 does (consecutive
triggers at most 60 s apart); the episode starts are D2 alarms, as in evaluate.l1_alarms.
Grids (one dimension at a time from the deployed values):
  GRID_W = window W in min with d = 0;  GRID_D = margin d in C with W = 10 min.
"""
import os, re, subprocess, tempfile
from pathlib import Path
from events import to_rtlola_csv
import run_l1

GRID_W = (10, 15, 20, 30, 45, 60, 90)
GRID_D = (0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0)
VARIANTS = [(w, 0.0) for w in GRID_W] + [(10, d) for d in GRID_D]
LINE = re.compile(r"\[([\d.]+)\]\[Trigger\]\[#\d+\]\[Value\] = \"X(\d+) ")
_SPEC = {}
# evaluate.py --d2-grid KEY ... restricts a run to these variant keys (the evaluation runs use the tuned ones only)


def key(w, d):
    return f"W{w}_d{d:g}"


def parse(k):
    w, d = k[1:].split("_d")
    return int(w), float(d)


def spec_text(room, variants=None):
    variants = VARIANTS if variants is None else variants
    head = ["input t_air: Float64", "input setpoint: Float64", "input cool_on: Float64", "input defrost: Float64",
            "input sched: Float64",
            "output run_cool: Float64 := if cool_on > 0.5 && sched < 0.5 then 1.0 else 0.0",
            "output t_now @0.1Hz := t_air.hold().defaults(to: 0.0)"]
    for w in sorted({w for w, _ in variants}):
        s = 60 * w
        head += [f"output cf{w} @0.1Hz := run_cool.aggregate(over: {s}s, using: avg).defaults(to: 0.0)",
                 f"output tw{w} @0.1Hz := t_now.offset(by: -{s // 10}).defaults(to: 1000.0)",
                 f"output nw{w} @0.1Hz := t_air.aggregate(over: {s}s, using: count)"]
    for i, (w, d) in enumerate(variants):
        dd = f" + {d:.2f}" if d else ""
        head.append(f'trigger @0.1Hz nw{w} > {60 * w // 10 - 5} && cf{w} > 0.99 && t_now >= tw{w}{dd} "X{i} D2 variant"')
    return "\n".join(head) + "\n"


def spec_path(room, variants):
    k = (room, tuple(variants))
    if k not in _SPEC:
        d = Path(tempfile.mkdtemp(prefix="rt6_d2_"))
        p = d / ("d2_room.lola" if room else "d2_case.lola")
        p.write_text(spec_text(room, variants))
        _SPEC[k] = p
    return _SPEC[k]


def grid_unit(events, store, unit, end, sched, variants=None):
    """{variant key: [episode start ts, ...]} for one unit (events may be pre-filtered to the unit)."""
    variants = VARIANTS if variants is None else variants
    rows = to_rtlola_csv(events, store, unit, sched)
    if int(rows[-1].split(",")[0]) < end:
        rows.append(f"{end},#,#,#,#,#")
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
        fh.write("\n".join(rows) + "\n")
    out = subprocess.run([run_l1.RTLOLA, "monitor", "--csv-in", fh.name, "--csv-time-column", "1", "--offline",
                          "relative-secs", str(spec_path(unit.startswith(("fr", "lt")), variants))], capture_output=True, text=True).stdout
    Path(fh.name).unlink()
    eps = {}
    for m in LINE.finditer(out):
        t, i = float(m.group(1)), int(m.group(2))
        L = eps.setdefault(i, [])
        if L and t - L[-1][1] <= 60:
            L[-1][1] = t
        else:
            L.append([t, t])
    return {key(*variants[i]): [int(a) for a, b in L] for i, L in sorted(eps.items())}


def grid_all(events, end, meta, keys=None):
    """keys: variant keys to evaluate (default: all of VARIANTS)."""
    variants = None if not keys else [parse(k) for k in keys]
    by = {}
    for e in events:
        if e["kind"] == "tel":
            by.setdefault((e["store"], e["unit"]), []).append(e)
    sch = {tuple(n.split("/")): (meta["df_offset"][i], meta["df_period"][i], meta["df_dur"][i])
           for i, n in enumerate(meta["units"])}
    return {f"{s}/{u}": grid_unit(by[(s, u)], s, u, end, sch.get((s, u)), variants) for s, u in sorted(by)}
