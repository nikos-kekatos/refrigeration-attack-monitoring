"""End-to-end evaluation of the monitoring tiers on every scenario.

Per scenario and seed: simulate 6 stores x 30 h (attacks at 26 h), run
  device   RTLola D1-D5 (run_l1.py)                         alarms  D1..D5
  store    MonPoly S1-S4                                     alarms  S1..S4
           observer.py                                       alarms  O-PUNSAT, O-UNSAT, O-ENERGY (per-unit
                                                             meters), O-RACK (rack meters)
  fleet    MonPoly F1-F3; evidence status from D5; gateway heartbeat timeout   F1..F3, EV-*, EV-HB
  baselines (option group 6), on the reported air temperature and mode, as a building-management system sees them:
    T1   high-temperature alarm with the default delays of the Danfoss EET series user guide: reported air
         above the limit for Htd = 30 min, or for Pdd = 60 min if the excursion starts during a defrost or
         within 60 min after it;
    T1S  the same alarm suppressed during defrost and for 60 min after it (alarm inhibited in defrost);
    TD   maximum-defrost alarm: a reported defrost episode longer than the configured duration + 5 min
         (45 min cases, 35 min rooms).
Outages (scenario actions handled here, not in the plant):
  gateway_down  the store gateway sees nothing (telemetry, meters, commands and sessions of that store are
                dropped before the store and fleet monitors) and sends no heartbeat; the device monitoring nodes
                read the controllers directly and keep monitoring (second batch, 2026-11-15), and their alarms
                are delivered to the cloud when the gateway returns (never, if it does not);
  wan_down      the gateway monitors locally (local alarm time = t) but alarms and heartbeats reach the cloud
                only when the link returns (cloud delivery time = end of outage). Fleet rules run on the
                commands as delivered to the cloud: a command of a store whose uplink is down arrives at the end
                of the outage (second batch).
Delivery is modelled, not measured: zero outside outages.
Device rules D2 and D3 are gated by the configured defrost schedule (column sched), D4 by the reported mode.
Rule S5 (parameter writes) runs at the store gateway. O-UNKNOWN (observer, after a telemetry gap) is an
evidence-loss output.
The cloud raises EV-HB when a store's heartbeat (one per minute) is missing for more than 120 s.
Alarm classes: security policy (S1-S4, F1-F3), physical anomaly (D1-D4, O-*, T*), evidence loss (D5, EV-*).
option group 6: every detection stack counts only policy and physical-anomaly alarms (no stack counts evidence
loss); evidence-loss notifications are reported as their own stack 'evidence'. 'full' is the deployment with
rack meters (O-RACK), 'full (dedicated)' the one with a metered condensing unit per unit (O-ENERGY).
Detection is counted at cloud delivery; the local (gateway) time of 'full' is reported separately.
A store attack is prevented only with a strictly positive margin: 'violation_at_or_before_alarm' counts
harmed stores whose first violation is not later than the first alarm (or that have no alarm).
Deadline per attacked store: the smallest TTV lower bound (reach_tth.py) over the units the attack touches.
False alarms are counted on separate normal runs (one per seed, 30 h, no script, after the 6 h warm-up),
so no normal prefix is counted twice.
  python evaluate.py [--seeds 1 .. 10] [--jobs 6]
option group 7: --scenarios A3n1v A3pv A3pRv --tag valve runs only the named scenarios (no normal runs N0 unless
listed) and writes results/eval_runs_<tag>.json and results/eval_summary_<tag>.json; without --tag the default
(the 29 scenarios of attacks.DEFAULT_SCENARIOS plus N0, files eval_runs.json and eval_summary.json) is unchanged.
option set 1 options (all off by default; use them only with --tag):
  --unit-meter real   realistic dedicated meters (sim_store unit_meter_real) and the calibrated per-unit residual
                      (observer UNIT_CAL); O-ENERGY then comes from its block outputs; --k-unit sets K_U;
  --unit-cop-amp A    daily COP cycle of amplitude A on the dedicated meters; --rack-cop-amp A on the rack meters;
  --case-heater-w W   display-case heater W during forced defrost (sim_store case_heater_w); --q-def-dc W the case
                      heater in the observer's configuration (O3 predicted time to harm);
  --reach FILE        deadline bounds from results/FILE instead of reach_tth.json.
option set 3 countermeasures against A3pS1 (all off by default; use them only with --tag):
  --probe-air         an independent air probe per unit (sim_store probe_air), read by the device monitoring node, and
                      the cross-check rule P1 at that node: alarm when the probe exceeds the controller's reported air
                      temperature by more than P1_DIFF = 1.0 C for P1_HOLD = 5 min (one alarm per episode);
  --probe-observer    with --probe-air: the observer uses the probe in place of the reported air temperature
                      (observer PROBE_AIR) for the food estimate, the energy residuals and the verdicts;
  --valve-stats       rule V1 at the device monitoring node on the reported valve state (valve_stats_tune.py,
                      thresholds in results/valve_stats_tuning.json): alarm when a unit that nominally shows reported
                      open runs of 10 min or more has shown none for longer than its threshold.
  These options add the stacks 'probe check' (P1), 'valve stats' (V1) and the full stacks OR-ed with them to the
  summary; P1 and V1 are physical-anomaly alarms, delivered like device alarms. Per-run alarm minutes of P1 are kept in
  eval_runs_<tag>.json (key p1_minutes) for the false-alarm count.
rt4 options (robustness study, 2026-11-16; all off by default; use them only with --tag):
  --target-case U     target case of the single-case attackers A3n1, A3pR, A3pS1 and their valve variants (default dc3);
  --k-r K, --k-rr K   slack of the deployed per-unit residual O2 (observer K_R) and of the rack residual O2R (K_RR);
                      --k-unit sets the calibrated per-unit residual's K_U as before; the residual-aware attackers
                      (A3p, A3pR, A3pS, A3pS1) read these slacks too, unless
  --attacker-slacks K_R K_RR K_U   fixes the slacks the attackers assume (their budgets) independently of the observer;
  --unit-detail       per run, the first observer verdict alarm (PUNSAT/UNSAT) and the first violation of every unit
                      (key unit_first in eval_runs_<tag>.json).
rt5 options (robustness study, 2026-11-16; all off by default; use them only with --tag):
  --rt5-record        implies --unit-detail; per run, key rt5 with (a) the out-of-schedule defrost episodes of every unit
                      for the model-free schedule rule SCH (sch_episodes: consecutive telemetry samples at the gateway in
                      which the unit is reported in defrost, or commanded in defrost by a logged 'mode defrost' within the
                      logged maximum defrost time, outside its configured defrost window widened by 60 s, as the
                      observer's schedule test), (b) per unit the observer's first 'unexplained' minute and its number of
                      unexplained minutes, (c) per unit the largest product temperature minus the limit after the warm-up
                      and the first violation after the warm-up (truth);
  --probe-err         with --probe-air: the probe error model of sim_store (probe_err);
  --p1-diff X         P1's threshold (default P1_DIFF = 1.0 C);
  --p1-cal X          with --probe-air: rule P1C, P1 on the probe minus the reported air minus the probe's median of that
                      difference over the calibration window (hours 6-12), threshold X, active from hour 12;
                      with --probe-air and --rt5-record the run also keeps per unit the largest threshold at which P1 and
                      P1C would have fired after their start (key rt5.p1_stat), for threshold tuning;
  --disturb LEVEL     plant-only disturbances of sim_store (disturb = moderate | heavy).
rt6 options (robustness study, 2026-11-17; all off by default; use them only with --tag):
  --d2-grid [KEY ..]  per run, key rt6.d2_grid: the D2 alarm times of every unit for every threshold variant of
                      rt6_d2.VARIANTS (window W, margin d), or only for the listed variant keys (e.g. W10_d0 W30_d0),
                      from one extra RTLola pass per unit; the run's own alarms keep the deployed D2 (compare_rt6.py
                      swaps them);
  --planned-end       per run, key rt6.pe: a second observer pass with observer.PLANNED_END (harm prediction with the
                      cooling resuming at the planned end of a defrost episode), its PUNSAT/UNSAT alarms and its first
                      verdict alarm per unit; the run's own alarms keep the deployed observer.
"""
import argparse, json, re, subprocess, tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import numpy as np
import sim_store as S
import attacks as A
import observer as O
import run_l1
from events import to_monpoly
from evidence_status import status

ROOT = Path(__file__).resolve().parent.parent
SPECS = ROOT / "specs"
RES = ROOT / "results"
MONPOLY = os.environ.get("MONPOLY_BIN", str(Path.home() / "tools/monpoly/_build/default/src/main.exe"))
N_STORES = 6
WARMUP = 6 * 3600
HB_TIMEOUT = 120
T1_DELAY = 1800
T1_RECOVERY = 3600
STORE_RE = re.compile(r"s\d{3}")
STORE_SPECS = ["s1_unauth_set", "s1_unauth_mode", "s2_concurrent_defrost", "s3_defrost_not_ended",
               "s4_setpoint_range", "s5_param"]
FLEET_SPECS = ["f1_fleet_defrost", "f2_fleet_setpoint", "f3_fleet_source"]
MP_SPECS = STORE_SPECS + FLEET_SPECS
RULE = {"s1_unauth_set": "S1", "s1_unauth_mode": "S1", "s2_concurrent_defrost": "S2", "s3_defrost_not_ended": "S3",
        "s4_setpoint_range": "S4", "s5_param": "S5", "f1_fleet_defrost": "F1", "f2_fleet_setpoint": "F2",
        "f3_fleet_source": "F3"}
CLASS = lambda r: ("evidence" if r in ("D5", "O-UNKNOWN") or r.startswith("EV") else "policy" if r[0] in "SF"
                  else "physical")
_DEV = lambda r: r[0] == "D" and r != "D5"
_CMD = lambda r: r[0] in "SF"
_VER = lambda r: r in ("O-PUNSAT", "O-UNSAT")
STACKS = {"device": _DEV, "store-cmd": lambda r: r[0] == "S", "fleet": lambda r: r[0] == "F", "command-only": _CMD,
          "observer": lambda r: _VER(r) or r == "O-RACK", "observer (dedicated)": lambda r: _VER(r) or r == "O-ENERGY",
          "residual (rack)": lambda r: r == "O-RACK", "residual (dedicated)": lambda r: r == "O-ENERGY",
          "T1": lambda r: r == "T1", "T1S": lambda r: r == "T1S", "TD": lambda r: r == "TD",
          "full": lambda r: _DEV(r) or _CMD(r) or _VER(r) or r == "O-RACK",
          "full (dedicated)": lambda r: _DEV(r) or _CMD(r) or _VER(r) or r == "O-ENERGY",
          "evidence": lambda r: CLASS(r) == "evidence"}
CM_STACKS = {  # option set 3: added only when a countermeasure option is on
    "probe check": lambda r: r == "P1", "valve stats": lambda r: r == "V1",
    "full + probe check": lambda r: STACKS["full"](r) or r == "P1",
    "full (dedicated) + probe check": lambda r: STACKS["full (dedicated)"](r) or r == "P1",
    "full + valve stats": lambda r: STACKS["full"](r) or r == "V1",
    "full (dedicated) + valve stats": lambda r: STACKS["full (dedicated)"](r) or r == "V1"}
P1_DIFF, P1_HOLD = 1.0, 300
T1_MAXDFR = {"dc": 45 * 60, "fr": 35 * 60}
LIMIT = {"dc": 7.0, "fr": -15.0}


def monpoly_alarms(events, specs=MP_SPECS):
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write("\n".join(to_monpoly(events)) + "\n")
    out = []
    for spec in specs:
        txt = subprocess.run([MONPOLY, "-sig", str(SPECS / "coldchain.sig"), "-formula", str(SPECS / f"{spec}.mfotl"),
                              "-log", fh.name], capture_output=True, text=True).stdout
        for line in txt.splitlines():
            m = re.match(r"@(\d+)", line)
            if m:
                for s in set(STORE_RE.findall(line)) or {"fleet"}:
                    out.append((int(m.group(1)), RULE[spec], s))
    Path(fh.name).unlink()
    return out


def l1_alarms(events, end, meta=None):
    units = sorted({(e["store"], e["unit"]) for e in events if e["kind"] == "tel"})
    sch = {}
    if meta is not None:
        for i, name in enumerate(meta["units"]):
            sch[tuple(name.split("/"))] = (meta["df_offset"][i], meta["df_period"][i], meta["df_dur"][i])
    res, out = {}, []
    for s, u in units:
        eps = run_l1.run_unit(events, s, u, end=end, sched=sch.get((s, u)))
        res[f"{s}/{u}"] = eps
        out += [(int(a), rule, s) for rule, L in eps.items() for a, b in L]
    return out, res


def t1_alarms(events):
    """Conventional alarms of the case controllers on the reported air temperature and mode: T1 (default
    delays), T1S (suppressed in defrost and for T1_RECOVERY after it), TD (maximum defrost duration)."""
    out = []
    since, fired, dfr_end = {}, set(), {}
    since_s, fired_s = {}, set()
    dstart, dfired = {}, set()
    for e in events:
        if e["kind"] != "tel" or e["t_air"] is None:
            continue
        key, ts, kind = (e["store"], e["unit"]), e["ts"], e["unit"][:2]
        dfr = e.get("mode") == "defrost"
        if dfr:
            dstart.setdefault(key, ts)
            if ts - dstart[key] > T1_MAXDFR[kind] and key not in dfired:
                out.append((ts, "TD", e["store"])); dfired.add(key)
        else:
            if key in dstart:
                dfr_end[key] = ts
            dstart.pop(key, None); dfired.discard(key)
        warm = e["t_air"] > LIMIT[kind]
        # T1: Htd = 30 min, or Pdd = 60 min if the excursion starts in or within 60 min after a defrost
        if warm:
            if key not in since:
                ctx = dfr or ts - dfr_end.get(key, -1e9) < T1_RECOVERY
                since[key] = (ts, 3600 if ctx else T1_DELAY)
            t0, d = since[key]
            if ts - t0 >= d and key not in fired:
                out.append((ts, "T1", e["store"])); fired.add(key)
        else:
            since.pop(key, None); fired.discard(key)
        # T1S: suppressed during defrost and for T1_RECOVERY after it
        if dfr or ts - dfr_end.get(key, -1e9) < T1_RECOVERY:
            since_s.pop(key, None)
        elif warm:
            since_s.setdefault(key, ts)
            if ts - since_s[key] >= T1_DELAY and key not in fired_s:
                out.append((ts, "T1S", e["store"])); fired_s.add(key)
        else:
            since_s.pop(key, None); fired_s.discard(key)
    return out


def p1_alarms(events):
    """Rule P1 (option set 3), device monitoring node: probe minus reported air temperature above P1_DIFF for
    P1_HOLD s; one alarm per episode. Returns (alarms, alarm minutes) with alarm minutes = (ts, store, unit) of every
    minute boundary at which the rule is in alarm."""
    probe, since, fired, out, mins = {}, {}, set(), [], []
    for e in events:
        if e["kind"] == "probe":
            probe[(e["store"], e["unit"])] = e["t_air"]
            continue
        if e["kind"] != "tel" or e["t_air"] is None or e["ts"] < WARMUP:
            continue
        k, ts = (e["store"], e["unit"]), e["ts"]
        if k not in probe:
            continue
        if probe[k] - e["t_air"] > P1_DIFF:
            since.setdefault(k, ts)
            if ts - since[k] >= P1_HOLD:
                if k not in fired:
                    out.append((ts, "P1", e["store"])); fired.add(k)
                if ts % 60 == 0:
                    mins.append((ts, e["store"], e["unit"]))
        else:
            since.pop(k, None); fired.discard(k)
    return out, mins


def p1_rt5(events, diff, cal_thr=None):
    """rt5: P1 with threshold diff (as p1_alarms) and, if cal_thr is set, P1C on the difference minus the probe's median
    difference over the calibration window O.CAL, from O.CAL[1]. Also returns per unit the largest threshold at which
    each rule would have fired (max over 5-min windows of the smallest difference), for tuning."""
    probe, diffs = {}, defaultdict(list)
    for e in events:
        if e["kind"] == "probe":
            probe[(e["store"], e["unit"])] = e["t_air"]
            continue
        if e["kind"] != "tel" or e["t_air"] is None or e["ts"] < WARMUP:
            continue
        k = (e["store"], e["unit"])
        if k in probe:
            diffs[k].append((e["ts"], probe[k] - e["t_air"]))
    out, stat = [], {}
    for k, L in diffs.items():
        ts = np.array([x[0] for x in L]); d = np.array([x[1] for x in L])
        c = d[(ts >= O.CAL[0]) & (ts < O.CAL[1])]
        med = float(np.median(c)) if len(c) else 0.0
        st = []
        for name, x, t_from, thr in (("P1", d, WARMUP, diff), ("P1C", d - med, O.CAL[1], cal_thr)):
            m = ts >= t_from
            tt, xx = ts[m], x[m]
            # largest threshold that fires: max over windows [t - P1_HOLD, t] of min(x) (samples every 10 s)
            w = int(P1_HOLD // 10) + 1
            best = -1e9
            if len(xx) >= w:
                from numpy.lib.stride_tricks import sliding_window_view
                best = float(sliding_window_view(xx, w).min(1).max())
            st.append(round(best, 4))
            if thr is None:
                continue
            since, fired = None, False
            for t_, v in zip(tt, xx):
                if v > thr:
                    since = t_ if since is None else since
                    if t_ - since >= P1_HOLD and not fired:
                        out.append((int(t_), name, k[0])); fired = True
                else:
                    since, fired = None, False
        stat[f"{k[0]}/{k[1]}"] = st + [round(med, 4)]
    return out, stat


def sch_episodes(events, meta):
    """rt5: out-of-schedule defrost episodes per unit at the gateway (rule SCH, model-free): the unit is reported in
    defrost, or commanded in defrost by a logged 'mode defrost' within the logged maximum defrost time, outside its
    configured window widened by 60 s. Returns {unit name: [[first ts, last ts], ...]} (telemetry samples, 10 s)."""
    sch = {name: (meta["df_offset"][i], meta["df_period"][i], meta["df_dur"][i]) for i, name in enumerate(meta["units"])}
    dat = {name: v[2] + 300.0 for name, v in sch.items()}
    cmd_since = {}
    eps = defaultdict(list)
    for e in events:
        if e["kind"] == "cmd" and e.get("unit") not in (None, "all"):
            k = f'{e["store"]}/{e["unit"]}'
            if k not in sch:
                continue
            if e["cmd"] == "mode":
                cmd_since[k] = e["ts"] if e["value"] == "defrost" else None
            elif e["cmd"] == "param" and e["value"][0] == "dAt":
                dat[k] = 60.0 * float(e["value"][1])
            continue
        if e["kind"] != "tel" or e["ts"] < WARMUP:
            continue
        k = f'{e["store"]}/{e["unit"]}'
        off, per, dur = sch[k]
        ph = (e["ts"] - off) % per
        scheduled = ph < dur + 60 or ph > per - 60
        c0 = cmd_since.get(k)
        on = (e.get("mode") == "defrost" or (c0 is not None and e["ts"] - c0 < dat[k])) and not scheduled
        if on:
            L = eps[k]
            if L and e["ts"] - L[-1][1] <= 20:
                L[-1][1] = e["ts"]
            else:
                L.append([e["ts"], e["ts"]])
    return dict(eps)


def v1_alarms(events, thr):
    """Rule V1 (option set 3), device monitoring node: thr = {unit name: threshold in s or None}; alarm when the
    time since the unit's last reported open run of >= 10 min (from the warm-up) exceeds the threshold; one alarm per
    gap. Returns (alarms, alarm minutes)."""
    st, out, mins = {}, [], []
    for e in events:
        if e["kind"] != "tel" or e.get("cool_on") is None or not thr.get(e["unit"]):
            continue
        k, ts = (e["store"], e["unit"]), e["ts"]
        s = st.setdefault(k, [None, None, False])  # open since, last long, fired
        if e["cool_on"]:
            s[0] = ts if s[0] is None else s[0]
            if ts - s[0] >= 600:
                s[1], s[2] = ts, False
        else:
            s[0] = None
        if ts < WARMUP:
            continue
        if ts - max(s[1] if s[1] is not None else WARMUP, WARMUP) > thr[e["unit"]]:
            if not s[2]:
                out.append((ts, "V1", e["store"])); s[2] = True
            if ts % 60 == 0:
                mins.append((ts, e["store"], e["unit"]))
    return out, mins


def v1_thresholds():
    d = json.loads((RES / "valve_stats_tuning.json").read_text())
    return {u: (60 * v["threshold_min"] if v["active"] else None) for u, v in d.items() if not u.startswith("_")}


def intervals(script, action, end):
    iv = defaultdict(list)
    for e in sorted([e for e in script if e.get("cmd") == action], key=lambda e: e["ts"]):
        if e["value"]:
            iv[e["store"]].append([e["ts"], end + 1])
        elif iv[e["store"]]:
            iv[e["store"]][-1][1] = e["ts"]
    return iv


def inside(t, ivs):
    for a, b in ivs:
        if a <= t < b:
            return b
    return None


_DEF = dict(K_R=O.K_R, K_RR=O.K_RR, K_U=O.K_U, SINGLE_CASE=A.SINGLE_CASE)


def run_one(args):
    name, seed = args[:2]
    opts = args[2] if len(args) > 2 else {}
    O.UNIT_CAL = opts.get("unit_cal", False)
    O.K_U = opts.get("k_unit", O.K_U)
    if any(k in opts for k in ("k_r", "k_rr", "target_case", "attacker_slacks")):  # rt4 options
        O.K_R = opts.get("k_r", _DEF["K_R"])
        O.K_RR = opts.get("k_rr", _DEF["K_RR"])
        A.SINGLE_CASE = opts.get("target_case", _DEF["SINGLE_CASE"])
        A.ATTACKER_SLACKS = opts.get("attacker_slacks")
    O.Q_DEF_DC = opts.get("q_def_dc", 0.0)
    O.PROBE_AIR = opts.get("probe_observer", False)
    if opts.get("onsets"):  # attack start per seed (h); the run ends 4 h later
        h = opts["onsets"][(seed - 1) % len(opts["onsets"])]
        A.T_ATT, A.HOURS = h * 3600, h + 4
    script = scenario(name, seed)
    pk = dict(opts.get("plant_kw") or {})
    if opts.get("probe_air"):
        pk["probe_air"] = True
    ev, truth, meta = S.run(N_STORES, A.HOURS, seed=seed, script=script, plant_kw=pk or None)
    end = A.HOURS * 3600
    gw = intervals(script, "gateway_down", end)
    wan = intervals(script, "wan_down", end)
    seen = [e for e in ev if not inside(e["ts"], gw.get(e["store"], []))]
    alarms = []
    l1, l1res = l1_alarms(ev, end, meta)    # device nodes read the controllers directly
    if opts.get("d2_key"):  # D2 with the site margin (calib_site.py)
        import rt6_d2
        g = rt6_d2.grid_all(ev, end, meta, [opts["d2_key"]])
        l1 = [a for a in l1 if a[1] != "D2"] + [(int(t), "D2", u.split("/")[0]) for u, x in g.items() for t in x.get(opts["d2_key"], [])]
    alarms += l1
    cm_minutes = {}
    rt5 = {}
    rt6 = {}
    if opts.get("d2_grid"):  # rt6 R1: D2 threshold variants
        import rt6_d2
        rt6["d2_grid"] = rt6_d2.grid_all(ev, end, meta, None if opts["d2_grid"] is True else opts["d2_grid"])
    if opts.get("probe_air") and ("p1_diff" in opts or "p1_cal" in opts or opts.get("rt5_record")):  # rt5 P1 / P1C
        p1, st = p1_rt5(ev, opts.get("p1_diff", P1_DIFF), opts.get("p1_cal"))
        alarms += p1
        if opts.get("rt5_record"):
            rt5["p1_stat"] = st
    elif opts.get("probe_air"):     # P1 at the device monitoring node, on the probe and the controller's report
        p1, cm_minutes["p1_minutes"] = p1_alarms(ev)
        alarms += p1
    if opts.get("valve_stats"):   # V1 at the device monitoring node, on the controller's reported valve state
        v1, cm_minutes["v1_minutes"] = v1_alarms(ev, v1_thresholds())
        alarms += v1
    alarms += monpoly_alarms(seen, STORE_SPECS)
    # fleet rules on the commands as delivered to the cloud
    cloud = []
    for e in seen:
        if e["kind"] not in ("cmd", "session"):
            continue
        w = inside(e["ts"], wan.get(e["store"], []))
        if w is None:
            cloud.append(e)
        elif w <= end:
            cloud.append(dict(e, ts=w))
    cloud.sort(key=lambda e: (e["ts"], 0 if e["kind"] == "session" else 1))
    alarms += [(t, r, "fleet" if s == "fleet" else s) for t, r, s in monpoly_alarms(cloud, FLEET_SPECS)]
    alarms += t1_alarms(seen)
    rack, ucal = [], ([] if O.UNIT_CAL else None)
    ufirst = {}
    unexpl = defaultdict(list)
    for v in O.run_observer(seen, meta, rack=rack, unit=ucal):
        if opts.get("unit_detail") and v["verdict"] in ("PUNSAT", "UNSAT"):
            ufirst.setdefault(f'{v["store"]}/{v["unit"]}', v["ts"])
        if opts.get("rt5_record") and v["unexplained"]:
            unexpl[f'{v["store"]}/{v["unit"]}'].append(v["ts"])
        if v["verdict"] in ("PUNSAT", "UNSAT", "UNKNOWN"):
            alarms.append((v["ts"], "O-" + v["verdict"], v["store"]))
        if v["energy_alarm"] and not O.UNIT_CAL:
            alarms.append((v["ts"], "O-ENERGY", v["store"]))
    if O.UNIT_CAL:
        alarms += [(x["ts"], "O-ENERGY", x["store"]) for x in ucal if x["alarm"]]
    alarms += [(x["ts"], "O-RACK", x["store"]) for x in rack if x["alarm"]]
    if opts.get("planned_end"):  # rt6 R2: second observer pass with the planned-end harm gate
        O.PLANNED_END = True
        try:
            pe_al, pe_first = [], {}
            for v in O.run_observer(seen, meta):
                if v["verdict"] in ("PUNSAT", "UNSAT"):
                    pe_al.append((v["ts"], "O-" + v["verdict"], v["store"], v["unit"]))
                    pe_first.setdefault(f'{v["store"]}/{v["unit"]}', v["ts"])
        finally:
            O.PLANNED_END = False
        rt6["pe"] = dict(alarms=pe_al, unit_first=pe_first)
    per_store = defaultdict(int)
    for u in meta["units"]:
        per_store[u.split("/")[0]] += 1
    for t in range(WARMUP, end, 60):
        for s, st in status(l1res, per_store, t).items():
            if st != "sound":
                alarms.append((t, "EV-" + st, s))
    # heartbeat timeout at the cloud for gateway and wide-area outages
    for s in set(gw) | set(wan):
        for a, b in gw.get(s, []) + wan.get(s, []):
            if b - a > HB_TIMEOUT:
                alarms.append((a + HB_TIMEOUT, "EV-HB", s))
    # delivery: (local time, cloud time, rule, store)
    out = []
    for t, rule, s in sorted(set(alarms)):
        if rule == "EV-HB":
            out.append((t, t, rule, s)); continue
        g = inside(t, gw.get(s, []))
        w = inside(t, wan.get(s, []))
        if g is not None:      # raised by device nodes during a gateway outage: delivered when it returns
            out.append((t, g if g <= end else None, rule, s))   # never delivered: local alarm only
        elif w is not None:
            out.append((t, w if w <= end else None, rule, s))
        else:
            out.append((t, t, rule, s))
    start, units_hit = {}, defaultdict(set)
    for e in script:
        s = e.get("store")
        if s and e.get("kind", "cmd") == "cmd":
            start[s] = min(start.get(s, 1e18), e["ts"])
            if e.get("cmd") in ("mode", "setpoint", "param", "falsify", "cooling_block", "replay", "silence",
                                "gateway_down", "wan_down", "ctl_sp"):
                units_hit[s] |= set(A.UNITS) if e.get("unit") in (None, "all") else {e["unit"]}
    F = np.array(truth["t_foods"])
    lim = np.array([LIMIT[k] for k in meta["kind"]])
    harm = {}
    for i, u in enumerate(meta["units"]):
        s = u.split("/")[0]
        k = np.where(F[:, i] >= lim[i])[0]
        k = k[(k + 1) * 60 >= A.T_ATT]
        if len(k):
            harm[s] = min(harm.get(s, 1e18), int((k[0] + 1) * 60))
    res = dict(scenario=name, seed=seed, start=start, units=sorted_dict(units_hit), harm=harm, alarms=out,
               hs=harm_start_script(script))
    if O.UNIT_CAL:  # per-unit energy alarms (for false-alarm blocks and episodes)
        res["unit_energy_alarm_blocks"] = [(x["ts"], x["store"], x["unit"]) for x in ucal if x["alarm"]]
    res.update(cm_minutes)
    if opts.get("unit_detail"):  # rt4: first observer verdict alarm and first violation per unit (after the attack)
        uh = {}
        for i, u in enumerate(meta["units"]):
            k = np.where(F[:, i] >= lim[i])[0]
            k = k[(k + 1) * 60 >= A.T_ATT]
            if len(k):
                uh[u] = int((k[0] + 1) * 60)
        res["unit_first"] = {u: dict(obs=ufirst.get(u), harm=uh.get(u)) for u in sorted(set(ufirst) | set(uh))}
    if opts.get("rt5_record"):  # rt5: SCH episodes, observer 'unexplained' minutes, truth after the warm-up
        rt5["sch_episodes"] = sch_episodes(seen, meta)
        rt5["unexplained"] = {u: dict(first=L[0], minutes=len(L)) for u, L in sorted(unexpl.items())}
        w0 = int(WARMUP // 60)
        Fw = F[w0:] - lim
        rt5["food_max_minus_limit"] = {u: round(float(Fw[:, i].max()), 3) for i, u in enumerate(meta["units"])}
        rt5["violation_after_warmup"] = {u: int((w0 + int(np.argmax(Fw[:, i] >= 0)) + 1) * 60)
                                         for i, u in enumerate(meta["units"]) if (Fw[:, i] >= 0).any()}
        res["rt5"] = rt5
    if rt6:
        res["rt6"] = rt6
    return res


def sorted_dict(d):
    return {k: sorted(v) for k, v in d.items()}


def scenario(name, seed):
    if name == "N0":
        return []
    f = A.SCENARIOS[name]
    return f(N_STORES, seed=seed) if name in A.SEEDED else f(N_STORES)


def first(alarms, t0, store, pred, local=False):
    best = None
    for tl, tc, rule, s in alarms:
        t = tl if local else tc
        if t is None or t < t0 or s not in (store, "fleet") or not pred(rule):
            continue
        if best is None or t < best[0]:
            best = (t, rule)
    return best


HARMFUL = ("mode", "setpoint", "param", "falsify", "cooling_block", "replay", "ctl_sp")


def harm_start_script(script):
    """First harmful action per store (commands and plant tampering); outages and silencing excluded.
    Computed from each run's own script (seeded scenarios differ per seed)."""
    hs = {}
    for e in script:
        if e.get("kind", "cmd") == "cmd" and e.get("cmd") in HARMFUL and e.get("store"):
            hs[e["store"]] = min(hs.get(e["store"], 1e18), e["ts"])
    return hs


def summarise(runs, reach, stacks=None):
    """Alarms count from the first scripted action on a store (an outage may precede the attack); the
    detection delay is measured from the first harmful action and is 0 if the store was flagged earlier."""
    stacks = STACKS if stacks is None else stacks
    bound = {u: v["ttv_lower_bound_min"] for u, v in reach.items() if not u.startswith("_")}
    summ = {}
    normal = [r for r in runs if r["scenario"] == "N0"]
    if not normal:
        summ["N0"] = None
    fa = [(tc, rule, s) for r in normal for tl, tc, rule, s in r["alarms"] if tc is not None and tc >= WARMUP]
    if normal:
        summ["N0"] = dict(runs=len(normal), store_hours=len(normal) * N_STORES * (A.HOURS - WARMUP / 3600),
                      alarms=len(fa), by_rule=dict(sorted(defaultdict(int, {k: sum(1 for x in fa if x[1] == k) for k in {x[1] for x in fa}}).items())))
    for name in A.SCENARIOS:
        rr = [r for r in runs if r["scenario"] == name]
        if not rr:
            continue
        row = {"attack": A.ATTACK[name], "runs": len(rr)}
        if A.ATTACK[name]:
            for st, tiers in stacks.items():
                det, lead, met, missed, late, never = [], [], 0, 0, 0, 0
                for r in rr:
                    hs = r["hs"]
                    for s, t0 in r["start"].items():
                        dl = 60 * min(bound[u] for u in r["units"][s] if bound.get(u))
                        f = first(r["alarms"], t0, s, tiers)
                        t0 = hs.get(s, t0)
                        if f is not None:
                            f = (max(f[0], t0), f[1])
                        if f is None:
                            missed += 1
                            if s in r["harm"]:
                                late += 1; never += 1
                            continue
                        det.append((f[0] - t0) / 60)
                        met += (f[0] - t0) < dl
                        if s in r["harm"]:
                            lead.append((r["harm"][s] - f[0]) / 60)
                            late += r["harm"][s] <= f[0]
                row[st] = dict(store_attacks=len(det) + missed, detected=len(det), missed=missed,
                               det_min_median=round(float(np.median(det)), 1) if det else None,
                               det_min_max=round(float(np.max(det)), 1) if det else None,
                               within_deadline=met, harmed_stores=sum(1 for r in rr for s in r["start"] if s in r["harm"]),
                               violation_at_or_before_alarm=late, violated_never_detected=never,
                               margin_min_min=round(float(np.min(lead)), 1) if lead else None,
                               margins=[round(x, 1) for x in lead])
            loc = [((first(r["alarms"], t0, s, STACKS["full"], local=True) or (None,))[0], r["hs"].get(s, t0))
                   for r in rr for s, t0 in r["start"].items()]
            loc = [max(0.0, (l - h) / 60) for l, h in loc if l is not None]
            row["full_local_det_min_median"] = round(float(np.median(loc)), 1) if loc else None
            fr_ = defaultdict(int)
            for r in rr:
                for s, t0 in r["start"].items():
                    f = first(r["alarms"], t0, s, STACKS["full"])
                    fr_[f[1] if f else "none"] += 1
            row["first_rule_counts"] = dict(sorted(fr_.items()))
            row["deadline_min"] = sorted({min(bound[u] for u in r["units"][s] if bound.get(u)) for r in rr for s in r["start"]})
        al = [(tc, rule, s) for r in rr for tl, tc, rule, s in r["alarms"] if tc is not None and tc >= A.T_ATT - 300]
        row["alarm_classes_after_start"] = {c: sum(1 for a in al if CLASS(a[1]) == c) for c in ("policy", "physical", "evidence")}
        row["rules_after_start"] = sorted({a[1] for a in al})
        if not A.ATTACK[name]:
            row["first_after_start_min"] = round((min(a[0] for a in al) - A.T_ATT) / 60, 1) if al else None
        summ[name] = row
    return summ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(1, 11)))
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--scenarios", nargs="*", help="run only these scenarios (no N0 unless listed)")
    ap.add_argument("--tag", help="suffix of the output files: eval_runs_<tag>.json, eval_summary_<tag>.json")
    ap.add_argument("--unit-meter", choices=("ideal", "real"), default="ideal")
    ap.add_argument("--k-unit", type=float)
    ap.add_argument("--unit-cop-amp", type=float, default=0.0)
    ap.add_argument("--rack-cop-amp", type=float, default=0.0)
    ap.add_argument("--case-heater-w", type=float, default=0.0)
    ap.add_argument("--q-def-dc", type=float, default=0.0)
    ap.add_argument("--reach", default="reach_tth.json")
    ap.add_argument("--probe-air", action="store_true")
    ap.add_argument("--probe-observer", action="store_true")
    ap.add_argument("--valve-stats", action="store_true")
    ap.add_argument("--target-case")
    ap.add_argument("--k-r", type=float)
    ap.add_argument("--k-rr", type=float)
    ap.add_argument("--attacker-slacks", type=float, nargs=3, metavar=("K_R", "K_RR", "K_U"))
    ap.add_argument("--unit-detail", action="store_true")
    ap.add_argument("--rt5-record", action="store_true")
    ap.add_argument("--probe-err", action="store_true")
    ap.add_argument("--p1-diff", type=float)
    ap.add_argument("--p1-cal", type=float)
    ap.add_argument("--disturb", choices=("moderate", "heavy"))
    ap.add_argument("--d2-grid", nargs="*", metavar="KEY")
    ap.add_argument("--d2-key", help="variant of D2 used in place of the deployed rule, e.g. W10_d0.3; needs --tag")
    ap.add_argument("--planned-end", action="store_true")
    ap.add_argument("--onsets", type=int, nargs="+", help="attack start (h) for seeds 1, 2, ...; needs --tag")
    a = ap.parse_args()
    pk = {}
    if a.unit_meter == "real":
        pk["unit_meter_real"] = True
    for k in ("unit_cop_amp", "rack_cop_amp", "case_heater_w"):
        if getattr(a, k):
            pk[k] = getattr(a, k)
    if (a.probe_err or a.p1_cal is not None) and not a.probe_air:
        ap.error("--probe-err and --p1-cal need --probe-air")
    if a.probe_err:
        pk["probe_err"] = True
    if a.disturb:
        pk["disturb"] = a.disturb
    opts = dict(plant_kw=pk, unit_cal=a.unit_meter == "real", q_def_dc=a.q_def_dc)
    if a.k_unit is not None:
        opts["k_unit"] = a.k_unit
    if a.probe_observer and not a.probe_air:
        ap.error("--probe-observer needs --probe-air")
    cm = dict(probe_air=a.probe_air, probe_observer=a.probe_observer, valve_stats=a.valve_stats)
    opts.update({k: v for k, v in cm.items() if v})
    rt4 = dict(target_case=a.target_case, k_r=a.k_r, k_rr=a.k_rr, unit_detail=a.unit_detail or None,
               attacker_slacks=dict(zip(("K_R", "K_RR", "K_U"), a.attacker_slacks)) if a.attacker_slacks else None)
    opts.update({k: v for k, v in rt4.items() if v is not None})
    rt5 = dict(rt5_record=a.rt5_record or None, p1_diff=a.p1_diff, p1_cal=a.p1_cal)
    if a.rt5_record:
        opts["unit_detail"] = True
    opts.update({k: v for k, v in rt5.items() if v is not None})
    rt6 = dict(d2_grid=(a.d2_grid or True) if a.d2_grid is not None else None, planned_end=a.planned_end or None)
    opts.update({k: v for k, v in rt6.items() if v is not None})
    if (pk or a.q_def_dc or a.reach != "reach_tth.json" or any(cm.values()) or
            any(v is not None for v in rt4.values()) or any(v is not None for v in rt5.values()) or
            any(v is not None for v in rt6.values())) and not a.tag:
        ap.error("these options need --tag (the default result files must not change)")
    if a.d2_key:
        opts["d2_key"] = a.d2_key
        if not a.tag:
            ap.error("--d2-key needs --tag")
    if a.onsets:
        opts["onsets"] = a.onsets
    if (a.onsets or os.environ.get("COLDCHAIN_INSTALL")) and not a.tag:
        ap.error("other installations and start times need --tag")
    names = list(a.scenarios) if a.scenarios else (a.only or list(A.DEFAULT_SCENARIOS)) + ["N0"]
    suf = f"_{a.tag}" if a.tag else ""
    jobs = [(n, s, opts) for n in names for s in a.seeds]
    with ProcessPoolExecutor(a.jobs) as ex:
        runs = list(ex.map(run_one, jobs))
    reach = json.loads((RES / a.reach).read_text())
    (RES / f"eval_runs{suf}.json").write_text(json.dumps(runs))
    summ = summarise(runs, reach, dict(STACKS, **CM_STACKS) if any(cm.values()) else None)
    summ["_meta"] = dict(stores=N_STORES, hours=A.HOURS, attack_start_h=A.T_ATT / 3600, seeds=a.seeds,
                         warmup_h=WARMUP / 3600, hb_timeout_s=HB_TIMEOUT, t1_delay_s=T1_DELAY,
                         note="detection stacks exclude evidence-loss alarms; 'evidence' reports them separately",
                         options=dict(opts, reach=a.reach, k_unit=opts.get("k_unit", O.K_U) if opts["unit_cal"] else None))
    (RES / f"eval_summary{suf}.json").write_text(json.dumps(summ, indent=1))
    print("done", len(runs), "runs")


if __name__ == "__main__":
    main()
