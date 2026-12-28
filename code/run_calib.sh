#!/bin/bash
# thresholds per site: calibrate one condition, then evaluate it with the frozen thresholds (gated, safe to restart)
#   bash run_calib.sh <I1|I2|I2u|I3|I4|dist26> cal | n0 | att
cd "$(dirname "$0")" || exit 1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
PY=.venv/bin/python; R=../results; P=$1
if [ $P = I2u ] && [ "$2" != cal ]; then echo "skipped: thresholds of I2u were not evaluated"; exit 0; fi
DIST=""; REACH=reach_tth.json; T=dc3
case $P in I2|I3|I4) export COLDCHAIN_INSTALL=$P; REACH=reach_tth_$P.json;; I2u) export COLDCHAIN_INSTALL=I2 COLDCHAIN_OBS_MODEL=I1; REACH=reach_tth_I2.json;; dist26) DIST="--disturb moderate";; esac
[ $P = I3 ] && T=dc1
if [ $2 = cal ]; then [ -f $R/calib_$P.json ] || $PY calib_site.py $P $DIST; exit; fi
TH=$($PY -c "import json;c=json.load(open('$R/calib_$P.json'))['chosen'];print('--d2-key W10_d%g --k-r %g --k-rr %g'%(c['d'],c['k_r'],c['k_rr']))")
if [ $2 = n0 ]; then S="N0"; SEEDS="$(seq 1 10) $(seq 31 50)"; else S="A1 A1r A1s A2a A2b A2c3 A2c6 A2cK A3 A3n A3n1 A3m A3r A3p A3pR A4c A4g A4w A5 A6 A6s"; SEEDS=$(seq 1 10); fi
[ -f $R/eval_summary_cal_$2_$P.json ] || $PY evaluate.py --scenarios $S --seeds $SEEDS --tag cal_$2_$P --reach $REACH --target-case $T $TH $DIST --jobs 4
