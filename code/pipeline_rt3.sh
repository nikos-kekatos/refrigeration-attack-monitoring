#!/bin/bash
# option set 3 experiments (2026-11-15), 4 workers.
# Log: results/pipeline_rt3.log. Steps whose output file exists are skipped (resumable).
set -u
cd "$(dirname "$0")"
PY=.venv/bin/python
R=../results
log() { echo "== $(date +%H:%M:%S) $*"; }
S7="A3pS1 A3pS1v A3pS A3pR A3n1 A3n1v A3pRv A3pS1d865 A3pS1vd865"
log start
# 1. default unchanged (seed 1: N0, A1, A3p vs eval_runs.json and the rt1 hashes; A3pS, A3pS1, A3pS1v vs stored)
log "step 1 done"
# 2. V1 thresholds (tuning seeds 11-13) and the widened parameter box (10 tuning simulations)
[ -f $R/valve_stats_tuning.json ] || $PY valve_stats_tune.py
[ -f $R/reach_tth_ufca.json ] || $PY reach_ufca.py
log "step 2 done"
# 3. countermeasures, seeds 1-10, idealised per-unit meters + rack meters:
#    cm_probe: probe + observer on the probe + P1 + V1;  cm_check: probe + P1 + V1, observer on the reported reading
[ -f $R/eval_summary_cm_probe.json ] || $PY evaluate.py --scenarios $S7 N0 --tag cm_probe --probe-air --probe-observer --valve-stats --jobs 4
log "cm_probe done"
[ -f $R/eval_summary_cm_check.json ] || $PY evaluate.py --scenarios $S7 N0 --tag cm_check --probe-air --valve-stats --jobs 4
log "cm_check done"
# 4. largest undetected deficit without countermeasure (A3pS1 with a fixed deficit), idealised and realistic meters
SW="A3pS1d750 A3pS1vd750 A3pS1d865 A3pS1vd865 A3pS1d1000 A3pS1vd1000"
[ -f $R/eval_summary_a3ps1_sweep.json ] || $PY evaluate.py --scenarios $SW --tag a3ps1_sweep --jobs 4
log "sweep ideal done"
[ -f $R/eval_summary_a3ps1_sweep_real.json ] || $PY evaluate.py --scenarios $SW --tag a3ps1_sweep_real --unit-meter real --k-unit 0.7 --jobs 4
log "sweep real done"
# 5. observer U_f / C_a mismatch (nominal rerun as a check; merged into sens_observer.json)
[ -f $R/.sens_rt3_done ] || { $PY sens_observer.py --only nominal "U_f x0.8" "U_f x1.2" "C_a x0.8" "C_a x1.2" && touch $R/.sens_rt3_done; }
log "sens done"
$PY compare_rt3.py
log "== done (then make_figures.py margins and make_tables.py)"
