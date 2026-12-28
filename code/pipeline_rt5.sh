#!/bin/bash
# rt5 experiments (robustness study026-11-16), 4 workers.
# Log: results/pipeline_rt5.log. Steps whose output file exists are skipped (resumable).
set -u
cd "$(dirname "$0")"
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4
PY=.venv/bin/python
R=../results
log() { echo "== $(date +%H:%M:%S) $*"; }
log start
log "verify done"
# tuning, seeds 11-13
[ -f $R/eval_summary_rt5_tune.json ] || $PY evaluate.py --scenarios N0 B1 B6 --seeds 11 12 13 --tag rt5_tune --rt5-record --jobs 4
$PY rt5_tune.py sch
[ -f $R/eval_summary_rt5_p1tune.json ] || $PY evaluate.py --scenarios N0 --seeds 11 12 13 --tag rt5_p1tune --probe-air --probe-err \
   --rt5-record --jobs 3
$PY rt5_tune.py p1
read T1 T2 <<< $($PY -c "import json;d=json.load(open('$R/rt5_tuning.json'))['p1'];print(d['P1']['threshold_C'],d['P1C']['threshold_C'])")
log "tuning done; P1 $T1 P1C $T2"
# E1 + E2: benign defrosts on sensitive cases, schedule rule vs observer (SCH computed offline from the recorded episodes)
E1="B1dc1 B1dc3 B1dc4 B6dc1 B6dc3 B6dc4 B1dc1p B1dc3p B1dc4p B6dc1p B6dc3p B6dc4p"
[ -f $R/eval_summary_rt5_e12.json ] || $PY evaluate.py --scenarios N0 B1 B2 B3 B4 B5 B6 B7 $E1 A1r A2c3 A2c6 A2cK A2m A2mr A2mo \
   A2s A2so --tag rt5_e12 --rt5-record --jobs 4
log "E1/E2 done"
# E3: direct controller access with the gateway up
[ -f $R/eval_summary_rt5_e3.json ] || $PY evaluate.py --scenarios A1d A2cKd A1rd A2bd A5d A6d --tag rt5_e3 --rt5-record --jobs 4
log "E3 done"
# E5: probe error model, P1 retuned (absolute) and P1C (calibrated per probe)
[ -f $R/eval_summary_rt5_e5.json ] || $PY evaluate.py --scenarios N0 B1 B2 B3 B4 B5 B6 B7 A3pS1 A3pS1v A3pS A3pR A3n1 A3n1v \
   --tag rt5_e5 --probe-air --probe-err --p1-diff $T1 --p1-cal $T2 --rt5-record --jobs 4
log "E5 done"
# E6: plant-only disturbances (moderate, then heavy stress)
[ -f $R/eval_summary_rt5_e6m.json ] || $PY evaluate.py --scenarios N0 A1 A1r A2c3 A2cK A2m A2mo A3 A3n A3n1 A3p A3pR B1 B2 \
   --tag rt5_e6m --disturb moderate --rt5-record --jobs 4
log "E6 moderate done"
[ -f $R/eval_summary_rt5_e6h.json ] || $PY evaluate.py --scenarios N0 A1 A2cK A3n1 A3pR A3p --tag rt5_e6h --disturb heavy \
   --rt5-record --jobs 4
log "E6 heavy done"
log "== done"
