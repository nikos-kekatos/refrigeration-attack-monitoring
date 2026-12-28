"""Supermarket refrigeration plant for the cold-chain case study (work package 1).

Model: Shafiei, Rasmussen, Stoustrup, "Modeling Supermarket Refrigeration Systems for Demand-Side
Management", Energies 6(2):900-920, 2013, DOI 10.3390/en6020900 (lit/shafiei2013_energies_srs_model.pdf).
  Eq. (1) MCp_foods dT_foods/dt = -Q_foods
  Eq. (2) MCp_dc    dT_dc/dt    = Q_load + Q_foods - Q_e
  Eq. (3)-(5) Q_foods = UA_foods (T_foods - T_dc), Q_load = UA_load (T_indoor - T_dc), Q_e = UA_e (T_dc - T_e)
  Eq. (6) UA_e = k_m M_r;  Eq. (7) dM_r/dt = m_in - m_out, 0 <= M_r <= M_r,max
  Eq. (8) m_in = OD KvA sqrt(2 rho_suc (P_rec - P_suc));  Eq. (9) m_out = Q_e / dh_lg
Parameters: Table 1 (7 display cases) and Table 3 (4 freezing rooms); P_rec = 38e5 Pa, P_suc = 26e5 Pa
(MT) and 14e5 Pa (LT), T_indoor = 26 C (text and Fig. 12 of Shafiei et al.).

Not given by Shafiei et al., so set here (ASSUMPTIONS, stated in the case-study plan):
  * T_e, dh_lg, rho_suc: CO2 saturation properties at P_suc (CoolProp); rho_suc = saturated vapour density.
  * M_r,max = 1 kg (calibrated so that the total display-case mass flow and the temperature cycling match
    Figs. 4-5 of Shafiei et al.; see validate_plant.py).
  * Hysteresis bands: display cases cut-in 5 C / cut-out 2 C; freezing rooms cut-in -18 C / cut-out -21 C
    (inside the ranges plotted in Figs. 4 and 10).
  * Defrost heater power Q_def (W) is an attack/scenario parameter; 0 means cooling is only switched off.
"""
from dataclasses import dataclass, field
import math
import installations

try:
    from CoolProp.CoolProp import PropsSI
except ImportError:  # values printed by CoolProp 7 for CO2, kept for environments without it
    PropsSI = None

_SAT = {26e5: (-10.65, 260.3e3, 69.7), 14e5: (-30.58, 304.6e3, 36.4)}


def co2_sat(p):
    """(T_e [C], dh_lg [J/kg], rho_vapour [kg/m3]) of CO2 at pressure p [Pa]."""
    if PropsSI is None:
        return _SAT[p]
    t = PropsSI("T", "P", p, "Q", 1, "CO2") - 273.15
    dh = PropsSI("H", "P", p, "Q", 1, "CO2") - PropsSI("H", "P", p, "Q", 0, "CO2")
    return t, dh, PropsSI("D", "P", p, "Q", 1, "CO2")


P_REC = 38e5
P_MT, P_LT = 26e5, 14e5
T_INDOOR = 26.0
MR_MAX = 1.0

# Table 1: UA_load, UA_foods, MCp_dc (x1e5), MCp_foods (x1e5), k_m, KvA (x1e-6)
DISPLAY_CASES = [
    (41.9, 72.9, 1.9, 4.6, 141.7, 2.33),
    (56.3, 82.6, 4.8, 88.6, 250.9, 2.27),
    (57.5, 118.5, 2.7, 2.8, 175.3, 2.71),
    (32.2, 230.5, 4.1, 2.7, 182.9, 0.86),
    (36.1, 158.9, 6.3, 1.5, 810.6, 2.38),
    (58.2, 75.3, 1.7, 6.5, 196.8, 2.33),
    (24.1, 150.2, 4.6, 60.0, 800.0, 0.70),
]
# Table 3: UA_load, UA_foods, MCp_fr (x1e5), MCp_foods (x1e6), k_m, KvA (x1e-6)
FREEZING_ROOMS = [
    (23, 185, 1.7, 84.5, 184.4, 2.97),
    (28, 250, 1.9, 38.0, 218.9, 1.28),
    (4, 83, 0.7, 52.0, 395.9, 0.54),
    (17, 250, 7.7, 20.8, 237.2, 2.47),
]
REF_CASES, REF_ROOMS = DISPLAY_CASES, FREEZING_ROOMS  # reference installation I1
INST = installations.load()  # None unless COLDCHAIN_INSTALL names another installation (installations.py)
if INST:
    DISPLAY_CASES, FREEZING_ROOMS = [tuple(p) for p in INST["dc"]], [tuple(p) for p in INST["fr"]]


@dataclass
class Unit:
    """One display case (MT) or freezing room (LT) with its expansion-valve hysteresis controller."""
    name: str
    ua_load: float
    ua_foods: float
    mcp_air: float
    mcp_foods: float
    k_m: float
    kva: float
    p_suc: float
    cut_in: float      # valve opens when T_air rises above cut_in
    cut_out: float     # valve closes when T_air falls below cut_out
    t_air: float = field(default=None)
    t_foods: float = field(default=None)
    m_r: float = 0.0
    od: int = 0

    def __post_init__(self):
        self.t_e, self.dh_lg, self.rho = co2_sat(self.p_suc)
        mid = 0.5 * (self.cut_in + self.cut_out)
        self.t_air = mid if self.t_air is None else self.t_air
        self.t_foods = mid if self.t_foods is None else self.t_foods

    def step(self, dt, t_indoor=T_INDOOR, od_force=None, q_def=0.0):
        """Advance dt seconds (explicit Euler). od_force overrides the controller (attack input).
        Returns the instantaneous valve mass flow m_in [kg/s]."""
        if od_force is None:
            if self.t_air > self.cut_in:
                self.od = 1
            elif self.t_air < self.cut_out:
                self.od = 0
        else:
            self.od = od_force
        m_in = self.od * self.kva * math.sqrt(2 * self.rho * (P_REC - self.p_suc))
        q_e = self.k_m * self.m_r * (self.t_air - self.t_e)
        m_out = q_e / self.dh_lg
        q_foods = self.ua_foods * (self.t_foods - self.t_air)
        q_load = self.ua_load * (t_indoor - self.t_air)
        dm = m_in - m_out
        self.m_r = min(MR_MAX, max(0.0, self.m_r + dt * dm))
        self.t_foods += dt * (-q_foods) / self.mcp_foods
        self.t_air += dt * (q_load + q_foods - q_e + q_def) / self.mcp_air
        return m_in

    def set_band(self, cut_in, cut_out):
        self.cut_in, self.cut_out = cut_in, cut_out


def make_store(mt_band=(5.0, 2.0), lt_band=(-18.0, -21.0)):
    units = []
    for i, (ul, uf, ma, mf, km, kv) in enumerate(DISPLAY_CASES, 1):
        units.append(Unit(f"dc{i}", ul, uf, ma * 1e5, mf * 1e5, km, kv * 1e-6, P_MT, *mt_band))
    for i, (ul, uf, ma, mf, km, kv) in enumerate(FREEZING_ROOMS, 1):
        units.append(Unit(f"fr{i}", ul, uf, ma * 1e5, mf * 1e6, km, kv * 1e-6, P_LT, *lt_band))
    return units
