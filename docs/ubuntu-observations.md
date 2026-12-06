# Ubuntu observations (Section 5)

## Environment

Recorded by `scripts/record-environment.sh` in `logs/environment.txt` before any run.

| Item | Value |
|---|---|
| Kind of machine | WSL2 virtual machine on a Windows 11 host (not a physical Ubuntu install, not a container) |
| Release | Ubuntu 26.04.1 LTS (Resolute Raccoon) |
| Kernel | 6.18.33.2-microsoft-standard-WSL2, x86_64 |
| Page size | 4096 bytes (`getconf PAGESIZE`) |
| Compiler | cc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 |
| Transparent huge pages | `madvise` (used only for regions that ask for them); huge page size 2 MiB |
| Memory | 8,047,248 kB total, 7,349,364 kB available; 2 GiB swap, none used |
| Working directory | `/mnt/c/...`, a Windows folder reached through the 9p file system |

No kernel setting was changed, swap was left enabled and the 16 MiB bound in `first-touch.c`
was kept. Both programs are the unmodified supplied files in `supplied/`.

## Predictions (written and committed before running the programs)

These predictions were written with AI assistance after reading the two source files and the
environment record, and before either program was executed on this machine.

### first-touch

The program maps 16 MiB of private anonymous memory, which is 16,777,216 / 4096 = 4096 base
pages here. It then touches one byte per page three times: a read, a write, and a second write.
`getrusage` counters are sampled around each phase.

| Phase | Predicted minor faults | Predicted major faults | Reason |
|---|---|---|---|
| Mapping only | 0, or a handful | 0 | `mmap` only records the region. No page gets backing until it is touched |
| First read | About one per page, so near 4096 | 0 | A read of an untouched anonymous page faults. Linux can satisfy it by mapping the shared zero page read-only, without allocating a frame |
| First write | About one per page again, so near 4096 | 0 | If the reads mapped the shared zero page, the first write to each page must fault again so that a private zero-filled frame can be installed |
| Repeat write | 0, or a handful | 0 | Every page now has its own writable frame |

Also predicted: `checksum=0` (untouched anonymous memory reads as zero) and `first_byte=2`
(set to 1, then incremented).

Why "about" and not exactly 4096:

- The page size decides the count. With 4 KiB pages there are 4096 pages; the lecture's Mac
  run had 16 KiB pages and therefore 1024. The Mac result (faults on first read, none on
  first write) is not used as the prediction here, because it reflects a different kernel's
  zero-fill strategy.
- Transparent huge pages are in `madvise` mode and the program does not call `madvise`, so
  2 MiB pages are not expected. If they were used, each phase would need about 8 faults
  instead of about 4096.
- The kernel may service more than one page per fault, which would lower the counts.
- The counters are per process. The C runtime, `printf` and the stack can add a few faults
  inside an interval that have nothing to do with the mapping.
- Major faults need I/O. Anonymous memory has no file behind it, and with 7 GiB available
  nothing should be swapped out, so 0 is expected. A major fault could still appear if a page
  of the program's own code had to be read from the 9p file system during a phase.

The least certain prediction is the split between first read and first write. It depends on
the zero-page behaviour. If this kernel allocated a private frame on the first read, the
first-write count would be near 0 instead of near 4096.

### cow-observe

The parent maps one private anonymous page, writes 7, creates a pipe and forks. The child
writes 9 to the same virtual address, reads it back, sends that byte through the pipe and
exits. The parent reads the byte from the pipe, waits for the child and prints both values.

Prediction for each of the three runs:

```
child_private_value=9 parent_private_value=7
```

with exit status 0. The mapping is `MAP_PRIVATE`, so after `fork` each process must see its
own copy of the page. The child's write must not be visible to the parent. The result should
be identical in every run because the pipe and `waitpid` remove any dependence on scheduling
order.

What the output will not be able to show: which physical frame each process used, whether the
two processes ever shared a frame, or when a copy was made (at `fork`, at the child's write,
or not at all for one side).

## Observations

Run with `sh scripts/run-observations.sh` on 2026-12-06. Each program was started three times
as a fresh process. The raw output is in `logs/first-touch-run{1,2,3}.txt` and
`logs/cow-observe-run{1,2,3}.txt`, unedited. `logs/compile.txt` holds the compiler output.

Compilation: both programs compiled with exit status 0 using the flags from the assignment.
gcc 15.2 printed three `-Wmisleading-indentation` warnings for `first-touch.c` lines 19-21
(a `for` loop and the next statement share a line). The supplied file was left unmodified.

### first-touch

| Phase | Run 1 (pid 508) | Run 2 (pid 511) | Run 3 (pid 514) |
|---|---|---|---|
| Mapping only | minor 0, major 0 | minor 0, major 0 | minor 0, major 0 |
| First read | minor 4096, major 0 | minor 4096, major 0 | minor 4096, major 0 |
| First write | minor 4096, major 0 | minor 4096, major 0 | minor 4096, major 0 |
| Repeat write | minor 0, major 0 | minor 0, major 0 | minor 0, major 0 |

All three runs also printed `page_size=4096 mapping_bytes=16777216` and
`checksum=0 first_byte=2`, and exited with status 0.

Prediction against observation:

| Phase | Predicted | Observed | Agreement |
|---|---|---|---|
| Mapping only | 0 or a handful minor, 0 major | 0 / 0 | Yes |
| First read | near 4096 minor, 0 major | 4096 / 0 | Yes |
| First write | near 4096 minor, 0 major | 4096 / 0 | Yes |
| Repeat write | 0 or a handful minor, 0 major | 0 / 0 | Yes |
| Values | `checksum=0 first_byte=2` | same | Yes |

The only difference from the prediction is that the hedging turned out to be unnecessary:
the counts were exactly 4096 and 0 in every run.

Interpretation:

- Mapping costs no faults. `mmap` created the region and returned; no page had backing yet.
  This is demand paging: the work was deferred until each page was touched.
- The first read took 4096 minor faults, the number of 4 KiB pages in the region
  (16 MiB / 4 KiB), which is what one fault per base page gives. On a 16 KiB system the same
  16 MiB would be 1024 pages, and with 2 MiB huge pages it would be 8. The count is consistent
  with huge pages not being used, as the `madvise` setting leads one to expect.
- The first write took another 4096 minor faults. So the read faults did not leave the pages
  writable. This is what zero-page handling would produce: the read is satisfied by mapping a
  shared, read-only page of zeros, and the first write then needs a private zero-filled frame.
  The counters fit that explanation but do not prove it; the program prints no frame numbers.
- Each page therefore cost two faults, 8192 in total. The lecture's Mac run showed 1024 faults
  on first read and none on first write. That system has 16 KiB pages and appears to give the
  page private backing on the first read. Same program, different page size and a different
  zero-fill strategy.
- The repeat write took no faults. Every page was resident and writable by then.
- All major-fault counts were 0: no fault of this process needed I/O. That was expected,
  because anonymous memory has no file to read and about 7 GiB was available. The counter
  shows that nothing had to be read back in; it does not show whether the kernel wrote
  anything to swap.
- No effect of other process activity is visible in the counts. The counters come from
  `getrusage(RUSAGE_SELF)`, so faults in other processes are not counted. Other processes
  could still have mattered indirectly, through memory pressure (reclaim, swap-in as major
  faults) or, with huge pages enabled, through whether a 2 MiB block was available. The
  program's own runtime could also add faults inside an interval. Counts of exactly 4096 and
  0 are consistent with none of this having happened, but each counter is a total for the
  interval and does not say which addresses faulted.

### cow-observe

| Run | Output | Exit status |
|---|---|---|
| 1 | `child_private_value=9 parent_private_value=7` | 0 |
| 2 | `child_private_value=9 parent_private_value=7` | 0 |
| 3 | `child_private_value=9 parent_private_value=7` | 0 |

Prediction against observation: identical in all three runs.

How the private writes stay isolated: the page is mapped `MAP_PRIVATE`. After `fork`, parent
and child have the same virtual address mapped, and the kernel may let both refer to one
frame as long as neither can write to it. The child's store of 9 cannot be allowed to reach
the parent, so it is resolved so that the child ends up writing to memory that only the
child sees. The parent reads its own byte afterwards and still finds 7. The pipe carries the
child's value to the parent, so the result does not depend on which process runs first.

What the printed values cannot prove:

- Physical-frame identities. The output has two byte values and nothing about frames. It
  does not show that parent and child ever shared a frame after `fork`, nor that they used
  different frames at the end.
- Exact copy timing. Different values at the end are consistent with a copy at the child's
  write (copy-on-write), with a copy made already at `fork`, and with the kernel reusing the
  original frame for one side. The program cannot tell these apart.
- Which side received the new frame, and whether a whole 4 KiB page was copied.
- Anything about fault counts: this program does not read `getrusage`.

The observation supports the private-mapping contract (isolation of the visible values). The
copy-on-write mechanism is the lecture's explanation for how Linux provides that contract
cheaply; this experiment is consistent with it but does not observe it directly.

### Model prediction versus Ubuntu observation

The replacement simulator in Sections 2-4 produces exact, repeatable numbers because every
rule is fixed by the assignment: one fault per absent page, a 10,000 us transfer, a chosen
victim rule. Those numbers are consequences of the model and say nothing about how long
Ubuntu takes or which page Linux would evict. The Section 5 numbers are measurements of one
kernel on one machine. They happened to be exact here, but they depend on the page size, the
huge-page setting and the kernel's zero-fill strategy, and no eviction or major fault was
observed at all.
