#!/bin/sh
# Checks the required and own-test traces against the hand traces and the invariants,
# runs a few regression cases, then checks that invalid input is rejected with status 2.
# Run from the repository root with `make test`.
set -u

status=0
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

# verify TRACE POLICY FRAMES WORKLOAD-FILE [EXPECTED ...]
# Checks the invariants, that the trace is for this policy, capacity and
# workload, and that it agrees with each expected file.
verify() {
    trace=$1 policy=$2 frames=$3 workload=$4
    shift 4
    set -- "$trace" --policy "$policy" --frames "$frames" --workload "$workload" \
        $(for expected in "$@"; do printf -- '--expected %s ' "$expected"; done)
    python3 tests/verify_trace.py "$@" || status=1
}

# Workload A: first eight steps by hand, all twenty against the instructor's worked traces.
for policy in FIFO LRU OPT CLOCK; do
    verify "traces/A-$policy-3.csv" "$policy" 3 workloads/A.txt \
        "tests/expected/A-$policy-3.first8.csv" "tests/expected/lecture-A-$policy-3.csv"
done
verify traces/B-FIFO-3.csv FIFO 3 workloads/B.txt tests/expected/B-FIFO-3.csv
verify traces/B-FIFO-4.csv FIFO 4 workloads/B.txt tests/expected/B-FIFO-4.csv

# Student-designed tests: every step was calculated by hand.
verify traces/C-FIFO-2.csv FIFO 2 workloads/C-dirty-state.txt tests/expected/C-FIFO-2.csv
for policy in FIFO LRU OPT CLOCK; do
    verify "traces/D-$policy-2.csv" "$policy" 2 workloads/D-cost-comparison.txt \
        "tests/expected/D-$policy-2.csv"
done
for policy in FIFO LRU; do
    verify "traces/D-rejected-$policy-2.csv" "$policy" 2 workloads/D-rejected.txt
done
for policy in FIFO OPT; do
    verify "traces/E-$policy-3.csv" "$policy" 3 workloads/E-opt-not-cheapest.txt
done

# Regression: OPT breaks a tie between never-used-again pages by lowest frame
# index, whether or not that frame is dirty.
echo "1:R 2:W 3:R" > "$scratch/tie-clean.txt"
echo "1:W 2:R 3:R" > "$scratch/tie-dirty.txt"
./bin/replacement OPT 2 1:R 2:W 3:R > "$scratch/tie-clean.csv"
./bin/replacement OPT 2 1:W 2:R 3:R > "$scratch/tie-dirty.csv"
verify "$scratch/tie-clean.csv" OPT 2 "$scratch/tie-clean.txt" tests/expected/tie-OPT-2-clean-first.csv
verify "$scratch/tie-dirty.csv" OPT 2 "$scratch/tie-dirty.txt" tests/expected/tie-OPT-2-dirty-first.csv

# Regression: the largest accepted input, with all 64 frames filled and reused.
# 256 distinct pages, all written: every policy must take 256 faults, evict
# 192 pages, write all 192 back and finish with 64 dirty resident pages.
seq 0 255 | sed 's/$/:W/' | tr '\n' ' ' > "$scratch/full.txt"
want="references=256 hits=0 faults=256 evictions=192 dirty_writebacks=192 final_resident_dirty=64"
for policy in FIFO LRU OPT CLOCK; do
    # shellcheck disable=SC2046
    ./bin/replacement "$policy" 64 $(cat "$scratch/full.txt") > "$scratch/full-$policy.csv"
    verify "$scratch/full-$policy.csv" "$policy" 64 "$scratch/full.txt"
    if grep -q "$want" "$scratch/full-$policy.csv" && grep -q "total_us=4480256 " "$scratch/full-$policy.csv"; then
        echo "OK   $policy with 64 frames and 256 references: counters and total as calculated"
    else
        echo "FAIL $policy with 64 frames and 256 references: unexpected summary"
        status=1
    fi
done

# Each call: a description, then the arguments that must be rejected.
reject() {
    description=$1
    shift
    message=$(./bin/replacement "$@" 2>&1 >/dev/null)
    code=$?
    if [ "$code" -eq 2 ] && [ -n "$message" ]; then
        echo "OK   rejected $description: $message"
    else
        echo "FAIL $description: exit status $code, message \"$message\""
        status=1
    fi
}

reject "zero frames" FIFO 0 1:R
reject "65 frames" FIFO 65 1:R
reject "non-numeric frame count" FIFO three 1:R
reject "unknown policy" MRU 3 1:R
reject "lower-case policy" fifo 3 1:R
reject "empty sequence" FIFO 3
reject "page 1000" LRU 3 1000:R
reject "negative page" LRU 3 -1:R
reject "missing operation" OPT 3 7
reject "operation X" OPT 3 7:X
reject "lower-case operation" OPT 3 7:r
reject "missing page" CLOCK 3 :W
reject "trailing characters" CLOCK 3 7:RW
# shellcheck disable=SC2046
reject "257 references" FIFO 3 $(yes 1:R | head -n 257 | tr '\n' ' ')

if [ "$status" -eq 0 ]; then
    echo "All checks passed"
else
    echo "Some checks FAILED"
fi
exit "$status"
