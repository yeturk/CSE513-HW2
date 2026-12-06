#!/bin/sh
# Produces the traces for the student-designed tests (Section 4) in traces/.
# Each run is written twice: NAME.csv for the tests and NAME.txt as a table.
# Run from the repository root after `make`.
set -eu
mkdir -p traces

# run NAME POLICY FRAMES WORKLOAD-FILE
run() {
    # shellcheck disable=SC2046  # the workload is deliberately split into words
    ./bin/replacement --csv "$2" "$3" $(cat "$4") > "traces/$1.csv"
    # shellcheck disable=SC2046
    ./bin/replacement "$2" "$3" $(cat "$4") > "traces/$1.txt"
}

# Test C: dirty-state test, FIFO with two frames.
run C-FIFO-2 FIFO 2 workloads/C-dirty-state.txt

# Test D: cost comparison, two frames. FIFO and LRU are the compared pair;
# OPT and Clock are run on the same workload for completeness.
for policy in FIFO LRU OPT CLOCK; do
    run "D-$policy-2" "$policy" 2 workloads/D-cost-comparison.txt
done

# The rejected first design for Test D (see docs/own-tests.md).
for policy in FIFO LRU; do
    run "D-rejected-$policy-2" "$policy" 2 workloads/D-rejected.txt
done

# Analysis example E: OPT is not the cheapest policy (see docs/own-tests.md).
for policy in FIFO OPT; do
    run "E-$policy-3" "$policy" 3 workloads/E-opt-not-cheapest.txt
done
