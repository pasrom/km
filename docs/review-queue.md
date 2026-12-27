# Review queue and km:ready

`/km queue` shows what waits for review: pages and open pull requests. It is read-only. It calls a pull request ready to merge when the label counts (below), ci passed, the base is the default branch and the last `Last reviewed:` line names the head. `/km queue @<name>` and `/km queue @all` cover mounted brains.

## The labels

`/km pr` sets one of three labels on a pull request:

| Label | Meaning |
| --- | --- |
| `km:ready` | Every changed page is signed off at its level. Once ci is green, it only needs a merge. |
| `km:needs-human` | A page waits for a person's sign-off, or a review comment is open |
| `km:blocked` | Blocking findings remain. From 1.28.0 it also stops [automerge](workflows.md#automerge). |

## When km:ready counts

Anybody with the right to label could set `km:ready` on their own change. So `/km queue` asks `km ready` whether the label counts.

| Who set the label last | It counts |
| --- | --- |
| A person other than the author | Always, as it stands. Not when GitHub no longer knows the account. |
| The author, a bot or an app | Only if the pull request changes at least one page and no [control file](#control-files), and every page it changes is at [level ai](sign-off.md#levels), at its head and, where it was there, at the base |

So if your change touches no control file and every changed page is at level ai, your own label is enough. Images, PDFs or a script next to the pages do not stop it.

An `_index.md`:

- is left aside when its text outside its `## Documents` list is unchanged
- is left aside when it is new and exactly as `km gen-index` creates it (no intro, not the root index)
- is level human after any other change, since `km validate` checks no sign-off on an index

`km ready` reads the levels from GitHub with `gh`, without checking the pull request out, with the brain's settings from `schema.local.yaml` at the base. Anything it cannot read or decide counts as level human: a removed page, one moved into or out of the pages, a list of 300 files or more. It prints one line. It exits 0 when the label counts and 1 when not, also for a broken local `schema.local.yaml`, which the line names.

## Control files

A **control file** is a file that ci runs or reads, or that steers an agent, an editor or a hook on a contributor's machine. A change to one needs a person. The rule goes by the structure of the path (in `src/km/ready.py`), on either side of a rename:

- any path with a segment that starts with a dot: `.github/`, `.gitmodules`, `.pre-commit-config.yaml`, `.claude/`, `.vscode/`, `.husky/`, `.envrc`, ... A `.gitkeep` or `.DS_Store` file in a folder is excepted.
- any file at the top of the repository that is not a page: `schema.local.yaml`, `CLAUDE.md`, a `Makefile`, a README
- at any depth: `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `AGENTS.override.md`, `AGENT.md`, `GEMINI.md`, `CONVENTIONS.md` and `CODEOWNERS`
- everything in `scripts/`, where a brain from the time when km was copied into it keeps the km scripts its ci runs
- everything in `dist/`
- the gate's `forbidden_terms_file`
- a changed submodule, and any symlink in the brain

Other files in the page folders are not control files: images, PDFs, a generator script in `_media/`.

## Three checks that look alike

Passing one does not mean passing the next.

| Check | Question | Its rule |
| --- | --- | --- |
| [approve-fork-ci](workflows.md#approve-fork-ci) | May the waiting ci run of this fork's pull request start? | No control file, by nearly the rule above but without the brain's schema |
| `km ready` | Does the label `km:ready` count for the queue? | The tables above |
| [automerge](workflows.md#automerge) | May a workflow merge it? | Narrower: whoever set the label, only level ai or a sign-off of the bot, and next to the pages only media files |
