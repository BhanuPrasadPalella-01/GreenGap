#!/usr/bin/env bash
# Runs Mondays 04:00 UTC. Every depot day is one object, written at 23:30 UTC.
set -euo pipefail
WEEK="$1"
gcloud storage ls "gs://ph-depot-landing/settlement/${WEEK}/*.csv.gz" > files.txt
echo "week ${WEEK}: $(wc -l < files.txt) objects"
xargs -a files.txt ./load_to_table.sh settlement_lines
