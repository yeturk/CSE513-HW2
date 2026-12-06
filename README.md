# CSE513 Assignment 2: Virtual Memory

A page-replacement simulator with read/write state (FIFO, LRU, OPT, Clock), the hand traces it
was checked against, and the Ubuntu observations for the two supplied programs.

The report (PDF, submitted on Teams) contains the six address cases, the hand traces, the
summary tables, the analysis and the AI-use statement. This repository holds the source, the
complete traces and the raw experiment logs.

## Requirements

- Ubuntu, or another Linux with a POSIX shell. Developed on Ubuntu 26.04.1 under WSL2.
- A C11 compiler available as `cc` (gcc 15.2 was used) and `make`.
- `python3` (standard library only), needed for `make test` and `make summary`, not for the
  simulator itself.

No network access, account or paid service is needed.

## Build and run

```sh
make                # builds bin/replacement, bin/first-touch and bin/cow-observe
make test           # regenerates all traces and runs every check
make summary        # prints the summary tables of all runs
```

Run the simulator directly:

```sh
./bin/replacement LRU 3 7:R 0:W 1:R 2:W 0:R 3:R 0:W 4:R
./bin/replacement CLOCK 3 $(cat workloads/A.txt)
./bin/replacement --csv FIFO 4 $(cat workloads/B.txt)
```

Usage: `replacement [--csv] FIFO|LRU|OPT|CLOCK frames page:op [page:op ...]`

## Input format

| Argument | Accepted values |
|---|---|
| Policy | `FIFO`, `LRU`, `OPT` or `CLOCK`, in upper case |
| Frames | An integer from 1 to 64 |
| References | 1 to 256 tokens of the form `page:op`; page is 0 to 999, op is `R` or `W` |

Anything else is rejected with an explanation on standard error and exit status 2, for example
`Invalid input: page number must be an integer from 0 to 999 (got "1000:R")`.

## Output

By default the simulator prints a table: one row per reference with the step, the reference,
hit or fault, the victim, whether a dirty writeback happened and all frames after the access.
A `*` after a page number marks a dirty page and `-` is an empty frame. Clock adds the
reference bits and the next hand position. A summary and the cost calculation follow:

```
Step  Ref    Result  Victim  Writeback  Frames
   1    7:R  FAULT   -       no           7    -    -
   2    0:W  FAULT   -       no           7    0*   -
   ...
Summary
  References, Hits, Faults, Evictions, Dirty writebacks, Dirty pages resident
Cost model: m = 1 us per reference, Tin = 10000 us per page input, Tout = 10000 us per dirty writeback
  Total   = N x 1 + F x 10000 + D x 10000
  Average = Total / N
```

With `--csv` the same information is printed as CSV, with dirty bits in their own column,
followed by two summary lines that start with `#`. The tests read this form.

## What `make test` checks

It prints one `PASS` or `FAIL` line per check and a final count (41 checks).

1. The six required runs agree with the hand traces (first eight steps of A, all of B) and
   workload A agrees with the instructor's worked traces for all twenty steps.
2. The own tests C and D agree with their hand traces at every step.
3. Regression cases: the OPT tie-break, and 64 full frames with 256 references.
4. Fifteen kinds of invalid input are rejected.
5. 300 seeded random workloads, four policies, two capacities each.

Every trace also passes `tests/verify_trace.py`, which re-derives the counters from the rows
and checks: hits + faults = N; dirty writebacks <= evictions <= faults; no page resident twice
and never more pages than frames; dirty-bit transitions; the writeback flag against the
victim's dirty bit; the cost formula; and, for Clock, the reference bits and hand of each row.

## Files

| Path | Contents |
|---|---|
| `src/replacement.c` | The extended simulator (my work, based on the supplied file) |
| `supplied/replacement.c` | Supplied starter, unmodified |
| `supplied/first-touch.c`, `supplied/cow-observe.c` | Supplied observation programs, unmodified |
| `workloads/` | Workloads A and B from the assignment; C, D, D-rejected and E are mine |
| `traces/NAME.csv`, `traces/NAME.txt` | Complete machine traces, as CSV and as tables |
| `traces/summary.txt` | Summary table of all runs |
| `tests/expected/` | Hand traces in CSV form; `lecture-A-*.csv` are transcribed from the Week 6 reading |
| `tests/verify_trace.py` | Policy-independent trace checker |
| `tests/fuzz_invariants.py` | Seeded randomized check |
| `tests/run-tests.sh` | The whole test run |
| `scripts/run-required.sh`, `scripts/run-own-tests.sh` | Produce the traces |
| `scripts/summarize.py` | Prints the summary table |
| `scripts/record-environment.sh`, `scripts/run-observations.sh` | Section 5 environment record and runs |
| `scripts/build-report.py` | Builds the report from the files above |
| `logs/` | Raw Section 5 output: environment, compile log, three runs of each program |
| `docs/hand-traces.md` | Hand traces for workloads A and B |
| `docs/own-tests.md` | Own tests C and D, the rejected first design, example E |
| `docs/ubuntu-observations.md` | Section 5 predictions, observations and interpretation |
| `docs/ai-use.md` | AI assistance record |

## Supplied, reused and added code

- `supplied/` holds the three programs from the Week 6 reading exactly as downloaded.
- `src/replacement.c` reuses from the supplied `replacement.c` the four victim rules (FIFO by
  load time, LRU by last use, OPT by farthest next use with lowest-index ties, Clock with a hand
  that clears reference bits) and the idea of one CSV row per reference.
- Added: `page:op` input and its validation, the dirty bit, eviction and writeback counters,
  final dirty count, the cost model, the table output, internal state checks. The supplied
  program's default sequence for an empty argument list was removed because the assignment
  requires a nonempty sequence.
- The test scripts and documents are new. No other third-party code is used.

The order of work is visible in the Git history: the hand traces were committed before the
simulator, the own-test expectations before the simulator was run on them, and the Section 5
predictions before the two programs were executed.

## Section 5 observations

`logs/` already contains the recorded runs. To repeat them on another machine:

```sh
sh scripts/record-environment.sh   # writes logs/environment.txt
sh scripts/run-observations.sh     # compiles and runs each program three times
```

Both scripts overwrite the files in `logs/`. Neither changes a kernel setting.

## Building the report

```sh
python3 scripts/build-report.py
```

The script reads the hand traces, the machine traces and the logs, stops if a machine trace
differs from its hand trace, and writes `output/CSE513-HW2-report.html`. If Microsoft Edge or
Chrome is installed it also prints the HTML to PDF; otherwise open the HTML file and print it.
The student's name and number are read from `.submission/metadata.json`, which is not in the
repository.

## Known limitations

- This is a deterministic teaching model, not a model of Linux. It has one process, no
  prefetching, sharing, pinning or background writeback, and fixed costs. Its times are
  consequences of the cost formula, not measurements.
- Dirty pages still resident at the end are counted but not flushed, as the assignment
  specifies. Two runs that end in different dirty states are therefore not fully comparable
  by total time alone (see the rejected design in `docs/own-tests.md`).
- Input is strict: lower-case policy names or operations are rejected, and a number may have
  at most four digits, so `00001` is rejected although it equals 1.
- References are command-line arguments. There is no file or standard-input reader; use
  `$(cat workloads/A.txt)`.
- With many frames the table is wide (five characters per frame).
- `tests/verify_trace.py` does not re-implement FIFO, LRU or OPT victim selection. Those
  rules are checked only by the hand traces, the instructor's traces and the regression cases.
  The randomized check tests consistency, not that the right victim was chosen.
- The scripts need a POSIX shell; they were run only on Ubuntu under WSL2.
- gcc 15 prints three `-Wmisleading-indentation` warnings for the supplied `first-touch.c`.
  The file was left unmodified.
