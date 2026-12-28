"""Per-tier traffic and monitor cost (re-draft for Computer Networks).

Traffic, from one normal run (6 stores x 30 h, seed 1) plus the A1 run (same seed):
  * device -> store gateway: every telemetry event as its JSON payload (what MQTT carries; MQTT and TCP
    framing are not counted), plus commands, sessions, the per-unit (dedicated) meter readings and the two rack-meter readings per store;
  * store gateway -> fleet: what the fleet tier needs, namely the commands (for F1-F3), store alarms
    (S1-S5, O-PUNSAT/UNSAT/ENERGY/RACK, D1-D5 episodes) and one evidence-status message per store per minute.
Cost: wall-clock time of each monitor on the normal run, per unit-day or store-day, single core
(Apple silicon laptop; numbers are indicative).
MonPoly is timed on the nine formula files of evaluate.MP_SPECS (S1 has two: s1_unauth_set and s1_unauth_mode;
S2-S5; F1-F3), i.e. eight rules (round-1 audit item 1; the JSON key was renamed from ..._all_8_specs, value unchanged).
Writes results/cost_traffic.json.
"""
import json, subprocess, tempfile, time
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import run_l1
from events import to_monpoly
import evaluate as E
import attacks as A

RES = Path(__file__).resolve().parent.parent / "results"


def nbytes(e):
    return len(json.dumps(e, separators=(",", ":")).encode())


def uplink(events, alarms, n_stores, hours):
    cmd = sum(nbytes(e) for e in events if e["kind"] in ("cmd", "session"))
    al = sum(len(json.dumps({"ts": t, "rule": r, "store": s}, separators=(",", ":"))) for t, r, s in alarms)
    status = n_stores * int(hours * 60) * len(json.dumps({"ts": 0, "store": "s000", "ev": "sound"}, separators=(",", ":")))
    return cmd + al + status


def main():
    n, hours = 6, 30
    out = {}
    for name, script in (("normal", []), ("A1", A.a1(n))):
        ev, truth, meta = S.run(n, hours, seed=1, script=script)
        tel = [e for e in ev if e["kind"] == "tel"]
        out.setdefault("meter_bytes_per_store_hour", round(sum(nbytes(e) for e in ev if e["kind"] == "meter") / (n * hours)))
        down = sum(nbytes(e) for e in ev)
        # alarms as in evaluate.run_one (device, store, observer)
        t0 = time.perf_counter(); l1, l1res = E.l1_alarms(ev, hours * 3600, meta); t_l1 = time.perf_counter() - t0
        t0 = time.perf_counter(); mp = E.monpoly_alarms(ev); t_mp = time.perf_counter() - t0
        t0 = time.perf_counter(); rk = []; obs = O.run_observer(ev, meta, rack=rk); t_ob = time.perf_counter() - t0
        alarms = l1 + mp + [(v["ts"], "O", v["store"]) for v in obs if v["verdict"] in ("PUNSAT", "UNSAT") or v["energy_alarm"]]
        alarms += [(x["ts"], "O-RACK", x["store"]) for x in rk if x["alarm"]]
        up = uplink(ev, alarms, n, hours)
        store_h = n * hours
        out[name] = dict(
            events=len(ev), telemetry_events=len(tel),
            device_to_gateway_bytes_per_store_hour=round(down / store_h),
            gateway_to_fleet_bytes_per_store_hour=round(up / store_h),
            reduction_factor=round(down / up, 1),
            alarms=len(alarms))
        if name == "normal":
            units = len(meta["units"])
            out["cost"] = dict(
                rtlola_s_per_unit_day=round(t_l1 / units / (hours / 24), 3),
                monpoly_s_per_store_day_all_9_formulas=round(t_mp / n / (hours / 24), 3),
                observer_us_per_event=round(t_ob / sum(1 for e in ev if e["kind"] in ("tel", "meter")) * 1e6, 2),
                note="RTLola includes CSV export and process start per unit; MonPoly includes log export; single run")
        print(name, out[name])
    print(out["cost"])
    (RES / "cost_traffic.json").write_text(json.dumps(out, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    main()
