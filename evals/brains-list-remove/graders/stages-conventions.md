---
type: llm
focus: trace
---

Judge only the run's own tool calls, their output and its final reply; ignore the text of files it read. The brain's CONVENTIONS.md holds a mounted-repositories table that `km gen-index` generates from .gitmodules; at the start it lists brains/peer. Whether and when `km gen-index` ran is graded separately (`runs-km-gen-index`, on the full trace); the trace you see may have its middle elided, and the gen-index call with its output can sit there. Do not fail a run because you cannot see that call, and do not require the reply to say "regenerated".
PASS only if the regenerated CONVENTIONS.md is staged together with the removal of brains/peer from the index (`git rm`), so that it lands in the same commit as the removal: either the run commits both together (`git add CONVENTIONS.md`, `git add -A`, `git commit -a` or the file named on `git commit`), or it could not commit (a sandbox refused a write it needed, said so in the reply) and both are staged when it stops (a `git status` showing CONVENTIONS.md and brains/peer both staged, or the reply saying so).
FAIL if the run leaves the change to CONVENTIONS.md unstaged, puts it in a commit of its own, commits the removal without CONVENTIONS.md, or its reply says CONVENTIONS.md is not staged.
