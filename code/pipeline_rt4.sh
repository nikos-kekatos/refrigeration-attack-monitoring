#!/bin/bash
# rt4 experiments (robustness study, 2026-11-16), 4 workers.
# Log: results/pipeline_rt4.log. Steps whose output file exists are skipped (resumable).
set -u
cd "$(dirname "$0")"
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4
PY=.venv/bin/python
R=../results
log() { echo "== $(date +%H:%M:%S) $*"; }
log start
log "verify done"
# M2 tuning first (its slacks feed the M2 runs)
[ -f $R/m2_tuning_rt4.json ] || $PY m2_cycle.py tune
log "m2 tune done"
# M3: observer-aware and staged command attackers (default options, per-unit detail)
[ -f $R/eval_summary_rt4_m3.json ] || $PY evaluate.py --scenarios A2m A2mr A2mo A2s A2so --tag rt4_m3 --unit-detail --jobs 4
log "m3 done"
# M1(b): single-case attackers on dc4 instead of dc3, idealised and realistic dedicated meters
[ -f $R/eval_summary_rt4_dc4.json ] || $PY evaluate.py --scenarios A3n1 A3pR A3pS1 A3n1v A3n1vt A3pRv A3pRvt A3pS1v \
   --target-case dc4 --tag rt4_dc4 --jobs 4
log "dc4 ideal done"
[ -f $R/eval_summary_rt4_dc4_real.json ] || $PY evaluate.py --scenarios A3n1 A3pR A3pS1 A3n1v A3pRv A3pS1v \
   --target-case dc4 --tag rt4_dc4_real --unit-meter real --k-unit 0.7 --jobs 4
log "dc4 real done"
# M1(a): deadlines from the state at attack start
[ -f $R/m1_deadline_rt4.json ] || $PY m1_deadline.py > $R/m1_deadline_rt4.log 2>&1
log "m1 deadline done"
# M2: false alarms under the cycle (observer only), then the evaluation with the cycle and the retuned slacks
[ -f $R/m2_fa_rt4.json ] || $PY m2_cycle.py fa
log "m2 fa done"
read KR KU KRR <<< $($PY -c "import json;d=json.load(open('$R/m2_tuning_rt4.json'))['_chosen_cycle'];print(d['K_R'],d['K_U'],d['K_RR'])")
log "retuned K_R=$KR K_U=$KU K_RR=$KRR"
SC="A3 A3n A3n1 A3m A3r A3p A3pR A3pS A3pS1 A3n1v A3pv A3pRv A3n1vt A3pvt A3pRvt A3pSv A3pS1v"
AD="A3p A3pR A3pS A3pS1 A3pv A3pRv A3pvt A3pRvt A3pSv A3pS1v"
CYC="--unit-cop-amp 0.15 --rack-cop-amp 0.15"
[ -f $R/eval_summary_rt4_m2_ideal.json ] || $PY evaluate.py --scenarios N0 $SC --tag rt4_m2_ideal $CYC --k-r $KR --k-rr $KRR \
   --attacker-slacks 0.5 0.15 0.7 --jobs 4
log "m2 ideal (attacker at old slacks) done"
[ -f $R/eval_summary_rt4_m2_real.json ] || $PY evaluate.py --scenarios N0 $SC --tag rt4_m2_real $CYC --unit-meter real \
   --k-unit $KU --k-r $KR --k-rr $KRR --attacker-slacks 0.5 0.15 0.7 --jobs 4
log "m2 real (attacker at old slacks) done"
[ -f $R/eval_summary_rt4_m2_real_const.json ] || $PY evaluate.py --scenarios A3 A3m A3r A3n1vt A3pvt A3pRvt \
   --tag rt4_m2_real_const --unit-meter real --k-unit 0.7 --jobs 4
log "m2 real constant-COP baseline done"
[ -f $R/eval_summary_rt4_m2_ideal_adapt.json ] || $PY evaluate.py --scenarios $AD --tag rt4_m2_ideal_adapt $CYC --k-r $KR \
   --k-rr $KRR --attacker-slacks $KR $KRR $KU --jobs 4
log "m2 ideal adapted done"
[ -f $R/eval_summary_rt4_m2_real_adapt.json ] || $PY evaluate.py --scenarios $AD --tag rt4_m2_real_adapt $CYC --unit-meter real \
   --k-unit $KU --k-r $KR --k-rr $KRR --attacker-slacks $KR $KRR $KU --jobs 4
log "m2 real adapted done"
log "== done"
