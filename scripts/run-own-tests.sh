#!/bin/sh
# Produces the traces for the two student-designed tests (Section 4) in traces/.
# Run from the repository root after `make`.
set -eu

C=$(cat workloads/C-dirty-state.txt)
D=$(cat workloads/D-cost-comparison.txt)
mkdir -p traces

# Test C: dirty-state test, FIFO with two frames.
# shellcheck disable=SC2086  # the workload is deliberately split into words
./bin/replacement FIFO 2 $C > traces/C-FIFO-2.csv

# Test D: cost comparison, two frames. FIFO and LRU are the compared pair;
# OPT and Clock are run on the same workload for completeness.
for policy in FIFO LRU OPT CLOCK; do
    # shellcheck disable=SC2086
    ./bin/replacement "$policy" 2 $D > "traces/D-$policy-2.csv"
done

# The rejected first design for Test D (see docs/own-tests.md).
for policy in FIFO LRU; do
    # shellcheck disable=SC2046
    ./bin/replacement "$policy" 2 $(cat workloads/D-rejected.txt) > "traces/D-rejected-$policy-2.csv"
done

# Analysis example E: OPT is not the cheapest policy (see docs/own-tests.md).
E=$(cat workloads/E-opt-not-cheapest.txt)
for policy in FIFO OPT; do
    # shellcheck disable=SC2086
    ./bin/replacement "$policy" 3 $E > "traces/E-$policy-3.csv"
done

echo "Wrote own-test traces to traces/"
