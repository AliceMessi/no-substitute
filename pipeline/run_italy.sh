#!/usr/bin/env sh
# Rebuilds the Italian tables and store from the raw downloads.
# Usage: sh pipeline/run_italy.sh <raw_dir>   (raw_dir has aifa-archive/, aifa-live/, aifa-transparency/, aifa-classi/)
set -eu
RAW="${1:?raw dir}"
PY="${PYTHON:-python}"
mkdir -p work data/it
$PY -X utf8 -I -W ignore pipeline/it_snapshots.py "$RAW/aifa-archive" work/it_snapshots.csv "$RAW/aifa-live" 2> work/it_snapshots.err
$PY -X utf8 -I pipeline/it_groups.py "$RAW/aifa-transparency" work/it_groups.csv > /dev/null
$PY -X utf8 -I pipeline/it_blackouts.py work/it_snapshots.csv work/it_groups.csv work/
$PY -X utf8 -I pipeline/it_tables.py work/ data/it/ "$RAW/aifa-classi"
