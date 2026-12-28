"""Impact under stealth (after Urbina et al. 2016). option set 2: formula and assumptions
written into the output, the calibrated per-unit residual added, and times that round to 0.0 h marked "<0.05".

Hidden-heat budget B of a residual (attacks.residual_budgets): the largest constant cooling deficit d (W) that keeps
the residual's expected normalised block value -d / N above minus its slack K, so that its one-sided CUSUM has no
drift:
  O2     deployed per-unit residual, idealised dedicated meter:  B = K_R  N_i = 0.5  N_i,
  O2cal  calibrated per-unit residual, realistic dedicated meter: B = K_U  N_i = 0.7  N_i,
  O2R    rack residual, rack meter:                               B = K_RR sum_rack N_j = 0.15 sum_rack N_j
         (all of it spendable on one unit of the rack),
with N_i = max(U_l,i (T_in - sp_i), 1,000 W) the unit's normaliser at the nominal indoor temperature T_in = 24 C and
the setpoint (the reading the firmware reports).
Time to violation under stealth (an energy estimate, not a bound proved for the CUSUM):
  t_stealth = C_f (T_lim - T_f^+) / B,
with C_f the product heat capacity of the nominal model, T_lim the limit (7 C cases, -15 C rooms) and T_f^+ the
initial product bound x0_upper.food of results/reach_tth.json (the warmest product temperature over normal operation
on the tuning seeds plus the leave-one-seed-out margin). It is the time the withheld heat B needs to raise the
product alone from T_f^+ to the limit. Assumptions: the full deficit warms the product (the air and the envelope
absorb nothing, which would lengthen the time), the deficit is constant at B, and the noise margin the attacker may
also exploit is ignored (which would shorten it). It is not a lower bound in the sense of the TTV bound: the true
trajectory starts below T_f^+ on most days, but the air heat capacity and the envelope are left out. Values that
round to 0.0 h are reported as "<0.05" (the margin T_lim - T_f^+ is then under a few tenths of a degree, so the
estimate gives no positive time).
Writes results/stealth_impact.json.
"""
import json
from pathlib import Path
import attacks as A
import observer as O

RES = Path(__file__).resolve().parent.parent / "results"
LIM = {"dc": 7.0, "fr": -15.0}
FORMULA = "t_stealth = C_f (T_lim - T_f^+) / B"


def hours(x):
    """Time in h rounded to 0.1 h; values that round to 0.0 are reported as the string '<0.05'."""
    return "<0.05" if round(x, 1) == 0.0 else round(x, 1)


def main():
    reach = json.loads((RES / "reach_tth.json").read_text())
    out = {}
    for u, (kind, ul, uf, ca, cf) in O.NOMINAL.items():
        tf0 = reach[u]["x0_upper"]["food"]
        budgets = A.residual_budgets(u)
        row = dict(kind=kind, C_f_J_per_K=cf, T_lim_C=LIM[kind], T_f_plus_C=tf0,
                   heat_to_limit_kJ=round(cf * (LIM[kind] - tf0) / 1000, 1))
        for name in ("O2", "O2cal", "O2R"):
            b = budgets[name]
            t = cf * (LIM[kind] - tf0) / b / 3600
            row[name] = dict(budget_W=round(b), t_stealth_h=hours(t), t_stealth_min=round(t * 60, 1))
        out[u] = row
        print(u, {k: row[k] for k in ("O2", "O2cal", "O2R")})
    out["_formula"] = FORMULA
    out["_budgets"] = dict(O2="K_R x N_i, K_R = %s" % O.K_R, O2cal="K_U x N_i, K_U = %s" % O.K_U,
                           O2R="K_RR x sum over the rack of N_j, K_RR = %s" % O.K_RR,
                           N_i="max(U_l,i (T_in - sp_i), %s W), T_in = %s C" % (O.LOAD_FLOOR, O.T_IN))
    out["_note"] = ("energy estimate of the time to violation for an attacker who withholds the residual's hidden-heat "
                    "budget B from the cooling: the heat C_f (T_lim - T_f^+) raises the product from its initial bound "
                    "x0_upper.food (reach_tth.json) to the limit; air and envelope absorption ignored (lengthens), noise "
                    "margin ignored (shortens); '<0.05' = rounds to 0.0 h, i.e. no positive time")
    (RES / "stealth_impact.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
