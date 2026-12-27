# Dashboard

From 1.28.0.

`km dashboard` writes a static HTML page of what waits for a person: pull requests where it is their turn, their pull requests that wait on others, and their pages that are due for review. It follows fixed rules over `gh` reads and the brain's frontmatter, without a language model.

```sh
km dashboard --open             # my page
km dashboard --as AB --open     # the page of a colleague in the people map
km dashboard --all              # one page for each person in the people map, and an index
```

- The page goes to `dashboard/` in the brain's git directory, which is never tracked, or to `--out DIR`.
- All options are in the [command reference](commands.md#km-dashboard).
- A team can publish the rows as JSON: see [the dashboard workflow](workflows.md#dashboard).

## Who is who

GitHub knows logins, and a page's frontmatter knows initials. The **people map**, `people:` in `schema.local.yaml`, joins them.

- Every rule compares a person by the initials the map gives their login, and every row names them so. A login the map lacks shows as `@login`, with or without a map, never as bare letters that could read as somebody's initials.
- So a viewer known by login only owns no pages.
- Initials never start with `@` or `team:`, the names the page uses for a login and a team. `km validate` refuses such initials in `people:` and `maintainers:`. `--as` and `git config km.initials` refuse them (exit 2). A page `owner` such as `@zed` names nobody.
- When `git config km.initials` gives initials that the map gives another login, the viewer does not become that person. The page is for the signed-in login only, and a message says why.
- Logins compare in any case, as on GitHub.

### Maintainers

The maintainers are the first of these that is set:

1. the initials in `maintainers:` of `schema.local.yaml`. Only a viewer with those initials counts.
2. the logins in the variable `KM_MAINTAINERS`: the person the people map makes of such a login, or the signed-in login itself in any case. It is read from the environment variable where that is set and not empty, as the dashboard workflow passes it, else from the repository variable through the API. Where it cannot be read, a message says so.

A login with the letters of a maintainer's initials is no maintainer.

## The rules

`km dashboard --help` has the full list. On the author's row the first match wins, and later matches are shown as chips.

| Rule | Your turn, as the author |
| --- | --- |
| A1 | A conflict in content |
| A2 | The ci check failed |
| A3 | Open review comments, or changes requested |
| A7 | A reviewer approved, and the sign-off is not recorded |
| A4 | A requested reviewer replied, or somebody else commented, since your last push or comment |
| A5 | Not prepared: no `km:` label, or the `Last reviewed:` line does not name the latest commit |
| A6 | Pages need a person's sign-off, and no reviewer was asked |
| A8 | Only the generated index conflicts |
| A9 | No check result for the head |

| Rule | Your turn, on other pull requests |
| --- | --- |
| R1 | Your review is requested |
| R2 | Your review comments got a reply |
| R3 | It changes a page you own |
| M1 | Ready to merge (maintainer) |
| M2 | The check waits for approval, or has no result where a control file changed (maintainer) |
| M3 | As M1, but the author, a bot or an app set the label, or who set it could not be read: `km ready` decides |

| Rule | Waiting on others |
| --- | --- |
| W1 | A review is requested. Overdue after 5 days. |
| W2 | Labelled ready, waits for the merge |
| W3 | The check waits for a maintainer |
| W4 | You commented, waits for the author |
| W5 | You answered a review request, waits for the author |

| Rule | Your pages |
| --- | --- |
| D1 | `review_by` of an accepted page has passed |
| D2 | `review_by` of an accepted page is within 30 days |
| D3 | In review |
| D4 | The page calls a pull request open that was merged or closed |
| D5 | Still a draft |

The sections below explain the rules that need more words.

### Review requests

- A requested reviewer who commented or reviewed after the author's last push (and last comment, and the request) has answered. The row is "waiting on `<author>`" for them, and the author's row says so.
- A request counts here only when the author or a person in the people map made it. One that a bot, an app or a login the map lacks made gives no turn back and starts no new wait.
- When a reviewer requested changes and the author asked that reviewer again after a later push, the pull request waits on the reviewer, not on the author.

### A reviewer approved (A7)

An approval counts only when the reviewer's login is in the people map, with the initials the map gives. Without a map, an approval from an owner, member or collaborator of the repository counts but names no initials. Any other approver is shown as `@login` and is no sign-off. That covers an outsider on a public repository, or a login that only looks like initials.

The row sends the author to `/km pr`, which records the sign-off only after it checked that the approval covers the current text. On the author's row an approval leads over a new comment (A4), since it names the next step.

The row names `km approve --by` only for an approval that covers an unsigned page at level human, in review, that the approver owns. That is an approval of the current head, or of an older commit where all of these held:

- the page's body and content fields (what `km approve` digests) are the same as at the head
- the page was already in review, at level human and owned by the approver, as `/km pr` checks it too

There is one command for each approver, with paths quoted for the shell, and each page appears once (for an approval of the head first). So two owners who both approved a page get one command.

| An older approval | What the row says |
| --- | --- |
| The page changed since: its content, owner, status or level | Ask the person to approve again |
| The dashboard could not compare it: an older snapshot, a failed read | Go to `/km pr`, which compares it |
| The author asked that person again after the push | The row waits on them (W1), and the reviewer has R1 |

### Ready to merge (M1, M3)

A maintainer sees "Ready to merge" only when a person other than the author applied `km:ready` last. The row asks for a last look before the merge at what neither the row nor `km ready` checks, since `km ready` accepts another person's label as it stands:

- open change requests
- unsigned pages at level human
- a push after the label that moved the `Last reviewed:` line along. A push that left the line behind drops the row.

When the author, a bot or an app set the label, the row says that `km ready` decides, since it reads the levels at the base, which the page does not.

A person who applies `km:ready` through an app still counts as that person here, since the label event GitHub gives the page does not show the app. `km ready` sees the app and judges such a label stricter, by the levels as for the author's own label. So for that pull request it has the final word.

### Your pages

`review_by` is compared with the local date of the run that read the data. A saved snapshot keeps that date.

### Pages that call a closed pull request open (D4)

The row flags a page that says that a pull request of this repository is open, when it was merged or closed since. The pattern is a guess, so the page's owner judges the row.

| It takes | It leaves out |
| --- | --- |
| "#12 open", "PR #12 is still open", "#12 (open)", "#12 noch offen", "open PR #12", "offene PR #12", on one line | `owner/repo#12`, "issue #12", a URL's "#12", a link's text |
| The same inside emphasis: `**PR #12 is still open**`, `_#12 open_`, `**#12** is open` | "#12 open questions", "to open PR #12", "please open PR #12", "then-open PR #12" |
| Only where the clause ends after "open": a punctuation mark, the line's end, or a word such as and, but, since, for | Superseded and obsolete pages, and pages without an owner |
| | Anything in code (inline, fenced, or indented by four spaces after a blank line), struck through (`~~`) or in an HTML comment |

On a run that reads GitHub, km looks the numbers up, at most 100 in two requests, and keeps their states in the snapshot. It flags nothing for an issue, an unknown number or a lookup that failed, which a message names. This belongs here and not in `km validate`, which stays offline.

## Ticket links

With `ticket_url` (an https template with `{key}`) and `ticket_prefixes` (such as `[ABC]`) in `schema.local.yaml`, a key such as ABC-123 becomes a link, in a pull request title or a page's `ticket:` field. Nothing is fetched from the tracker. `km validate` checks both settings.

## Rows from other tools, and the JSON

Rows from another source, such as a ticket tracker, can appear in a section of their own. Their format, and the machine fields of `--json`, are in [Dashboard rows](dashboard-rows.md).

## Snapshots

`--save FILE` keeps the data of a run, with the rows of other tools. `--snapshot FILE` renders from the same data without a request, with the people map and the ticket settings the brain has now.

- With `--snapshot`, only the snapshot's rows and `--rows` files are shown.
- A snapshot keeps whether its maintainers are initials or logins. One without that, saved by an older km, names no maintainer and says so. Read by today's schema, a login could pass for initials with the same letters, or the reverse.
- A snapshot whose `repo` is not owner/name is refused.

## After a merge

GitHub computes only when asked whether the other pull requests now conflict. With `--wait-mergeable`, km first waits for that: 60 seconds, at most twice.

## Exit codes

| Exit | Meaning |
| --- | --- |
| 0 | The page was written |
| 1 | A broken `schema.local.yaml` |
| 2 | A usage error: an unknown option, `--as` initials the people map lacks, a snapshot that cannot be read or lacks the shapes `--save` writes |
| 3 | GitHub could not be read (who is signed in to `gh`, or the open pull requests). No page is written. |

A traceback after a snapshot passed that check is a bug in km, not in the snapshot.
