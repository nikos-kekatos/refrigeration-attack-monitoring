"""Two additions to the main tables from stored runs (no simulation) -> ../results/table_gaps.json
schedule: attacked stores (of 140, nine scenarios of tab:schedule) with the alarm within the nominal deadline, per method. Alarm sources as
  in compare_rt5 (SCH) and compare_rt6 (observer, planned end); TD from the same runs. Timely counts are recomputed as a check.
traffic: bytes per store-hour from the store to the cloud, per combination of tiers, as cost_traffic.uplink counts them (compact JSON
  payloads): alarms of the tiers present, the store status once per minute, and the command and session log only if the fleet tier runs.
  Normal operation, stored runs N0 seeds 1-10 (no alarm); the log is rebuilt from the benign operations of each seed.
"""
import json
import attacks as A, evaluate as E, sim_store as S
from compare_rt5 import sch_alarms
from compare_rt6 import pe_run
from cost_traffic import nbytes
from events import cmd
RES = E.RES
load = lambda f: json.loads((RES / f).read_text())
AT = ["A1r", "A2c3", "A2c6", "A2cK", "A2m", "A2mr", "A2mo", "A2s", "A2so"]
VER = lambda r: r in ("O-PUNSAT", "O-UNSAT")


def schedule():
    b = {u: v["ttv_lower_bound_min"] for u, v in load("reach_tth.json").items() if u[0] != "_"}
    e12 = [r for r in load("eval_runs_rt5_e12.json") if r["scenario"] in AT]
    r2 = [r for r in load("eval_runs_rt6_r2.json") if r["scenario"] in AT]
    X = load("compare_rt5.json")["E2"]["X_min"]
    import inspect; print(inspect.signature(sch_alarms), X)
    g60 = X["G60"] if isinstance(X, dict) else X
    M = {"SCH_X0": (e12, lambda r: sch_alarms(r, 0, 60), lambda q: q.startswith("SCH")),
         "SCH_30": (e12, lambda r: sch_alarms(r, g60, 60), lambda q: q.startswith("SCH")),
         "observer": (r2, None, VER), "planned_end": ([pe_run(r) for r in r2], None, VER), "TD": (e12, None, lambda q: q == "TD")}
    out = {}
    for k, (runs, extra, p) in M.items():
        n = ok = dl = 0
        for r in runs:
            al = [a for a in r["alarms"] if not a[2].startswith("SCH")] + (extra(r) if extra else [])
            for s, t0 in r["start"].items():
                n += 1; hs = r["hs"].get(s, t0); f = E.first(al, t0, s, p)
                if f is None: continue
                t = max(f[0], hs)
                ok += s in r["harm"] and t < r["harm"][s]
                dl += (t - hs) / 60 < min(b[u] for u in r["units"][s] if b.get(u) is not None)
        out[k] = dict(n=n, timely=ok, deadline=dl)
    return out


def traffic():
    log = 0; H = A.HOURS
    for seed in range(1, 11):
        f = S.Fleet(E.N_STORES, seed)
        for e in S.benign_ops(f, H, seed + 1):
            log += nbytes(cmd(e["ts"], e["store"], e["unit"], e["cmd"], e["value"], e.get("session"), e.get("src", "unknown"))
                          if e["kind"] == "cmd" else e)
    status = 60 * len(json.dumps({"ts": 0, "store": "s000", "ev": "sound"}, separators=(",", ":")))
    n0 = [r for r in load("eval_runs.json") if r["scenario"] == "N0"]
    assert len(n0) == 10 and not any(a[0] >= E.WARMUP for r in n0 for a in r["alarms"])
    lg = log / (10 * E.N_STORES * H)
    c = load("cost_traffic.json")
    return dict(status_bytes_per_store_hour=status, log_bytes_per_store_hour=round(lg, 1), without_fleet=status, with_fleet=round(status + lg),
                raw_telemetry_bytes_per_store_hour=c["normal"]["device_to_gateway_bytes_per_store_hour"],
                seed1_uplink_stored=c["normal"]["gateway_to_fleet_bytes_per_store_hour"])


if __name__ == "__main__":
    o = dict(schedule=schedule(), traffic=traffic()); (RES / "table_gaps.json").write_text(json.dumps(o, indent=1)); print(json.dumps(o, indent=1))
