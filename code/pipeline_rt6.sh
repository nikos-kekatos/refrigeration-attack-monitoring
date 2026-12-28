#!/bin/bash
# rt6 experiments (robustness study026-11-17), 4 workers.
# Log: results/pipeline_rt6.log. Steps whose output file exists are skipped (resumable).
set -u
cd "$(dirname "$0")"
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4
PY=.venv/bin/python
R=../results
log() { echo "== $(date +%H:%M:%S) $*"; }
log start
log "verify done"
# R1: D2 threshold grid under the moderate disturbances; tuning on seeds 11-13 (N0, B1-B7)
BEN="B1 B2 B3 B4 B5 B6 B7"
[ -f $R/eval_summary_rt6_d2tune.json ] || $PY evaluate.py --scenarios N0 $BEN --seeds 11 12 13 --tag rt6_d2tune \
   --disturb moderate --d2-grid --rt5-record --jobs 4
$PY rt6_tune.py
KEYS=$($PY -c "import json;print(' '.join(json.load(open('$R/rt6_tuning.json'))['eval_keys']))")
log "R1 tuning done; D2 variants evaluated: $KEYS"
# R1 evaluation, seeds 1-10, deployed D2 (W10_d0) and the tuned variants (compare_rt6.py swaps them in)
A3F="A3 A3n A3r A3p A3n1 A3pR A3m A3n1v A3pRv"
[ -f $R/eval_summary_rt6_r1.json ] || $PY evaluate.py --scenarios N0 $BEN $A3F --tag rt6_r1 --disturb moderate --d2-grid $KEYS \
   --rt5-record --jobs 4
log "R1 disturbed done"
# R2: planned-end harm gate (second observer pass), seeds 1-10
E1="B1dc1 B1dc3 B1dc4 B6dc1 B6dc3 B6dc4 B1dc1p B1dc3p B1dc4p B6dc1p B6dc3p B6dc4p"
[ -f $R/eval_summary_rt6_r2.json ] || $PY evaluate.py --scenarios B1 B4 B6 $E1 A1 A1r A1rG70 A2c3 A2c6 A2cK A2m A2mr A2mo \
   A2s A2so --tag rt6_r2 --planned-end --rt5-record --jobs 4
log "R2 done"
# R1 on the matched model (cost of the retuned D2 without disturbances)
[ -f $R/eval_summary_rt6_r1m.json ] || $PY evaluate.py --scenarios N0 $BEN $A3F --tag rt6_r1m --d2-grid $KEYS --rt5-record --jobs 4
log "R1 matched done"
$PY compare_rt6.py
log "== done"
