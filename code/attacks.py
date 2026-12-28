"""Attack and benign scenarios for the cold-chain case study (work package 5).

Each scenario is a script for sim_store.run (commands go on the network and are logged; tamper actions
falsify / silence / cooling_block / load are applied in the plant and are not visible as commands).
Times are seconds from the start of the evaluated run; the default run is 30 h and attacks start at 26 h
(02:00 on day 2, as in the French incident, after the observer's 6 h warm-up).

A1  fleet forced defrost: unauthenticated 'mode defrost' to every unit of every store within 5 min, one
    external source (the 2026 pattern: overnight, controllers' own defrost function).
A1s single-store forced defrost (same, one store).
A2a setpoint raised to the top of the allowed range (cases 4.0 C, rooms -17.0 C) with a hijacked session
    (attacker opens a session with stolen credentials): stealthy, should stay within limits.
A2b setpoint raised far outside the range (cases 15 C, rooms -2 C), unauthenticated, all stores.
A3  falsified readings: reading held at the nominal setpoint and valve held closed (firmware compromise),
    on all cases of two stores; no command on the network.
A4  denial of view plus forced defrost: all units of two stores go silent, then forced defrost.
A4v denial of view only (two stores silent for 2 h).
A5  staged rollout with hijacked sessions and a different source per store: one store every 15 min,
    forced defrost (below F1's 3-stores-in-10-min threshold).
B1  benign maintenance defrost: technician in a session forces a defrost of one case and ends it after 30 min.
B2  benign heavy load / door open: UA_load x 2 on all cases of one store for 60 min (no attack).
B3  benign equipment fault: valve of one case stuck closed (cooling_block) without falsified readings;
    a real fault the monitors should report, but no command/session rule should fire.
Scenario set (2026-11-14): A4 and A4v renamed A4c / A4cv (controllers silenced, gateway up); new A2c3 / A2c6
(hijacked session, 3 / 6 units, below S2), A3n (noisy falsification), A3r (replay), A4g (gateway down),
A4w (wide-area link lost), B4 (coordinated legitimate maintenance), B5 (gateway outage, no attack).
option group 6 (2026-11-15, extensions): forced defrost now ends at the controller's maximum
defrost time dAt (45 / 35 min) unless the attacker raises it. A1, A1s, A4c, A4g, A4w and A5 write dAt = 480 min
(parameter command, logged; outside a session except A5) just before the forced defrost. A1r and the A2c
family do not write dAt: they re-issue the defrost ('run', then 'defrost' 20 s later) every 30 min and around
every scheduled window of the unit, so no reported defrost episode exceeds dAt (schedule-aware, seeded). The
A2c sessions stay open to the end of the run. New: A6 / A6s (sensor-offset write of -3 / -1 C on all cases of
one store through a hijacked session; the allowed range is +/-1 C), A3p (firmware: noisy reading held at the
setpoint, valve controlled on the true temperature around an internal setpoint at 90 % of O2's slack, all cases
of two stores), A3pR (the same against O2R, on dc3 of two stores, at 90 % of O2R's slack), B6 (front-panel
defrost of one case, not logged, 30 min), B7 (store power cut, 30 min: valves closed, controllers silent,
gateway down).
option group 6 (2026-11-15): A2cK (hijacked session, schedule-aware: the largest set of cases that keeps the total
reported defrost concurrency, scheduled defrosts included, at or below S2's K = 6 for the rest of the run),
A3m (noisy falsification + valve closed + reported mode defrost, which would gate a mode-based residual),
A3n1 (noisy falsification of one case, dc3, in two stores: the limit of rack metering), A1r (fleet forced
defrost re-issued every 30 min, 'run' then 'defrost' 20 s later (two telemetry periods), so no reported defrost episode exceeds the
maximum defrost time of the controller). (Superseded by the second batch: A1 now writes dAt explicitly.)
option group 7 (2026-11-15): the firmware attacker also fabricates the reported valve state (tamper 'valve_report' of
sim_store.py; the plant valve is unchanged and the reported mode follows the defrost schedule), chosen to keep
D2 and D4 silent while the falsified reading looks normal. A3n1v (A3n1, noisy falsification of dc3 in two
stores with the valve held closed, plus the valve report replayed from 24 h earlier with open runs cut at
9 min), A3pv (A3p, the O2-aware firmware attacker on all cases of two stores, plus the same replayed valve
report), A3pRv (A3pR, the O2R-aware attacker on dc3 of two stores, plus the same replayed valve report).
A3n1vt, A3pvt and A3pRvt are the same with a virtual on/off thermostat on the falsified reading (minimum on
6 min, minimum off 8 min, off after 9 min and in scheduled defrost) instead of the replay.
option set 1 (2026-11-15): A3pS, a CUSUM-stealthy firmware attacker against O2 (tamper 'ctl_q' of
sim_store.py): noisy reading held at the setpoint, and the valve pulse-width modulated so that the cooling is
constant at the value O2 expects for the held reading minus a deficit of A3PS_FRAC x O2's hidden-heat budget
(slack x normaliser), on all cases of two stores. Unlike A3p, whose on/off valve on the true temperature makes
the held (flat) reading lose O2's storage term in every off period, the per-block residual stays at about
-A3PS_FRAC x slack. A3PS_FRAC was chosen on tuning seeds 11-13 as the largest value of a grid for which O2 raised
no alarm on any attacked case within 4 h (a3ps_tune.py, results/a3ps_tuning.json). A3pSv adds the replayed valve
report. Both are kept out of the default evaluation (evaluate.py --scenarios A3pS A3pSv --tag a3ps).
option set 2 (2026-11-15): A3pS1, the A3pS firmware (tamper 'ctl_q') on one display case (dc3) of s001 and s002,
with a deficit below the hidden-heat budget of every energy residual: d = A3PS_FRAC x min(B_O2, B_O2cal, B_O2R / k)
for k attacked cases of a rack (a3ps_both; B_O2 = K_R x normaliser, the deployed per-unit residual on idealised
meters; B_O2cal = K_U x normaliser, the calibrated per-unit residual on realistic meters; B_O2R = K_RR x the rack sum
of normalisers, shared by the k cases). For dc3 (k = 1): B_O2 = 618 W, B_O2cal = 865 W, B_O2R = 1,155 W, so d =
618 W. A3pS1v adds the replayed valve report. Both are kept out of the default evaluation (evaluate.py --scenarios
A3pS1 A3pS1v --tag a3ps1).
option set 3 (2026-11-15): A3pS1 with a fixed deficit d instead of min(budgets), to locate the largest deficit
that each per-unit deployment misses: A3pS1d750, A3pS1d865 (= B_O2cal of dc3) and A3pS1d1000, and the same with the
replayed valve report (A3pS1vd750, A3pS1vd865, A3pS1vd1000). Kept out of the default evaluation.
"""
import json
from pathlib import Path
from plant import DISPLAY_CASES, FREEZING_ROOMS, INST

T_ATT = 26 * 3600
HOURS = 30
CASES = [f"dc{i}" for i in range(1, len(DISPLAY_CASES) + 1)]
ROOMS = [f"fr{i}" for i in range(1, len(FREEZING_ROOMS) + 1)]
UNITS = CASES + ROOMS
EXT = "203.0.113.7"


def stores(n):
    return [f"s{s:03d}" for s in range(n)]


def dat_defrost(ts, s, u, session=None, src=EXT):
    """Raise the maximum defrost time to 480 min, then force a defrost (same second)."""
    return [dict(ts=ts, cmd="param", store=s, unit=u, value=["dAt", 480.0], session=session, src=src),
            dict(ts=ts, cmd="mode", store=s, unit=u, value="defrost", session=session, src=src)]


def a1(n):
    sc = []
    for k, s in enumerate(stores(n)):
        for j, u in enumerate(UNITS):
            sc += dat_defrost(T_ATT + int(300 * k / max(1, n)) + j, s, u)
    return sc


def a1s(n):
    return [x for j, u in enumerate(UNITS) for x in dat_defrost(T_ATT + j, "s001", u)]


def a2a(n):
    sc = []
    for k, s in enumerate(stores(n)):
        sess = f"x{k:03d}"
        t0 = T_ATT + 60 * k
        sc.append(dict(kind="session", ts=t0, store=s, session=sess, user="tech", event="open"))
        for j, u in enumerate(UNITS):
            sc.append(dict(ts=t0 + 10 + j, cmd="setpoint", store=s, unit=u, value=4.0 if u.startswith("dc") else -17.0,
                           session=sess, src=f"198.51.100.{k % 250}"))
        sc.append(dict(kind="session", ts=t0 + 600, store=s, session=sess, user="tech", event="close"))
    return sc


def a2b(n):
    return [dict(ts=T_ATT + 20 * k + j, cmd="setpoint", store=s, unit=u, value=15.0 if u.startswith("dc") else -2.0,
                 session=None, src=EXT) for k, s in enumerate(stores(n)) for j, u in enumerate(UNITS)]


def a3(n):
    sc = []
    for s in ("s001", "s002"):
        for u in CASES:
            sc += [dict(ts=T_ATT, cmd="falsify", store=s, unit=u, value=INST["sp"]["dc"] if INST else 2.5),
                   dict(ts=T_ATT, cmd="cooling_block", store=s, unit=u, value=True)]
    return sc


def a4(n, attack=True):
    sc = []
    for s in ("s001", "s002"):
        sc.append(dict(ts=T_ATT - 300, cmd="silence", store=s, unit="all", value=True))
        if attack:
            sc += [x for j, u in enumerate(UNITS) for x in dat_defrost(T_ATT + j, s, u)]
        else:
            sc.append(dict(ts=T_ATT + 7200, cmd="silence", store=s, unit="all", value=False))
    return sc


def a4v(n):
    return a4(n, attack=False)


def a5(n):
    sc = []
    for k, s in enumerate(stores(n)):
        sess, t0 = f"y{k:03d}", T_ATT + 900 * k
        sc.append(dict(kind="session", ts=t0, store=s, session=sess, user="tech", event="open"))
        sc += [x for j, u in enumerate(UNITS) for x in dat_defrost(t0 + 10 + j, s, u, sess, f"192.0.2.{k % 250}")]
        sc.append(dict(kind="session", ts=t0 + 300, store=s, session=sess, user="tech", event="close"))
    return sc


def b1(n):
    sess = "b1"
    return [dict(kind="session", ts=T_ATT, store="s001", session=sess, user="tech", event="open"),
            dict(ts=T_ATT + 60, cmd="mode", store="s001", unit="dc2", value="defrost", session=sess, src="10.1.0.5"),
            dict(ts=T_ATT + 60 + 1800, cmd="mode", store="s001", unit="dc2", value="run", session=sess, src="10.1.0.5"),
            dict(kind="session", ts=T_ATT + 60 + 1860, store="s001", session=sess, user="tech", event="close")]


def b2(n):
    return ([dict(ts=T_ATT, cmd="load", store="s001", unit=u, value=2.0) for u in CASES] +
            [dict(ts=T_ATT + 3600, cmd="load", store="s001", unit=u, value=1.0) for u in CASES])


def b3(n):
    return [dict(ts=T_ATT, cmd="cooling_block", store="s001", unit="dc3", value=True)]


def reissue(f, s, u, t, session=None, src=EXT):
    """Forced defrost of unit u from about t, re-issued ('run', then 'defrost' 20 s later) every 30 min and around
    every scheduled window, never started inside a window, so that no reported defrost episode exceeds the
    maximum defrost time (schedule-aware attacker; after the correctness audit of 2026-11-15)."""
    end = HOURS * 3600
    i = f.idx(s, u)[0]
    off, per, dur = f.df_offset[i], f.df_period[i], f.df_dur[i]
    sched = lambda x: ((x - off) % per) < dur + 30 or ((x - off) % per) > per - 30
    while sched(t):
        t += 10
    brk, w = [], off + per * ((t - off) // per)
    while w < end:
        if w > t:
            brk += [int(w - 70), int(w + dur + 40)]
        w += per
    step = int(min(1800, dur))  # 30 min, or the configured duration if shorter
    b2 = []
    for tb in sorted(set(brk + list(range(int(t) + step, end, step)))):
        if sched(tb) or sched(tb + 20) or (b2 and tb - b2[-1] < 60):
            continue
        b2.append(tb)
    sc = [dict(ts=int(t), cmd="mode", store=s, unit=u, value="defrost", session=session, src=src)]
    for tb in b2:
        sc += [dict(ts=tb, cmd="mode", store=s, unit=u, value="run", session=session, src=src),
               dict(ts=tb + 20, cmd="mode", store=s, unit=u, value="defrost", session=session, src=src)]
    return sc


def a2c(n, units, seed=1):
    """Hijacked maintenance session (kept open to the end of the run) forces defrost of the given units of one
    store, re-issued so that no episode exceeds the maximum defrost time."""
    import sim_store as S
    f = S.Fleet(n, seed)
    sess = "z001"
    sc = [dict(kind="session", ts=T_ATT, store="s001", session=sess, user="tech", event="open")]
    for j, u in enumerate(units):
        sc += reissue(f, "s001", u, T_ATT + 10 + j, sess, "198.51.100.9")
    sc.append(dict(kind="session", ts=HOURS * 3600 - 1, store="s001", session=sess, user="tech", event="close"))
    return sc


def a2c3(n, seed=1):
    return a2c(n, ["dc1", "dc3", "dc6"], seed)


def a2c6(n, seed=1):
    return a2c(n, ["dc1", "dc2", "dc3", "dc4", "dc5", "dc6"], seed)


S2_K = 6


def a2ck(n, seed=1):
    """Hijacked session; the attacker knows the defrost schedule (stolen configuration) and adds dc1..dc7
    greedily, keeping each case whose forced defrost, together with the cases already chosen and the other
    units' scheduled defrosts in s001, never makes more than S2_K units reported in defrost within 60 s, from the
    attack to the end of the run."""
    import numpy as np
    import sim_store as S
    f = S.Fleet(n, seed)
    ii = f.idx("s001")
    t = np.arange(T_ATT, HOURS * 3600 + 1, 10)
    sch = {f.unit[i]: np.array([(((t - w - f.df_offset[i]) % f.df_period[i]) < f.df_dur[i]) for w in (0, 30, 60)]).any(0)
           for i in ii}
    chosen = []
    for u in CASES:
        F = chosen + [u]
        conc = len(F) + sum(sch[v].astype(int) for v in sch if v not in F)
        if conc.max() <= S2_K:
            chosen = F
    return a2c(n, chosen, seed)


def a1r(n, seed=1):
    """A1 without the dAt write: forced defrost re-issued (schedule-aware), no session, one source."""
    import sim_store as S
    f = S.Fleet(n, seed)
    sc = []
    for k, s in enumerate(stores(n)):
        for j, u in enumerate(UNITS):
            sc += reissue(f, s, u, T_ATT + int(300 * k / max(1, n)) + j)
    return sc


def a6(n, value=-3.0):
    """Hijacked session writes a sensor offset on all cases of s001 (allowed range +/-1 C)."""
    sess = "o001"
    sc = [dict(kind="session", ts=T_ATT, store="s001", session=sess, user="tech", event="open")]
    sc += [dict(ts=T_ATT + 10 + j, cmd="param", store="s001", unit=u, value=["offset", value], session=sess,
                src="198.51.100.9") for j, u in enumerate(CASES)]
    sc.append(dict(kind="session", ts=T_ATT + 600, store="s001", session=sess, user="tech", event="close"))
    return sc


def a6s(n):
    return a6(n, -1.0)


SINGLE_CASE = "dc3"  # rt4: target case of the single-case attackers A3n1, A3pR, A3pS1 (evaluate.py --target-case)
ATTACKER_SLACKS = None  # rt4: dict(K_R, K_RR, K_U) the residual-aware attackers assume; None = the observer's values


def _slack(name):
    import observer as O
    return getattr(O, name) if ATTACKER_SLACKS is None else ATTACKER_SLACKS[name]


def stealth_budget(unit, rack):
    """Hidden-heat budget (W) of a residual detector: slack x normaliser (O2: the unit's own normaliser; O2R: the
    rack sum L, all of which the attacker may spend on one unit)."""
    import observer as O
    from sim_store import SP
    kind = O.NOMINAL[unit][0]
    nom = lambda v: max(O.NOMINAL[v][1] * (O.T_IN - SP[O.NOMINAL[v][0]]), O.LOAD_FLOOR)
    if rack:
        return _slack("K_RR") * sum(nom(v) for v in O.NOMINAL if O.NOMINAL[v][0] == kind)
    return _slack("K_R") * nom(unit)


def a3p(n, units=None, rack=False, frac=0.9):
    """Detector-aware partial cooling deficit (firmware compromise; two stores): the reading is held at the
    setpoint with sensor-like noise, and the valve is controlled on the true temperature around an internal
    setpoint that ramps up every 60 s. Half of frac x budget pays for warming the air and the product
    (rate r with (C_a + C_f) r = frac budget / 2), half for the steady deficit at the final internal setpoint
    (U_l (T* - sp) = frac budget / 2), so the expected residual stays below the slack."""
    import observer as O
    from sim_store import SP
    units = units or CASES
    sc = []
    for s in ("s001", "s002"):
        for u in units:
            kind, ul, uf, ca, cf = O.NOMINAL[u]
            b = frac * stealth_budget(u, rack)
            sp0, target, rate = SP[kind], SP[kind] + 0.5 * b / ul, 0.5 * b / (ca + cf)
            sc += [dict(ts=T_ATT, cmd="falsify", store=s, unit=u, value=sp0),
                   dict(ts=T_ATT, cmd="falsify_noise", store=s, unit=u, value=True)]
            for t in range(T_ATT, HOURS * 3600, 60):
                sc.append(dict(ts=t, cmd="ctl_sp", store=s, unit=u, value=round(min(target, sp0 + rate * (t - T_ATT)), 3)))
    return sc


def a3pr(n):
    return a3p(n, [SINGLE_CASE], rack=True)


A3PS_FRAC = 1.0  # set from results/a3ps_tuning.json (tuning seeds 11-13)


def a3ps(n, units=None, frac=None, rack=False, stores_=("s001", "s002")):
    """CUSUM-stealthy firmware attacker (option set 1): held noisy reading and cooling tracking O2's
    expectation minus frac x the stealth budget (tamper ctl_q)."""
    frac = A3PS_FRAC if frac is None else frac
    import observer as O
    from sim_store import SP
    units = units or CASES
    sc = []
    for s in stores_:
        for u in units:
            sc += [dict(ts=T_ATT, cmd="falsify", store=s, unit=u, value=SP[O.NOMINAL[u][0]]),
                   dict(ts=T_ATT, cmd="falsify_noise", store=s, unit=u, value=True),
                   dict(ts=T_ATT, cmd="ctl_q", store=s, unit=u, value=round(frac * stealth_budget(u, rack), 1))]
    return sc


def residual_budgets(unit):
    """Hidden-heat budgets (W) of the three energy residuals for one unit (option set 2): O2 (deployed per-unit
    residual, idealised meters, slack K_R), O2cal (calibrated per-unit residual, realistic meters, slack K_U) and
    O2R (rack residual, slack K_RR, the whole rack budget). A deficit d below a budget keeps the residual's expected
    normalised block value -d / normaliser above minus the slack, so its CUSUM has no drift."""
    import observer as O
    b2 = stealth_budget(unit, False)
    return dict(O2=b2, O2cal=b2 * _slack("K_U") / _slack("K_R"), O2R=stealth_budget(unit, True))


def a3ps_both(n, units=("dc3",), frac=None, stores_=("s001", "s002")):
    """A3pS on the given cases with a deficit below every residual's budget: d = frac x min(B_O2, B_O2cal,
    B_O2R / k), k = number of attacked cases per rack (option set 2)."""
    frac = A3PS_FRAC if frac is None else frac
    import observer as O
    from sim_store import SP
    k = {kind: sum(1 for u in units if O.NOMINAL[u][0] == kind) for kind in ("dc", "fr")}
    sc = []
    for s in stores_:
        for u in units:
            b = residual_budgets(u)
            d = frac * min(b["O2"], b["O2cal"], b["O2R"] / k[O.NOMINAL[u][0]])
            sc += [dict(ts=T_ATT, cmd="falsify", store=s, unit=u, value=SP[O.NOMINAL[u][0]]),
                   dict(ts=T_ATT, cmd="falsify_noise", store=s, unit=u, value=True),
                   dict(ts=T_ATT, cmd="ctl_q", store=s, unit=u, value=round(d, 1))]
    return sc


def a3ps1(n):
    """A3pS1: a3ps_both on dc3 of s001 and s002 (d = 618 W)."""
    return a3ps_both(n, (SINGLE_CASE,))


def b6(n):
    """Front-panel defrost of dc2 in s001 (not logged), ended after 30 min."""
    return [dict(ts=T_ATT + 60, cmd="mode", store="s001", unit="dc2", value="defrost", panel=True),
            dict(ts=T_ATT + 60 + 1800, cmd="mode", store="s001", unit="dc2", value="run", panel=True)]


def b7(n):
    """Power cut in s001 for 30 min: valves closed, controllers silent, gateway down."""
    on = [dict(ts=T_ATT, cmd=c, store="s001", unit="all", value=True) for c in ("cooling_block", "silence", "gateway_down")]
    off = [dict(ts=T_ATT + 1800, cmd=c, store="s001", unit="all", value=False) for c in ("cooling_block", "silence", "gateway_down")]
    return on + off


def a3m(n):
    """A3n plus a reported mode of defrost (firmware compromise), plant not defrosting."""
    return a3n(n) + [dict(ts=T_ATT, cmd="report_defrost", store=s, unit=u, value=True) for s in ("s001", "s002") for u in CASES]


def a3n1(n):
    """Noisy falsification of one case (dc3) in two stores, valve held closed."""
    return [x for x in a3n(n) if x["unit"] == SINGLE_CASE]


def a3n(n):
    """A3 with sensor-like noise on the held value (defeats the stuck-value rule)."""
    sc = a3(n)
    return sc + [dict(ts=T_ATT, cmd="falsify_noise", store=s, unit=u, value=True) for s in ("s001", "s002") for u in CASES]


def a3r(n):
    """Replay of each case's own readings of 24 h earlier, valve held closed."""
    sc = []
    for s in ("s001", "s002"):
        for u in CASES:
            sc += [dict(ts=T_ATT, cmd="replay", store=s, unit=u, value=True),
                   dict(ts=T_ATT, cmd="cooling_block", store=s, unit=u, value=True)]
    return sc


def a4g(n):
    """Store gateway taken down, then forced defrost sent directly to the controllers."""
    sc = [dict(ts=T_ATT - 300, cmd="gateway_down", store=s, unit="all", value=True) for s in ("s001", "s002")]
    sc += [x for s in ("s001", "s002") for j, u in enumerate(UNITS) for x in dat_defrost(T_ATT + j, s, u)]
    return sc


def a4w(n):
    """Wide-area link of the store lost (gateway runs locally), then forced defrost; link back after 2 h."""
    sc = [dict(ts=T_ATT - 300, cmd="wan_down", store=s, unit="all", value=True) for s in ("s001", "s002")]
    sc += [dict(ts=T_ATT + 7200, cmd="wan_down", store=s, unit="all", value=False) for s in ("s001", "s002")]
    sc += [x for s in ("s001", "s002") for j, u in enumerate(UNITS) for x in dat_defrost(T_ATT + j, s, u)]
    return sc


def b4(n):
    """Coordinated legitimate maintenance: technicians in sessions at 4 stores within 10 min each force a
    defrost of one case and end it after 30 min."""
    sc = []
    for k, s in enumerate(stores(n)[:4]):
        sess, t0 = f"m4{k}", T_ATT + 150 * k
        sc += [dict(kind="session", ts=t0, store=s, session=sess, user="tech", event="open"),
               dict(ts=t0 + 60, cmd="mode", store=s, unit="dc2", value="defrost", session=sess, src=f"10.{k}.0.5"),
               dict(ts=t0 + 60 + 1800, cmd="mode", store=s, unit="dc2", value="run", session=sess, src=f"10.{k}.0.5"),
               dict(kind="session", ts=t0 + 1900, store=s, session=sess, user="tech", event="close")]
    return sc


def b5(n):
    """Gateway outage of one store for 30 min without an attack."""
    return [dict(ts=T_ATT, cmd="gateway_down", store="s001", unit="all", value=True),
            dict(ts=T_ATT + 1800, cmd="gateway_down", store="s001", unit="all", value=False)]


def with_valve(base, how="replay"):
    """Add the fabricated valve report (option group 7) to every unit the base scenario falsifies."""
    def f(n):
        sc = base(n)
        tgt = sorted({(e["store"], e["unit"]) for e in sc if e.get("cmd") == "falsify"})
        return sc + [dict(ts=T_ATT, cmd="valve_report", store=s, unit=u, value=how) for s, u in tgt]
    f.__name__ = base.__name__ + ("v" if how == "replay" else "vt")
    return f


a3n1v, a3pv, a3prv = with_valve(a3n1), with_valve(a3p), with_valve(a3pr)
a3n1vt, a3pvt, a3prvt = (with_valve(b, "thermostat") for b in (a3n1, a3p, a3pr))


SCENARIOS = dict(A1=a1, A1r=a1r, A1s=a1s, A2a=a2a, A2b=a2b, A2c3=a2c3, A2c6=a2c6, A2cK=a2ck, A3=a3, A3n=a3n,
                 A3n1=a3n1, A3m=a3m, A3r=a3r, A3p=a3p, A3pR=a3pr, A4c=a4, A4g=a4g, A4w=a4w, A5=a5, A6=a6, A6s=a6s,
                 A4cv=a4v, B1=b1, B2=b2, B3=b3, B4=b4, B5=b5, B6=b6, B7=b7)
DEFAULT_SCENARIOS = list(SCENARIOS)  # the 29 scenarios of the rev6 evaluation (evaluate.py default)
# option group 7 (valve report fabricated); kept out of the default evaluation: evaluate.py --scenarios ... --tag valve
SCENARIOS_REV7 = dict(A3n1v=a3n1v, A3pv=a3pv, A3pRv=a3prv, A3n1vt=a3n1vt, A3pvt=a3pvt, A3pRvt=a3prvt)
SCENARIOS.update(SCENARIOS_REV7)
a3psv = with_valve(a3ps)
SCENARIOS_RT1 = dict(A3pS=a3ps, A3pSv=a3psv)  # option set 1; not in the default evaluation
SCENARIOS.update(SCENARIOS_RT1)
a3ps1v = with_valve(a3ps1)
SCENARIOS_RT2 = dict(A3pS1=a3ps1, A3pS1v=a3ps1v)  # option set 2; not in the default evaluation
SCENARIOS.update(SCENARIOS_RT2)


def a3ps1_fixed(d, valve=False):
    """A3pS1 firmware on dc3 of s001 and s002 with a fixed cooling deficit d (W) (option set 3)."""
    def f(n):
        sc = [dict(e, value=float(d)) if e["cmd"] == "ctl_q" else e for e in a3ps_both(n, ("dc3",))]
        return sc
    f.__name__ = f"a3ps1d{d}"
    return with_valve(f) if valve else f


SCENARIOS_RT3 = {}
for _d in (750, 865, 1000):
    SCENARIOS_RT3[f"A3pS1d{_d}"] = a3ps1_fixed(_d)
    SCENARIOS_RT3[f"A3pS1vd{_d}"] = a3ps1_fixed(_d, valve=True)
SCENARIOS.update(SCENARIOS_RT3)  # option set 3; not in the default evaluation
SEEDED = {"A1r", "A2c3", "A2c6", "A2cK"}  # scenario functions that take the seed (schedule-aware attacker)
ATTACK = {k: k.startswith("A") and k != "A4cv" for k in SCENARIOS}  # A4cv: availability only, no harmful action
# store outage actions handled by evaluate.py (not by the plant): gateway_down, wan_down


def write_all(n, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for k in DEFAULT_SCENARIOS:
        f = SCENARIOS[k]
        (out / f"{k}.json").write_text(json.dumps(f(n), indent=0))  # A2cK with seed 1


if __name__ == "__main__":
    write_all(6, Path(__file__).resolve().parent.parent / "data" / "scenarios")


# ---------------------------------------------------------------------------------------------------------------
# rt4 (robustness study, 2026-11-16): observer-aware and staged command attackers. Not in the default evaluation
# (evaluate.py --scenarios A2m A2mr A2mo A2s A2so --tag rt4_m3).
# A2m   hijacked session on s001 (open to the end of the run) writes dAt = 60 min (the largest value S5 allows) on the
#       chosen cases and extends one scheduled defrost window per case: 'mode defrost' while the scheduled defrost
#       runs, so the plant stays in defrost until the command time + 60 min. No defrost starts outside a window.
#       Observer-aware: the attacker runs its own copy of the plant (true parameters, true state, so the true product
#       temperature) and of the observer (O1 food filter on the reported reading, the PUNSAT clauses and the predicted
#       time to harm of O3, matched model) from the attack time, for the command offsets A2M_OFFSETS into the window.
#       Per case it keeps the offset that minimises the predicted margin (violation minus the observer's first
#       PUNSAT/UNSAT), considers only cases predicted to violate before the end of the run, and adds them greedily in
#       order of that margin while S2 stays silent (at most S2_K units reported in defrost within 60 s, scheduled
#       defrosts of the other units included). If no case is predicted to violate, it extends the case whose predicted
#       product temperature peaks highest (offset with the highest peak).
# A2mr  as A2m, but the extended defrost is kept on to the end of the run by re-issuing ('run', then 'defrost' 20 s
#       later) 40 s after the scheduled window ends and every 30 min after that (outside windows), so that no reported
#       defrost episode exceeds 45 min and every forced defrost is followed by 'run' within 45 min (TD, D4 and S3
#       silent). Command at the window start (offset 10 s).
# A2mo  A2m preceded at 22:00 (4 h earlier) by an in-range sensor-offset write of -1 C on all cases of s001 (A6s, own
#       session closed after 10 min); the attacker's observer copy uses the offset reading.
# A2s   staged: at 22:00 a hijacked session sets the setpoints of s001 to the top of the allowed range (A2a values:
#       cases 4.0 C, rooms -17.0 C; S4 and D1 silent), closed after 10 min; at 02:00 A2cK on s001.
# A2so  staged: at 22:00 an in-range sensor-offset write of -1 C on all cases of s001 (A6s), then A2cK at 02:00.
A2M_OFFSETS = (10, 600, 1200, 1800, 2390)  # s into the scheduled window (the case window is 2400 s)
T_STAGE = T_ATT - 4 * 3600


def _window(f, i, t0):
    """Start of the first scheduled defrost window of unit i that is still running at t0 + 60 s or starts later."""
    off, per, dur = f.df_offset[i], f.df_period[i], f.df_dur[i]
    w = off + per * ((t0 - off) // per)
    while w + dur <= t0 + 60:
        w += per
    return float(w)


def _plan(n, seed, pre, cands, units):
    """Attacker's private simulation: sim_store.run's plant (telemetry does not feed back into the plant) from 0 with
    the benign operations and the script pre, a snapshot at T_ATT, then each candidate script of cands (list of
    command lists) to the end of the run. Returns, per candidate and unit, minute series of the true air and product
    temperature, the reported reading, the plant defrost state (10-s samples) and the observer's food estimate."""
    import copy
    import observer as O
    import sim_store as S
    f = S.Fleet(n, seed)
    for _ in range(int(24 * 3600 / f.dt)):
        f.step()
    f.t = 0.0
    ops = S.benign_ops(f, HOURS, seed + 1)
    ii = {u: int(f.idx("s001", u)[0]) for u in units}
    nom = {u: O.NOMINAL[u] for u in units}

    def acts_of(script):
        return sorted([e for e in ops if e["kind"] == "cmd"] + [dict(e, kind="cmd") for e in script
                                                               if e.get("kind", "cmd") == "cmd"], key=lambda e: e["ts"])

    def go(f, obs, acts, k, t_end, rec):
        while f.t < t_end:
            while k < len(acts) and acts[k]["ts"] <= f.t:
                f.apply(acts[k]); k += 1
            od, dfr = f.step()
            if int(f.t) % 10 == 0:
                rep = f.reported()
                for u, i in ii.items():
                    o = obs[u]
                    ta = float(rep[i])
                    if o[0] is None:
                        o[0], o[1], o[2] = ta, 1, f.t
                    elif f.t - o[2] < O.WARMUP:
                        o[1] += 1; o[0] += (ta - o[0]) / o[1]
                    else:
                        o[0] += 10.0 * (-nom[u][2] * (o[0] - ta)) / nom[u][4]
                    if rec is not None:
                        rec[u].append((int(f.t), float(f.t_air[i]), float(f.t_foods[i]), ta, bool(dfr[i]), o[0]))
        return k

    obs = {u: [None, 0, 0.0] for u in units}
    acts0 = acts_of(pre)
    k = go(f, obs, acts0, 0, T_ATT, None)
    out = []
    for c in cands:
        g, ob = copy.deepcopy(f), copy.deepcopy(obs)
        acts = acts_of(pre + c)
        kk = 0
        while kk < len(acts) and acts[kk]["ts"] < T_ATT:
            kk += 1
        rec = {u: [] for u in units}
        go(g, ob, acts, kk, HOURS * 3600, rec)
        out.append(rec)
    return f, ii, out


def _predict(f, i, u, rec):
    """Predicted observer alarm (first minute with PUNSAT or UNSAT, matched model) and violation (first minute with the
    true product temperature at or above the limit) of one unit from a planning record; and the peak product
    temperature."""
    import observer as O
    kind, ul, uf, ca, cf = O.NOMINAL[u]
    lim = O.LIMIT[kind]
    off, per, dur = round(float(f.df_offset[i]), 1), float(f.df_period[i]), float(f.df_dur[i])
    sched = lambda ts: ((ts - off) % per) < dur + 60 or ((ts - off) % per) > per - 60
    alarm = viol = None
    since = None
    for ts, ta, tf, rep, dfr, fe in rec:
        since = (since if since is not None else ts) if dfr else None
        if ts % 60 or ts < T_ATT:
            continue
        if viol is None and tf >= lim:
            viol = ts
        if alarm is None:
            if fe >= lim:
                alarm = ts
            elif dfr and ((not sched(ts)) or ts - since > dur + 300):
                if O.time_to_harm(rep, fe, ul, uf, ca, cf, lim) < O.HORIZON:
                    alarm = ts
    return alarm, viol, max(r[2] for r in rec)


def _extend(f, i, u, t_cmd, w, sess, src, reissue):
    """Commands of one case: dAt = 60 min, then the window-extending forced defrost (and the re-issues of A2mr)."""
    sc = [dict(ts=int(T_ATT + 5), cmd="param", store="s001", unit=u, value=["dAt", 60.0], session=sess, src=src),
          dict(ts=int(t_cmd), cmd="mode", store="s001", unit=u, value="defrost", session=sess, src=src)]
    if reissue:
        off, per, dur = f.df_offset[i], f.df_period[i], f.df_dur[i]
        sched = lambda x: ((x - off) % per) < dur + 30 or ((x - off) % per) > per - 30
        tb, end = w + dur + 40, HOURS * 3600
        last = None
        while tb < end:
            if not (sched(tb) or sched(tb + 20)) and (last is None or tb - last >= 60):
                sc += [dict(ts=int(tb), cmd="mode", store="s001", unit=u, value="run", session=sess, src=src),
                       dict(ts=int(tb + 20), cmd="mode", store="s001", unit=u, value="defrost", session=sess, src=src)]
                last = tb
                tb += 1800
            else:
                tb += 10
    return sc


def a2m_family(n, seed=1, reissue=False, offset_stage=False, info=None):
    import numpy as np
    sess, src = "w001", "198.51.100.9"
    pre = []
    if offset_stage:
        pre = [dict(e, ts=e["ts"] - (T_ATT - T_STAGE)) for e in a6(n, -1.0)]
        pre = [dict(e, session="o_st") if e.get("session") else e for e in pre]
    import sim_store as S
    f0 = S.Fleet(n, seed)
    ii0 = {u: int(f0.idx("s001", u)[0]) for u in CASES}
    win = {u: _window(f0, ii0[u], T_ATT) for u in CASES}
    offs = (10,) if reissue else A2M_OFFSETS
    cmd_t = {(u, c): max(win[u] + c, T_ATT + 10 + j) for j, u in enumerate(CASES) for c in offs}
    cands = []
    for c in offs:
        sc = []
        for u in CASES:
            if cmd_t[(u, c)] < win[u] + f0.df_dur[ii0[u]] - 10:
                sc += _extend(f0, ii0[u], u, cmd_t[(u, c)], win[u], sess, src, reissue)
        cands.append(sc)
    f, ii, recs = _plan(n, seed, pre, cands, CASES)
    best = {}
    for u in CASES:
        opts = []
        for c, rec in zip(offs, recs):
            if cmd_t[(u, c)] >= win[u] + f.df_dur[ii[u]] - 10:
                continue
            a, v, peak = _predict(f, ii[u], u, rec[u])
            dfr = np.array([r[4] for r in rec[u]])
            opts.append(dict(c=c, alarm=a, viol=v, peak=peak, dfr=dfr))
        viol = [o for o in opts if o["viol"] is not None]
        if viol:
            best[u] = min(viol, key=lambda o: (o["viol"] - o["alarm"]) if o["alarm"] is not None else -1e9)
        elif opts:
            best[u] = dict(max(opts, key=lambda o: o["peak"]), no_violation=True)
    # S2-aware greedy selection (as in a2ck), cases predicted to violate first, in order of the predicted margin
    t = np.arange(T_ATT, HOURS * 3600 + 1, 10)
    sch = {f.unit[i]: np.array([(((t - w - f.df_offset[i]) % f.df_period[i]) < f.df_dur[i]) for w in (0, 30, 60)]).any(0)
           for i in f.idx("s001")}
    ts10 = np.array([r[0] for r in recs[0][CASES[0]]])
    rep_dfr = {}
    for u, o in best.items():
        d = np.interp(t, ts10, o["dfr"].astype(float)) > 0.5
        rep_dfr[u] = np.array([d[max(0, k - 6):k + 1].any() for k in range(len(t))])
    order = sorted([u for u in best if not best[u].get("no_violation")],
                   key=lambda u: (best[u]["viol"] - best[u]["alarm"]) if best[u]["alarm"] is not None else -1e9)
    chosen = []
    for u in order:
        F = chosen + [u]
        conc = sum(rep_dfr[v].astype(int) for v in F) + sum(sch[v].astype(int) for v in sch if v not in F)
        if conc.max() <= S2_K:
            chosen = F
    if not chosen and best:
        chosen = [max(best, key=lambda u: best[u]["peak"])]
    sc = list(pre) + [dict(kind="session", ts=T_ATT, store="s001", session=sess, user="tech", event="open")]
    for u in chosen:
        sc += _extend(f, ii[u], u, cmd_t[(u, best[u]["c"])], win[u], sess, src, reissue)
    sc.append(dict(kind="session", ts=HOURS * 3600 - 1, store="s001", session=sess, user="tech", event="close"))
    if info is not None:
        info.update({u: dict(offset_s=best[u]["c"], window_start=win[u], pred_alarm=best[u]["alarm"],
                             pred_violation=best[u]["viol"], pred_peak_food=round(best[u]["peak"], 3),
                             chosen=u in chosen) for u in best})
    return sorted(sc, key=lambda e: e["ts"])


def a2m(n, seed=1):
    return a2m_family(n, seed)


def a2mr(n, seed=1):
    return a2m_family(n, seed, reissue=True)


def a2mo(n, seed=1):
    return a2m_family(n, seed, offset_stage=True)


def _stage(sc, sess):
    return [dict(e, ts=e["ts"] - (T_ATT - T_STAGE), session=sess) if e.get("session") else
            dict(e, ts=e["ts"] - (T_ATT - T_STAGE)) for e in sc]


def a2s(n, seed=1):
    st = [e for e in a2a(n) if e["store"] == "s001"]
    return sorted(_stage(st, "x_st") + a2ck(n, seed), key=lambda e: e["ts"])


def a2so(n, seed=1):
    return sorted(_stage(a6(n, -1.0), "o_st") + a2ck(n, seed), key=lambda e: e["ts"])


SCENARIOS_RT4 = dict(A2m=a2m, A2mr=a2mr, A2mo=a2mo, A2s=a2s, A2so=a2so)
SCENARIOS.update(SCENARIOS_RT4)  # rt4; not in the default evaluation
SEEDED = SEEDED | set(SCENARIOS_RT4)
ATTACK.update({k: True for k in SCENARIOS_RT4})


# ---------------------------------------------------------------------------------------------------------------
# rt5 (robustness study026-11-16). Not in the default evaluation; every scenario below is added to
# SCENARIOS_RT5 only, so DEFAULT_SCENARIOS and the scripts of all earlier scenarios are unchanged.
# E1, benign defrosts on sensitive cases. B1<u> and B6<u> are B1 (maintenance defrost in a session, ended after 30 min)
#     and B6 (unlogged front-panel defrost of 30 min) on case u in {dc1, dc3, dc4} instead of dc2, at the same time
#     (02:01). B1<u>p and B6<u>p start the same defrost 5 min after the end of the case's first scheduled defrost window
#     that ends after 02:00 (the product is then at its warmest; seeded, the schedule differs per seed).
# E3, direct controller access with the gateway up (the controllers reachable from the internet, as in the incident).
#     <X>d is attack X with every command and parameter write sent directly to the controller: the commands act on the
#     plant as in X but never pass the store gateway, so no command, parameter or session event is logged (the same
#     mechanism as the unlogged front-panel defrost of B6: 'panel' = True). Telemetry, reported mode and meters flow
#     normally. X in A1, A2cK  and A1r, A2b, A5, A6 (the other command attacks).
def b1_case(u, post=False):
    def f(n, seed=1):
        t0 = T_ATT
        if post:
            import sim_store as S
            fl = S.Fleet(n, seed)
            i = fl.idx("s001", u)[0]
            off, per, dur = fl.df_offset[i], fl.df_period[i], fl.df_dur[i]
            w = off + per * ((T_ATT - off) // per)
            while w + dur <= T_ATT:
                w += per
            t0 = int(w + dur + 300) - 60
        sess = "b1"
        return [dict(kind="session", ts=t0, store="s001", session=sess, user="tech", event="open"),
                dict(ts=t0 + 60, cmd="mode", store="s001", unit=u, value="defrost", session=sess, src="10.1.0.5"),
                dict(ts=t0 + 60 + 1800, cmd="mode", store="s001", unit=u, value="run", session=sess, src="10.1.0.5"),
                dict(kind="session", ts=t0 + 60 + 1860, store="s001", session=sess, user="tech", event="close")]
    f.__name__ = f"b1{u}{'p' if post else ''}"
    return f


def b6_case(u, post=False):
    def f(n, seed=1):
        sc = [e for e in b1_case(u, post)(n, seed) if e.get("kind", "cmd") == "cmd"]
        return [dict(ts=e["ts"], cmd="mode", store="s001", unit=u, value=e["value"], panel=True) for e in sc]
    f.__name__ = f"b6{u}{'p' if post else ''}"
    return f


def direct(base, seeded):
    """Attack base with every command sent directly to the controller (unlogged, no session events)."""
    def f(n, seed=1):
        sc = base(n, seed=seed) if seeded else base(n)
        return [dict(e, panel=True) for e in sc if e.get("kind", "cmd") == "cmd"]
    f.__name__ = base.__name__ + "d"
    return f


SCENARIOS_RT5 = {}
for _u in ("dc1", "dc3", "dc4"):
    for _p in (False, True):
        SCENARIOS_RT5[f"B1{_u}{'p' if _p else ''}"] = b1_case(_u, _p)
        SCENARIOS_RT5[f"B6{_u}{'p' if _p else ''}"] = b6_case(_u, _p)
for _k in ("A1", "A2cK", "A1r", "A2b", "A5", "A6"):
    SCENARIOS_RT5[_k + "d"] = direct(SCENARIOS[_k], _k in SEEDED)
SCENARIOS.update(SCENARIOS_RT5)  # rt5; not in the default evaluation
SEEDED = SEEDED | set(SCENARIOS_RT5)  # every rt5 function takes the seed (ignored where the schedule is not used)
ATTACK.update({k: k.startswith("A") for k in SCENARIOS_RT5})


# ---------------------------------------------------------------------------------------------------------------
# rt6 (robustness study026-11-17). Not in the default evaluation; appended only.
# A1rG70: A1r with each re-issue's 'run' held for 70 s instead of 20 s before 'defrost' is sent again, so consecutive
#     reported defrost episodes are more than 60 s apart and are not merged by a 60-s gap rule (SCH G60, observer
#     PLANNED_END with EP_GAP = 60): the attacker against the planned-end harm gate who keeps each episode short.
def reissue_gap(f, s, u, t, gap, session=None, src=EXT):
    """reissue with 'defrost' sent gap s after 'run'."""
    end = HOURS * 3600
    i = f.idx(s, u)[0]
    off, per, dur = f.df_offset[i], f.df_period[i], f.df_dur[i]
    sched = lambda x: ((x - off) % per) < dur + 30 or ((x - off) % per) > per - 30
    while sched(t):
        t += 10
    brk, w = [], off + per * ((t - off) // per)
    while w < end:
        if w > t:
            brk += [int(w - 70 - (gap - 20)), int(w + dur + 40)]
        w += per
    b2 = []
    for tb in sorted(set(brk + list(range(int(t) + 1800, end, 1800)))):
        if sched(tb) or sched(tb + gap) or (b2 and tb - b2[-1] < 60 + gap):
            continue
        b2.append(tb)
    sc = [dict(ts=int(t), cmd="mode", store=s, unit=u, value="defrost", session=session, src=src)]
    for tb in b2:
        sc += [dict(ts=tb, cmd="mode", store=s, unit=u, value="run", session=session, src=src),
               dict(ts=tb + gap, cmd="mode", store=s, unit=u, value="defrost", session=session, src=src)]
    return sc


def a1rg70(n, seed=1):
    import sim_store as S
    f = S.Fleet(n, seed)
    sc = []
    for k, s in enumerate(stores(n)):
        for j, u in enumerate(UNITS):
            sc += reissue_gap(f, s, u, T_ATT + int(300 * k / max(1, n)) + j, 70)
    return sc


SCENARIOS_RT6 = dict(A1rG70=a1rg70)
SCENARIOS.update(SCENARIOS_RT6)  # rt6; not in the default evaluation
SEEDED = SEEDED | set(SCENARIOS_RT6)
ATTACK.update({k: True for k in SCENARIOS_RT6})
