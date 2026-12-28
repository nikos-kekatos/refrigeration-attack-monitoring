#!/bin/bash
# Other installations and start times. 4 workers each.
#   bash pipeline_inst.sh <part>
# Parts: I2 I3 I4 I2u onset onset_dist dist26 I4unit. A part whose summary exists is skipped.
set -eu
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
PY=.venv/bin/python; R=../results; P=$1
[ -f $R/eval_summary_inst_$P.json ] && { echo "$P exists"; exit 0; }
ATT="A1 A1r A1s A2a A2b A2c3 A2c6 A2cK A3 A3n A3n1 A3m A3r A3p A3pR A4c A4g A4w A5 A6 A6s"
ON="26 28 31 33 36 38 40 43 45 48"
target() { $PY -c "import json;d=json.load(open('$R/reach_tth_$1.json'));print(min((v['ttv_lower_bound_min'],u) for u,v in d.items() if u[:2]=='dc' and v['ttv_lower_bound_min'] is not None)[1])"; }
case $P in
  I2|I3|I4) T=$(target $P); COLDCHAIN_INSTALL=$P $PY evaluate.py --tag inst_$P --reach reach_tth_$P.json --target-case $T --jobs 4 ;;
  I2u) T=$(target I2); COLDCHAIN_INSTALL=I2 COLDCHAIN_OBS_MODEL=I1 $PY evaluate.py --tag inst_I2u --reach reach_tth_I2.json --target-case $T --jobs 4 ;;
  I4unit) T=$(target I4); COLDCHAIN_INSTALL=I4 $PY evaluate.py --scenarios A1 A1r A2a A2c3 A3 A3n1 A3pR --tag inst_I4unit --reach reach_tth_I4.json --target-case $T --unit-detail --jobs 4 ;;
  onset) $PY evaluate.py --scenarios $ATT --tag inst_onset --onsets $ON --jobs 4 ;;
  onset_dist) $PY evaluate.py --scenarios $ATT --tag inst_onset_dist --onsets $ON --disturb moderate --jobs 4 ;;
  dist26) $PY evaluate.py --scenarios $ATT N0 --tag inst_dist26 --disturb moderate --jobs 4 ;;
esac
echo "== $(date +%H:%M:%S) $P done"
