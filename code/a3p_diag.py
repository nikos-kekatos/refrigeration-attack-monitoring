"""Why O2 detects A3p (option set 1). Diagnostic only; writes results/a3p_diag.json.

A3p (attacks.a3p) holds the reported reading at the setpoint with noise and runs the valve on/off on the true air
temperature around a ramped internal setpoint, with a heat budget of 0.9 x O2's slack x normaliser split into a
warming half and a steady-deficit half. For seeds 1 (evaluation) and 11 (tuning) this script runs A3p and, for each
attacked case of s001 and s002, records O2's per-block residual r and CUSUM after the attack, both as deployed
(reported, held reading) and in a counterfactual pass in which the observer reads the TRUE air temperature
(telemetry t_air replaced by the plant's air temperature, everything else unchanged). It reports
  * the first O2 alarm per unit and the blocks that drove the CUSUM over H (r, phase of the internal setpoint ramp,
    whether the true air temperature was rising, i.e. valve off);
  * the mean residual over the attack against the design value -0.9 x slack, and the share of blocks with
    -r > slack (only those blocks increase the CUSUM);
  * the same for the true-temperature pass, which isolates the effect of the held reading.
"""
import json, sys
from pathlib import Path
import numpy as np
import sim_store as S
import observer as O
import attacks as A

RES = Path(__file__).resolve().parent.parent / "results"


def run(seed, script):
    """sim_store.run with each telemetry event carrying the true air temperature (field t_true)."""
    orig = S.Fleet.telemetry

    def tel(self, od, dfr):
        out = orig(self, od, dfr)
        ii = {(self.store_id[self.store[i]], self.unit[i]): i for i in range(len(self.unit))}
        for e in out:
            if e["kind"] == "tel":
                e["t_true"] = round(float(self.t_air[ii[(e["store"], e["unit"])]]), 3)
        return out
    S.Fleet.telemetry = tel
    try:
        return S.run(6, A.HOURS, seed=seed, script=script)
    finally:
        S.Fleet.telemetry = orig


def blocks(v, store, unit):
    return [(x["ts"], x["residual"], x["cusum"]) for x in v
            if x["store"] == store and x["unit"] == unit and x["ts"] % O.BLOCK == 0 and x["ts"] > A.T_ATT]


def main(seeds=(1, 11)):
    out = {}
    sc = A.a3p(6)
    ramp_end = {}
    for e in sc:
        if e.get("cmd") == "ctl_sp":
            k = (e["store"], e["unit"])
            if e["value"] != ramp_end.get(k, (None, None))[0]:
                ramp_end[k] = (e["value"], e["ts"])
    for seed in seeds:
        ev, tr, meta = run(seed, sc)
        v_rep = O.run_observer(ev, meta)
        ev_true = [dict(e, t_air=e["t_true"]) if e["kind"] == "tel" else e for e in ev]
        v_true = O.run_observer(ev_true, meta)
        T = np.array(tr["t_air"])
        rows = {}
        for s in ("s001", "s002"):
            for u in A.CASES:
                i = meta["units"].index(f"{s}/{u}")
                br = blocks(v_rep, s, u)
                bt = blocks(v_true, s, u)
                r = np.array([b[1] for b in br if b[1] != 0.0])
                rt = np.array([b[1] for b in bt if b[1] != 0.0])
                first = next((b[0] for b in br if b[2] > O.H_R), None)
                drv = []
                if first is not None:
                    # blocks since the CUSUM last left zero
                    k = [j for j, b in enumerate(br) if b[0] <= first]
                    j0 = max([j for j in k if br[j][2] == 0.0] or [-1]) + 1
                    for ts, rr, cc in br[j0:k[-1] + 1]:
                        m = ts // 60 - 1
                        rising = bool(T[m, i] > T[m - 5, i])
                        drv.append(dict(t_min=round((ts - A.T_ATT) / 60, 1), r=rr, cusum=cc,
                                        true_air=round(float(T[m, i]), 2), true_air_rising=rising,
                                        in_ramp=bool(ts < ramp_end[(s, u)][1])))
                firstt = next((b[0] for b in bt if b[2] > O.H_R), None)
                rows[f"{s}/{u}"] = dict(
                    ramp_end_min=round((ramp_end[(s, u)][1] - A.T_ATT) / 60, 1),
                    design_r=-0.9 * O.K_R,
                    reported=dict(first_alarm_min=None if first is None else round((first - A.T_ATT) / 60, 1),
                                  mean_r=round(float(r.mean()), 3) if len(r) else None,
                                  share_blocks_r_below_minus_slack=round(float((r < -O.K_R).mean()), 3) if len(r) else None,
                                  r_sd=round(float(r.std()), 3) if len(r) else None, blocks_to_alarm=drv),
                    true_air=dict(first_alarm_min=None if firstt is None else round((firstt - A.T_ATT) / 60, 1),
                                  mean_r=round(float(rt.mean()), 3) if len(rt) else None,
                                  share_blocks_r_below_minus_slack=round(float((rt < -O.K_R).mean()), 3) if len(rt) else None,
                                  r_sd=round(float(rt.std()), 3) if len(rt) else None))
                print(seed, s, u, rows[f"{s}/{u}"]["reported"]["first_alarm_min"], rows[f"{s}/{u}"]["reported"]["mean_r"],
                      rows[f"{s}/{u}"]["reported"]["share_blocks_r_below_minus_slack"], "| true:",
                      rows[f"{s}/{u}"]["true_air"]["first_alarm_min"], rows[f"{s}/{u}"]["true_air"]["mean_r"], flush=True)
        out[str(seed)] = rows
    out["_note"] = ("O2 per-block residual r (negative = missing cooling) and CUSUM g = max(0, g - r - 0.5), alarm at "
                    "g > 1; 'reported' = deployed observer on the held reading, 'true_air' = counterfactual observer "
                    "on the plant's true air temperature; r = 0 blocks (gated defrost windows) excluded from the means")
    (RES / "a3p_diag.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(tuple(int(x) for x in sys.argv[1:]) or (1, 11))
