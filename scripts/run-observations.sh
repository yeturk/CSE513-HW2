#!/bin/sh
# Section 5: compiles the two supplied observation programs with the exact
# flags from the assignment and runs each three times as a fresh process.
# Raw output goes to logs/ and is never edited afterwards.
# Run from the repository root, after scripts/record-environment.sh.
set -u
mkdir -p logs bin

{
    echo "# Compiled $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
    for program in first-touch cow-observe; do
        echo "\$ cc -std=c11 -O2 -Wall -Wextra supplied/$program.c -o bin/$program"
        cc -std=c11 -O2 -Wall -Wextra "supplied/$program.c" -o "bin/$program" 2>&1
        echo "exit status: $?"
        echo
    done
} > logs/compile.txt

for program in first-touch cow-observe; do
    for run in 1 2 3; do
        log="logs/$program-run$run.txt"
        {
            echo "# $(date -u '+%Y-%m-%d %H:%M:%S UTC')  \$ ./bin/$program"
            "./bin/$program" 2>&1
            echo "# exit status: $?"
        } > "$log"
        cat "$log"
        echo
    done
done
