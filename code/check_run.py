"""Simulates scenario A1, seed 1, and compares the run with the stored one (no result file is changed)."""
import json
import evaluate as E

if __name__ == "__main__":
    new = json.loads(json.dumps(E.run_one(("A1", 1, dict(plant_kw={}, unit_cal=False, q_def_dc=0.0)))))
    old = next(r for r in json.loads((E.RES / "eval_runs.json").read_text()) if r["scenario"] == "A1" and r["seed"] == 1)
    diff = [k for k in old if new.get(k) != old[k]]
    print("simulated run A1, seed 1:", "identical to the stored run" if not diff else f"differs in {diff}")
    raise SystemExit(bool(diff))
