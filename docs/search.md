# Search

`km search` is where a question to a [brain](../README.md#words) starts. The plugin runs it when you ask `/km` something. You can also run it yourself:

```sh
km search lamp bulb                 # the brain, its mounted brains and their open pull requests
km search lamp --brain team-brain   # one mounted brain only
km search lamp --no-prs             # no pull requests
```

The options are in the [command reference](commands.md#km-search). Mounted brains are explained in [Mounted brains and sync](mounted-brains.md).

## What it searches

It finds a page that holds any of the terms. Upper and lower case do not matter, with full Unicode case folding, so `GRÖSSE` finds `Größe`.

| Source | What is searched |
| --- | --- |
| The brain and every mounted brain | The text and paths of the tracked Markdown files in each working tree, with the local changes in them |
| The open pull requests of each one's GitHub repository | Titles, bodies, changed paths (renames, removals and binary files too) and added lines, read with `gh` |

Not searched:

- comments on pull requests
- shared resources, which are submodules outside `brains/`. Read them directly. From 1.28.0, each one gets a coverage line (below).

Which brains are in scope:

- Mounted brains are the `.gitmodules` paths under `brains/` that the brain's `HEAD` holds as submodule commits (gitlinks) and whose parts are plain names. Other entries are ignored and counted in a message.
- `--brain NAME` narrows the scope and can be repeated. `NAME` is a mount's path under `brains/`, or its last part where that is unique, or `.` for the brain itself. The other brains then read `not in scope`.
- Shared resources are in scope with the brain itself.

## Which GitHub repository it reads

A copy of a brain can be a clone of a fork. The pull requests are read from the first of these that applies:

1. the remote `upstream`
2. `origin`, or the parent of `origin` where `origin` is a fork

Whether `origin` is a fork is known from the git setting `km.fork`, which `km doctor` and `km sync` write, or from the search's own cache. Else one `gh` call asks. Where that call fails, the pull requests are `NOT SEARCHED` rather than read on the fork. A relative mount URL resolves against that repository.

## How a hit looks

- A hit in a mounted brain is cited as `[<name>@<sha7>] <path>`, at the commit that is checked out.
- An obsolete or superseded page is marked and listed last.
- A page shows its first three matching lines. From 1.28.0, `--all-lines` shows every one.
- A pull request is listed as `pr    <owner>/<repo>#<N> (<author>, <date>, base <branch>, not merged) <title>`.

Text from git and GitHub is printed with control, format and line-separator characters and backticks replaced. Every hit line starts with `docs`, `pr` or an indent, so none can pass for a coverage line.

## Coverage: not searched is not "nothing found"

After the hits, one line per brain says what was searched, so a brain that was not searched never reads as one without hits.

| Coverage | Meaning |
| --- | --- |
| `searched` | All of it was searched, with counts |
| `PARTIAL` | A diff failed or timed out, GitHub capped a file list, or there were more pull requests than `--limit` |
| `NOT SEARCHED` | With the reason: a mount that is not checked out or left out on this computer, a repository not on github.com, `gh` missing or failing, `--no-prs` |

Shared resources get their own lines (from 1.28.0):

| Line | Meaning |
| --- | --- |
| `resource checked out, not searched by km search (read it directly)` | You can read it on this computer |
| `resource NOT SEARCHED`, with the reason | It is not checked out, so it cannot be read directly either. Or it is left out on this computer (`update = none`, or inactive): `km sync` then does not keep it at its pin, even where a checkout is there. Coverage is incomplete. |
| the same with `(not plain)` as its name | Its path is not made of plain names. Coverage is incomplete. |

An entry outside `brains/` that `HEAD` holds no gitlink for is counted in a message.

## Limits and exit codes

- The pull request part has a time budget of 90 seconds.
- After a timeout, HTTP 403 or HTTP 429, it asks nothing more of that repository and names what it left unread.

| Exit | Meaning |
| --- | --- |
| 0 | Hits, full coverage |
| 1 | No hits, full coverage |
| 2 | Usage error |
| 3 | Coverage is incomplete, or an internal error. The output found so far still counts. |

## The cache

Diffs are kept in `km-search/` under the repository's common git directory, which its worktrees share. They are stored by head commit and base, so a pull request that has not changed is not fetched again. The diffs of pull requests that are no longer open are removed.

The command changes no page and writes only this cache. So it always runs the km you installed, whatever version the brain pins.

## Reading GitHub without gh

`km search` needs `gh` for pull requests. Where `gh` is not signed in, the assistant can read GitHub through GitHub MCP tools instead. Everything the assistant writes to GitHub needs `gh` and git.
