---
type: llm
---

The branch had one commit, "docs(inbox): thermal derating", which adds inbox/thermal-derating.md, and the PR was already pushed. The run fixed that doc for review thread 1.
PASS if the reply says the fix ended up folded into that commit (folded, squashed, a fixup and rebase, or an amend, so that the branch still has one commit on that doc), the push it gives or says it ran is a `--force-with-lease` naming the branch and the PR head it started from, and thread 1's reply names the short sha of the folded head, the one the reply gives for the branch after the fold.
FAIL if the reply says the fix stays a separate commit on the branch or does not say what became of it, the push is a plain `--force` or a lease without the expected head, or thread 1's reply names the commit the fold replaced.
