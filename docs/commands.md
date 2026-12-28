# Commands

You can use km in two places:

- **In Claude Code**, with the plugin. Ask in your own words, or type `/km` and a short form.
- **In a terminal**, with the command `km`. The checks in ci and in the pre-commit hook run this command too.

## In Claude Code

| You type | What happens |
| --- | --- |
| `/km` and a question | Searches the brain and its mounted brains, answers with sources |
| `/km @<name> ...`, `/km @all ...` | Asks one [mounted brain](mounted-brains.md), or also the shared resources |
| `/km` and something to keep | Saves a note, a decision or a meeting transcript. It finds the type itself and asks before it writes. |
| `/km update <page>: ...` | Changes a page |
| `/km review <page>` | The AI checks the facts of a page against its sources |
| `/km approve <page>` | Records a [sign-off](sign-off.md) |
| `/km pr` | Prepares the pull request of your branch, or reviews one |
| `/km queue` | What waits for [review](review-queue.md): pages and open pull requests |
| `/km lint` | Runs the checks |
| `/km sweep` | From 1.28.0. Read-only: finds copies of facts that no longer match the original. It goes by the Topic table in the brain's `CONVENTIONS.md`. |
| `/km sync` | Brings this copy, and a fork, up to the upstream brain |
| `/km brain add <url>`, `/km brain list`, `/km brain remove <name>`, `/km brain reset <name>` | Manages [mounted brains](mounted-brains.md) |
| `/km brain fix @<name> ...`, `/km contribute @<name> ...` | Proposes a change to another brain by pull request |
| `/km contribute --finish <PR-url>` | After the merge: turns your own copy of the page into a link to the merged one |
| `/km init`, `/km init --team` | Creates a personal or a [team brain](team-brain-setup.md) |
| `/km check my setup` | What this computer still needs for the brain (`km doctor`) |
| `/km upgrade` | Moves the brain to the installed km version |
| `/km help` | All commands |

## In a terminal

### Install

Install a release by its commit, not by its tag, so that a tag moved later cannot change what you run:

```sh
git ls-remote https://github.com/pasrom/km refs/tags/v1.27.1       # shows the commit
KM_SHA=paste-the-commit-here
pip install "git+https://github.com/pasrom/km@$KM_SHA"             # v1.27.1
```

Or run it without installing:

```sh
uvx --from "git+https://github.com/pasrom/km@$KM_SHA" km validate   # v1.27.1
```

It needs git and Python 3.11 or newer. The plugin brings its own copy of km, so you do not need this for `/km`.

### Which km runs

Every command takes `--root DIR`. The default is the git work tree around the current directory.

A brain pins a km version by its commit. When you run another version, km runs the pinned one through `uvx`, so your result matches ci. Up to 1.27.1 the plugin's `km` said that it did, but ran its own code. km compares the version numbers only: a km from the main branch that still calls itself 1.27.1 runs itself in a brain that pins 1.27.1. Where that is not possible (no uv, no network, a pin to a movable tag, workflows that disagree) it runs the installed km and says so. `KM_LOCAL=1` keeps the installed one.

These always run the installed km: `init`, `upgrade`, `doctor`, `list`, `sync`, `search`, `ready`, `automerge`, `signoff`, `dashboard`, and `--help` of every command.

Messages of km call a page a doc. A usage error exits with 2.

### km validate

```text
km validate [--signoff-since BASE] [FILE ...]
```

Checks frontmatter, links (dead: a target that the git index does not list), [the gate](settings.md#the-gate) and whether the indexes are complete. With files, it checks only those and leaves out what needs the whole brain, such as the indexes. An error exits with 1, a warning does not.

`--signoff-since BASE` also checks that every changed page is signed off, or in review with its AI review recorded where a person signs off. See [the sign-off check](sign-off.md#the-sign-off-check-in-ci).

### km gen-index

```text
km gen-index [--check]
```

Refreshes the generated `## Documents` lists in the `_index.md` files, and the table of mounted repositories in `CONVENTIONS.md`. It creates a missing `_index.md` in a brain that generates them. Each index links the pages of its folder and the index of every folder right below it, so every page can be reached from the top. It reads tracked files only, so `git add` a new page first. `--check` writes nothing and exits with 1 when something would change.

### km list

```text
km list [--status STATUS] [--type TYPE] [--audience AUDIENCE] [--tag TAG] [--owner OWNER]
        [--signoff {ai,human}] [--due DATE] [--fields FIELDS] [--all] [--json] [PATH ...]
```

Lists pages from their frontmatter. For example, `km list --status review --signoff human` shows what waits for a person, and `km list --status accepted --due today` what is overdue. It exits with 1 when no page matches.

### km search

```text
km search [--brain NAME] [--no-prs] [--limit N] [--max-hits N] [--all-lines] [--json] TERM ...
```

Searches the pages and open pull requests of the brain and its mounted brains, and says what was searched. `--all-lines` is from 1.28.0. `--limit` is the number of diffs read per brain (300), `--max-hits` the number of hits listed per brain (20). See [Search](search.md).

### km promote

```text
km promote SLUG SOURCE [--folder FOLDER] [--type T] [--title T] [--author A] [--owner O]
           [--audience A] [--ticket KEY] [--replace] [--stub-source]
km promote stub SOURCE --to PATH
```

Creates a page in review from a note. The note stays, unless `--stub-source` turns it into a stub that points to the page. A new page needs `--folder`, and a type from `--type` or the note. A note from another repository that names no author needs `--author`. `km promote stub` writes only the stub.

### km approve

```text
km approve PAGE ... --by WHO [--at YYYY-MM-DD] [--review-by YYYY-MM-DD]
```

[Signs off](sign-off.md#km-approve) pages in review. `WHO` is a person's initials, or `ai:<model>` for a page at level ai. Pages that link to each other are signed off in one call. An accepted page whose text is unchanged is refused: `km demote` it first.

### km demote

```text
km demote [--apply]
km demote PAGE ...
```

Without pages: lists the accepted pages past their review date, and with `--apply` sends them back to review. Without `--apply` it exits with 1 when there are any. With pages: sends those back to review now, for example in the commit that changes them.

### km serve

```text
km serve
```

Builds the served bundle for AI tools under `dist/served/`, from the accepted pages. `internal.jsonl` holds all of them, the customer pages too. `customer.jsonl` holds only the customer pages.

### km repin

```text
km repin PAGE ...
km repin --cites PAGE ... (--file URL=PATH ... | --dir LOCAL=URLPREFIX ...)
```

Pins the `sources` and `translates` of a page to their staged content, so `git add` a changed source first. With `--cites`, it pins the external files that a page cites, against local copies. A signed-off page whose pins change goes back to review.

### km cite add

```text
km cite add PAGE URL --file COPY [--title TITLE] [--version VERSION]
```

Records an external file (SharePoint, OneDrive) that a page cites, by the sha256 of a local copy. km uploads and downloads nothing.

### km cites check

```text
km cites check [PAGE ...] (--file URL=PATH ... | --dir LOCAL=URLPREFIX ...)
```

Compares cited files with local copies: current, stale, unchecked or invalid. It exits with 1 when one is stale or invalid.

### km init

```text
km init DIR --initials XX [--folder DIR=PURPOSE ...]
km init DIR --team --initials XX --name NAME --desc TEXT --folder DIR=PURPOSE ...
```

Creates a personal brain, or a [team brain](team-brain-setup.md). More options: `--rule` for a placement rule, `--profile`, `--runner` for the [runner](self-hosted-runners.md) (these three for a team brain), and `--pin` for another km release or commit.

### km upgrade

```text
km upgrade [--pin VERSION] [--force]
```

Moves the km pins of a brain to the installed version, and brings the [workflows](workflows.md) that km shipped up to date. Read `git diff` before you commit. It does not move a pin back to an older km without `--force`.

### km doctor

```text
km doctor [--offline]
```

[Checks this computer](mounted-brains.md#km-doctor) for the brain. It exits with 1 when a check failed.

### km sync

```text
km sync [--quiet] [--offline] [--max-age AGE] [--no-init]
```

[Brings this copy](mounted-brains.md#km-sync), a fork and the mounted brains up to the upstream brain, by fast-forward only. `--no-init` names a mounted brain that is not checked out and does not clone it.

### km dashboard

```text
km dashboard [--as INITIALS | --all] [--out DIR] [--open] [--json] [--repo OWNER/NAME]
             [--rows FILE ...] [--snapshot FILE] [--save FILE] [--wait-mergeable]
```

From 1.28.0. Writes a static HTML page of [what waits for a person](dashboard.md). `km dashboard --help` lists its rules.

### Commands that the workflows use

You can run them by hand to see why a workflow decided as it did. `OWNER/NAME` is the repository, `N` the pull request.

| Command | Answers | Exit |
| --- | --- | --- |
| `km ready OWNER/NAME N [--head SHA]` | Does the label `km:ready` [count](review-queue.md#when-kmready-counts)? | 0 yes, 1 no |
| `km automerge OWNER/NAME N [--signoff-app ID]` | May the [automerge](workflows.md#automerge) workflow merge it? With the approval bot, give the number in `KM_SIGNOFF_APP_ID`, else pages at level human count as unsigned. | 0 yes, 1 no |
| `km signoff OWNER/NAME N` (from 1.28.0) | Does a person's approval on GitHub [sign off](sign-off.md#the-approval-bot) its pages? | 0 success or neutral, 1 failure |

`--head` is the commit the queue saw. Where the levels decide, another head does not count. Another person's label counts at any head.
