"""Ground-truth effect of each scenario (work package 5): simulate 6 stores x 30 h per scenario and report,
from the true food temperatures, how many units cross the food limit after the attack start and when.
Writes results/scenario_truth.json."""
import json
from pathlib import Path
import numpy as np
import sim_store as S
import attacks as A

RES = Path(__file__).resolve().parent.parent / "results"
N = 6


def main():
    out = {}
    for name, f in A.SCENARIOS.items():
        ev, truth, meta = S.run(N, A.HOURS, seed=1, script=f(N))
        F = np.array(truth["t_foods"])
        lim = np.array([7.0 if k == "dc" else -15.0 for k in meta["kind"]])
        k0 = A.T_ATT // 60 - 1
        over = F[k0:] >= lim
        hit = np.where(over.any(0))[0]
        first = [int(np.argmax(over[:, i])) for i in hit]
        out[name] = dict(attack=A.ATTACK[name], units_over_limit=len(hit), stores_hit=sorted({meta["units"][i].split("/")[0] for i in hit}),
                         first_harm_min=min(first) if first else None, median_harm_min=float(np.median(first)) if first else None,
                         commands=sum(e["kind"] == "cmd" for e in ev), sessions=sum(e["kind"] == "session" for e in ev))
        print(name, out[name])
    (RES / "scenario_truth.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
