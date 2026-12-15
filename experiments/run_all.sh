#!/usr/bin/env bash
# Reproduce the four-scenario experiment from scratch (about 4 minutes).
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f ../subject_system/ini.c ]] || python3 setup_subject.py
python3 experiments/validate_model.py --configs 60 --inputs 300
python3 experiments/new_tests.py
mkdir -p experiments/out/ca
for t in 2 3; do
    python3 acts_bridge.py export --csm csm.json --t $t --relations none --seed none -o experiments/out/ca/inih_t$t > /dev/null
    python3 acts_bridge.py generate --map experiments/out/ca/inih_t$t.acts.map.json --strategy one-level \
        -o experiments/out/ca/inih_t$t.csv > /dev/null
done
rm -f experiments/out/ca/inih_t*.configs.json
rm -rf experiments/out/default experiments/out/ca2 experiments/out/ca3
start=$(date +%s)
python3 experiments/run_experiments.py --sets default
echo "{\"default\": $(( $(date +%s) - start ))}" > experiments/out/timings_default.json
python3 experiments/run_experiments.py --sets ca2 ca3
python3 experiments/analyze_experiments.py > /dev/null
python3 experiments/report.py
