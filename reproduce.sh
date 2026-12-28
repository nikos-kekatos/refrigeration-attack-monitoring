#!/bin/sh
# Rebuilds the generated tables from the stored results and compares them with the stored tables.
#   sh reproduce.sh [--sim]     PYTHON=<interpreter> selects another Python
set -eu
cd "$(dirname "$0")/code"
PY=${PYTHON:-.venv/bin/python}; T=../results/tables; K=$(mktemp -d); trap 'rm -rf "$K"' EXIT
cp $T/*.tex "$K/"; cp ../results/tier_deadline.json "$K/"; mkdir "$K/fig"; cp ../figures/fig_*.tex "$K/fig/"
rm $T/*.tex   # every table must be written again
trap 'for f in "$K"/*.tex; do n=$(basename "$f"); [ -f "$T/$n" ] || cp "$f" "$T/"; done; rm -rf "$K"' EXIT
run() { $PY "$@" > "$K/$1.log" 2>&1 || { echo "FAILED $1"; cat "$K/$1.log"; touch "$K/failed"; }; }
{ run tier_deadline.py; run make_main_tables.py; } &
{ run make_tables.py --stacks device command-only observer T1 TD full "full (dedicated)"; run make_inst_params.py; } &
{ run attribution.py; run make_inst_detail.py; run make_inst_table.py; run make_calib_table.py; } &
run make_tikz.py &
wait
bad=0; [ -f "$K/failed" ] && bad=1
for f in "$K"/*.tex; do n=$(basename "$f"); cmp -s "$f" "$T/$n" && echo "same    $n" || { echo "DIFFERS $n"; bad=1; }; done
for f in "$K"/fig/*.tex; do n=$(basename "$f"); cmp -s "$f" "../figures/$n" && echo "same    $n" || { echo "DIFFERS $n"; bad=1; }; done
cmp -s "$K/tier_deadline.json" ../results/tier_deadline.json && echo "same    tier_deadline.json" || { echo "DIFFERS tier_deadline.json"; bad=1; }
[ "${1:-}" = "--sim" ] && { $PY check_run.py || bad=1; }
[ $bad -eq 0 ] && echo "All checks passed" || { echo "Some checks failed"; exit 1; }
