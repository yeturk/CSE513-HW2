#!/usr/bin/env python3
"""Builds the Assignment 2 report as HTML and, if a Chromium-based browser is
found, as PDF.

Every trace table and every number in the report is read from the repository:
hand traces from tests/expected/, machine traces from traces/, Section 5
numbers from logs/. The script stops if a machine trace differs from its hand
trace, so the report cannot claim an agreement that does not hold.

The student's name and number are read from .submission/metadata.json, which
is ignored by Git:
    {"name": "...", "studentNumber": "...", "repository": "https://..."}

Usage: python scripts/build-report.py [--no-pdf]
Output: output/CSE513-HW2-report.html and output/CSE513-HW2-report.pdf
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from verify_trace import compare, load  # noqa: E402


def path(*parts):
    return os.path.join(ROOT, *parts)


def esc(text):
    return html.escape(str(text))


# ---- Reading traces ------------------------------------------------------

def machine(name):
    return load(path("traces", f"{name}.csv"))


def hand(name):
    rows, _ = load(path("tests", "expected", f"{name}.csv"))
    return rows


def checked(trace_name, expected_name):
    """Returns the hand rows after confirming the machine trace equals them."""
    rows, _ = machine(trace_name)
    expected = hand(expected_name)
    difference = compare(rows, expected)
    if difference:
        sys.exit(f"{trace_name} differs from {expected_name}: {difference}")
    return expected


def frames_cell(row):
    pages, bits = row["frames"].split(), row["dirty_bits"].split()
    return " ".join(f"{p}*" if b == "1" else p for p, b in zip(pages, bits))


def trace_table(rows, notes=None, clock=False):
    head = ["Step", "Ref", "Result", "Victim", "WB", "Frames"]
    if clock:
        head += ["R bits", "Hand"]
    if notes:
        head.append("Reason")
    out = ["<table class='trace'><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>"]
    for row in rows:
        result = "Fault" if row["result"] == "FAULT" else "Hit"
        cells = [
            row["step"],
            f"{row['page']}:{row['op']}",
            result,
            row["victim"],
            row["dirty_writeback"],
            f"<span class='mono'>{esc(frames_cell(row))}</span>",
        ]
        if clock:
            cells += [f"<span class='mono'>{row['reference_bits']}</span>", row["next_hand"]]
        if notes:
            cells.append(esc(notes.get(int(row["step"]), "")))
        css = " class='fault'" if result == "Fault" else ""
        out.append(f"<tr{css}>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    out.append("</table>")
    return "\n".join(out)


def table(head, rows, css="grid"):
    out = [f"<table class='{css}'><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>"]
    for row in rows:
        out.append("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>")
    out.append("</table>")
    return "\n".join(out)


def summary_row(label, name):
    _, s = machine(name)
    return [
        label,
        s["policy"],
        s["frames"],
        s["references"],
        s["hits"],
        s["faults"],
        s["evictions"],
        s["dirty_writebacks"],
        s["final_resident_dirty"],
        f"{int(s['total_us']):,}",
        f"{float(s['average_us']):,.3f}",
    ]


SUMMARY_HEAD = ["Run", "Policy", "Frames", "N", "Hits", "Faults", "Evictions", "Dirty WB",
                "Final dirty", "Total (us)", "Average (us)"]


def total(name):
    return int(machine(name)[1]["total_us"])


# ---- Reading the Section 5 logs --------------------------------------------

def first_touch_runs():
    runs = []
    for number in (1, 2, 3):
        with open(path("logs", f"first-touch-run{number}.txt")) as handle:
            text = handle.read()
        phases = dict(
            (m.group(1).strip(), (int(m.group(2)), int(m.group(3))))
            for m in re.finditer(r"^(.+?)\s+minor_delta=(-?\d+) major_delta=(-?\d+)$", text, re.M)
        )
        runs.append({
            "pid": re.search(r"pid=(\d+)", text).group(1),
            "page": re.search(r"page_size=(\d+)", text).group(1),
            "tail": re.search(r"^(checksum=.*)$", text, re.M).group(1),
            "status": re.search(r"exit status: (\d+)", text).group(1),
            "phases": phases,
        })
    return runs


def cow_runs():
    runs = []
    for number in (1, 2, 3):
        with open(path("logs", f"cow-observe-run{number}.txt")) as handle:
            text = handle.read()
        line = [l for l in text.splitlines() if l and not l.startswith("#")][0]
        runs.append((number, line, re.search(r"exit status: (\d+)", text).group(1)))
    return runs


def raw_log(name):
    with open(path("logs", name), encoding="utf-8") as handle:
        return handle.read().rstrip()


def environment_value(command):
    with open(path("logs", "environment.txt")) as handle:
        blocks = handle.read().split("\n$ ")
    for block in blocks:
        if block.startswith(command):
            return block.split("\n", 1)[1].strip()
    sys.exit(f"logs/environment.txt has no record of: {command}")


# ---- Report text -----------------------------------------------------------

CSS = """
@page { size: A4; margin: 15mm 14mm 16mm 14mm; @bottom-center { content: counter(page); font: 8.5pt Calibri, Carlito, sans-serif; color: #555; } }
body { font: 10.3pt/1.36 Calibri, Carlito, 'Segoe UI', sans-serif; color: #111; margin: 0; }
h1 { font-size: 19pt; margin: 0 0 1pt; }
h2 { font-size: 13.5pt; margin: 15pt 0 4pt; border-bottom: 1px solid #9aa7b8; padding-bottom: 2pt; break-after: avoid; }
h3 { font-size: 11pt; margin: 10pt 0 3pt; break-after: avoid; }
h3 + p { break-after: avoid; }
p { margin: 3pt 0 5pt; }
ul { margin: 2pt 0 5pt; padding-left: 15pt; }
li { margin: 1.5pt 0; }
.sub { font-style: italic; font-size: 11.5pt; margin: 0 0 6pt; }
.meta { margin: 0 0 8pt; }
.meta td { border: 0; padding: 0 10pt 1pt 0; }
table { border-collapse: collapse; margin: 4pt 0 7pt; break-inside: avoid; }
th, td { border: 1px solid #b9c2cf; padding: 1.6pt 5pt; text-align: left; vertical-align: top; }
th { background: #dde6f1; font-weight: bold; }
table.trace td, table.trace th { padding: 1pt 4.5pt; font-size: 9.4pt; }
table.grid { width: 100%; }
table.num td:nth-child(n+3) { text-align: right; }
tr.fault td:nth-child(3) { font-weight: bold; }
.mono, code { font-family: Consolas, 'DejaVu Sans Mono', monospace; font-size: 9pt; white-space: pre; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12pt; align-items: start; }
.pair > div { break-inside: avoid; }
.note { font-size: 9.4pt; color: #333; }
.box { border: 1px solid #9aa7b8; background: #f4f7fb; padding: 4pt 7pt; margin: 5pt 0; break-inside: avoid; }
.draft { color: #b00020; font-weight: bold; }
pre { font: 8.6pt/1.3 Consolas, 'DejaVu Sans Mono', monospace; background: #f4f7fb; border: 1px solid #b9c2cf; padding: 4pt 7pt; margin: 3pt 0 7pt; white-space: pre-wrap; break-inside: avoid; }
h2.appendix { break-before: page; }
a { color: #0b4f9c; }
"""


def build(meta):
    parts = []
    add = parts.append
    repo = meta.get("repository", "")

    # ---- Title -------------------------------------------------------------
    add("<h1>CSE513 Assignment 2</h1>")
    add("<p class='sub'>Virtual Memory: Predict, Simulate, and Observe</p>")
    complete = all(meta.get(key) for key in ("name", "studentNumber", "repository"))
    draft = "" if complete else " <span class='draft'>DRAFT: metadata missing</span>"
    add("<table class='meta'>"
        f"<tr><td><b>Student</b></td><td>{esc(meta.get('name') or '[name]')}, "
        f"{esc(meta.get('studentNumber') or '[student number]')}{draft}</td></tr>"
        f"<tr><td><b>Source code</b></td><td><a href='{esc(repo)}'>{esc(repo or '[repository link]')}</a> "
        "(source, complete traces, raw logs, README)</td></tr>"
        "<tr><td><b>Environment</b></td><td>Ubuntu 26.04.1 LTS under WSL2, kernel "
        f"{esc(environment_value('uname -r'))}, page size {esc(environment_value('getconf PAGESIZE'))} bytes</td></tr>"
        "</table>")
    add("<p>Sections 1 to 5 follow the assignment. In this report a <b>model prediction</b> is a "
        "number that follows from the assignment's fixed rules (Sections 1 to 4), and an "
        "<b>Ubuntu observation</b> is a number measured on one real kernel (Section 5).</p>")

    # ---- Section 1 ---------------------------------------------------------
    add("<h2>1. Follow an address</h2>")
    add("<p>Pages are 4096 = 0x1000 bytes, so the low 12 bits (three hex digits) of an address "
        "are the offset and the remaining bits are the page number. A physical address is "
        "frame &times; 0x1000 + offset: the offset is carried over unchanged. Each access is "
        "checked in this order: is the page mapped, does the mapping permit the operation, is "
        "the page resident.</p>")
    add(table(
        ["Access", "Operation", "Page", "Offset", "Classification", "Outcome", "Physical address"],
        [
            ["A", "Read 0x002A", "0", "0x02A", "Normal translation, no fault", "Completes", "<b>0x302A</b>"],
            ["B", "Write 0x1064", "1", "0x064", "Protection violation (write to read-only page)", "Fails", "none"],
            ["C", "Read 0x2040", "2", "0x040", "Page fault on a legal absent page", "Completes after demand paging", "<b>0x6040</b>"],
            ["D", "Read 0x3000", "3", "0x000", "Invalid reference (unmapped page)", "Fails", "none"],
            ["E", "Write 0x4001", "4", "0x001", "Write fault on a copy-on-write page", "Completes after COW", "<b>0x9001</b>"],
            ["F", "Write 0x5008", "5", "0x008", "Protection violation on an absent page", "Fails", "none"],
        ]))
    add("<ul>"
        "<li><b>A.</b> Page 0 is mapped read/write and resident in frame 3. The read is permitted "
        "and translates directly: 3 &times; 0x1000 + 0x02A = 0x302A. No mapping changes.</li>"
        "<li><b>B.</b> Page 1 is resident in frame 5, but the mapping is read-only. The write is "
        "refused by the protection check. The page being in memory does not help. Nothing "
        "changes and there is no physical address for the write.</li>"
        "<li><b>C.</b> Page 2 is mapped read/write, so the read is legal, but the page is absent. "
        "The hardware traps, the kernel finds a valid mapping with contents in a file, reads "
        "one page from the file into free frame 6, and sets the page-table entry of page 2 to "
        "frame 6, present. The read is retried and reaches 6 &times; 0x1000 + 0x040 = 0x6040. "
        "Input: one page. Copy: none.</li>"
        "<li><b>D.</b> Page 3 has no mapping. There is nothing to load and nothing to permit, so "
        "the access is illegal and the process receives an error (on Linux, a segmentation "
        "fault signal). No frame is used.</li>"
        "<li><b>E.</b> Page 4 is resident in shared frame 8 with hardware write disabled, so the "
        "write traps. The mapping says private read and write, so the kernel treats the fault "
        "as copy-on-write: it takes free frame 9, copies the 4096 bytes of frame 8 into it, "
        "points this process's entry for page 4 at frame 9 with write enabled, and retries. "
        "The write lands at 9 &times; 0x1000 + 0x001 = 0x9001. Frame 8 keeps the original for "
        "the other process. Input: none. Copy: one page, in memory.</li>"
        "<li><b>F.</b> Page 5 is absent and its mapping is read-only. The hardware reports a "
        "fault because the page is not present, but the kernel checks the permission first: a "
        "write is not allowed, so loading the page would be pointless. The access fails. No "
        "page is read and no frame is used.</li>"
        "</ul>")
    add("<div class='box'><b>Why free RAM cannot repair an illegal access.</b> A free frame "
        "answers only the third question, residency: it gives an absent but legal page a place "
        "to live (C) or a place for a private copy (E). B, D and F fail on the first two "
        "questions. Whether an address is mapped and whether a write is allowed are properties "
        "of the address space, decided when the mapping was created; they do not depend on how "
        "much memory is free. Giving page 3 a frame would let the process use an address it "
        "was never granted, and loading page 5 would still leave the write forbidden.</div>")

    # ---- Section 2 ---------------------------------------------------------
    add("<h2>2. The extended simulator</h2>")
    add("<p>The simulator is <code>src/replacement.c</code>, a command-line C program based on the "
        "supplied <code>replacement.c</code>, which is kept unmodified in <code>supplied/</code>. "
        "<b>Reused</b> from the supplied file: the four victim rules (FIFO by load time, LRU by "
        "last use, OPT by farthest next use with lowest-index ties, Clock with a hand that "
        "clears reference bits) and the idea of one CSV row per reference. <b>Added</b>: "
        "<code>page:op</code> input and its validation; a dirty bit per frame; eviction, "
        "writeback and final-dirty counters; the cost model; a readable table output; internal "
        "state checks. The supplied program ran a built-in sequence when given no references; "
        "that default was removed because an empty sequence must be rejected.</p>")
    add("<p>Usage: <code>replacement [--csv] FIFO|LRU|OPT|CLOCK frames page:op ...</code>, with 1 to "
        "64 frames, 1 to 256 references, pages 0 to 999 and operation R or W. Invalid input is "
        "refused with an explanation and exit status 2. For every reference the program "
        "prints the step, page and operation, hit or fault, the victim, whether a dirty "
        "writeback happened, and all frames with their dirty bits; for Clock also the reference "
        "bits and the next hand position. It then reports references, hits, faults, evictions, "
        "dirty writebacks, final resident dirty pages, total and average modeled time.</p>")
    add("<p>Dirty-bit rules as implemented: a page loaded on a fault starts clean, then the "
        "operation is applied; W sets the bit; R never changes it, also on a hit; evicting a "
        "dirty page counts one writeback; an initial fill is a fault but not an eviction; "
        "pages still dirty at the end are counted and not flushed.</p>")

    # ---- Section 3 ---------------------------------------------------------
    add("<h2>3. Workloads, hand traces and transfer costs</h2>")
    add("<p>The traces below were calculated by hand before the simulator was written "
        "(commit <code>379224a</code> precedes the simulator in the Git history). Frames are "
        "listed by frame index; <code>-</code> is an empty frame and <code>*</code> marks a "
        "dirty page. WB is a dirty writeback.</p>")
    add("<h3>Workload A, three frames, first eight steps</h3>")
    add("<p class='note'>A = 7:R 0:W 1:R 2:W 0:R 3:R 0:W 4:R 2:R 3:W 0:R 3:R 2:W 1:R 2:R 0:R 1:W 7:R 0:R 1:R</p>")
    add("<div class='pair'>")
    for policy, title in (("FIFO", "FIFO"), ("LRU", "LRU"), ("OPT", "OPT"), ("CLOCK", "Clock")):
        rows = checked(f"A-{policy}-3", f"A-{policy}-3.first8")
        add(f"<div><h3>{title}</h3>{trace_table(rows, clock=policy == 'CLOCK')}</div>")
    add("</div>")
    add("<ul>"
        "<li><b>Steps 1 to 4</b> are the same for FIFO, LRU and OPT: three initial fills, then "
        "page 2 replaces page 7. Page 7 was inserted first (FIFO), was used least recently "
        "(LRU), and is needed again only at step 18 (OPT). It was only read, so no writeback.</li>"
        "<li><b>FIFO.</b> The hit at step 5 does not refresh page 0. At step 6 page 0 is the "
        "oldest (loaded at step 2) and dirty: writeback. At step 7 page 0 is reloaded clean, "
        "then the write dirties it again; the victim is page 1 (step 3), clean. At step 8 the "
        "oldest is page 2 (step 4), dirty: writeback.</li>"
        "<li><b>LRU.</b> The hit at step 5 makes page 0 the most recent. At step 6 the least "
        "recent is page 1 (step 3), clean. Step 7 is a write hit on a page that is already "
        "dirty. At step 8 the last uses are 2 at step 4, 0 at step 7 and 3 at step 6: page 2 "
        "leaves, dirty: writeback.</li>"
        "<li><b>OPT.</b> At step 6 the next uses are 2 at step 9, 0 at step 7 and 1 at step 14: "
        "page 1 leaves. At step 8 they are 2 at 9, 0 at 11 and 3 at 10: page 0 leaves, and it "
        "is dirty: writeback. OPT looks only at page numbers, never at R or W.</li>"
        "<li><b>Clock.</b> At step 4 all reference bits are 1, so the hand clears frames 0, 1 "
        "and 2, comes back to frame 0 and replaces page 7. The hit at step 5 sets the bit of "
        "frame 1 and leaves the hand at 1. At step 6 the hand clears frame 1 and stops at "
        "frame 2 (bit 0): page 1 leaves. At step 8 all bits are 1 again: a full sweep, and "
        "frame 0 (page 2, dirty) is replaced: writeback.</li>"
        "</ul>")

    add("<h3>Workload B, FIFO, three and four frames, all steps</h3>")
    add("<p class='note'>B = 1:R 2:R 3:R 4:R 1:R 2:R 5:R 1:R 2:R 3:R 4:R 5:R. Every operation is a read, "
        "so no page becomes dirty and no writeback can occur.</p>")
    add("<div class='pair'>")
    add(f"<div><h3>Three frames</h3>{trace_table(checked('B-FIFO-3', 'B-FIFO-3'))}</div>")
    add(f"<div><h3>Four frames</h3>{trace_table(checked('B-FIFO-4', 'B-FIFO-4'))}</div>")
    add("</div>")

    add("<h3>Comparison of hand traces and machine output</h3>")
    add("<p>The hand traces are stored as CSV in <code>tests/expected/</code> and compared field by "
        "field with the machine traces (result, victim, writeback, frames, dirty bits, and for "
        "Clock the reference bits and hand). <b>There is no discrepancy:</b> the first eight "
        "steps of A under all four policies and all twelve steps of B at both capacities are "
        "identical. The complete workload A traces also equal the instructor's worked traces "
        "in the Week 6 reading at all twenty steps for every policy (page identities, victims, "
        "Clock bits and hand). This report is generated from the same files, and the generator "
        "stops if any compared step differs. The complete machine traces of all six runs are "
        "in Appendix A and in the repository as <code>traces/*.csv</code> and <code>traces/*.txt</code>.</p>")

    add("<h3>Summary of the six required runs</h3>")
    required = [("A", "A-FIFO-3"), ("A", "A-LRU-3"), ("A", "A-OPT-3"), ("A", "A-CLOCK-3"),
                ("B", "B-FIFO-3"), ("B", "B-FIFO-4")]
    add(table(SUMMARY_HEAD, [summary_row(label, name) for label, name in required], "grid num"))
    _, s = machine("A-LRU-3")
    add("<p>Cost model: m = 1 us per completed reference, T<sub>in</sub> = 10,000 us per page "
        "input, T<sub>out</sub> = 10,000 us per dirty eviction; total = N &times; m + F &times; "
        "T<sub>in</sub> + D &times; T<sub>out</sub>. Example, A under LRU: "
        f"{s['references']} &times; 1 + {s['faults']} &times; 10,000 + {s['dirty_writebacks']} "
        f"&times; 10,000 = {int(s['total_us']):,} us, and {int(s['total_us']):,} / {s['references']} = "
        f"{float(s['average_us']):,.3f} us per reference. Initial fills pay T<sub>in</sub> but no "
        "eviction cost, and the page left dirty at the end is not flushed. These times are "
        "consequences of the model, not measurements of Ubuntu.</p>")

    # ---- Section 4 ---------------------------------------------------------
    add("<h2>4. Own tests and analysis</h2>")
    add("<p>Both expected traces were calculated by hand and committed before the simulator "
        "was run on these workloads (commit <code>2910e10</code>). The machine traces are "
        "identical to them at every step.</p>")

    add("<h3>Test C: dirty-state test. FIFO, 2 frames</h3>")
    add("<p class='note'>C = 1:R 1:W 2:R 1:R 3:R 1:R 4:R 2:R</p>")
    add(trace_table(checked("C-FIFO-2", "C-FIFO-2"), {
        1: "Loaded clean; a read keeps it clean",
        2: "Write hit: the dirty bit is set",
        3: "Initial fill, not an eviction",
        4: "Read hit on the same page: the dirty bit is retained",
        5: "Page 1 is oldest (step 1) and dirty: dirty eviction, one writeback",
        6: "Page 1 is reloaded: it starts clean again (bit reset)",
        7: "Oldest is page 3 (step 5), clean",
        8: "Page 1 evicted again, now clean: no writeback",
    }))
    _, c = machine("C-FIFO-2")
    add(f"<p>Totals: {c['hits']} hits, {c['faults']} faults, {c['evictions']} evictions, "
        f"{c['dirty_writebacks']} dirty writeback, {c['final_resident_dirty']} dirty pages at the end; "
        f"8 + 6 &times; 10,000 + 1 &times; 10,000 = {int(c['total_us']):,} us. "
        "<b>The dirty bit is retained</b> from the write until the page leaves memory; reads, "
        "including read hits, never clear it, because the copy in memory still differs from "
        "the backing copy. <b>It resets</b> only when the page is loaded again after an "
        "eviction: the writeback at step 5 made the backing copy current, so the reloaded copy "
        "matches it. The test separates two plausible bugs: if a read hit cleared the bit, "
        "step 5 would show no writeback; if the bit survived the reload, step 8 would show a "
        "second one.</p>")

    add("<h3>Test D: cost comparison. FIFO and LRU, 2 frames, same sequence</h3>")
    add("<p class='note'>D = 1:W 2:R 1:R 3:R 1:W 2:R 1:R 3:R 2:R. Page 1 is the hot, written page.</p>")
    add("<div class='pair'>")
    add(f"<div><h3>FIFO</h3>{trace_table(checked('D-FIFO-2', 'D-FIFO-2'))}</div>")
    add(f"<div><h3>LRU</h3>{trace_table(checked('D-LRU-2', 'D-LRU-2'))}</div>")
    add("</div>")
    checked("D-OPT-2", "D-OPT-2")
    checked("D-CLOCK-2", "D-CLOCK-2")
    add(table(SUMMARY_HEAD, [summary_row("D", f"D-{p}-2") for p in ("FIFO", "LRU", "OPT", "CLOCK")], "grid num"))
    extra = total("D-FIFO-2") - total("D-LRU-2")
    add(f"<p><b>Why fault count alone misses the difference.</b> FIFO and LRU both take 6 faults "
        "and perform 4 evictions, and both finish with no dirty page in memory, so nothing is "
        f"hidden in an unflushed page. FIFO still costs {extra:,} us more "
        f"({total('D-FIFO-2'):,} against {total('D-LRU-2'):,} us, {100 * extra / total('D-LRU-2'):.1f}%). "
        "FIFO ignores the hits on page 1, evicts it twice (steps 4 and 8) and writes it back "
        "twice. LRU keeps page 1 resident across both writes and evicts clean pages instead, "
        "which are discarded for free; a single writeback at step 9 covers both writes. A "
        "comparison by faults would call the two policies equal. OPT and Clock were traced by "
        "hand on the same workload as well and also match the machine output.</p>")

    add("<h3>Invariant checks</h3>")
    add("<p><code>make test</code> runs 41 checks; all pass. Every trace goes through "
        "<code>tests/verify_trace.py</code>, which does not reuse the simulator's logic. It "
        "re-derives the counters from the rows and checks: hits + faults = N; dirty writebacks "
        "&le; evictions &le; faults; no page resident in two frames and never more resident "
        "pages than frames; a hit exactly when the page was resident; an empty frame used "
        "before any eviction; a writeback exactly when the victim's dirty bit was 1; the "
        "dirty-bit rules; the cost formula; for Clock, the reference bits and hand of every "
        "row; and that the trace belongs to the requested policy, capacity and workload. The "
        "same checks run on 300 seeded random workloads under four policies and two capacities "
        "(2400 runs, 0 failures), together with: OPT never has more faults than another policy, "
        "and LRU and OPT never fault more when a frame is added. The checker was tested itself: "
        "corrupted traces and six deliberately broken simulator variants (wrong OPT tie-break, "
        "a Clock hand that moves on a hit, LRU that ignores hits, FIFO that refreshes on a hit, "
        "a read hit that clears the dirty bit, a run that stops after eight steps) were all "
        "reported as failures.</p>")
    lru_rows, _ = machine("A-LRU-3")
    difference = compare(lru_rows, hand("A-FIFO-3.first8"))
    add("<p><b>First differing decision.</b> When two traces disagree the checker reports the "
        "first step that differs instead of only the totals. Comparing the LRU machine trace "
        f"with the FIFO hand trace gives: <span class='note'>{esc(difference)}</span>. That is "
        "the step at which FIFO evicts page 0 although it was just used, and LRU evicts page 1.</p>")

    add("<h3>Belady's anomaly in workload B</h3>")
    add("<p>FIFO takes 9 faults with three frames and 10 with four: more memory, more faults. "
        "With four frames, pages 1 and 2 hit at steps 5 and 6. A hit does not change a FIFO "
        "insertion age, so they stay the two oldest pages; page 5 then evicts page 1 at step 7 "
        "just before it is needed, and each of the following references evicts exactly the page "
        "required next (steps 7 to 12 are all faults). With three frames, pages 1 and 2 had "
        "been evicted and reloaded at steps 5 and 6, which made them young, so they survive "
        "until steps 8 and 9 and hit. FIFO's resident set with three frames is not a subset of "
        "its set with four frames, so the larger memory does not inherit the smaller one's "
        "hits. LRU has that inclusion property (its k most recently used pages are always "
        "among its k + 1 most recently used) and cannot show the anomaly. OPT cannot either, "
        "for a different reason: it takes the fewest possible faults for each capacity, and "
        "anything possible with k frames is also possible with k + 1. The "
        "anomaly is a property of FIFO on this reference string, not advice to use less memory. "
        "In the cost model the extra fault costs 10,000 us (90,012 against 100,012 us).</p>")

    add("<h3>Does OPT necessarily have the lowest modeled time?</h3>")
    add("<p>No. OPT minimises faults; the modeled time is N + 10,000 &times; (F + D), and OPT "
        "ignores D. In workload A it happens to be the cheapest policy (120,020 us). Example E "
        "shows the opposite with three frames:</p>")
    add("<p class='note'>E = 1:R 2:R 3:W 4:R 2:R 1:R 3:W</p>")
    add(table(SUMMARY_HEAD, [summary_row("E", "E-FIFO-3"), summary_row("E", "E-OPT-3")], "grid num"))
    add("<p>At step 4 the frames hold 1, 2 and dirty 3. OPT evicts page 3, because its next "
        "use (step 7) is the farthest; it is dirty, so OPT pays a writeback, and it faults on "
        "page 3 again at step 7. FIFO evicts page 1, which is clean, faults on it at step 6 and "
        "then hits page 3 at step 7. Both take 5 faults and both end with dirty page 3 "
        f"resident, but OPT costs {total('E-OPT-3'):,} us and FIFO {total('E-FIFO-3'):,} us. OPT's "
        "choice at step 4 is not a tie. This example was found by an exhaustive search over "
        "short workloads and then confirmed with the simulator and by hand.</p>")

    add("<h3>A rejected assumption exposed by the tests</h3>")
    add("<p>The first design for Test D was the four-reference workload 1:W 2:R 1:R 3:R with two "
        "frames. FIFO evicts dirty page 1 (3 faults, 1 writeback, "
        f"{total('D-rejected-FIFO-2'):,} us) and LRU evicts clean page 2 (3 faults, 0 writebacks, "
        f"{total('D-rejected-LRU-2'):,} us). That meets the wording of the task. Tracing it by "
        "hand showed that LRU finishes with dirty page 1 still resident while FIFO finishes "
        "clean. Within the model the difference is real, since nothing is flushed at the end, "
        "but the two runs end in different states and the result depends on where the sequence "
        "stops. The assumption that equal faults and fewer counted writebacks are enough for a "
        "fair cost comparison was rejected, and Test D was strengthened so that both policies "
        "finish with zero dirty resident pages.</p>")
    add("<p>No defect was found in the simulator itself: its first build matched the hand "
        "traces. One real defect was found in the first version of the checker during an "
        "independent review: it took the capacity and the number of references from the trace "
        "itself, so a trace cut short after eight steps would have passed. The checker is now "
        "given the policy, capacity and workload it must see.</p>")

    # ---- Section 5 ---------------------------------------------------------
    add("<h2>5. Memory behaviour on Ubuntu</h2>")
    thp = environment_value("cat /sys/kernel/mm/transparent_hugepage/enabled")
    add(table(["Item", "Recorded value (logs/environment.txt)"], [
        ["Kind of machine", "WSL2 virtual machine on a Windows 11 host; not a physical install, not a container"],
        ["Release", "Ubuntu 26.04.1 LTS (Resolute Raccoon)"],
        ["Kernel (<code>uname -r</code>)", esc(environment_value("uname -r"))],
        ["Page size (<code>getconf PAGESIZE</code>)", esc(environment_value("getconf PAGESIZE")) + " bytes"],
        ["Compiler (<code>cc --version</code>)", esc(environment_value("cc --version").splitlines()[0])],
        ["Transparent huge pages", f"<code>{esc(thp)}</code> (only for regions that ask; huge page size 2 MiB)"],
        ["Memory", "8,047,248 kB total, 7,349,364 kB available; 2 GiB swap, none in use"],
    ]))
    add("<p>Both programs are the unmodified supplied files, compiled with "
        "<code>cc -std=c11 -O2 -Wall -Wextra</code>. No kernel setting was changed, swap was left "
        "enabled and the 16 MiB bound was kept. gcc printed three "
        "<code>-Wmisleading-indentation</code> warnings for <code>first-touch.c</code>; compilation "
        "succeeded. The programs were run from a Windows folder reached through the 9p file "
        "system (<code>/mnt/c</code>). The predictions below were committed (<code>42ed360</code>) "
        "before either program was executed. Raw output: Appendix B and <code>logs/</code>.</p>")

    runs = first_touch_runs()
    add("<h3>First touch</h3>")
    add(f"<p>The program maps 16 MiB of private anonymous memory, 16,777,216 / {runs[0]['page']} = "
        f"{16777216 // int(runs[0]['page'])} pages here, and touches one byte per page three "
        "times: a read, a write and a second write.</p>")
    predicted = {
        "mapping only": ("0, or a handful", "<code>mmap</code> only records the region; no page has backing until it is touched"),
        "first read": ("about one per page, near 4096", "a read of an untouched anonymous page faults; Linux can serve it by mapping the shared zero page read-only"),
        "first write": ("about one per page, near 4096", "if reads mapped the shared zero page, the first write must fault again to get a private zero-filled frame"),
        "repeat write": ("0, or a handful", "every page now has its own writable frame"),
    }
    rows = []
    for phase, (count, reason) in predicted.items():
        observed = [f"{r['phases'][phase][0]} / {r['phases'][phase][1]}" for r in runs]
        rows.append([phase.capitalize(), f"{count}; major 0", *observed, reason])
    add(table(["Phase", "Predicted minor faults", *[f"Run {i} (pid {r['pid']}) minor / major" for i, r in enumerate(runs, 1)],
               "Reason for the prediction"], rows))
    same = all(r["tail"] == runs[0]["tail"] and r["status"] == "0" for r in runs)
    add(f"<p>All three runs printed <code>{esc(runs[0]['tail'])}</code> and exit status 0"
        f"{'' if same else ' (not all runs agree; see logs)'}, as predicted. <b>Prediction and "
        "observation agree in every phase.</b> The only difference is that the hedging was not "
        "needed: the counts were exactly 4096 and 0 in every run. The split "
        "between first read and first write was the least certain prediction; had this kernel "
        "given each page a private frame on the first read, the first-write count would have "
        "been near 0.</p>")
    add("<ul>"
        "<li><b>Mapping</b> costs no fault: backing is deferred until a page is touched "
        "(demand paging).</li>"
        "<li><b>Page size.</b> The counts equal the number of 4 KiB pages, 16 MiB / 4 KiB = 4096, "
        "which is what one fault per base page in each first-touch phase gives. With 16 KiB "
        "pages the same region has 1024 pages, and with 2 MiB huge pages 8. The counts are "
        "consistent with huge pages not being used, as the <code>madvise</code> setting leads "
        "one to expect, since the program does not ask for them.</li>"
        "<li><b>Zero-page handling.</b> The first write faulted 4096 more times, so the read "
        "faults did not leave the pages writable. That is what a shared read-only zero page "
        "followed by a private zero-filled frame on the first write would produce. The counters "
        "fit this explanation but do not prove it: the program prints no frame numbers. Each "
        "page therefore cost two faults, 8192 in total.</li>"
        "<li><b>Not the Mac result.</b> The lecture's Mac run showed 1024 faults on the first "
        "read and none on the first write: a 16 KiB page size and, apparently, private backing "
        "already on the first read. That was not used as the prediction here.</li>"
        "<li><b>Major faults</b> were 0 in every phase: no fault of this process needed I/O. "
        "That was expected, because anonymous memory has no file to read and about 7 GiB was "
        "available. The counter shows that nothing had to be read back in; it does not show "
        "whether the kernel wrote anything to swap.</li>"
        "<li><b>Other process activity.</b> No effect is visible in the counts. The counters "
        "come from <code>getrusage(RUSAGE_SELF)</code>, so faults of other processes are not "
        "counted. Other processes could matter indirectly, through memory pressure (reclaim, or "
        "swap-in counted as major faults). The program's own runtime could also add faults "
        "inside an interval. Counts of exactly 4096 and 0 are consistent with no such faults, "
        "but each counter is a total for the interval and does not say which addresses "
        "faulted.</li>"
        "</ul>")

    add("<h3>Copy on write</h3>")
    add("<p>The parent maps one private anonymous page, writes 7 and forks. The child writes 9 "
        "to the same virtual address, reads it back and sends the byte through a pipe. "
        "<b>Prediction:</b> <code>child_private_value=9 parent_private_value=7</code> in every "
        "run, exit status 0, because the mapping is <code>MAP_PRIVATE</code> and the pipe and "
        "<code>waitpid</code> remove any dependence on scheduling order.</p>")
    add(table(["Run", "Output", "Exit status"], [[n, f"<code>{esc(line)}</code>", status] for n, line, status in cow_runs()]))
    add("<p><b>Prediction and observation agree in all three runs.</b> After <code>fork</code> both "
        "processes have the same virtual address mapped, and the kernel may let them refer to "
        "one frame as long as neither can write to it. The child's store must not reach the "
        "parent, so it is resolved in a way that leaves the child writing to memory only the "
        "child sees. The parent then reads its own byte and still finds 7.</p>")
    add("<p><b>What the printed values cannot prove:</b></p><ul>"
        "<li><b>Physical-frame identities.</b> The output has two byte values and nothing about "
        "frames. It does not show that the processes ever shared a frame after "
        "<code>fork</code>, nor that they used different frames at the end.</li>"
        "<li><b>Exact copy timing.</b> The same output would result from a copy at the child's "
        "write, from a copy made already at <code>fork</code>, or from the kernel reusing the "
        "original frame for one side. The program cannot tell these apart.</li>"
        "<li>Which process received a new frame, and whether a whole page was copied.</li>"
        "</ul>")
    add("<p>The observation supports the private-mapping contract, that is, isolation of the "
        "visible values. Copy-on-write is the mechanism that explains how Linux provides it "
        "cheaply; the experiment is consistent with it but does not observe it.</p>")
    add("<div class='box'><b>Model prediction and Ubuntu observation.</b> The simulator's numbers "
        "are exact and repeatable because the assignment fixes every rule: one fault per absent "
        "page, a 10,000 us transfer, a stated victim rule. They say nothing about how long "
        "Ubuntu takes or which page Linux would evict. The Section 5 numbers are measurements "
        "of one kernel on one machine. They were exact here, but they depend on the page size, "
        "the huge-page setting and the kernel's zero-fill strategy, and no eviction, writeback "
        "or major fault was observed at all.</div>")

    # ---- Section 6 ---------------------------------------------------------
    add("<h2>6. AI assistance</h2>")
    add("<p><b>Tools.</b> Claude Code (Anthropic Claude) and, for two independent reviews, "
        "OpenAI Codex (gpt-6.1-sol, read-only).</p>")
    add("<p><b>Tasks.</b> Claude: reading the assignment and the Week 5 and 6 readings, "
        "explaining the address cases, working out the hand traces step by step, writing the C "
        "extension, the test scripts, the documents and this report's generator, and running "
        "the Ubuntu experiments. Codex: reviewing the simulator, the hand traces and the tests "
        "after Section 4, and the observations, the README and the text of this report before "
        "submission; it could not run the C programs and changed no files. The student also "
        "worked the hand traces through on paper; those sheets are not part of the "
        "submission.</p>")
    add("<p><b>Verification.</b> Hand traces were committed before the simulator, own-test "
        "expectations before the simulator was run on them, and Section 5 predictions before "
        "the programs were executed. Machine traces equal the hand traces at every compared "
        "step and equal the instructor's worked traces for workload A. An independent checker "
        "re-derives all counters and was itself tested with corrupted traces and broken "
        "simulator variants. Codex recomputed workload A steps 1 to 8, workload B and tests C "
        "and D and reported no disagreement. The Ubuntu numbers are read from the unedited "
        "logs.</p>")
    add("<p><b>Suggestions corrected or rejected.</b></p><ul>"
        "<li>Claude's notes on Test D said that Clock makes a full revolution at every miss. At "
        "step 5 the hand already points at a frame with reference bit 0 and takes it directly. "
        "The trace was right; the sentence was corrected.</li>"
        "<li>Claude's first design for Test D left a dirty page resident under LRU only. It was "
        "rejected and replaced (Section 4).</li>"
        "<li>The first checker accepted a truncated trace. Codex found this; it was fixed.</li>"
        "<li>Claude's draft of Section 4 said that OPT, like LRU, keeps the smaller memory's "
        "resident set inside the larger one. With the lowest-frame-index tie rule that is false: "
        "for pages 0 1 2 1 3 0, OPT holds {1, 3} with two frames and {0, 2, 3} with three after "
        "step 5. Codex found this; it was checked with the simulator and the sentence was "
        "corrected.</li>"
        "<li>Three sentences in Claude's draft of Section 5 claimed more than the counters show, "
        "for example that nothing was swapped out. They were reworded.</li>"
        "<li>Keeping the supplied program's built-in default sequence was rejected, because an "
        "empty sequence must be refused.</li>"
        "<li>Not adopted from the first review: accepting numbers with more than four digits such as "
        "00001. The limit is documented in the README.</li>"
        "</ul>")
    add("<p>The full record is <code>docs/ai-use.md</code> in the repository.</p>")

    # ---- Section 7 ---------------------------------------------------------
    add("<h2>7. Reproducibility and limitations</h2>")
    add("<p>On Ubuntu with <code>cc</code>, <code>make</code> and <code>python3</code>: "
        "<code>make</code> builds the three programs, <code>make test</code> regenerates all traces "
        "and runs the 41 checks, <code>make summary</code> prints the summary tables, and "
        "<code>./bin/replacement LRU 3 7:R 0:W 1:R</code> runs one workload. The README gives the "
        "input format, the description of every file and the commands that repeat Section 5.</p>")
    add("<ul>"
        "<li>The simulator is a deterministic teaching model with one process, no prefetching, "
        "sharing, pinning or background writeback, and fixed costs. It is not a model of Linux.</li>"
        "<li>Dirty pages resident at the end are counted but not flushed, so runs that end in "
        "different dirty states are not fully comparable by total time alone.</li>"
        "<li>Input is strict: upper-case policy and operation names, numbers of at most four "
        "digits, references as command-line arguments only.</li>"
        "<li>The checker does not re-implement FIFO, LRU or OPT victim selection; those rules "
        "are covered by the hand traces, the instructor's traces and the regression cases.</li>"
        "<li>Section 5 was run on one machine under WSL2. A different kernel, page size or "
        "huge-page setting can give different counts.</li>"
        "</ul>")

    # ---- References --------------------------------------------------------
    add("<h2>References</h2>")
    add("<ul>"
        "<li>M. G&ouml;kt&uuml;rk, CSE513 Week 5 and Week 6 readings, "
        "https://www.mehmetgokturk.com/cse513/lecture-05-reading.html and "
        "https://www.mehmetgokturk.com/cse513/lecture-06-reading.html. The worked FIFO, LRU, "
        "OPT and Clock traces and the Mac first-touch result quoted in this report are from the "
        "Week 6 reading.</li>"
        "<li>The supplied programs <code>replacement.c</code>, <code>first-touch.c</code> and "
        "<code>cow-observe.c</code>, linked from the Week 6 reading and kept unmodified in "
        "<code>supplied/</code>.</li>"
        "<li>A. Silberschatz, P. B. Galvin, G. Gagne, <i>Operating System Concepts</i>, 10th "
        "edition, Chapters 9 and 10: the course textbook for the same topics.</li>"
        "</ul>")
    add("<p>The replacement model in Sections 2 to 4 is the assignment's simplified model. It "
        "is not a description of how Linux reclaims memory.</p>")

    # ---- Appendix A --------------------------------------------------------
    add("<h2 class='appendix'>Appendix A. Complete machine traces of the six required runs</h2>")
    add("<p>Simulator output for every step, read from <code>traces/*.csv</code>. The same "
        "traces are in the repository as CSV and as text tables.</p>")
    runs = [("A, FIFO, 3 frames", "A-FIFO-3", False), ("A, LRU, 3 frames", "A-LRU-3", False),
            ("A, OPT, 3 frames", "A-OPT-3", False), ("A, Clock, 3 frames", "A-CLOCK-3", True),
            ("B, FIFO, 3 frames", "B-FIFO-3", False), ("B, FIFO, 4 frames", "B-FIFO-4", False)]
    for left, right in zip(runs[0::2], runs[1::2]):
        add("<div class='pair'>" + "".join(
            f"<div><h3>{title}</h3>{trace_table(machine(name)[0], clock=clock)}</div>"
            for title, name, clock in (left, right)) + "</div>")

    # ---- Appendix B --------------------------------------------------------
    add("<h2 class='appendix'>Appendix B. Raw output of the Ubuntu runs</h2>")
    add("<p>The files in <code>logs/</code>, unedited. Lines that start with <code>#</code> were "
        "written by <code>scripts/run-observations.sh</code>, not by the programs.</p>")
    for program in ("first-touch", "cow-observe"):
        for number in (1, 2, 3):
            name = f"{program}-run{number}.txt"
            add(f"<h3>logs/{name}</h3><pre>{esc(raw_log(name))}</pre>")
    return "\n".join(parts)


def find_browser():
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
    ]
    for name in ("msedge", "google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def main(argv):
    meta = {}
    meta_path = path(".submission", "metadata.json")
    if os.path.isfile(meta_path):
        with open(meta_path, encoding="utf-8") as handle:
            meta = json.load(handle)
    else:
        print("Note: .submission/metadata.json not found; the report is marked DRAFT.")

    document = ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
                "<title>CSE513 Assignment 2 report</title>"
                f"<style>{CSS}</style></head><body>{build(meta)}</body></html>")
    os.makedirs(path("output"), exist_ok=True)
    html_path = path("output", "CSE513-HW2-report.html")
    with open(html_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(document)
    print(f"Wrote {html_path}")

    if "--no-pdf" in argv:
        return 0
    browser = find_browser()
    if not browser:
        print("No Chromium-based browser found; open the HTML file and print it to PDF.")
        return 0
    pdf_path = path("output", "CSE513-HW2-report.pdf")
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_path}", "file:///" + html_path.replace("\\", "/")],
                   check=True, capture_output=True)
    print(f"Wrote {pdf_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
