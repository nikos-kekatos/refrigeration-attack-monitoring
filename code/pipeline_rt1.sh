#!/bin/bash
# option set 1 experiments (2026-11-15), 4 workers.
# Log: results/pipeline_rt1.log. Steps are resumable: a step whose output file exists is skipped.
set -u
cd "$(dirname "$0")"
PY=.venv/bin/python
R=../results
log() { echo "== $(date +%H:%M:%S) $*"; }
log start
# 1. diagnostic of A3p
[ -f $R/a3p_diag.json ] || $PY a3p_diag.py 1 11
log "step 1 done"
# 2. tuning on seeds 11-13
[ -f $R/unit_tuning_realmeter.json ] || $PY realmeter_eval.py tune
[ -f $R/a3ps_tuning.json ] || $PY a3ps_tune.py
KU=$($PY -c "import json;print(json.load(open('$R/unit_tuning_realmeter.json'))['_chosen_K_U'])")
FR=$($PY -c "import json;v=json.load(open('$R/a3ps_tuning.json'))['_chosen_frac'];print(v if v is not None else 0.6)")
log "chosen K_U=$KU A3PS_FRAC=$FR"
# 3. sensitivity of the per-unit residual (normal seeds 1-10, A3n seeds 1-3)
[ -f $R/sens_realmeter.json ] || $PY realmeter_eval.py sens
log "step 3 done"
# 4. evaluations with tags (default result files untouched)
[ -f $R/eval_summary_a3ps.json ] || $PY evaluate.py --scenarios A3pS A3pSv --tag a3ps --jobs 4
log "a3ps done"
[ -f $R/eval_summary_realmeter.json ] || $PY evaluate.py --scenarios N0 A3n A3n1 A3p A3pR A3n1v A3pv A3pRv A3pS A3pSv \
   --tag realmeter --unit-meter real --k-unit $KU --jobs 4
log "realmeter done"
[ -f $R/eval_summary_heater.json ] || $PY evaluate.py --scenarios N0 A1 A1r A2cK --tag heater --case-heater-w 1000 \
   --q-def-dc 1000 --reach reach_tth_heater.json --jobs 4
log "heater done"
# 5. figures and tables
$PY make_figures.py margins
$PY make_tables.py --stacks device command-only observer T1 TD full "full (dedicated)"
log "== done"
