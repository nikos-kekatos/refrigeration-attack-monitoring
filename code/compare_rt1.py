"""Comparison tables for option set 1 (no simulation; reads result JSON; writes results/compare_rt1.json).

Metering : per scenario, the stacks 'full (dedicated)' and 'residual (dedicated)' with ideal dedicated
meters (eval_summary.json / eval_summary_valve.json / eval_summary_a3ps.json) and with realistic, calibrated dedicated
meters (eval_summary_realmeter.json), next to the rack-meter stacks 'full' and 'residual (rack)' (from the ideal
runs; the rack meter is the same in both runs). Normal operation: alarms of the realmeter N0 runs, with per-unit
O-ENERGY alarm blocks and episodes. Stealthy attacker : eval_summary_a3ps.json. Electric case defrost
: eval_summary_heater.json against eval_summary.json for A1, A1r, A2cK.
"""
import json
from pathlib import Path

RES = Path(__file__).resolve().parent.parent / "results"
L = lambda f: json.loads((RES / f).read_text()) if (RES / f).exists() else {}


def cell(x):
    if x is None:
        return "-"
    return (f"{x['detected']}/{x['store_attacks']}, late {x['violation_at_or_before_alarm']}/{x['harmed_stores']}, "
            f"med {x['det_min_median']}, min margin {x['margin_min_min']}, deadline {x['within_deadline']}")


def episodes(blocks):
    n, last = 0, {}
    for ts, s, u in sorted(blocks, key=lambda b: (b[1], b[2], b[0])):
        if last.get((s, u)) != ts - 300:
            n += 1
        last[(s, u)] = ts
    return n


def main():
    ideal = {**L("eval_summary.json"), **L("eval_summary_valve.json"), **L("eval_summary_a3ps.json")}
    real = L("eval_summary_realmeter.json")
    out = {"metering": {}, "a3ps": {}, "heater": {}}
    print("== Metering: ideal vs realistic dedicated meters vs rack meters")
    for n in ("A3n", "A3n1", "A3p", "A3pR", "A3n1v", "A3pv", "A3pRv", "A3pS", "A3pSv"):
        if n not in real:
            continue
        row = {}
        for lab, src, st in (("full (dedicated), ideal", ideal, "full (dedicated)"),
                             ("full (dedicated), realistic", real, "full (dedicated)"),
                             ("residual (dedicated), ideal", ideal, "residual (dedicated)"),
                             ("residual (dedicated), realistic", real, "residual (dedicated)"),
                             ("full (rack)", ideal, "full"), ("residual (rack)", ideal, "residual (rack)")):
            x = src.get(n, {}).get(st)
            row[lab] = x and {k: x[k] for k in ("detected", "store_attacks", "violation_at_or_before_alarm",
                                                "harmed_stores", "det_min_median", "margin_min_min", "within_deadline")}
            print(f"{n:6s} {lab:34s} {cell(x)}")
        out["metering"][n] = row
    runs = L("eval_runs_realmeter.json") or []
    n0 = [r for r in runs if r["scenario"] == "N0"]
    if n0:
        blocks = [b for r in n0 for b in r.get("unit_energy_alarm_blocks", [])]
        eps = sum(episodes(r.get("unit_energy_alarm_blocks", [])) for r in n0)
        out["metering"]["N0_realistic"] = dict(summary=real.get("N0"), unit_energy_alarm_blocks=len(blocks),
                                               unit_energy_alarm_episodes=eps,
                                               units=len({(r["seed"], s, u) for r in n0 for t, s, u in r.get("unit_energy_alarm_blocks", [])}))
        print("N0 realistic:", out["metering"]["N0_realistic"])
    print("N0 ideal (eval_summary.json):", ideal.get("N0"))
    a = L("eval_summary_a3ps.json")
    print("== A3pS (CUSUM-stealthy against O2), ideal meters")
    for n in ("A3pS", "A3pSv"):
        if n in a:
            out["a3ps"][n] = {st: a[n][st] for st in ("full", "full (dedicated)", "residual (dedicated)",
                                                         "residual (rack)", "device", "observer", "observer (dedicated)")}
            for st, x in out["a3ps"][n].items():
                print(f"{n:6s} {st:22s} {cell(x)}")
    ar = L("eval_runs_a3ps.json") or []
    ttv = {}
    for r in ar:
        for s, t in r["harm"].items():
            if s in r["start"]:
                ttv.setdefault(r["scenario"], []).append(round((t - r["hs"].get(s, r["start"][s])) / 60, 1))
    out["a3ps"]["ttv_min"] = {k: sorted(v) for k, v in ttv.items()}
    print("A3pS time from attack to first violation (min):", out["a3ps"]["ttv_min"])
    h = L("eval_summary_heater.json")
    print("== Electric case defrost (1 kW during forced defrost) vs off-cycle")
    for n in ("A1", "A1r", "A2cK"):
        if n not in h:
            continue
        out["heater"][n] = {}
        for st in ("full", "full (dedicated)", "observer", "T1", "TD", "device", "command-only"):
            out["heater"][n][st] = dict(heater=h[n][st], offcycle=ideal[n][st])
            print(f"{n:5s} {st:18s} heater: {cell(h[n][st])}\n{'':24s} off-cycle: {cell(ideal[n][st])}")
        out["heater"][n]["deadline_min"] = dict(heater=h[n]["deadline_min"], offcycle=ideal[n]["deadline_min"])
    if h:
        out["heater"]["N0"] = h.get("N0")
        print("N0 heater:", h.get("N0"))
    (RES / "compare_rt1.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
