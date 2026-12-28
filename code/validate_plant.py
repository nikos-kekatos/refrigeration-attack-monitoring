"""Check plant.py against Shafiei et al. 2013 (Figs. 4, 5, 10) and compute first time-to-harm figures.

Checks (values of Shafiei et al. read from the figures, so approximate):
  * display-case air temperatures cycle inside the 0-8 C range of Fig. 4;
  * total display-case mass flow (sum of valve flows) lies in the 0.03-0.11 kg/s range of Fig. 5;
  * freezing-room temperatures lie in the -24 to -16 C range of Fig. 10.
Time to harm (attack A1, forced defrost from the steady cycle): first time T_foods exceeds the product
limit, for heater powers Q_def in {0, 500, 1500} W. Limits: 7 C chilled (Reg. 853/2004 meat), and
-15 C frozen (-18 C plus the 3 C tolerance of Dir. 89/108/EEC). Writes results/plant_validation.json and
figures/plant_*.png.
"""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from plant import make_store

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
FIG = HERE.parent / "figures"
RES.mkdir(exist_ok=True)
FIG.mkdir(exist_ok=True)
DT = 1.0
LIMIT = {"dc": 7.0, "fr": -15.0}


def run(units, seconds, attack_at=None, q_def=0.0):
    n = int(seconds / DT)
    T = np.zeros((n, len(units)))
    F = np.zeros((n, len(units)))
    M = np.zeros(n)
    for k in range(n):
        att = attack_at is not None and k * DT >= attack_at
        M[k] = sum(u.step(DT, od_force=0 if att else None, q_def=q_def if att else 0.0) for u in units)
        T[k] = [u.t_air for u in units]
        F[k] = [u.t_foods for u in units]
    return T, F, M


def main():
    out = {}
    # warm-up 24 h so food temperatures reach their cycle, then 5 h like the figures of Shafiei et al.
    units = make_store()
    run(units, 24 * 3600)
    T, F, M = run(units, 5 * 3600)
    names = [u.name for u in units]
    dc = [i for i, nm in enumerate(names) if nm.startswith("dc")]
    fr = [i for i, nm in enumerate(names) if nm.startswith("fr")]
    periods = []
    for i in dc + fr:
        x = T[:, i]
        up = np.where((x[1:] > units[i].cut_in) & (x[:-1] <= units[i].cut_in))[0]
        periods.append(float(np.mean(np.diff(up)) * DT / 60) if len(up) > 2 else None)
    out["check"] = dict(
        dc_air_min=float(T[:, dc].min()), dc_air_max=float(T[:, dc].max()),
        fr_air_min=float(T[:, fr].min()), fr_air_max=float(T[:, fr].max()),
        mdc_mean=float(M.mean()), mdc_min_1min=float(M.reshape(-1, 60).mean(1).min()),
        mdc_max_1min=float(M.reshape(-1, 60).mean(1).max()),
        cycle_period_min={nm: p for nm, p in zip([names[i] for i in dc + fr], periods)},
        food_temp_end={nm: float(F[-1, i]) for i, nm in enumerate(names)},
        note="M includes freezing-room valves; display-case-only mean in mdc_dc_mean")
    # display-case-only mass flow
    units2 = make_store()
    run(units2, 24 * 3600)
    Md = []
    for _ in range(5 * 3600):
        Md.append(sum(u.step(DT) for u in units2 if u.name.startswith("dc")))
        for u in units2:
            if u.name.startswith("fr"):
                u.step(DT)
    Md = np.array(Md)
    out["check"]["mdc_dc_mean"] = float(Md.mean())
    out["check"]["mdc_dc_1min_range"] = [float(Md.reshape(-1, 60).mean(1).min()), float(Md.reshape(-1, 60).mean(1).max())]

    fig, ax = plt.subplots(3, 1, figsize=(8, 8), sharex=True)
    t = np.arange(len(T)) * DT / 60
    for i in dc:
        ax[0].plot(t, T[:, i], lw=0.7, label=names[i])
    ax[0].set_ylabel("T_dc [C]"); ax[0].legend(ncol=7, fontsize=6)
    for i in fr:
        ax[1].plot(t, T[:, i], lw=0.7, label=names[i])
    ax[1].set_ylabel("T_fr [C]"); ax[1].legend(ncol=4, fontsize=6)
    ax[2].plot(t, Md.reshape(-1, 60).mean(1).repeat(60)[: len(t)], lw=0.7)
    ax[2].set_ylabel("m_dc [kg/s], 1-min mean"); ax[2].set_xlabel("time [min]")
    fig.tight_layout(); fig.savefig(FIG / "plant_normal_5h.png", dpi=130)

    # time to harm under forced defrost
    tth = {}
    for q in (0.0, 500.0, 1500.0):
        u3 = make_store()
        run(u3, 24 * 3600)
        T3, F3, _ = run(u3, 72 * 3600, attack_at=0.0, q_def=q)
        row = {}
        for i, nm in enumerate(names):
            lim = LIMIT[nm[:2]]
            idx = np.where(F3[:, i] > lim)[0]
            air = np.where(T3[:, i] > lim)[0]
            row[nm] = dict(food_h=(float(idx[0] * DT / 3600) if len(idx) else None),
                           air_h=(float(air[0] * DT / 3600) if len(air) else None))
        tth[f"q_def_{int(q)}W"] = row
    out["time_to_harm"] = tth
    out["assumptions"] = "see plant.py docstring (M_r,max 1 kg, bands 5/2 C and -18/-21 C, CO2 saturation at P_suc)"
    (RES / "plant_validation.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
