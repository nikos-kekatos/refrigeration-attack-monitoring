"""Model-based store-gateway monitor for the cold-chain case study (work package 4, layer 2).

Runs per unit on the reported telemetry (events.py schema) with the operator's nominal model (plant.py,
Tables 1 and 3 of Shafiei et al. 2013, not the per-store perturbed values) and the configured defrost
schedule. Three outputs per unit, once per minute:

  O1 food-temperature estimate: Eq. (1) driven by the reported air temperature,
     dTf/dt = -UA_foods (Tf - T_air) / MCp_foods.
  O2 energy residual (physical consistency, catches falsified readings): Eq. (2) with the reported air
     temperature and the cooling Q_e = COP * power,
     r = MCp_air dT/dt - [UA_load (T_in - T) + UA_foods (Tf - T) - Q_e], normalised by the nominal load
     UA_load (T_in - T) and accumulated with a one-sided CUSUM on -r (missing cooling energy; slack K_R,
     alarm at H_R). Blocks that overlap a defrost window of the configured schedule (operator configuration
     held by the gateway, not the reported mode) are skipped, so a compromised controller cannot switch the
     residual off by reporting defrost (option group 6). O2 needs per-unit electrical power, i.e. a unit with its
     own metered condensing unit (power_kw in the simulator, idealised: same COP as the observer; see UNIT_CAL below
     for realistic dedicated meters).
  O2R rack residual (option group 6): per store and rack (MT = 7 cases, LT = 4 rooms), the summed cooling demand
     implied by Eq. (2) and the reported air temperatures, D = sum_i [UA_load (T_in - T) + UA_foods (Tf - T)
     + Q_def,sched - MCp_air dT/dt], against the rack meter. The meter is calibrated per rack over hours 6-12
     by least squares, P = a D / COP + b (a absorbs the unknown COP, b the auxiliary load); afterwards
     r = (a D / COP + b - P) / (a L / COP), L = sum of max(nominal load, floor), with a one-sided CUSUM on r
     (slack K_RR, alarm at H_RR). Blocks with a missing unit are skipped.
  O3 deadline verdict against the food-safety limit (7 C cases, -15 C rooms), four-valued:
     UNSAT  food estimate at or above the limit;
     PUNSAT warming not explained by the schedule (defrost reported outside its window, defrost longer than
            the scheduled duration plus 5 min, or air above the cut-in with the valve closed for more than
            10 min) and the predicted time to harm with cooling off is below HORIZON;
     PSAT   warming explained by a scheduled defrost still within its duration;
     SAT    otherwise.
  The predicted time to harm (option group 6) integrates the upper comparison system of the TTV bound (T_in = 27.5 C,
  pointwise max over U_l in +/-10 %, heater power for rooms, residual refrigeration ignored) from the current
  reported air temperature and food estimate, with 10-s Euler steps, and returns the last step before the
  crossing.
  After a telemetry gap longer than MAX_GAP (option group 6, correction): the nominal estimate is held, and an upper
  estimate is propagated across the gap with the same upper system (cooling off throughout); afterwards both
  follow Eq. (1). While the upper estimate is at or above the limit and the nominal one below it, the verdict
  is UNKNOWN (evidence class): the product may have passed the limit during the gap.
  Dedicated meters arrive as their own 'meter' events (field 'unit'); the latest reading is used.
  O2R with a silent unit (option group 6): the unit's demand in the block is bounded by the configuration, zero in a
  scheduled defrost window and its nominal load U_l (T_in - setpoint) otherwise.
  O2R ambient correction (option group 7, off by default: RACK_AMBIENT = False): if the gateway has its own store
     air-temperature sensor (event kind 'ambient', field t_in), the calibration fits
     P = a D / COP + c (D / COP) (T_s - T_ref) + b, T_ref = mean store temperature in the calibration window,
     i.e. a rack efficiency that varies linearly with the store temperature; the residual uses the same model
     and the normaliser a L / COP. Blocks without an ambient reading use T_ref.
  Calibrated per-unit residual (option set 1, off by default: UNIT_CAL = False), for realistic dedicated
     meters (sim_store unit_meter_real): per unit, the block demand D_i of O2R's sum (the same Eq. (2) terms of
     the unit, scheduled heater included) and the block mean of the unit's meter; calibrated over hours 6-12 by
     least squares, P = a D / COP + b, on the blocks outside the unit's scheduled defrost windows (the O2 gate);
     afterwards r = (P - a D / COP - b) / (a L / COP) (negative = missing cooling, the sign of O2), with a
     one-sided CUSUM g = max(0, g - r - K_U), alarm at g > H_U, gated blocks skipped. K_U is chosen on tuning seeds
     11-13 with the rule used for K_RR (realmeter_eval.py, results/unit_tuning_realmeter.json). With UNIT_CAL the
     per-minute O2 (energy_alarm) is not used; evaluate.py takes O-ENERGY from these block outputs.
  Q_DEF_DC (option set 1, default 0): defrost heater power assumed for display cases in O3's predicted time to
     harm and in the gap upper estimate (configuration of a store with electric case defrost).
option set 3 options (2026-11-15; all off by default, so the default outputs are unchanged):
  PROBE_AIR  the observer uses the latest reading of the unit's independent air probe (sim_store probe_air, event
             kind 'probe') in place of the controller's reported air temperature, for the food estimate (O1), the
             energy residuals (O2, O2R, calibrated per-unit residual) and the verdicts (O3); the reported valve state,
             mode and setpoint still come from the controller. Before the first probe reading the reported value is
             used.
  UF_SCALE, CA_SCALE  model mismatch (robustness study): the observer's U_f and C_a are the nominal values times
             these factors, while the plant keeps the nominal values.
rt6 option (robustness study026-11-17; off by default: PLANNED_END = False):
  PLANNED_END  planned-end harm gate. Reported defrost samples of a unit form episodes, merged across gaps of at most
             EP_GAP = 60 s (as the schedule rule SCH with G60 merges a re-issued defrost, 'run' then 'defrost' 20 s
             later). An episode's planned end is its start plus the configured defrost duration (df_dur), or, for a
             session defrost (a logged 'mode defrost' for the unit inside a session open at the gateway, at most EP_GAP
             before the episode starts), plus the configured maximum defrost time (df_dur + 300 s; the session events
             carry no declared maintenance duration). Logged dAt writes do not change the planned end. While a PUNSAT
             test runs inside an episode before its planned end, the predicted time to harm integrates the upper system
             with the cooling off up to the planned end and then holds the air at its predicted value (the cooling is
             assumed to at least balance the load from then on; the evaporator refill is ignored) while the product
             relaxes towards it. Once the merged episode runs past its planned end, the prediction is the deployed one
             (cooling off for the whole horizon). The 'unexplained' test is unchanged.
Assumptions: nominal indoor temperature 24 C; COP as in sim_store.py; HORIZON = 60 min.
"""
import numpy as np
import os
from plant import DISPLAY_CASES, FREEZING_ROOMS, REF_CASES, REF_ROOMS
from sim_store import COP, HALF_BAND, SP

LIMIT = {"dc": 7.0, "fr": -15.0}
T_IN = 24.0
HORIZON = 3600.0
WARMUP = 6 * 3600.0  # food estimate initialised as the mean air temperature over the first 6 h
K_R, H_R = 0.5, 1.0  # one-sided CUSUM on -r per 5-min block: slack 0.5, alarm at 1.0 (two blocks at r = -1)
BLOCK = 300
COP_SCALE = 1.0  # robustness study: observer's assumed COP relative to the plant's
CAL = (6 * 3600, 12 * 3600)  # rack-meter calibration window (s)
K_RR, H_RR = 0.15, 1.0  # rack CUSUM; slack tuned on seeds 11-13 (rack_tune.py, results/rack_tuning.json)
Q_DEF_FR = 1000.0  # W, scheduled room defrost heater (configuration)
T_IN_HI, UL_LO, UL_HI = 27.5, 0.9, 1.1  # upper comparison system (the TTV bound)
MAX_GAP = 120  # s; longer telemetry gaps are evidence gaps (reported by the evidence status)
RACK_AMBIENT = False  # option group 7: O2R efficiency correction on the store temperature (robustness study only)
UNIT_CAL = False  # option set 1: calibrated per-unit residual for realistic dedicated meters
K_U, H_U = 0.7, 1.0  # calibrated per-unit CUSUM; K_U set from results/unit_tuning_realmeter.json (seeds 11-13)
Q_DEF_DC = 0.0  # W, option set 1: case defrost heater in the configuration (0 = off-cycle cases)
PROBE_AIR = False  # option set 3: observer driven by the independent air probe
UF_SCALE, CA_SCALE = 1.0, 1.0  # option set 3: observer U_f and C_a relative to the plant (robustness study)
PLANNED_END = False  # rt6: planned-end harm gate
EP_GAP = 60  # s; rt6: defrost samples at most this far apart belong to one episode
LOAD_FLOOR = 1000.0  # W; normaliser floor so that units with a tiny envelope load (fr3: about 170 W) are not over-sensitive

if os.environ.get("COLDCHAIN_OBS_MODEL") == "I1":  # observer left on the reference installation's nominal model
    DISPLAY_CASES, FREEZING_ROOMS = REF_CASES, REF_ROOMS
NOMINAL = {f"dc{i}": ("dc", p[0], p[1], p[2] * 1e5, p[3] * 1e5) for i, p in enumerate(DISPLAY_CASES, 1)}
NOMINAL.update({f"fr{i}": ("fr", p[0], p[1], p[2] * 1e5, p[3] * 1e6) for i, p in enumerate(FREEZING_ROOMS, 1)})


def upper(t_air, t_food, ua_load, ua_foods, mcp_air, mcp_foods, q_hi, dt):
    """One Euler step of the upper comparison system of the TTV bound."""
    d = T_IN_HI - t_air
    q_f = ua_foods * (t_food - t_air)
    t_air = t_air + dt * (max(UL_LO * ua_load * d, UL_HI * ua_load * d) + q_f + q_hi) / mcp_air
    return t_air, t_food + dt * (-q_f) / mcp_foods


def time_to_harm(t_air, t_food, ua_load, ua_foods, mcp_air, mcp_foods, limit, q_hi=0.0, dt=10.0, horizon=HORIZON):
    """Seconds until the food of the upper comparison system reaches the limit (last step before the
    crossing; inf if not within horizon)."""
    if t_food >= limit:
        return 0.0
    t = 0.0
    while t < horizon:
        t_air, t_food = upper(t_air, t_food, ua_load, ua_foods, mcp_air, mcp_foods, q_hi, dt)
        if t_food >= limit:
            return t
        t += dt
    return float("inf")


def time_to_harm_planned(t_air, t_food, ua_load, ua_foods, mcp_air, mcp_foods, limit, q_hi, rem, dt=10.0,
                         horizon=HORIZON):
    """rt6 PLANNED_END: as time_to_harm, with the upper system (cooling off) only for the first rem seconds; afterwards
    the air is held and the food follows Eq. (1). Equal to time_to_harm when rem >= horizon."""
    if t_food >= limit:
        return 0.0
    t = 0.0
    while t < horizon:
        if t < rem:
            t_air, t_food = upper(t_air, t_food, ua_load, ua_foods, mcp_air, mcp_foods, q_hi, dt)
        else:
            t_food = t_food + dt * (-ua_foods * (t_food - t_air)) / mcp_foods
        if t_food >= limit:
            return t
        t += dt
    return float("inf")


class UnitObserver:
    def __init__(self, store, unit, df_offset, df_period, df_dur):
        self.store, self.unit = store, unit
        self.kind, self.ua_load, self.ua_foods, self.mcp_air, self.mcp_foods = NOMINAL[unit]
        if UF_SCALE != 1.0 or CA_SCALE != 1.0:  # option set 3: observer model mismatch
            self.ua_foods, self.mcp_air = self.ua_foods * UF_SCALE, self.mcp_air * CA_SCALE
        self.probe = None         # latest independent-probe reading (PROBE_AIR only)
        self.cop = COP[self.kind] * COP_SCALE
        self.df = (df_offset, df_period, df_dur)
        self.t_food = None
        self.last = None          # (ts, t_air)
        self.cusum = 0.0
        self.valve_closed_warm = 0.0
        self.dfr_since = None
        self.acc = []             # samples of the current 5-min block
        self.r_block = 0.0
        self.acc_d = []           # (ts, ta, demand terms without dT/dt) for the rack residual
        self.blocks = {}          # block end ts -> (demand W, normalising load W)
        self.p_meter = None       # latest dedicated-meter reading (kW)
        self.t_food_hi = None     # upper estimate after a gap
        self.q_hi = Q_DEF_FR if self.kind == "fr" else Q_DEF_DC
        self.acc_sched = False    # a sample of the current block lies in a scheduled defrost window
        self.bsched = {}          # block end ts -> gated (calibrated per-unit residual)
        self.mblocks = {}         # block end ts -> dedicated-meter readings (kW), UNIT_CAL only
        self.ep = None            # rt6 PLANNED_END: [start, last defrost sample, planned duration] of the episode
        self.sess_cmd = None      # rt6 PLANNED_END: ts of the last logged in-session 'mode defrost' for this unit

    def scheduled(self, ts):
        off, per, dur = self.df
        ph = (ts - off) % per
        return ph < dur + 60 or ph > per - 60  # 60 s tolerance for clock and schedule rounding

    def update(self, e):
        """Feed one telemetry event; returns a verdict dict on minute boundaries, else None."""
        ts, ta = e["ts"], e["t_air"]
        if ta is None:
            return None
        if self.t_food is None:
            self.t_food, self.last, self.t0, self.n_init = ta, (ts, ta), ts, 1
            return None
        if ts - self.t0 < WARMUP:
            # in steady cycling the food temperature equals the time average of the air temperature (Eq. 1)
            self.n_init += 1
            self.t_food += (ta - self.t_food) / self.n_init
            self.last = (ts, ta)
            return None
        t0, ta0 = self.last
        dt = ts - t0
        if dt <= 0:
            return None
        if dt > MAX_GAP:
            # evidence gap (silent unit): hold the nominal estimate; propagate the upper estimate with cooling off
            a, f = ta0, max(self.t_food, self.t_food_hi if self.t_food_hi is not None else -1e9)
            for _ in range(int(dt // 10)):
                a, f = upper(a, f, self.ua_load, self.ua_foods, self.mcp_air, self.mcp_foods, self.q_hi, 10.0)
            self.t_food_hi = f
            self.last, self.acc, self.acc_d = (ts, ta), [], []
            return None
        self.t_food += dt * (-self.ua_foods * (self.t_food - ta)) / self.mcp_foods
        if self.t_food_hi is not None:
            self.t_food_hi += dt * (-self.ua_foods * (self.t_food_hi - ta)) / self.mcp_foods
            if self.t_food_hi - self.t_food < 0.05:
                self.t_food_hi = None
        dfr = e.get("mode") == "defrost"
        sched_now = self.scheduled(ts)
        q_def = Q_DEF_FR if (self.kind == "fr" and sched_now) else 0.0
        self.acc_sched = self.acc_sched or sched_now
        self.acc_d.append((ts, ta, self.ua_load * (T_IN - ta) + self.ua_foods * (self.t_food - ta) + q_def,
                           max(self.ua_load * (T_IN - ta), LOAD_FLOOR)))
        if self.p_meter is not None:
            q_e = self.cop * self.p_meter * 1000
            load = max(self.ua_load * (T_IN - ta), LOAD_FLOOR)
            rhs = self.ua_load * (T_IN - ta) + self.ua_foods * (self.t_food - ta) - q_e
            self.acc.append((ts, ta, rhs, load, sched_now))
        self.dfr_since = (self.dfr_since if self.dfr_since is not None else ts) if dfr else None
        if PLANNED_END and dfr:
            if self.ep is None or ts - self.ep[1] > EP_GAP:
                sess = self.sess_cmd is not None and 0 <= ts - self.sess_cmd <= EP_GAP
                self.ep = [ts, ts, self.df[2] + (300 if sess else 0)]
            else:
                self.ep[1] = ts
        sp = e.get("setpoint") or 0.0
        warm_closed = (e.get("cool_on") == 0) and ta > sp + HALF_BAND and not dfr
        self.valve_closed_warm = self.valve_closed_warm + dt if warm_closed else 0.0
        self.last = (ts, ta)
        if ts % 60 != 0:
            return None
        if ts % BLOCK == 0:
            # residual over a 5-min block: least-squares slope of the noisy air temperature against the mean
            # right-hand side of Eq. (2); blocks touching a scheduled defrost window are skipped
            if len(self.acc) >= 10 and not any(a[4] for a in self.acc):
                t_, ta_, rhs_, load_ = (np.array([a[i] for a in self.acc]) for i in range(4))
                slope = np.polyfit(t_ - t_[0], ta_, 1)[0]
                self.r_block = float((self.mcp_air * slope - rhs_.mean()) / load_.mean())
                self.cusum = max(0.0, self.cusum - self.r_block - K_R)
            else:
                self.r_block = 0.0
            self.acc = []
            if len(self.acc_d) >= 10:
                t_, ta_, d_, l_ = (np.array([a[i] for a in self.acc_d]) for i in range(4))
                slope = np.polyfit(t_ - t_[0], ta_, 1)[0]
                self.blocks[ts] = (float(d_.mean() - self.mcp_air * slope), float(l_.mean()))
                self.bsched[ts] = self.acc_sched
            self.acc_d = []
            self.acc_sched = False
        r_min = self.r_block
        sched = self.scheduled(ts)
        off, per, dur = self.df
        unexplained = ((dfr and not sched) or (dfr and ts - self.dfr_since > dur + 300)
                       or self.valve_closed_warm > 600)
        lim = LIMIT[self.kind]
        if self.t_food >= lim:
            verdict = "UNSAT"
        elif self.t_food_hi is not None and self.t_food_hi >= lim:
            verdict = "UNKNOWN"
        elif unexplained:
            if PLANNED_END and dfr and self.ep is not None and ts < self.ep[0] + self.ep[2]:
                tth = time_to_harm_planned(ta, self.t_food, self.ua_load, self.ua_foods, self.mcp_air, self.mcp_foods,
                                           lim, self.q_hi, self.ep[0] + self.ep[2] - ts)
            else:
                tth = time_to_harm(ta, self.t_food, self.ua_load, self.ua_foods, self.mcp_air, self.mcp_foods, lim,
                                   self.q_hi if dfr else 0.0)
            verdict = "PUNSAT" if tth < HORIZON else "SAT"
        elif dfr:
            verdict = "PSAT"
        else:
            verdict = "SAT"
        return dict(ts=ts, store=self.store, unit=self.unit, food_est=round(self.t_food, 3), verdict=verdict,
                    residual=round(r_min, 3), cusum=round(self.cusum, 2), energy_alarm=self.cusum > H_R,
                    unexplained=bool(unexplained))


def rack_residual(obs, meters, meta, ambient=None):
    """O2R per store and rack from the units' block demands and the rack meter; returns one dict per block.
    ambient: {(store): {block: [t_in, ...]}} used only if RACK_AMBIENT."""
    out = []
    ambient = ambient or {}
    for s in meta["stores"]:
        for rack, kind in (("mt", "dc"), ("lt", "fr")):
            us = [o for (ss, u), o in obs.items() if ss == s and o.kind == kind]
            m = meters.get((s, rack), {})
            rows = []
            for b in sorted(m):
                if len(m[b]) < 10 or not any(b in o.blocks for o in us):
                    continue
                D = L = 0.0
                for o in us:
                    if b in o.blocks:
                        d_, l_ = o.blocks[b]
                    else:  # silent unit: demand bounded by the configuration
                        nom = o.ua_load * (T_IN - SP[o.kind])
                        d_ = 0.0 if o.scheduled(b) or o.scheduled(b - BLOCK) else nom
                        l_ = max(nom, LOAD_FLOOR)
                    D += d_; L += l_
                rows.append((b, D / COP[kind] / 1000, L / COP[kind] / 1000, float(np.mean(m[b]))))
            cal = [r for r in rows if CAL[0] <= r[0] < CAL[1]]
            if len(cal) < 10:
                continue
            y = np.array([r[3] for r in cal])
            amb = ambient.get(s, {})
            use_amb = RACK_AMBIENT and sum(1 for r in cal if r[0] in amb) >= 10
            if use_amb:
                t_ref = float(np.mean([np.mean(amb[r[0]]) for r in cal if r[0] in amb]))
                ts_ = lambda b: float(np.mean(amb[b])) - t_ref if b in amb else 0.0
                X = np.array([[r[1], r[1] * ts_(r[0]), 1.0] for r in cal])
                a, c, b0 = np.linalg.lstsq(X, y, rcond=None)[0]
            else:
                X = np.array([[r[1], 1.0] for r in cal])
                a, b0 = np.linalg.lstsq(X, y, rcond=None)[0]
                c, ts_ = 0.0, (lambda b: 0.0)
            g = 0.0
            for b, d, l, p in rows:
                if b < CAL[1]:
                    continue
                r = (a * d + c * d * ts_(b) + b0 - p) / max(a * l, 1e-6)
                g = max(0.0, g + r - K_RR)
                out.append(dict(ts=b, store=s, rack=rack, residual=round(r, 3), cusum=round(g, 2), alarm=g > H_RR,
                                gain=round(float(a), 3), aux_kw=round(float(b0), 3)))
    return out


def unit_residual(obs, k=None):
    """Calibrated per-unit residual (UNIT_CAL) from each unit's block demands and dedicated-meter block means;
    returns one dict per unit and block after the calibration window."""
    k = K_U if k is None else k
    out = []
    for (s, u), o in obs.items():
        cop = COP[o.kind] * COP_SCALE
        rows = [(b, d_ / cop / 1000, l_ / cop / 1000, float(np.mean(o.mblocks[b])))
                for b, (d_, l_) in sorted(o.blocks.items())
                if b in o.mblocks and len(o.mblocks[b]) >= 10 and not o.bsched.get(b, True)]
        cal = [r for r in rows if CAL[0] <= r[0] < CAL[1]]
        if len(cal) < 10:
            continue
        X = np.array([[r[1], 1.0] for r in cal])
        a, b0 = np.linalg.lstsq(X, np.array([r[3] for r in cal]), rcond=None)[0]
        g = 0.0
        for b, d, l, p in rows:
            if b < CAL[1]:
                continue
            r = (p - a * d - b0) / max(a * l, 1e-6)
            g = max(0.0, g - r - k)
            out.append(dict(ts=b, store=s, unit=u, residual=round(r, 3), cusum=round(g, 2), alarm=g > H_U,
                            gain=round(float(a), 3), aux_kw=round(float(b0), 3)))
    return out


def run_observer(events, meta, rack=None, unit=None):
    """Per-unit verdicts; if a list is passed as rack, the O2R rack-residual outputs are appended to it; if a list
    is passed as unit and UNIT_CAL is set, the calibrated per-unit residual outputs are appended to it."""
    obs = {}
    for i, name in enumerate(meta["units"]):
        s, u = name.split("/")
        obs[(s, u)] = UnitObserver(s, u, meta["df_offset"][i], meta["df_period"][i], meta["df_dur"][i])
    out, meters, ambient = [], {}, {}
    open_sess = {}  # rt6 PLANNED_END: store -> open session ids
    for e in events:
        if PLANNED_END and e["kind"] == "session":
            L = open_sess.setdefault(e["store"], set())
            (L.add if e["event"] == "open" else L.discard)(e["session"])
            continue
        if PLANNED_END and e["kind"] == "cmd":
            if (e.get("cmd") == "mode" and e.get("value") == "defrost" and e.get("session") is not None
                    and e["session"] in open_sess.get(e["store"], ())):
                for (s, u), o in obs.items():
                    if s == e["store"] and e.get("unit") in (None, "all", u):
                        o.sess_cmd = e["ts"]
            continue
        if e["kind"] == "tel":
            o = obs[(e["store"], e["unit"])]
            if PROBE_AIR and o.probe is not None and e["t_air"] is not None:
                e = dict(e, t_air=o.probe)
            v = o.update(e)
            if v:
                out.append(v)
        elif e["kind"] == "probe":
            if PROBE_AIR:
                obs[(e["store"], e["unit"])].probe = e["t_air"]
        elif e["kind"] == "meter" and "unit" in e:
            o = obs.get((e["store"], e["unit"]))
            if o is not None:
                o.p_meter = e["power_kw"]
                if UNIT_CAL:
                    o.mblocks.setdefault(-(-e["ts"] // BLOCK) * BLOCK, []).append(e["power_kw"])
        elif e["kind"] == "meter" and rack is not None:
            b = -(-e["ts"] // BLOCK) * BLOCK
            meters.setdefault((e["store"], e["rack"]), {}).setdefault(b, []).append(e["power_kw"])
        elif e["kind"] == "ambient" and rack is not None:
            b = -(-e["ts"] // BLOCK) * BLOCK
            ambient.setdefault(e["store"], {}).setdefault(b, []).append(e["t_in"])
    if rack is not None:
        rack += rack_residual(obs, meters, meta, ambient)
    if unit is not None and UNIT_CAL:
        unit += unit_residual(obs)
    return out
