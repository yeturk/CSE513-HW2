#!/bin/sh
# Produces the six required traces (Section 3) in traces/.
# Run from the repository root after `make`.
set -eu

A=$(cat workloads/A.txt)
B=$(cat workloads/B.txt)
mkdir -p traces

for policy in FIFO LRU OPT CLOCK; do
    # shellcheck disable=SC2086  # the workload is deliberately split into words
    ./bin/replacement "$policy" 3 $A > "traces/A-$policy-3.csv"
done
# shellcheck disable=SC2086
./bin/replacement FIFO 3 $B > traces/B-FIFO-3.csv
# shellcheck disable=SC2086
./bin/replacement FIFO 4 $B > traces/B-FIFO-4.csv

echo "Wrote six traces to traces/"
