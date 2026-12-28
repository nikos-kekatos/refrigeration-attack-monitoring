"""Fleet simulator for the cold-chain case study (work package 3).

N stores, each with the 7 display cases and 4 freezing rooms of plant.py (Shafiei et al. 2013), simulated
together with numpy (vectorised version of plant.Unit.step; equivalence checked in test_sim.py).
Each unit has a case controller with:
  * hysteresis on the reported air temperature, band = setpoint +/- 1.5 C; nominal setpoints 2.5 C (cases)
    and -19.5 C (rooms); the case setpoint is 1 C below plant.py's 5/2 C band because with 40-min off-cycle
    defrosts a 3.5 C setpoint let the smallest-food-mass case reach 6.96 C food temperature;
  * scheduled defrost: display cases off-cycle (cooling off) 40 min every 4 h, freezing rooms electric
    defrost 30 min once a day with heater Q_DEF_LT; start times staggered per unit and store;
  * commands: setpoint <v>, mode defrost (forced), mode run, and parameter writes 'param' with value
    [name, v]: 'dAt' (maximum defrost time, min) and 'offset' (sensor offset, C). A forced defrost ends after
    dAt (configured: scheduled duration + 5 min, i.e. 45 min cases, 35 min rooms; the Danfoss EET series
    allows up to 480 min) or at 'mode run' (option group 6). The sensor offset is added to the temperature the
    controller uses and reports. A 'mode' action with panel=True is a front-panel defrost (not logged).
Tamper hooks for the attack injector (work package 5): 'falsify' (reported air temperature held at a fake
value), 'silence' (unit stops sending telemetry) and 'cooling_block' (valve held closed while the reported
valve state and mode stay normal, the falsified-readings chain shown for Danfoss controllers); 'load'
multiplies UA_load (benign door-open or heavy-load scenario).

Reported temperatures carry Gaussian sensor noise (sigma 0.05 C, assumption); falsified readings do not.
Per-store variation (seeded): UA_load x U(0.9, 1.1), indoor temperature 24 +/- 1.5 C plus a daily +/-1 C sine.
Benign operator activity: one maintenance session per store per day (08:00-18:00) that changes one setpoint
by at most 0.5 C and closes after 20 min.

Assumptions (not in Shafiei et al.; stated in the plan): defrost timings chosen to match the warm-episode
lengths of the Sun et al. data (MT above 5 C for 34-45 min, 6 per day; LT 1 per day); Q_DEF_LT = 1,000 W;
attributed electrical power power_kw = Q_e / COP with COP 2.5 (MT) and 1.5 (LT).
power_kw is the idealised per-unit measurement of a unit with its own metered condensing unit; it uses the
same COP that the observer assumes (default; unit_meter_real below gives realistic dedicated meters).
Rack metering (option group 6): per store, one electrical meter on the medium-temperature rack (the 7 cases) and one
on the low-temperature rack (the 4 rooms), event kind 'meter', every telemetry period:
  P_rack = g * sum_i Q_e,i / COP + P_aux + noise,
with an actual COP gain g ~ U(0.85, 1.15) per rack and store, unknown to the observer, an auxiliary load
P_aux (fans, controls) ~ U(0.5, 1.0) kW (MT) or U(0.2, 0.5) kW (LT), and Gaussian meter noise of 1 % of the
reading. These parameters come from a separate random stream (seed + 200), so the plant is unchanged.
Tamper 'report_defrost' (option group 6): a compromised controller reports mode defrost while the plant does not
defrost. Tamper 'ctl_sp' (option group 6): compromised firmware controls the valve on the true air temperature
around an internal setpoint (nan = off) while the reported reading is set by falsify / falsify_noise.
The reported valve state is the controller's commanded output, so a valve held closed by cooling_block is
still reported as commanded (correction 2026-11-15; the earlier code reported the blocked valve).
Dedicated meters (option group 6): every unit's electrical power Q_e / COP is emitted as its own 'meter' event
(field 'unit'), independent of the controller's telemetry, so a silenced controller does not silence it.
Rack-meter realism options (robustness study only, attributes set through run(plant_kw=...)):
  rack_cop_amp  relative amplitude of a daily COP cycle; it follows the phase of the store indoor temperature
                (indoor_phase), not an outdoor temperature: gain = g / (1 + a sin(2 pi t / 86400 + indoor_phase)),
                so the meter reads less power per unit of cooling, i.e. the effective COP rises, when the store
                is warmer (the opposite of physical intuition; corrected docstring, round-1 audit item 15);
  aux_step_kw   extra auxiliary load (lights, anti-sweat heaters) on both racks from 08:00 to 22:00.
Tamper 'valve_report' (option group 7, 2026-11-15): compromised firmware fabricates the reported valve state
(cool_on); the plant valve is unchanged. Values:
  'replay'      the unit's own reported valve state of 24 h earlier (aligned with the temperature replay
                buffer), with every reported open run cut after VALVE_CAP = 540 s by one closed sample;
  'replay_raw'  the same without the cut (smoke test only: a replayed open run of 10 min or more next to a
                flat falsified reading fires D2, since nominal case open runs have a median of 12 min);
  'thermostat'  a virtual on/off thermostat on the falsified reading against the setpoint, with
                anti-short-cycle timers (minimum on 360 s, minimum off 480 s), forced off after VALVE_CAP and
                in the configured defrost windows;
  None          back to the commanded valve state.
The cut keeps every reported open run below D2's 10-min window (D2 needs the valve open for > 99 % of the
window); the reported mode is not touched (it follows the defrost schedule, so D4 stays silent). The open-run
length is tracked on the reported stream, so a run that started before the tamper counts.
Optional ambient telemetry (option group 7, robustness study only): with emit_ambient = True the gateway's own store
air-temperature sensor is emitted per store as kind 'ambient' (field t_in, C, noise sigma ambient_sigma) every
telemetry period. Off by default, so the default event stream is unchanged.

option set 1 options (2026-11-15; all off by default, so the default event stream is unchanged; every
random draw comes from its own new stream, seed + 500 / + 600):
  unit_meter_real  realistic dedicated meters: P_i = g_i Q_e,i / COP + P_aux,i + noise, with a hidden gain
                   g_i ~ U(0.85, 1.15) per unit, a small auxiliary load P_aux,i ~ U(0.05, 0.15) kW (cases) or
                   U(0.05, 0.125) kW (rooms), i.e. the rack ranges divided by the number of units of the rack,
                   and Gaussian noise of 1 % of the reading (the same kinds of error as the rack meter);
  unit_cop_amp     relative amplitude of a daily COP cycle on the dedicated meters, with the same phase and form
                   as rack_cop_amp (store indoor temperature phase): the analogue of the rack COP cycle;
  case_heater_w    electric defrost heater of the display cases (W), on while a forced defrost is active (the
                   scheduled case defrost stays off-cycle, so normal operation is unchanged); 0 = off-cycle only.
Tamper 'ctl_q' (option set 1, CUSUM-stealthy firmware attacker): value = cooling deficit d (W) or None.
The firmware drives the (pulse-width-modulated) valve so that the unit's cooling Q_e tracks
  Q* = U_l,nom (T_in,nom - sp) + U_f (T_f,mirror - sp) - d,
the cooling that the observer's O2 expects for the held reading sp minus d; T_f,mirror is the firmware's copy
of the observer's food filter driven by the reported reading (initialised to the true food temperature). Valve
open when Q_e < Q*, closed otherwise, decided every simulation step (1 s); closed during defrost.

option set 3 option (2026-11-15; off by default, own random stream seed + 700, so the default event stream is
unchanged):
  probe_air  an independent air-temperature probe per unit, wired to the device monitoring node and not to the
             controller, so firmware cannot falsify, replay or silence it: every telemetry period one event of kind
             'probe' (fields unit, t_air) with the true air temperature plus Gaussian noise of SENSOR_SIGMA, the noise of
             the controller's own sensor (no offset, bias or quantisation: those are options of the controller's
             sensor). The probe events precede the unit's telemetry event of the same time stamp.

rt5 options (robustness study, 2026-11-16; all off by default, each with its own random stream, so the default
event stream is unchanged):
  probe_err  (with probe_air) probe error model: per probe an independent calibration offset U(-PROBE_CAL, PROBE_CAL),
             a static placement offset U(-PROBE_PLACE, PROBE_PLACE), a cooling-dependent placement term
             -g M_r / M_r,max with g ~ U(0, PROBE_DYN) (a probe nearer the evaporator outlet reads colder while the
             evaporator is fed), and a first-order lag with time constant U(PROBE_LAG) s; the independent noise of
             SENSOR_SIGMA is kept (stream seed + 700); parameters from stream seed + 800.
  disturb    plant-only disturbances unknown to the observer ('moderate' or 'heavy', table DISTURB): door openings
             during opening hours (Poisson starts, UA_load x door_factor while open) and night-fill restocking (each
             unit restocked n times per night between 22:00 and 06:00: a fraction phi of the product mass is replaced by
             product at T_load, and UA_load x door_factor for the restocking spell). door_factor 1.38 (moderate) is the
             rise of LT compressor power with the case door held open in the Sun et al. door-open fault (0.424 vs
             0.308 kW, 09:30-11:30 vs 06:00-09:00 of the same file; the five baseline files change by +2 to +4 % over
             the same windows). Rates, durations, fractions and loading temperatures are assumptions. Stream seed + 900.

  python sim_store.py --stores 3 --hours 24 --out ../data/events/sim_3x24.jsonl [--mqtt localhost]
"""
import argparse, json, math
from pathlib import Path
import numpy as np
from plant import DISPLAY_CASES, FREEZING_ROOMS, P_MT, P_LT, P_REC, MR_MAX, co2_sat, INST
from events import tel, cmd, session, write_jsonl

MT_DEFROST = dict(period=4 * 3600, dur=40 * 60, heat=0.0)
LT_DEFROST = dict(period=24 * 3600, dur=30 * 60, heat=1000.0)
COP = {"dc": 2.5, "fr": 1.5}
SP = {"dc": 2.5, "fr": -19.5}
HALF_BAND = 1.5
if INST:  # another installation (installations.py): setpoints, band and defrost schedule
    SP, HALF_BAND = INST["sp"], INST["half_band"]
    MT_DEFROST["period"] = INST["period_dc"]
    LT_DEFROST.update(period=INST["period_fr"], dur=INST["dur_fr"])
SENSOR_SIGMA = 0.05  # C, reported-temperature noise (assumption)
VALVE_CAP = 540.0     # s, longest fabricated open run (option group 7; D2 window 600 s)
TH_MIN_ON, TH_MIN_OFF = 360.0, 480.0  # s, anti-short-cycle timers of the fabricated thermostat
PROBE_CAL, PROBE_PLACE, PROBE_DYN, PROBE_LAG = 0.5, 0.5, 1.0, (60.0, 120.0)  # rt5 probe error model (C, C, C, s)
DISTURB = {  # rt5 plant-only disturbances; rates per hour per unit, durations s, temperatures C
    "moderate": dict(hours=(8, 22), rate_dc=30.0, rate_fr=6.0, dur_dc=(5, 15), dur_fr=(10, 30), door_factor=1.38,
                     restock_n=1, phi=(0.1, 0.3), tload_dc=(4.0, 7.0), tload_fr=(-18.0, -15.0), spell=900),
    "heavy": dict(hours=(8, 22), rate_dc=60.0, rate_fr=12.0, dur_dc=(5, 20), dur_fr=(10, 40), door_factor=3.0,
                  restock_n=2, phi=(0.2, 0.4), tload_dc=(5.0, 8.0), tload_fr=(-17.0, -14.0), spell=1800)}


class Fleet:
    def __init__(self, n_stores, seed=1, dt=1.0):
        rng = np.random.default_rng(seed)
        self.dt, self.n_stores = dt, n_stores
        rows, self.names = [], []
        for s in range(n_stores):
            for i, p in enumerate(DISPLAY_CASES, 1):
                rows.append(("dc", s, f"dc{i}", p[0], p[1], p[2] * 1e5, p[3] * 1e5, p[4], p[5] * 1e-6))
            for i, p in enumerate(FREEZING_ROOMS, 1):
                rows.append(("fr", s, f"fr{i}", p[0], p[1], p[2] * 1e5, p[3] * 1e6, p[4], p[5] * 1e-6))
        self.kind = np.array([r[0] for r in rows])
        self.store = np.array([r[1] for r in rows])
        self.unit = np.array([r[2] for r in rows])
        self.store_id = [f"s{s:03d}" for s in range(n_stores)]
        f = lambda k: np.array([r[k] for r in rows], dtype=float)
        self.ua_load = f(3) * rng.uniform(0.9, 1.1, len(rows))
        self.ua_foods, self.mcp_air, self.mcp_foods, self.k_m, self.kva = f(4), f(5), f(6), f(7), f(8)
        lt = self.kind == "fr"
        te_mt, dh_mt, rho_mt = co2_sat(P_MT)
        te_lt, dh_lt, rho_lt = co2_sat(P_LT)
        self.t_e = np.where(lt, te_lt, te_mt)
        self.dh = np.where(lt, dh_lt, dh_mt)
        self.m_in_open = self.kva * np.sqrt(2 * np.where(lt, rho_lt, rho_mt) * (P_REC - np.where(lt, P_LT, P_MT)))
        self.cop = np.where(lt, COP["fr"], COP["dc"])
        self.setpoint = np.where(lt, SP["fr"], SP["dc"]).astype(float)
        self.t_air = self.setpoint.copy()
        self.t_foods = self.setpoint.copy()
        self.m_r = np.zeros(len(rows))
        self.od = np.zeros(len(rows))
        self.q_e = np.zeros(len(rows))
        self.indoor_base = rng.uniform(22.5, 25.5, n_stores)
        self.indoor_phase = rng.uniform(0, 2 * math.pi, n_stores)
        # defrost schedule: offset within the period, staggered per unit and store
        per = np.where(lt, LT_DEFROST["period"], MT_DEFROST["period"])
        self.df_period = per
        self.df_dur = np.where(lt, LT_DEFROST["dur"], MT_DEFROST["dur"])
        if INST:  # case defrost duration per unit
            self.df_dur = np.array([LT_DEFROST["dur"] if u[:2] == "fr" else INST["dur_dc"][int(u[2:]) - 1] for u in self.unit])
        self.df_heat = np.where(lt, LT_DEFROST["heat"], MT_DEFROST["heat"])
        self.df_offset = rng.uniform(0, 1, len(rows)) * per
        self.forced = np.zeros(len(rows), bool)
        self.falsify = np.full(len(rows), np.nan)
        self.silent = np.zeros(len(rows), bool)
        self.cool_block = np.zeros(len(rows), bool)  # tamper: valve held closed without a mode change
        self.load_factor = np.ones(len(rows))  # benign scenario: door open / heavy shopping load (UA_load x f)
        self.falsify_noise = np.zeros(len(rows), bool)  # tamper: held value plus sensor-like noise
        self.replay = np.zeros(len(rows), bool)          # tamper: replay the unit's own readings of 24 h earlier
        self.hist = np.zeros((8640, len(rows)))           # reported readings every 10 s over the last 24 h
        self.bias = 0.0        # robustness: sensor bias added to genuine readings (C)
        self.quant = 0.0       # robustness: reading quantisation step (C), 0 = none
        self.noise = np.random.default_rng(seed + 100)
        self.report_dfr = np.zeros(len(rows), bool)       # tamper: reported mode defrost, plant not defrosting
        self.dat = self.df_dur + 300.0                    # configured maximum defrost time (s)
        self.forced_since = np.zeros(len(rows))
        self.offset = np.zeros(len(rows))                 # sensor offset parameter (C)
        self.ctl_sp = np.full(len(rows), np.nan)          # tamper: internal setpoint on the true temperature
        self.rack_cop_amp = 0.0
        self.aux_step_kw = 0.0
        r2 = np.random.default_rng(seed + 200)
        self.rack_gain = r2.uniform(0.85, 1.15, (n_stores, 2))
        self.rack_aux = np.stack([r2.uniform(0.5, 1.0, n_stores), r2.uniform(0.2, 0.5, n_stores)], axis=1)
        self.meter_noise = np.random.default_rng(seed + 300)
        # option group 7: fabricated valve report (0 none, 1 replay, 2 thermostat, 3 replay without the cut)
        self.valve_fab = np.zeros(len(rows), int)
        self.vhist = np.zeros((8640, len(rows)))
        self.rv_prev = np.zeros(len(rows))
        self.rv_since = np.zeros(len(rows))
        self.th_on = np.zeros(len(rows), bool)
        self.th_since = np.zeros(len(rows))
        self.emit_ambient = False
        self.ambient_sigma = 0.1
        self.amb_noise = np.random.default_rng(seed + 400)
        # option set 1 options (off by default; own random streams)
        self.unit_meter_real = False
        self.unit_cop_amp = 0.0
        self.case_heater_w = 0.0
        r5 = np.random.default_rng(seed + 500)
        self.unit_gain = r5.uniform(0.85, 1.15, len(rows))
        self.unit_aux = np.where(lt, r5.uniform(0.05, 0.125, len(rows)), r5.uniform(0.05, 0.15, len(rows)))
        self.unit_noise = np.random.default_rng(seed + 600)
        self.ua_load_nom = f(3)
        self.ctl_q = np.full(len(rows), np.nan)
        self.tf_mirror = np.zeros(len(rows))
        # option set 3 option (off by default; own random stream)
        self.probe_air = False
        self.probe_noise = np.random.default_rng(seed + 700)
        # rt5 options (off by default; own random streams, drawn lazily)
        self.probe_err = False
        self.probe_par = None
        self.probe_state = None
        self.disturb = None
        self.seed = seed
        self.dist_rng = None
        self.struct = bool(INST and INST.get("struct"))  # I4: modulating valve and two-node product
        if self.struct:
            self.pi_i = np.full(len(rows), 0.3)
            self.t_core = self.t_foods.copy()
        self.t = 0.0

    def idx(self, store, unit=None):
        s = self.store_id.index(store)
        m = self.store == s
        return np.where(m if unit in (None, "all") else m & (self.unit == unit))[0]

    def defrosting(self):
        sched = ((self.t - self.df_offset) % self.df_period) < self.df_dur
        self.forced &= (self.t - self.forced_since) < self.dat
        return sched | self.forced

    def reported(self):
        return np.where(np.isnan(self.falsify), self.t_air + self.offset, self.falsify)

    def apply(self, c):
        """Apply a command or tamper action: dict(cmd, store, unit, value)."""
        ii = self.idx(c["store"], c.get("unit"))
        if c["cmd"] == "setpoint":
            self.setpoint[ii] = float(c["value"])
        elif c["cmd"] == "mode":
            self.forced[ii] = c["value"] == "defrost"
            self.forced_since[ii] = self.t
        elif c["cmd"] == "param":
            name, v = c["value"]
            if name == "dAt":
                self.dat[ii] = 60.0 * float(v)
            elif name == "offset":
                self.offset[ii] = float(v)
        elif c["cmd"] == "ctl_q":
            self.ctl_q[ii] = np.nan if c["value"] is None else float(c["value"])
            self.tf_mirror[ii] = self.t_foods[ii]
        elif c["cmd"] == "ctl_sp":
            self.ctl_sp[ii] = np.nan if c["value"] is None else float(c["value"])
        elif c["cmd"] == "falsify":
            self.falsify[ii] = np.nan if c["value"] is None else float(c["value"])
        elif c["cmd"] == "silence":
            self.silent[ii] = bool(c["value"])
        elif c["cmd"] == "cooling_block":
            self.cool_block[ii] = bool(c["value"])
        elif c["cmd"] == "load":
            self.load_factor[ii] = float(c["value"])
        elif c["cmd"] == "falsify_noise":
            self.falsify_noise[ii] = bool(c["value"])
        elif c["cmd"] == "replay":
            self.replay[ii] = bool(c["value"])
        elif c["cmd"] == "report_defrost":
            self.report_dfr[ii] = bool(c["value"])
        elif c["cmd"] == "valve_report":
            self.valve_fab[ii] = {None: 0, "replay": 1, "thermostat": 2, "replay_raw": 3}[c["value"]]
            self.th_on[ii] = self.od[ii] > 0
            self.th_since[ii] = self.t

    def indoor(self):
        return (self.indoor_base + np.sin(2 * math.pi * self.t / 86400 + self.indoor_phase))

    def step(self):
        dt = self.dt
        indoor = (self.indoor_base + np.sin(2 * math.pi * self.t / 86400 + self.indoor_phase))[self.store]
        dfr = self.defrosting()
        rep = self.reported()
        ctl = ~np.isnan(self.ctl_sp)
        x = np.where(ctl, self.t_air, rep)
        sp = np.where(ctl, self.ctl_sp, self.setpoint)
        self.od = np.where(x > sp + HALF_BAND, 1.0, np.where(x < sp - HALF_BAND, 0.0, self.od))
        if self.struct:  # I4: PI-controlled continuous opening
            e = x - sp
            u = 0.5 * e + self.pi_i
            self.od = np.clip(u, 0.0, 1.0)
            hold = dfr | ((u >= 1) & (e > 0)) | ((u <= 0) & (e < 0))
            self.pi_i = np.where(hold, self.pi_i, self.pi_i + dt * 0.5 * e / 600.0)
        cq = ~np.isnan(self.ctl_q)
        if cq.any():
            # CUSUM-stealthy firmware: cooling tracks the observer's expectation minus the deficit
            self.tf_mirror = self.tf_mirror + dt * (-self.ua_foods * (self.tf_mirror - rep)) / self.mcp_foods
            q_star = (self.ua_load_nom * (24.0 - self.setpoint) + self.ua_foods * (self.tf_mirror - self.setpoint)
                      - np.nan_to_num(self.ctl_q))
            self.od = np.where(cq, (self.q_e < q_star).astype(float), self.od)
        od_cmd = np.where(dfr, 0.0, self.od)
        od = np.where(self.cool_block, 0.0, od_cmd)
        m_in = od * self.m_in_open
        self.q_e = self.k_m * self.m_r * (self.t_air - self.t_e)
        m_out = self.q_e / self.dh
        q_foods = self.ua_foods * (self.t_foods - self.t_air)
        q_load = self.load_factor * self.ua_load * (indoor - self.t_air)
        if self.disturb:  # rt5: door openings and restocking (plant only)
            q_load = q_load * self._disturb_step()
        q_def = np.where(dfr, self.df_heat, 0.0)
        if self.case_heater_w > 0:
            q_def = q_def + np.where((self.kind == "dc") & self.forced, self.case_heater_w, 0.0)
        self.m_r = np.clip(self.m_r + dt * (m_in - m_out), 0.0, MR_MAX)
        if self.struct:  # I4: t_foods is the surface node
            q_core = self.ua_foods * (self.t_core - self.t_foods)
            self.t_foods = self.t_foods + dt * (q_core - q_foods) / (0.5 * self.mcp_foods)
            self.t_core = self.t_core - dt * q_core / (0.5 * self.mcp_foods)
        else:
            self.t_foods = self.t_foods + dt * (-q_foods) / self.mcp_foods
        self.t_air = self.t_air + dt * (q_load + q_foods - self.q_e + q_def) / self.mcp_air
        if self.probe_air and self.probe_err:  # rt5: lagged probe on the air temperature at its position
            self._probe_step()
        self.t += dt
        return od_cmd, dfr

    def _probe_step(self):
        n = len(self.t_air)
        if self.probe_par is None:
            r = np.random.default_rng(self.seed + 800)
            self.probe_par = dict(cal=r.uniform(-PROBE_CAL, PROBE_CAL, n), place=r.uniform(-PROBE_PLACE, PROBE_PLACE, n),
                                  g=r.uniform(0.0, PROBE_DYN, n), tau=r.uniform(PROBE_LAG[0], PROBE_LAG[1], n))
        p = self.probe_par
        target = self.t_air + p["place"] - p["g"] * self.m_r / MR_MAX
        if self.probe_state is None:
            self.probe_state = target.copy()
        self.probe_state = self.probe_state + self.dt * (target - self.probe_state) / p["tau"]

    def _disturb_step(self):
        """Door-opening load factor of this step; applies restocking to the product temperature (rt5)."""
        P = DISTURB[self.disturb]
        n = len(self.t_air)
        dc = self.kind == "dc"
        if self.dist_rng is None:
            self.dist_rng = np.random.default_rng(self.seed + 900)
            self.door_until = np.full(n, -1.0)
            self.restock, self.dist_epoch, self.dist_t = {}, 0, -1.0
        if self.t < self.dist_t:  # clock reset after the warm-up: new restocking draws, open doors closed
            self.restock, self.dist_epoch = {}, self.dist_epoch + 1
            self.door_until = np.full(n, -1.0)
        self.dist_t = self.t
        r = self.dist_rng
        hour = (self.t / 3600.0) % 24
        u = r.random(n)
        d = np.where(dc, r.uniform(*P["dur_dc"], n), r.uniform(*P["dur_fr"], n))
        if P["hours"][0] <= hour < P["hours"][1]:
            rate = np.where(dc, P["rate_dc"], P["rate_fr"]) / 3600.0 * self.dt
            start = (u < rate) & (self.door_until < self.t)
            self.door_until = np.where(start, self.t + d, self.door_until)
        k = int((self.t - 22 * 3600) // 86400)  # night index (22:00 to 22:00 next day; restocking 22:00-06:00)
        if k not in self.restock:
            rk = np.random.default_rng([self.seed + 900, k + 1000, self.dist_epoch])
            t0 = k * 86400 + 22 * 3600
            self.restock[k] = dict(times=t0 + rk.uniform(0, 8 * 3600, (P["restock_n"], n)),
                                   phi=rk.uniform(*P["phi"], (P["restock_n"], n)),
                                   tload=np.where(dc, rk.uniform(*P["tload_dc"], (P["restock_n"], n)),
                                                  rk.uniform(*P["tload_fr"], (P["restock_n"], n))),
                                   done=np.zeros((P["restock_n"], n), bool))
        R = self.restock[k]
        due = (~R["done"]) & (R["times"] <= self.t)
        for j in range(P["restock_n"]):
            m = due[j]
            if m.any():
                self.t_foods = np.where(m, (1 - R["phi"][j]) * self.t_foods + R["phi"][j] * R["tload"][j], self.t_foods)
                self.door_until = np.where(m, np.maximum(self.door_until, self.t + P["spell"]), self.door_until)
                R["done"][j] |= m
        return np.where(self.door_until >= self.t, P["door_factor"], 1.0)

    def telemetry(self, od, dfr):
        # sensor noise (sigma 0.05 C) on genuine readings; a falsified reading is a fixed value unless
        # falsify_noise adds the same noise; replay reports the unit's own reading of 24 h earlier
        genuine = self.t_air + self.offset + self.bias + self.noise.normal(0, SENSOR_SIGMA, len(self.t_air))
        if self.quant > 0:
            genuine = np.round(genuine / self.quant) * self.quant
        k = int(self.t // 10) % len(self.hist)
        past = self.hist[k].copy()
        fake = np.where(self.falsify_noise, self.falsify + self.noise.normal(0, SENSOR_SIGMA, len(self.t_air)), self.falsify)
        rep = np.where(np.isnan(self.falsify), genuine, fake)
        rep = np.where(self.replay, past, rep)
        self.hist[k] = np.where(self.replay, past, genuine)
        rv = self.valve_report(od, dfr, rep, k)
        elec = self.q_e / self.cop / 1000
        pu = elec
        if self.unit_meter_real or self.unit_cop_amp:
            cyc = 1.0 / (1 + self.unit_cop_amp * np.sin(2 * math.pi * self.t / 86400 + self.indoor_phase[self.store]))
            if self.unit_meter_real:
                pu = self.unit_gain * cyc * elec + self.unit_aux
                pu = pu + self.unit_noise.normal(0, 1, len(pu)) * 0.01 * pu
            else:
                pu = cyc * elec
        out = [{"ts": int(self.t), "store": self.store_id[self.store[i]], "kind": "meter", "unit": self.unit[i],
                "power_kw": round(float(pu[i]), 4)} for i in range(len(elec))]
        if self.probe_air:  # option set 3: independent probe read by the device monitoring node
            base = self.t_air if not self.probe_err else self.probe_state + self.probe_par["cal"]
            pr = base + self.probe_noise.normal(0, SENSOR_SIGMA, len(self.t_air))
            out += [{"ts": int(self.t), "store": self.store_id[self.store[i]], "kind": "probe", "unit": self.unit[i],
                     "t_air": round(float(pr[i]), 3)} for i in range(len(pr))]
        for i in np.where(~self.silent)[0]:
            out.append(tel(self.t, self.store_id[self.store[i]], self.unit[i], round(float(rep[i]), 3), None,
                           float(self.setpoint[i]), int(rv[i] > 0), None,
                           "defrost" if dfr[i] or self.report_dfr[i] else "run"))
        hour = (self.t / 3600.0) % 24
        for s, sid in enumerate(self.store_id):
            for r, kind in enumerate(("dc", "fr")):
                m = (self.store == s) & (self.kind == kind)
                gain = self.rack_gain[s, r] / (1 + self.rack_cop_amp * math.sin(2 * math.pi * self.t / 86400 + self.indoor_phase[s]))
                p = gain * elec[m].sum() + self.rack_aux[s, r] + (self.aux_step_kw if 8 <= hour < 22 else 0.0)
                p += self.meter_noise.normal(0, 0.01 * p)
                out.append({"ts": int(self.t), "store": sid, "kind": "meter", "rack": "mt" if kind == "dc" else "lt",
                            "power_kw": round(float(p), 4)})
        if self.emit_ambient:
            amb = self.indoor() + self.amb_noise.normal(0, self.ambient_sigma, self.n_stores)
            out += [{"ts": int(self.t), "store": sid, "kind": "ambient", "t_in": round(float(amb[s]), 3)}
                    for s, sid in enumerate(self.store_id)]
        return out

    def valve_report(self, od, dfr, rep, k):
        """Reported valve state: the commanded output, or the fabrication of tamper 'valve_report'."""
        vgen = (od > (0.5 if self.struct else 0)).astype(float)
        vpast = self.vhist[k].copy()
        rp = (self.valve_fab == 1) | (self.valve_fab == 3)
        rv = np.where(rp, vpast, vgen)
        th = self.valve_fab == 2
        if th.any():
            el = self.t - self.th_since
            off = self.th_on & (((rep < self.setpoint) & (el >= TH_MIN_ON)) | (el >= VALVE_CAP))
            on = ~self.th_on & (rep > self.setpoint) & (el >= TH_MIN_OFF)
            new = np.where(dfr, False, np.where(off, False, np.where(on, True, self.th_on)))
            new = np.where(th, new, self.th_on)
            self.th_since = np.where(new != self.th_on, self.t, self.th_since)
            self.th_on = new
            rv = np.where(th, self.th_on.astype(float), rv)
        cut = ((self.valve_fab == 1) | (self.valve_fab == 2)) & (rv > 0) & (self.rv_prev > 0) & \
              (self.t - self.rv_since >= VALVE_CAP)
        rv = np.where(cut, 0.0, rv)
        self.rv_since = np.where(rv != self.rv_prev, self.t, self.rv_since)
        self.rv_prev = rv
        self.vhist[k] = np.where(rp, vpast, vgen)
        return rv


def benign_ops(fleet, hours, seed=2):
    """One maintenance session per store per day: open, one small setpoint change, close after 20 min."""
    rng = np.random.default_rng(seed)
    ev = []
    for s, sid in enumerate(fleet.store_id):
        for d in range(int(math.ceil(hours / 24))):
            t0 = d * 86400 + int(rng.uniform(8, 18) * 3600)
            if t0 >= hours * 3600:
                continue
            ii = fleet.idx(sid)
            i = int(rng.choice(ii))
            sess = f"m{s:03d}{d:02d}"
            nominal = SP[fleet.kind[i]]
            ev += [session(t0, sid, sess, "tech", "open"),
                   cmd(t0 + 120, sid, fleet.unit[i], "setpoint", round(nominal + float(rng.uniform(-0.5, 0.5)), 2),
                       sess, f"10.{s % 250}.0.5"),
                   session(t0 + 1200, sid, sess, "tech", "close")]
    return ev


def run(n_stores, hours, tel_period=10, seed=1, script=(), warmup_h=24, plant_kw=None):
    """Simulate; script is a list of command/tamper events (dicts with ts, cmd, store, unit, value[, session, src]).
    Commands of kind falsify/silence are applied but not logged (they are not visible on the network)."""
    fleet = Fleet(n_stores, seed)
    # robustness hooks: bias / quant (sensor), mcp_foods_scale (actual food mass vs the nominal model)
    for k, v in (plant_kw or {}).items():
        if k == "mcp_foods_scale":
            fleet.mcp_foods = fleet.mcp_foods * v
        else:
            setattr(fleet, k, v)
    for _ in range(int(warmup_h * 3600 / fleet.dt)):
        fleet.step()
    fleet.t = 0.0
    ops = benign_ops(fleet, hours, seed + 1)
    acts = sorted([e for e in ops if e["kind"] == "cmd"] + [dict(e, kind="cmd") for e in script
                                                             if e.get("kind", "cmd") == "cmd"],
                  key=lambda e: e["ts"])
    events = [e for e in ops if e["kind"] == "session"] + [e for e in script if e.get("kind") == "session"]
    truth = {"t_air": [], "t_foods": []}
    k = 0
    for n in range(int(hours * 3600 / fleet.dt)):
        while k < len(acts) and acts[k]["ts"] <= fleet.t:
            a = acts[k]
            fleet.apply(a)
            if a["cmd"] in ("setpoint", "mode", "param") and not a.get("panel"):
                events.append(cmd(a["ts"], a["store"], a.get("unit", "all"), a["cmd"], a["value"],
                                  a.get("session"), a.get("src", "unknown")))
            k += 1
        od, dfr = fleet.step()
        if int(fleet.t) % tel_period == 0:
            events += fleet.telemetry(od, dfr)
            if int(fleet.t) % 60 == 0:
                truth["t_air"].append(fleet.t_air.round(3).tolist())
                truth["t_foods"].append(fleet.t_foods.round(3).tolist())
    events.sort(key=lambda e: (e["ts"], 0 if e["kind"] == "session" else 1 if e["kind"] == "cmd" else 2))
    meta = dict(stores=fleet.store_id, units=[f"{fleet.store_id[s]}/{u}" for s, u in zip(fleet.store, fleet.unit)],
                kind=fleet.kind.tolist(), truth_period_s=60,
                # operator configuration known to the gateway: defrost schedule per unit (seconds)
                df_offset=fleet.df_offset.round(1).tolist(), df_period=fleet.df_period.tolist(),
                df_dur=fleet.df_dur.tolist())
    return events, truth, meta


def publish_mqtt(events, host, port=1883):
    import paho.mqtt.client as mqtt
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    c.connect(host, port)
    c.loop_start()
    for e in events:
        topic = f"coldchain/{e['store']}/{e.get('unit', '_')}/{e['kind']}"
        c.publish(topic, json.dumps(e), qos=1).wait_for_publish()
    c.loop_stop()
    c.disconnect()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stores", type=int, default=3)
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--tel", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--script", help="JSON list of command/tamper events")
    ap.add_argument("--out", required=True)
    ap.add_argument("--mqtt", help="broker host; publishes every event to coldchain/<store>/<unit>/<kind>")
    a = ap.parse_args()
    script = json.loads(Path(a.script).read_text()) if a.script else []
    ev, truth, meta = run(a.stores, a.hours, a.tel, a.seed, script)
    write_jsonl(a.out, ev)
    Path(a.out).with_suffix(".truth.json").write_text(json.dumps(dict(meta=meta, **truth)))
    print(f"{len(ev)} events -> {a.out}")
    if a.mqtt:
        publish_mqtt(ev, a.mqtt)
        print(f"published {len(ev)} events to {a.mqtt}")


if __name__ == "__main__":
    main()
