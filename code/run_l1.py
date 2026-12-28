"""Run the RTLola device monitors (specs/l1_case.lola, specs/l1_room.lola) on every unit of an event file.
Trigger lines are merged into alarm episodes (consecutive triggers of the same rule at most 60 s apart).
  python run_l1.py <events.jsonl> <out.json>
"""
import json, re, subprocess, sys, tempfile
import os
from pathlib import Path
from events import read_jsonl, to_rtlola_csv

SPECS = Path(__file__).resolve().parent.parent / "specs"
RTLOLA = os.environ.get("RTLOLA_BIN", str(Path.home() / ".cargo/bin/rtlola-cli"))
LINE = re.compile(r"\[([\d.]+)\]\[Trigger\]\[#\d+\]\[Value\] = \"(D\d)")


def run_unit(events, store, unit, end=None, sched=None):
    """end: last time of the run; an all-absent row at that time keeps the monitor clock running after a
    unit falls silent (offline replay; online, the gateway clock does this)."""
    spec = SPECS / ("l1_room.lola" if unit.startswith(("fr", "lt")) else "l1_case.lola")
    rows = to_rtlola_csv(events, store, unit, sched)
    end = end if end is not None else max(e["ts"] for e in events)
    if int(rows[-1].split(",")[0]) < end:
        rows.append(f"{end},#,#,#,#,#")
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
        fh.write("\n".join(rows) + "\n")
    out = subprocess.run([RTLOLA, "monitor", "--csv-in", fh.name, "--csv-time-column", "1",
                          "--offline", "relative-secs", str(spec)], capture_output=True, text=True).stdout
    Path(fh.name).unlink()
    eps = {}
    for m in LINE.finditer(out):
        t, rule = float(m.group(1)), m.group(2)
        L = eps.setdefault(rule, [])
        if L and t - L[-1][1] <= 60:
            L[-1][1] = t
        else:
            L.append([t, t])
    return eps


def main(path, out):
    ev = read_jsonl(path)
    units = sorted({(e["store"], e["unit"]) for e in ev if e["kind"] == "tel"})
    res = {f"{s}/{u}": run_unit(ev, s, u) for s, u in units}
    Path(out).write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    r = main(sys.argv[1], sys.argv[2])
    tot = {}
    for u, eps in r.items():
        for rule, L in eps.items():
            tot[rule] = tot.get(rule, 0) + len(L)
    print("alarm episodes per rule:", tot)
