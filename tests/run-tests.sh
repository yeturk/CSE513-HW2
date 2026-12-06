#!/bin/sh
# Runs every check and prints one PASS or FAIL line per check, in five groups.
# Run from the repository root with `make test`.
set -u

passed=0
failed=0
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

count() {
    if [ "$1" -eq 0 ]; then
        passed=$((passed + 1))
    else
        failed=$((failed + 1))
    fi
}

section() {
    printf '\n%s\n' "$1"
    printf '%s\n' "$1" | sed 's/./-/g'
}

# verify LABEL TRACE POLICY FRAMES WORKLOAD-FILE [EXPECTED ...]
# Checks the model invariants, that the trace is for this policy, capacity
# and workload, and that it agrees with each expected file.
verify() {
    label=$1 trace=$2 policy=$3 frames=$4 workload=$5
    shift 5
    set -- "$trace" --label "$label" --policy "$policy" --frames "$frames" --workload "$workload" \
        $(for expected in "$@"; do printf -- '--expected %s ' "$expected"; done)
    python3 tests/verify_trace.py "$@"
    count $?
}

# reject DESCRIPTION ARGUMENTS...: the simulator must refuse these arguments
# with exit status 2 and an explanation.
reject() {
    description=$1
    shift
    message=$(./bin/replacement "$@" 2>&1 >/dev/null)
    code=$?
    if [ "$code" -eq 2 ] && [ -n "$message" ]; then
        printf 'PASS  %-24s %s\n' "$description" "$message"
        count 0
    else
        printf 'FAIL  %-24s exit status %s, message "%s"\n' "$description" "$code" "$message"
        count 1
    fi
}

section "1. Required runs (Section 3): machine trace against hand trace"
for policy in FIFO LRU OPT CLOCK; do
    verify "A  $policy, 3 frames" "traces/A-$policy-3.csv" "$policy" 3 workloads/A.txt \
        "tests/expected/A-$policy-3.first8.csv" "tests/expected/lecture-A-$policy-3.csv"
done
verify "B  FIFO, 3 frames" traces/B-FIFO-3.csv FIFO 3 workloads/B.txt tests/expected/B-FIFO-3.csv
verify "B  FIFO, 4 frames" traces/B-FIFO-4.csv FIFO 4 workloads/B.txt tests/expected/B-FIFO-4.csv

section "2. Own tests (Section 4): every step calculated by hand"
verify "C  FIFO, 2 frames" traces/C-FIFO-2.csv FIFO 2 workloads/C-dirty-state.txt tests/expected/C-FIFO-2.csv
for policy in FIFO LRU OPT CLOCK; do
    verify "D  $policy, 2 frames" "traces/D-$policy-2.csv" "$policy" 2 workloads/D-cost-comparison.txt \
        "tests/expected/D-$policy-2.csv"
done
for policy in FIFO LRU; do
    verify "D-rejected  $policy, 2" "traces/D-rejected-$policy-2.csv" "$policy" 2 workloads/D-rejected.txt
done
for policy in FIFO OPT; do
    verify "E  $policy, 3 frames" "traces/E-$policy-3.csv" "$policy" 3 workloads/E-opt-not-cheapest.txt
done

section "3. Regression cases"
# OPT breaks a tie between never-used-again pages by lowest frame index,
# whether or not that frame is dirty.
echo "1:R 2:W 3:R" > "$scratch/tie-clean.txt"
echo "1:W 2:R 3:R" > "$scratch/tie-dirty.txt"
./bin/replacement --csv OPT 2 1:R 2:W 3:R > "$scratch/tie-clean.csv"
./bin/replacement --csv OPT 2 1:W 2:R 3:R > "$scratch/tie-dirty.csv"
verify "OPT tie, clean frame 0" "$scratch/tie-clean.csv" OPT 2 "$scratch/tie-clean.txt" \
    tests/expected/tie-OPT-2-clean-first.csv
verify "OPT tie, dirty frame 0" "$scratch/tie-dirty.csv" OPT 2 "$scratch/tie-dirty.txt" \
    tests/expected/tie-OPT-2-dirty-first.csv

# The largest accepted input with all 64 frames filled and reused: 256
# distinct pages, all written. Every policy must take 256 faults, evict 192
# pages, write all 192 back and finish with 64 dirty resident pages.
seq 0 255 | sed 's/$/:W/' | tr '\n' ' ' > "$scratch/full.txt"
want="references=256 hits=0 faults=256 evictions=192 dirty_writebacks=192 final_resident_dirty=64"
for policy in FIFO LRU OPT CLOCK; do
    # shellcheck disable=SC2046
    ./bin/replacement --csv "$policy" 64 $(cat "$scratch/full.txt") > "$scratch/full-$policy.csv"
    verify "64 frames x 256, $policy" "$scratch/full-$policy.csv" "$policy" 64 "$scratch/full.txt"
    if grep -q "$want" "$scratch/full-$policy.csv" && grep -q "total_us=4480256 " "$scratch/full-$policy.csv"; then
        printf 'PASS  %-22s final dirty=64, total=4480256 us, as calculated by hand\n' "64 frames x 256, $policy"
        count 0
    else
        printf 'FAIL  %-22s summary differs from the hand calculation\n' "64 frames x 256, $policy"
        count 1
    fi
done

section "4. Invalid input is rejected with an explanation"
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
reject "unknown option" --xml FIFO 3 1:R
# shellcheck disable=SC2046
reject "257 references" FIFO 3 $(yes 1:R | head -n 257 | tr '\n' ' ')

section "5. Randomized invariant check"
python3 tests/fuzz_invariants.py
count $?

printf '\nResult: %s checks passed, %s failed\n' "$passed" "$failed"
[ "$failed" -eq 0 ]
