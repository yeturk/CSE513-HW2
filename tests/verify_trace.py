#!/usr/bin/env python3
"""Independent checks on a trace produced by the replacement simulator.

The victim choice of FIFO, LRU and OPT is not reimplemented here; those are
checked by comparison with hand traces. The script re-derives the counters
from the rows alone and checks the rules that hold for every policy:

  * hits + faults = N and dirty writebacks <= evictions <= faults
  * resident pages never exceed capacity and never appear twice
  * a HIT happens exactly when the page was already resident
  * a fault uses an empty frame if one exists, otherwise replaces one page
  * a writeback happens exactly when the victim's dirty bit was 1
  * dirty bits follow the rules: loaded clean, W sets, R keeps, hit never clears
  * the summary counters and the cost formula match the rows

For a Clock trace it also checks every row against the Clock rule: starting
from the previous hand, reference bits of 1 are cleared until an empty frame
or a frame with bit 0 is reached; the page goes there; the hand ends one past
it; a hit only sets the bit and leaves the hand alone.

Optional arguments tie the trace to what was asked for:

  --policy P      the summary must name this policy
  --frames N      the summary must report this capacity
  --workload FILE the rows must be exactly these page:op tokens, in order
  --refs "..."    the same, with the tokens given directly
  --expected FILE compare with a hand trace and report the first differing
                  step; only the columns and rows present in FILE are compared
  --label TEXT    name to print instead of the trace path

Usage: verify_trace.py TRACE.csv [options]
"""
import argparse
import csv
import sys

COST_ACCESS, COST_INPUT, COST_OUTPUT = 1, 10000, 10000


def load(path):
    rows, summary = [], {}
    with open(path, newline="") as handle:
        lines = handle.read().splitlines()
    data = [line for line in lines if line and not line.startswith("#")]
    for line in lines:
        if line.startswith("#"):
            for item in line[1:].split():
                key, _, value = item.partition("=")
                summary[key] = value
    for row in csv.DictReader(data):
        rows.append(row)
    return rows, summary


def check_clock_row(row, slot, was_fault, previous_pages, previous_bits, previous_hand, capacity):
    """Returns (error or None, bits after, hand after) for one Clock row."""
    bits = row["reference_bits"].split()
    if len(bits) != capacity or any(bit not in ("0", "1") for bit in bits):
        return "reference bits must be one 0 or 1 per frame", previous_bits, previous_hand
    if not row["next_hand"].isdigit() or int(row["next_hand"]) >= capacity:
        return "next hand must be a frame index", bits, previous_hand
    hand = int(row["next_hand"])

    expected_bits = list(previous_bits)
    if was_fault:
        scan = previous_hand
        while previous_pages[scan] != "-" and expected_bits[scan] == "1":
            expected_bits[scan] = "0"
            scan = (scan + 1) % capacity
        expected_slot, expected_hand = scan, (scan + 1) % capacity
    else:
        expected_slot, expected_hand = slot, previous_hand
    expected_bits[expected_slot] = "1"

    error = None
    if slot != expected_slot:
        error = f"Clock should have used frame {expected_slot}, the trace used frame {slot}"
    elif bits != expected_bits:
        error = f"reference bits should be {' '.join(expected_bits)}"
    elif hand != expected_hand:
        error = f"next hand should be {expected_hand}"
    return error, bits, hand


def check(rows, summary, policy=None, frames=None, refs=None):
    errors = []

    def fail(step, message):
        errors.append(f"step {step}: {message}")

    if policy is not None and summary.get("policy") != policy:
        errors.append(f"trace is for policy {summary.get('policy')}, expected {policy}")
    if frames is not None and summary.get("frames") != str(frames):
        errors.append(f"trace is for {summary.get('frames')} frames, expected {frames}")
    if refs is not None:
        got = [f"{row['page']}:{row['op']}" for row in rows]
        if len(got) != len(refs):
            errors.append(f"trace has {len(got)} rows, the workload has {len(refs)} references")
        for index, (mine, theirs) in enumerate(zip(got, refs), start=1):
            if mine != theirs:
                errors.append(f"step {index}: trace shows {mine}, the workload has {theirs}")
                break

    capacity = int(summary["frames"])
    is_clock = summary.get("policy") == "CLOCK"
    previous_pages = ["-"] * capacity
    previous_dirty = ["-"] * capacity
    previous_bits = ["0"] * capacity
    previous_hand = 0
    hits = faults = evictions = writebacks = 0

    for index, row in enumerate(rows, start=1):
        step = row["step"]
        if int(step) != index:
            fail(step, f"expected step number {index}")
        pages = row["frames"].split()
        dirty = row["dirty_bits"].split()
        page, op = row["page"], row["op"]
        victim, wrote = row["victim"], row["dirty_writeback"] == "yes"

        if len(pages) != capacity or len(dirty) != capacity:
            fail(step, "frame list does not match the capacity")
            break
        resident = [p for p in pages if p != "-"]
        if len(resident) != len(set(resident)):
            fail(step, "a page appears in two frames")
        if page not in pages:
            fail(step, "referenced page is not resident after the access")
            break
        slot = pages.index(page)
        was_resident = page in previous_pages

        if row["result"] == "HIT":
            hits += 1
            if not was_resident:
                fail(step, "HIT reported for a page that was absent")
            if pages != previous_pages:
                fail(step, "a hit changed the frame contents")
            if victim != "-" or wrote:
                fail(step, "a hit reported a victim or a writeback")
            expected_bit = "1" if op == "W" else previous_dirty[slot]
        elif row["result"] == "FAULT":
            faults += 1
            if was_resident:
                fail(step, "FAULT reported for a page that was resident")
            changed = [i for i in range(capacity) if pages[i] != previous_pages[i]]
            if changed != [slot]:
                fail(step, "a fault must change exactly the frame that receives the page")
            had_empty = "-" in previous_pages
            if had_empty:
                if victim != "-":
                    fail(step, "victim reported although an empty frame existed")
                if previous_pages[slot] != "-":
                    fail(step, "an occupied frame was replaced while an empty frame existed")
                elif not is_clock and slot != previous_pages.index("-"):
                    fail(step, "the lowest-index empty frame was not used")
            else:
                evictions += 1
                if victim != previous_pages[slot]:
                    fail(step, "victim does not match the page that left the frame")
            victim_was_dirty = previous_dirty[slot] == "1"
            if wrote != (victim != "-" and victim_was_dirty):
                fail(step, "writeback flag does not match the victim's dirty bit")
            if wrote:
                writebacks += 1
            expected_bit = "1" if op == "W" else "0"
        else:
            fail(step, f"unknown result {row['result']}")
            break

        if dirty[slot] != expected_bit:
            fail(step, f"dirty bit of page {page} should be {expected_bit}")
        for i in range(capacity):
            if i != slot and dirty[i] != previous_dirty[i]:
                fail(step, f"dirty bit of frame {i} changed without an access")

        if is_clock:
            error, previous_bits, previous_hand = check_clock_row(
                row, slot, row["result"] == "FAULT", previous_pages, previous_bits, previous_hand, capacity
            )
            if error:
                fail(step, error)
        elif row["reference_bits"] != "-" or row["next_hand"] != "-":
            fail(step, "reference bits and hand must be '-' for a policy other than Clock")

        previous_pages, previous_dirty = pages, dirty

    n = len(rows)
    final_dirty = previous_dirty.count("1")
    total = n * COST_ACCESS + faults * COST_INPUT + writebacks * COST_OUTPUT
    derived = {
        "references": n,
        "hits": hits,
        "faults": faults,
        "evictions": evictions,
        "dirty_writebacks": writebacks,
        "final_resident_dirty": final_dirty,
        "total_us": total,
    }
    for key, value in derived.items():
        if int(summary.get(key, -1)) != value:
            errors.append(f"summary {key}={summary.get(key)} but the rows give {value}")
    if n and abs(float(summary.get("average_us", -1)) - total / n) > 0.0005:
        errors.append(f"summary average_us={summary.get('average_us')} but the rows give {total / n:.3f}")
    if hits + faults != n:
        errors.append("hits + faults != N")
    if not writebacks <= evictions <= faults:
        errors.append("expected dirty writebacks <= evictions <= faults")
    return errors, derived


def compare(rows, expected_rows):
    """Returns a description of the first differing step, or None."""
    for mine, theirs in zip(rows, expected_rows):
        differing = [key for key in theirs if mine.get(key) != theirs[key]]
        if differing:
            details = ", ".join(f"{key}: hand={theirs[key]!r} machine={mine.get(key)!r}" for key in differing)
            return f"first difference at step {theirs['step']}: {details}"
    if len(rows) < len(expected_rows):
        return f"machine trace has only {len(rows)} rows, hand trace has {len(expected_rows)}"
    return None


def main(argv):
    parser = argparse.ArgumentParser(description="Check a replacement-simulator trace.")
    parser.add_argument("trace")
    parser.add_argument("--policy")
    parser.add_argument("--frames", type=int)
    parser.add_argument("--workload", help="file with the page:op tokens that were run")
    parser.add_argument("--refs", help="the page:op tokens that were run, in one string")
    parser.add_argument("--expected", action="append", default=[], help="hand trace to compare with")
    parser.add_argument("--label", help="name to print instead of the trace path")
    args = parser.parse_args(argv[1:])

    refs = None
    if args.workload:
        with open(args.workload) as handle:
            refs = handle.read().split()
    elif args.refs is not None:
        refs = args.refs.split()

    rows, summary = load(args.trace)
    errors, derived = check(rows, summary, args.policy, args.frames, refs)
    label = args.label or args.trace
    notes = []
    for path in args.expected:
        expected_rows, _ = load(path)
        name = path.replace("\\", "/").split("/")[-1]
        kind = "instructor's trace" if name.startswith("lecture-") else "hand trace"
        difference = compare(rows, expected_rows)
        if difference:
            errors.append(f"differs from the {kind} ({name}): {difference}")
        else:
            notes.append(f"{kind} {len(expected_rows)}/{len(expected_rows)} steps")
    if errors:
        print(f"FAIL  {label}")
        for error in errors:
            print(f"        {error}")
        return 1
    counters = (
        f"hits={derived['hits']:<3} faults={derived['faults']:<3} "
        f"evictions={derived['evictions']:<3} writebacks={derived['dirty_writebacks']:<3}"
    )
    print(f"PASS  {label:<22} {counters}  {', '.join(notes) or 'invariants only'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
