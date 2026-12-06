# Student-designed tests (Section 4)

Both expected traces below were calculated by hand from the Section 2 rules, with AI assistance,
**before** the simulator was run on these workloads. The Git history records this file and the
matching `tests/expected/` files ahead of the machine traces in `traces/`.

Notation as in `hand-traces.md`: frames by index, `-` empty, `*` dirty, WB = dirty writeback.

## Test C: dirty-state test

- Policy: **FIFO**, **2 frames**
- Workload (`workloads/C-dirty-state.txt`): `1:R 1:W 2:R 1:R 3:R 1:R 4:R 2:R`

Required ingredients: a write hit (step 2), a later read of the same page (step 4), a dirty
eviction (step 5) and a subsequent reload (step 6). Step 8 evicts the reloaded page a second
time to show that its dirty bit was reset.

| Step | Ref | Result | Victim | WB | Frames | What it shows |
|---|---|---|---|---|---|---|
| 1 | 1:R | Fault | - | no | `1 -` | Loaded clean; a read keeps it clean |
| 2 | 1:W | Hit | - | no | `1* -` | Write hit sets the dirty bit |
| 3 | 2:R | Fault | - | no | `1* 2` | Initial fill, not an eviction |
| 4 | 1:R | Hit | - | no | `1* 2` | Read hit: the dirty bit is **retained** |
| 5 | 3:R | Fault | 1 | yes | `3 2` | Page 1 is oldest (step 1) and dirty: one writeback |
| 6 | 1:R | Fault | 2 | no | `3 1` | Page 1 is reloaded: it starts clean again (**reset**) |
| 7 | 4:R | Fault | 3 | no | `4 1` | Oldest is 3 (step 5), clean |
| 8 | 2:R | Fault | 1 | no | `4 2` | Page 1 evicted again, now clean: **no** writeback |

Expected totals: N = 8, hits = 2, faults = 6, evictions = 4, dirty writebacks = 1,
final resident dirty pages = 0.

Expected cost: 8 x 1 + 6 x 10,000 + 1 x 10,000 = **70,008 us**; average 70,008 / 8 = **8,751.000 us**.

When the bit is retained and when it resets:

- Retained: from the write until the page leaves memory. Reads, including read hits, never
  clear it (step 4). The in-memory copy still differs from the backing copy.
- Reset: only when the page is loaded again after an eviction (step 6). The writeback at step 5
  made the backing copy current, so the freshly loaded copy matches it.

Two plausible bugs would be caught here. If a read hit cleared the dirty bit, step 5 would show
no writeback. If the dirty bit survived the reload, step 8 would show a second writeback.

## Test D: cost-comparison test

- Policies: **FIFO** and **LRU**, **2 frames**, same sequence
- Workload (`workloads/D-cost-comparison.txt`): `1:W 2:R 1:R 3:R 1:W 2:R 1:R 3:R 2:R`

Page 1 is the hot, written page. Steps 1-3 are identical for both policies:

| Step | Ref | Result | Victim | WB | Frames |
|---|---|---|---|---|---|
| 1 | 1:W | Fault | - | no | `1* -` |
| 2 | 2:R | Fault | - | no | `1* 2` |
| 3 | 1:R | Hit | - | no | `1* 2` |

### FIFO

| Step | Ref | Result | Victim | WB | Frames | Reason |
|---|---|---|---|---|---|---|
| 4 | 3:R | Fault | 1 | yes | `3 2` | Loaded: 1 at 1, 2 at 2. The hit at step 3 did not refresh page 1 |
| 5 | 1:W | Fault | 2 | no | `3 1*` | Loaded: 3 at 4, 2 at 2. Page 1 reloads clean, then W dirties it |
| 6 | 2:R | Fault | 3 | no | `2 1*` | Loaded: 3 at 4, 1 at 5 |
| 7 | 1:R | Hit | - | no | `2 1*` | |
| 8 | 3:R | Fault | 1 | yes | `2 3` | Loaded: 2 at 6, 1 at 5. Page 1 is dirty again: second writeback |
| 9 | 2:R | Hit | - | no | `2 3` | |

Expected totals: hits = 3, faults = 6, evictions = 4, dirty writebacks = 2, final dirty = 0.
Cost: 9 + 6 x 10,000 + 2 x 10,000 = **80,009 us**; average **8,889.889 us**.

### LRU

| Step | Ref | Result | Victim | WB | Frames | Reason |
|---|---|---|---|---|---|---|
| 4 | 3:R | Fault | 2 | no | `1* 3` | Last used: 1 at 3, 2 at 2 |
| 5 | 1:W | Hit | - | no | `1* 3` | Already dirty |
| 6 | 2:R | Fault | 3 | no | `1* 2` | Last used: 1 at 5, 3 at 4 |
| 7 | 1:R | Hit | - | no | `1* 2` | |
| 8 | 3:R | Fault | 2 | no | `1* 3` | Last used: 1 at 7, 2 at 6 |
| 9 | 2:R | Fault | 1 | yes | `2 3` | Last used: 1 at 7, 3 at 8. Page 1 leaves once, dirty |

Expected totals: hits = 3, faults = 6, evictions = 4, dirty writebacks = 1, final dirty = 0.
Cost: 9 + 6 x 10,000 + 1 x 10,000 = **70,009 us**; average **7,778.778 us**.

### Why fault count alone misses the difference

Both policies take 6 faults and perform 4 evictions, and both end with no dirty page in memory,
so no cost is hidden in an unflushed page. FIFO still costs 10,000 us (14.3%) more. FIFO evicts
the written page 1 twice, so its contents are written back twice (steps 4 and 8). LRU keeps
page 1 resident across both writes, so a single writeback at step 9 covers them. The victims
LRU chooses instead are clean pages, which are discarded for free. A comparison that counts
only faults would call the two policies equal.

### OPT and Clock on the same workload (also traced by hand)

OPT, steps 4-9:

| Step | Ref | Result | Victim | WB | Frames | Reason |
|---|---|---|---|---|---|---|
| 4 | 3:R | Fault | 2 | no | `1* 3` | Next use: 1 at 5, 2 at 6 |
| 5 | 1:W | Hit | - | no | `1* 3` | |
| 6 | 2:R | Fault | 3 | no | `1* 2` | Next use: 1 at 7, 3 at 8 |
| 7 | 1:R | Hit | - | no | `1* 2` | |
| 8 | 3:R | Fault | 1 | yes | `3 2` | Page 1 is never used again; page 2 is used at 9 |
| 9 | 2:R | Hit | - | no | `3 2` | |

Expected: hits = 4, faults = 5, evictions = 3, writebacks = 1, final dirty = 0; 60,009 us.

Clock, all steps (R = reference bits, Hand = next candidate):

| Step | Ref | Result | Victim | WB | Frames | R | Hand |
|---|---|---|---|---|---|---|---|
| 1 | 1:W | Fault | - | no | `1* -` | `1 0` | 1 |
| 2 | 2:R | Fault | - | no | `1* 2` | `1 1` | 0 |
| 3 | 1:R | Hit | - | no | `1* 2` | `1 1` | 0 |
| 4 | 3:R | Fault | 1 | yes | `3 2` | `1 0` | 1 |
| 5 | 1:W | Fault | 2 | no | `3 1*` | `1 1` | 0 |
| 6 | 2:R | Fault | 3 | no | `2 1*` | `1 0` | 1 |
| 7 | 1:R | Hit | - | no | `2 1*` | `1 1` | 1 |
| 8 | 3:R | Fault | 1 | yes | `2 3` | `0 1` | 0 |
| 9 | 2:R | Hit | - | no | `2 3` | `1 1` | 0 |

Expected: hits = 3, faults = 6, evictions = 4, writebacks = 2, final dirty = 0; 80,009 us.
Clock chooses the same victims as FIFO on this workload, but not always by a full revolution.
At steps 4, 6 and 8 the scan clears reference bits before it stops; at step 5 the hand already
points at frame 1 with reference bit 0 and that frame is taken directly.

## A rejected first design for Test D

The first candidate was the four-reference workload `1:W 2:R 1:R 3:R` with 2 frames
(`workloads/D-rejected.txt`). By hand, FIFO evicts dirty page 1 at step 4 (3 faults,
1 writeback, 40,004 us) and LRU evicts clean page 2 (3 faults, 0 writebacks, 30,004 us). That
satisfies the wording of the task, and within the model the 10,000 us difference is real: the
model never flushes at the end. But LRU finishes with dirty page 1 still resident while FIFO
finishes clean, so the two runs end in different states and the comparison depends on where
the sequence happens to stop. The assumption "equal faults and fewer counted writebacks is
enough for a fair cost comparison" was rejected. Test D was strengthened so that both policies
finish with zero dirty resident pages.

## Analysis example E: OPT is not the cheapest policy

- Policies: **FIFO** and **OPT**, **3 frames**
- Workload (`workloads/E-opt-not-cheapest.txt`): `1:R 2:R 3:W 4:R 2:R 1:R 3:W`

This example was found by an exhaustive search over short workloads with a throwaway script,
after Tests C and D were complete. It is not one of the two required tests. It was then run
through the simulator and the decisive steps were checked by hand:

| Step | Ref | FIFO | OPT |
|---|---|---|---|
| 1-3 | 1:R 2:R 3:W | Faults, `1 2 3*` | Faults, `1 2 3*` |
| 4 | 4:R | Evicts 1 (oldest, clean): `4 2 3*` | Evicts 3 (next use at 7, farthest; dirty, WB): `1 2 4` |
| 5 | 2:R | Hit | Hit |
| 6 | 1:R | Fault, evicts 2 (clean): `4 1 3*` | Hit |
| 7 | 3:W | Hit: `4 1 3*` | Fault, evicts 1 (clean, tie on never-used pages): `3* 2 4` |

Both take 5 faults and both end with one dirty resident page (page 3). OPT performs one dirty
writeback and FIFO performs none: OPT 7 + 50,000 + 10,000 = **60,007 us**, FIFO
7 + 50,000 = **50,007 us**. OPT's choice at step 4 is not a tie: page 3 really is the page
needed farthest in the future, and OPT ignores that it is dirty. OPT minimises the number of
faults, not the modeled time.
