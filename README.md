# Runtime monitoring of supermarket refrigeration under attack

Simulator, monitors, specifications and stored results for a hierarchy of runtime monitors that detects attacks on
supermarket refrigeration controllers. Device rules run in RTLola, store and fleet rules run in MonPoly, and a
model-based observer with energy residuals runs in Python. All attack data come from simulation. The package contains no
personal data. Some results were computed from public recordings of other authors, which are named below.

## Quick check from the stored results

```
cd code && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && cd ..
sh reproduce.sh          # rebuilds the generated tables and compares them with the stored ones
sh reproduce.sh --sim    # also simulates one attack run and compares it with the stored run (needs RTLola and MonPoly)
```

`SHA256SUMS` lists the checksum of every file.

## Requirements

- Python 3.9.6 (tested) with the packages in `code/requirements.txt`.
- RTLola interpreter `rtlola-cli` 0.1.2 (`cargo install rtlola-cli --version 0.1.2`). Set `RTLOLA_BIN` if it is not at
  `~/.cargo/bin/rtlola-cli`.
- MonPoly, commit adf23484edfe6306a0444b820302ff214533019c, https://bitbucket.org/monpoly/monpoly, built with dune. Set
  `MONPOLY_BIN` if the binary is not at `~/tools/monpoly/_build/default/src/main.exe`.

## Layout

| Path | Content |
|---|---|
| `code/plant.py`, `code/sim_store.py` | refrigeration plant (model of Shafiei et al. 2013) and fleet simulator |
| `code/attacks.py`, `code/installations.py` | attack and benign scenarios; the other installations |
| `code/observer.py` | product-temperature observer, per-unit residuals and rack residual |
| `code/events.py`, `code/run_l1.py` | event export for RTLola and MonPoly; runner of the device rules |
| `code/evaluate.py` | simulation, all monitors, detection stacks, margins and deadlines |
| `code/reach_*.py` | lower bounds on the time to violation |
| `code/*_tune.py`, `code/compare_*.py` | threshold tuning on separate seeds; analyses of the stored runs |
| `code/attribution.py` | compares each attacked run with the attack-free run of the same seed |
| `code/make_*.py` | tables and figures |
| `specs/` | device specifications (`.lola`) and store and fleet formulas (`.mfotl`) |
| `results/` | stored runs (`eval_runs*.json`), summaries (`eval_summary*.json`), analyses and tables |
| `data/` | download script for the laboratory data |

The suffixes `rt4` to `rt6` in file names identify the additional studies.

## Full simulation

Run from `code/`. Evaluation uses seeds 1-10, rule tuning seeds 11-13 and the initial temperatures of the deadline seeds 11-20.
These commands overwrite the stored results, so work on a copy.

```
.venv/bin/python reach_tth.py                    # deadlines
.venv/bin/python evaluate.py --jobs 4            # 29 scenarios and normal operation
.venv/bin/python sens_observer.py                # model and sensor errors
.venv/bin/python cost_traffic.py                 # traffic and monitor cost
.venv/bin/python evaluate.py --scenarios A3n1v A3pv A3pRv A3n1vt A3pvt A3pRvt --tag valve --jobs 4
sh pipeline_rt1.sh                               # realistic meters, hidden cooling deficit, heater
sh pipeline_rt2.sh                               # hidden deficit on one display case
sh pipeline_rt3.sh                               # temperature probe, deficit sweep, model mismatch
sh pipeline_rt4.sh                               # actual-state deadlines, efficiency cycle, staged attacks
sh pipeline_rt5.sh                               # benign defrosts, schedule rule, direct access, probe errors, disturbances
sh pipeline_rt6.sh                               # cooling-response rule under disturbances, planned end of a defrost
bash run_inst_stream.sh draw:I2 draw:I3 draw:I4 I2 I2u I3 I4 I4unit onset onset_dist dist26   # other installations and start times
bash n0_onset.sh                                 # attack-free runs for the start times
.venv/bin/python attribution.py                  # alarms caused by the attack
for c in I1 I2 I2u I3 I4 dist26; do for s in cal n0 att; do bash run_calib.sh $c $s; done; done   # thresholds for each site
COLDCHAIN_INSTALL=I4 .venv/bin/python rack_fit_check.py I4   # fitted gain of the rack meters (also rack_load_check.py)
```

The pipelines skip steps whose result file exists. Delete that file to run a step again.

## Laboratory data

The defrost lengths were compared with the data of Sun et al., https://doi.org/10.6084/m9.figshare.13232627 (CC BY 4.0). The
data are not redistributed here. `sh data/fetch_sun2021.sh` downloads them and checks their checksums, and
`code/load_sun.py` converts them. The attack experiments do not use them.

Further scripts use public recordings. `code/ext_sun_probe.py` and `code/ext_sun_interior.py` use the
laboratory data. `code/ext_coldroom.py` needs pandas and the files `Preprocessed.zip` and `experiment_actions.csv` of
https://doi.org/10.5281/zenodo.15130001 (CC BY 4.0) in `data_external/coldroom_15130001/`.
`code/ext_apples.py` and `code/apples_baselines.py` need the unpacked files of https://doi.org/10.17632/h4sghvyjyt.2 (CC BY 4.0) in
`data_external/apples_h4sghvyjyt/`. `code/monge_positions.py <file.xlsx>` needs the spreadsheet of
https://doi.org/10.17632/vdt2n9sygc.1 (CC BY 4.0). The results are in `results/ext_*.json`, `results/apples_*.json` and
`results/monge_positions.json`.

## Licence

The code, the specifications and the scripts are under the MIT License (`LICENSE`). The files in `results/` and
`figures/` are under CC BY 4.0 (`LICENSE-DATA`).
