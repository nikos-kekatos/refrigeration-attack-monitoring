#!/bin/bash
# option set 2 experiments (2026-11-15), 4 workers.
# Log: results/pipeline_rt2.log. Steps whose output file exists are skipped (resumable).
set -u
cd "$(dirname "$0")"
PY=.venv/bin/python
R=../results
log() { echo "== $(date +%H:%M:%S) $*"; }
log start
# 1. default unchanged (seed 1: N0, A1, A3p vs eval_runs.json and the rt1 hashes; A3pS vs eval_runs_a3ps.json)
log "step 1 done"
# 2. A3pS1 / A3pS1v, seeds 1-10: idealised per-unit meters (+ rack, same run) and realistic per-unit meters
[ -f $R/eval_summary_a3ps1.json ] || $PY evaluate.py --scenarios A3pS1 A3pS1v --tag a3ps1 --jobs 4
log "a3ps1 done"
[ -f $R/eval_summary_a3ps1_real.json ] || $PY evaluate.py --scenarios A3pS1 A3pS1v --tag a3ps1_real \
   --unit-meter real --k-unit 0.7 --jobs 4
log "a3ps1_real done"
$PY compare_rt2.py
# 3. cheap code fixes: heater bound from the exact x0+ (10 tuning simulations), realmeter tuning rerun (6 simulations)
$PY reach_heater.py
log "reach_heater done"
mv $R/unit_tuning_realmeter.json $R/unit_tuning_realmeter_handwritten_rt1.json 2>/dev/null
$PY realmeter_eval.py tune || cp $R/unit_tuning_realmeter_handwritten_rt1.json $R/unit_tuning_realmeter.json
log "realmeter tune done"
$PY stealth_impact.py
log "== done (figures and tables: run make_figures.py and make_tables.py afterwards, see HANDOVER)"
