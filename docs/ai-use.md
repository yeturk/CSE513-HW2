# AI assistance record

This record supports the AI-use statement in the report. The student must review it and confirm
that it describes the work and their own understanding accurately before submission.

## Tools and tasks

- **Claude Code (Anthropic Claude):** reading the assignment and the Week 5/6 course pages,
  explaining the address-translation cases, working out the hand traces step by step, writing
  the C extension, the test scripts, the documents and the report generator, and running the
  Ubuntu experiments.
- **OpenAI Codex (gpt-6.1-sol, read-only):** two independent reviews. The first covered the
  simulator, the hand traces and the tests after Section 4 was finished; the second covered
  the Ubuntu observations, the README and the text of the report before submission. It could
  not execute the C programs and changed no files.

The student also worked the hand traces through on paper. Those sheets are not part of the
submission; the typeset traces in the report and in `docs/` are the ones produced with Claude.

## How the output was verified

- The hand traces were written and committed before the simulator existed; the own-test
  expectations before the simulator was run on them; the Section 5 predictions before the two
  programs were executed. The commit order is in the Git history.
- The machine traces equal the hand traces at every compared step, and workload A equals the
  instructor's worked traces from the Week 6 reading for all twenty steps under each policy.
- A separate checker re-derives every counter from the trace rows and checks the model
  invariants, the dirty-bit rules, the cost formula and each Clock transition. It was tested
  itself: deliberately corrupted traces and six deliberately broken simulator variants were
  all reported as failures.
- Codex recomputed workload A steps 1-8, workload B and tests C and D independently and
  reported no disagreement. In the second review it compared the numbers quoted in the report
  text with the traces and the logs and reported no mismatch.
- The Ubuntu numbers in the report are copied from the unedited logs in `logs/`.

## Suggestions that were corrected or rejected

- **A wrong explanation written by Claude.** The first version of the Test D notes said that
  Clock makes a full revolution at every miss. At step 5 the hand already points at a frame
  with reference bit 0 and takes it directly. Codex pointed this out; the trace was right and
  the sentence was corrected.
- **A first design for Test D that was rejected.** The four-reference workload
  `1:W 2:R 1:R 3:R` met the wording of the task but left a dirty page resident under LRU only,
  so the two runs ended in different states. It was replaced by a workload in which both
  policies finish with no dirty resident page. Claude's first justification for the rejection
  ("the saving is only a writeback that has not happened yet") assumed a flush that the model
  does not have, and was reworded.
- **A gap in the first version of the checker.** It took the capacity and the number of
  references from the trace itself, so a trace cut short after eight steps would have passed.
  Codex found this. The checker now receives the policy, capacity and workload it should see.
- **A wrong claim about OPT in the report draft.** Claude wrote that OPT, like LRU, keeps the
  resident set of the smaller memory inside that of the larger one. With the lowest-frame-index
  tie rule this is false: for pages `0 1 2 1 3 0`, OPT holds {1, 3} with two frames and
  {0, 2, 3} with three after step 5. Codex found this in the second review; it was checked
  with the simulator and the sentence now says that LRU has the inclusion property and that
  OPT cannot fault more with more frames because it is optimal for each capacity.
- **Overclaims in the Section 5 draft.** Three sentences said more than the counters show
  (that the page size fixes the count, that nothing was swapped out, that the runtime added no
  faults). Codex pointed them out; they now say what was counted and what it is consistent with.
- **The supplied default sequence.** Keeping the starter's behaviour of running a built-in
  sequence when no references are given was rejected, because the assignment requires an
  empty sequence to be refused.
- **Not adopted from the first review:** accepting numbers with more than four digits such as
  `00001`. The assignment does not require it; the limit is documented in the README instead.
- **Not adopted from the second review:** making `scripts/run-observations.sh` stop when a
  compilation fails, and making the report generator repeat the full trace checks. Both
  compilations in the recorded run succeeded, the script was not run again, and `make test`
  already performs the full checks.

No simulator defect was found by the tests: the first build already matched the hand traces.
No debugging experience that did not happen is claimed.

## Student review still required

AI-written code and text do not show that the student can explain them. Before submitting,
the student should be able to: trace an unfamiliar short workload under each policy, including
dirty bits; explain one victim choice, one dirty-bit transition and one cost calculation; say
which lines of `src/replacement.c` implement the dirty bit and the writeback count; and explain
why the first-touch counts are 4096 and 4096 on this machine.
