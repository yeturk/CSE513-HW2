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
