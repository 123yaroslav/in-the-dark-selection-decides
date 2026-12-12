#!/bin/bash
# Runs a job list to completion at low load. Restarts after a crash; finished runs are skipped.
# usage: tools/run_until_done.sh JOBS.json LOG PARALLEL
cd "$(dirname "$0")/.."
JOBS=$1; LOG=$2; PAR=${3:-3}
for attempt in 1 2 3 4 5 6 7 8; do
  caffeinate -i python3 src/jobs.py "$JOBS" "$PAR" >> "$LOG" 2>&1
  if tail -3 "$LOG" | grep -q "ALL DONE" && ! tail -400 "$LOG" | grep -q "^FAILED"; then exit 0; fi
  echo "RESTART attempt $attempt $(date)" >> "$LOG"
  sleep 60
done
