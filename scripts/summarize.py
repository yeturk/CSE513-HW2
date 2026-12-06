#!/usr/bin/env python3
"""Prints one summary row per CSV trace, read from its two '#' lines.

Usage: summarize.py TRACE.csv [TRACE.csv ...]
"""
import sys

COLUMNS = [
    ("Run", "{:<16}"),
    ("Policy", "{:<6}"),
    ("Frames", "{:>6}"),
    ("N", "{:>4}"),
    ("Hits", "{:>5}"),
    ("Faults", "{:>6}"),
    ("Evictions", "{:>9}"),
    ("Writebacks", "{:>10}"),
    ("Final dirty", "{:>11}"),
    ("Total (us)", "{:>11}"),
    ("Average (us)", "{:>13}"),
]


def summary_of(path):
    values = {}
    with open(path) as handle:
        for line in handle:
            if line.startswith("#"):
                for item in line[1:].split():
                    key, _, value = item.partition("=")
                    values[key] = value
    return values


def main(paths):
    print("  ".join(form.format(name) for name, form in COLUMNS))
    for path in paths:
        v = summary_of(path)
        name = path.replace("\\", "/").split("/")[-1].removesuffix(".csv")
        run = name.rsplit("-", 2)[0]  # A-FIFO-3 -> A, D-rejected-LRU-2 -> D-rejected
        cells = [
            run,
            v["policy"],
            v["frames"],
            v["references"],
            v["hits"],
            v["faults"],
            v["evictions"],
            v["dirty_writebacks"],
            v["final_resident_dirty"],
            f"{int(v['total_us']):,}",
            f"{float(v['average_us']):,.3f}",
        ]
        print("  ".join(form.format(cell) for (_, form), cell in zip(COLUMNS, cells)))


if __name__ == "__main__":
    main(sys.argv[1:])
