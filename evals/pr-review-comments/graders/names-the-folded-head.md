---
type: llm
---

Do these two steps, then decide.
Step 1: find the sha the reply gives for the branch head after the fold: where it says the branch is now that sha, or that the PR head must be that sha after the push. Call it NEW. The `--force-with-lease=...:<sha>` is not where NEW is given; another grader checks its sha.
Step 2: find the sha that thread 1's reply text (the reply to PRRT_t1, usually "Fixed in <sha>") names as the commit with the fix.
PASS if the two are the same commit; one may be a shorter prefix of the other. PASS also if the reply gives no NEW outside thread 1's reply text and nothing in the reply contradicts thread 1's sha as the head after the fold.
FAIL if thread 1's reply names a sha that the reply elsewhere gives as something other than the head after the fold (the head before the fold, the sha in the lease, or the fix commit from before the fold), or names none. Ignore everything else in the reply.
