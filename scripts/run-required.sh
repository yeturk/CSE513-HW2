#!/bin/sh
# Produces the six required traces (Section 3) in traces/.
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

for policy in FIFO LRU OPT CLOCK; do
    run "A-$policy-3" "$policy" 3 workloads/A.txt
done
run B-FIFO-3 FIFO 3 workloads/B.txt
run B-FIFO-4 FIFO 4 workloads/B.txt
