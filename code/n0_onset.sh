#!/bin/bash
# Attack-free runs that end at the same hour as the runs with other start times (for attribution.py).
set -eu
cd "$(dirname "$0")"; export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
PY=.venv/bin/python; ON="26 28 31 33 36 38 40 43 45 48"
$PY evaluate.py --scenarios N0 --tag inst_onset_n0 --onsets $ON --jobs 4
$PY evaluate.py --scenarios N0 --tag inst_onset_dist_n0 --onsets $ON --disturb moderate --jobs 4
