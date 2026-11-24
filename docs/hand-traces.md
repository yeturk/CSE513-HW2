# Hand traces (calculated before the simulator was written)

These traces were worked out step by step from the rules in Assignment 2, Section 2, with AI
assistance, **before** the extended simulator existed. They were not produced by running code.
The Git history records this file ahead of `src/replacement.c`. The same traces are stored in
machine-comparable form under `tests/expected/`.

Notation: frames are listed by index (0, 1, 2, ...); `-` is an empty frame; `*` marks a dirty
page. WB = dirty writeback at eviction.

Rules applied in every trace:

- A loaded page starts clean, then the operation is applied: W sets dirty, R leaves it unchanged.
- A hit never clears the dirty bit. R on a dirty page leaves it dirty.
- An initial fill is a fault but not an eviction.
- Evicting a dirty page costs one writeback; evicting a clean page costs none.

## Workload A, three frames

References 1-8: `7:R 0:W 1:R 2:W 0:R 3:R 0:W 4:R`
(the remaining twelve, needed for OPT look-ahead: `2:R 3:W 0:R 3:R 2:W 1:R 2:R 0:R 1:W 7:R 0:R 1:R`)

Steps 1-4 are identical for FIFO, LRU and OPT:

| Step | Ref | Result | Victim | WB | Frames |
|---|---|---|---|---|---|
| 1 | 7:R | Fault | - | no | `7 - -` |
| 2 | 0:W | Fault | - | no | `7 0* -` |
| 3 | 1:R | Fault | - | no | `7 0* 1` |
| 4 | 2:W | Fault | 7 | no | `2* 0* 1` |

Step 4 evicts page 7 under all three policies, for different reasons: it was inserted first
(FIFO), it was used least recently (LRU), and its next use is at step 18, later than page 0
(step 5) and page 1 (step 14) (OPT). Page 7 was only read, so no writeback.

### FIFO, steps 5-8

| Step | Ref | Result | Victim | WB | Frames | Reason |
|---|---|---|---|---|---|---|
| 5 | 0:R | Hit | - | no | `2* 0* 1` | Read hit: page 0 stays dirty, insertion age unchanged |
| 6 | 3:R | Fault | 0 | yes | `2* 3 1` | Insertion steps: 2 at 4, 0 at 2, 1 at 3. Page 0 is oldest and dirty |
| 7 | 0:W | Fault | 1 | no | `2* 3 0*` | Oldest is 1 (step 3), clean. Page 0 reloads clean, then W dirties it |
| 8 | 4:R | Fault | 2 | yes | `4 3 0*` | Oldest is 2 (step 4), dirty |

After eight references: 1 hit, 7 faults, 4 evictions, 2 writebacks.

### LRU, steps 5-8

| Step | Ref | Result | Victim | WB | Frames | Reason |
|---|---|---|---|---|---|---|
| 5 | 0:R | Hit | - | no | `2* 0* 1` | Page 0 becomes most recent |
| 6 | 3:R | Fault | 1 | no | `2* 0* 3` | Last uses: 2 at 4, 0 at 5, 1 at 3. Page 1 is least recent, clean |
| 7 | 0:W | Hit | - | no | `2* 0* 3` | Write hit: page 0 was already dirty |
| 8 | 4:R | Fault | 2 | yes | `4 0* 3` | Last uses: 2 at 4, 0 at 7, 3 at 6. Page 2 is least recent, dirty |

After eight references: 2 hits, 6 faults, 3 evictions, 1 writeback.

### OPT, steps 5-8

| Step | Ref | Result | Victim | WB | Frames | Reason |
|---|---|---|---|---|---|---|
| 5 | 0:R | Hit | - | no | `2* 0* 1` | |
| 6 | 3:R | Fault | 1 | no | `2* 0* 3` | Next uses: 2 at 9, 0 at 7, 1 at 14. Page 1 is farthest, clean |
| 7 | 0:W | Hit | - | no | `2* 0* 3` | |
| 8 | 4:R | Fault | 0 | yes | `2* 4 3` | Next uses: 2 at 9, 0 at 11, 3 at 10. Page 0 is farthest, dirty |

After eight references: 2 hits, 6 faults, 3 evictions, 1 writeback.

### Clock, steps 1-8

R = reference bits by frame index. Hand = next candidate after the access.

| Step | Ref | Result | Victim | WB | Frames | R | Hand | Reason |
|---|---|---|---|---|---|---|---|---|
| 1 | 7:R | Fault | - | no | `7 - -` | `1 0 0` | 1 | Frame 0 empty |
| 2 | 0:W | Fault | - | no | `7 0* -` | `1 1 0` | 2 | Frame 1 empty |
| 3 | 1:R | Fault | - | no | `7 0* 1` | `1 1 1` | 0 | Frame 2 empty, hand wraps |
| 4 | 2:W | Fault | 7 | no | `2* 0* 1` | `1 0 0` | 1 | All R=1: clear 0, 1, 2; back at frame 0 with R=0 |
| 5 | 0:R | Hit | - | no | `2* 0* 1` | `1 1 0` | 1 | Hit sets R of frame 1; hand does not move |
| 6 | 3:R | Fault | 1 | no | `2* 0* 3` | `1 0 1` | 0 | Frame 1 has R=1: clear, advance. Frame 2 has R=0: evict page 1 |
| 7 | 0:W | Hit | - | no | `2* 0* 3` | `1 1 1` | 0 | Hit sets R of frame 1 |
| 8 | 4:R | Fault | 2 | yes | `4 0* 3` | `1 0 0` | 1 | All R=1: full revolution, evict frame 0 (page 2, dirty) |

After eight references: 2 hits, 6 faults, 3 evictions, 1 writeback.

## Workload B, FIFO

References: `1:R 2:R 3:R 4:R 1:R 2:R 5:R 1:R 2:R 3:R 4:R 5:R`. All operations are reads, so no
page ever becomes dirty and no writeback can occur.

### Three frames

| Step | Ref | Result | Victim | Frames |
|---|---|---|---|---|
| 1 | 1:R | Fault | - | `1 - -` |
| 2 | 2:R | Fault | - | `1 2 -` |
| 3 | 3:R | Fault | - | `1 2 3` |
| 4 | 4:R | Fault | 1 | `4 2 3` |
| 5 | 1:R | Fault | 2 | `4 1 3` |
| 6 | 2:R | Fault | 3 | `4 1 2` |
| 7 | 5:R | Fault | 4 | `5 1 2` |
| 8 | 1:R | Hit | - | `5 1 2` |
| 9 | 2:R | Hit | - | `5 1 2` |
| 10 | 3:R | Fault | 1 | `5 3 2` |
| 11 | 4:R | Fault | 2 | `5 3 4` |
| 12 | 5:R | Hit | - | `5 3 4` |

Totals: 3 hits, 9 faults, 6 evictions, 0 writebacks, 0 dirty pages resident at the end.

### Four frames

| Step | Ref | Result | Victim | Frames |
|---|---|---|---|---|
| 1 | 1:R | Fault | - | `1 - - -` |
| 2 | 2:R | Fault | - | `1 2 - -` |
| 3 | 3:R | Fault | - | `1 2 3 -` |
| 4 | 4:R | Fault | - | `1 2 3 4` |
| 5 | 1:R | Hit | - | `1 2 3 4` |
| 6 | 2:R | Hit | - | `1 2 3 4` |
| 7 | 5:R | Fault | 1 | `5 2 3 4` |
| 8 | 1:R | Fault | 2 | `5 1 3 4` |
| 9 | 2:R | Fault | 3 | `5 1 2 4` |
| 10 | 3:R | Fault | 4 | `5 1 2 3` |
| 11 | 4:R | Fault | 5 | `4 1 2 3` |
| 12 | 5:R | Fault | 1 | `4 5 2 3` |

Totals: 2 hits, 10 faults, 6 evictions, 0 writebacks, 0 dirty pages resident at the end.

Four frames give one more fault than three. With four frames, pages 1 and 2 hit at steps 5-6,
which leaves them as the oldest entries; page 5 then evicts page 1 just before it is needed
again, and every later reference evicts the page required next. With three frames, pages 1 and
2 had been reloaded at steps 5-6, so they were young enough to survive until steps 8-9.
