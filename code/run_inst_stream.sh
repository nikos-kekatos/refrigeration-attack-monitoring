#!/bin/bash
# One stream of the installation and start-time experiments, one step at a time. Safe to restart.
#   bash run_inst_stream.sh draw:I2 I2 I2u ...     draw:<name> = draw the installation and compute its deadlines
cd "$(dirname "$0")" || exit 1
R=../results; rc=0
for s in "$@"; do
  case $s in
    draw:*) n=${s#draw:}
      [ -f $R/reach_tth_$n.json ] && { echo "$s exists"; continue; }
      sh -c "{ [ -f $R/installation_$n.json ] || .venv/bin/python installations.py $n; } && COLDCHAIN_INSTALL=$n .venv/bin/python reach_tth.py" > $R/inst_$n.log 2>&1 ;;
    *) bash pipeline_inst.sh $s > $R/pipeline_inst_$s.log 2>&1 ;;
  esac
  e=$?; echo "$(date +%H:%M:%S) $s rc=$e"; [ $e -eq 0 ] || rc=1
done
exit $rc
