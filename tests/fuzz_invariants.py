#!/usr/bin/env python3
"""Runs the simulator on many pseudo-random workloads and checks invariants.

The workloads come from a fixed seed, so every run tests the same inputs.
For each workload and each policy the trace goes through the same
checks as tests/verify_trace.py, including that the trace belongs to the
requested policy, capacity and workload and, for Clock, that every row
follows the Clock rule. Three properties that compare runs are checked too:

  * OPT never takes more faults than FIFO, LRU or Clock on the same input
  * LRU faults do not increase when one frame is added (stack property)
  * OPT faults do not increase when one frame is added

FIFO and Clock are deliberately not held to the last two: Belady's anomaly
shows that FIFO may fault more with more frames.

Usage: fuzz_invariants.py [workloads] [seed]   (defaults: 300 and 513)
"""
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_trace import check, load  # noqa: E402

BINARY = os.environ.get("REPLACEMENT_BIN", "./bin/replacement")
POLICIES = ["FIFO", "LRU", "OPT", "CLOCK"]


def run(policy, frames, tokens, scratch):
    result = subprocess.run([BINARY, policy, str(frames)] + tokens, capture_output=True, text=True)
    if result.returncode != 0:
        return None, [f"exit status {result.returncode}: {result.stderr.strip()}"]
    with open(scratch, "w", newline="") as handle:
        handle.write(result.stdout)
    rows, summary = load(scratch)
    errors, derived = check(rows, summary, policy, frames, tokens)
    return derived, errors


def main(argv):
    count = int(argv[1]) if len(argv) > 1 else 300
    seed = int(argv[2]) if len(argv) > 2 else 513
    rng = random.Random(seed)
    failures = runs = 0
    belady_cases = 0

    with tempfile.TemporaryDirectory() as folder:
        scratch = os.path.join(folder, "trace.csv")
        for _ in range(count):
            frames = rng.randint(1, 6)
            length = rng.randint(1, 40)
            distinct = rng.randint(1, 9)
            pages = rng.sample(range(0, 1000), distinct)
            write_share = rng.choice([0.0, 0.2, 0.5, 1.0])
            tokens = [
                f"{rng.choice(pages)}:{'W' if rng.random() < write_share else 'R'}" for _ in range(length)
            ]
            label = f"frames={frames} workload={' '.join(tokens)}"

            faults = {}
            for policy in POLICIES:
                for capacity in (frames, frames + 1):
                    derived, errors = run(policy, capacity, tokens, scratch)
                    runs += 1
                    if errors:
                        failures += 1
                        print(f"FAIL {policy} capacity={capacity} {label}")
                        for error in errors[:5]:
                            print(f"  {error}")
                        continue
                    faults[policy, capacity] = derived["faults"]

            for capacity in (frames, frames + 1):
                for policy in ("FIFO", "LRU", "CLOCK"):
                    if (policy, capacity) in faults and ("OPT", capacity) in faults:
                        if faults["OPT", capacity] > faults[policy, capacity]:
                            failures += 1
                            print(f"FAIL OPT has more faults than {policy} at capacity={capacity} {label}")
            for policy in ("LRU", "OPT"):
                if (policy, frames) in faults and (policy, frames + 1) in faults:
                    if faults[policy, frames + 1] > faults[policy, frames]:
                        failures += 1
                        print(f"FAIL {policy} faults increased with one more frame: {label}")
            if faults.get(("FIFO", frames + 1), 0) > faults.get(("FIFO", frames), 0):
                belady_cases += 1

    print(f"{count} workloads, {runs} simulator runs, seed {seed}: {failures} failures")
    print(f"FIFO took more faults with one extra frame in {belady_cases} of the workloads (allowed)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
