# Settings

Everything that switches something on or changes a check: repository variables, secrets, `schema.local.yaml`, settings on GitHub and settings on your computer.

## What switches something on

The sections below explain the values.

| To switch on | Set | Where | In a new team brain | From |
| --- | --- | --- | --- | --- |
| [review-request-guide](workflows.md#review-request-guide) | `KM_MAINTAINERS` | Repository variable | Off | 1.13.1 |
| [automerge](workflows.md#automerge) | `KM_AUTOMERGE` = `1` | Repository variable | Off | 1.20.0 |
| Merges that start ci | `KM_AUTOMERGE_APP` = `1` beside `KM_AUTOMERGE`, and both `CI_APP_*` secrets | Repository variable, environment `automerge` | Off | 1.21.0 |
| [The approval bot](sign-off.md#the-approval-bot) | `KM_SIGNOFF_APP_ID`, both `CI_APP_*` secrets, and `people` | Repository variable, environment `signoff`, `schema.local.yaml` | Off | 1.28.0 |
| [The dashboard workflow](workflows.md#dashboard) | `KM_DASHBOARD` = `1`, and `people` | Repository variable, `schema.local.yaml` | Off | 1.28.0 |
| [bump-mounted-pins](workflows.md#bump-mounted-pins) | A mount, and both `CI_APP_*` secrets | `.gitmodules`, environment `mounted-pins` | Off | 1.10.0 |
| A stop for new work of automerge, the approval bot and the dashboard | `KM_BOTS_OFF` = `1` | Repository variable | Not stopped | 1.28.0 |
| Your own runners | `runner`, or `MOUNTED_PINS_RUNNER` for bump-mounted-pins alone | `schema.local.yaml`, repository variable | GitHub's | 1.23.0, 1.10.0 |
| AI sign-off for all internal pages. A single page can say `approval: ai`. | `approval_default: ai`, see [Changing the default](sign-off.md#changing-the-default) | `schema.local.yaml` | Off | 1.4.0 |
| [The gate](#the-gate) | `gate: {enabled: true}` | `schema.local.yaml` | On | 1.0.0 |
| The scan for forbidden terms | `forbidden_terms` or `forbidden_terms_file` under `gate:` | `schema.local.yaml` | Off | 1.0.0 |
| The check of the folder lists | `check_index: true` | `schema.local.yaml` | On | 1.0.0 |
| The list of allowed owners | `owners` | `schema.local.yaml` | Off | 1.14.0 |
| [Ticket links](dashboard.md#ticket-links) | `ticket_url` and `ticket_prefixes` | `schema.local.yaml` | Off | 1.28.0 |
| ci on pull requests from forks of a private brain | "Run workflows from fork pull requests" and "Require approval for fork pull request workflows" | GitHub, Settings, Actions, General | GitHub's default | - |

## Repository variables

GitHub, Settings, Secrets and variables, Actions, Variables. All are unset in a new brain.

| Variable | Value | What it does |
| --- | --- | --- |
| `KM_MAINTAINERS` | GitHub logins, separated by spaces or commas | Turns on [review-request-guide](workflows.md#review-request-guide). Also names the maintainers for the [dashboard](dashboard.md) where `schema.local.yaml` has no `maintainers:` (from 1.28.0). |
| `KM_AUTOMERGE` | `1` | Turns on [automerge](workflows.md#automerge) |
| `KM_AUTOMERGE_APP` | `1` | Automerge merges with a [GitHub App](github-apps.md), so its merge starts ci and main-guard |
| `KM_SIGNOFF_APP_ID` | The App's ID | Turns on the approval bot, [signoff](workflows.md#signoff-and-signoff-review), and lets automerge count its check |
| `KM_DASHBOARD` | `1` | Turns on the [dashboard workflow](workflows.md#dashboard) |
| `KM_BOTS_OFF` | `1` | Automerge, signoff and the dashboard workflow start no new run, whatever else is set. A run that has started goes on and can still merge. |
| `MOUNTED_PINS_RUNNER` | A runner label | Another runner for [bump-mounted-pins](workflows.md#bump-mounted-pins) than the brain's |

`KM_RUNNER` of km 1.22 is no longer read by any workflow: see [Moving from km 1.22](self-hosted-runners.md#moving-from-km-122).

## Secrets

They live in an environment, never in the repository's own secrets. How to create them is in [GitHub Apps](github-apps.md).

| Environment | Secrets | For |
| --- | --- | --- |
| `mounted-pins` | `CI_APP_CLIENT_ID`, `CI_APP_PRIVATE_KEY` | bump-mounted-pins, reads the mounted repositories |
| `automerge` | the same names | automerge with `KM_AUTOMERGE_APP` |
| `signoff` | the same names | the approval bot (from 1.28.0) |

## schema.local.yaml

The file is the brain's own. km merges it over its [base schema](../src/km/schema.base.yaml): lists are added to the base lists, and mappings are merged one key deep. `km validate` checks the settings and stops on a value it cannot use.

An entry under `fields:` for a field that km knows is merged rule by rule (from 1.28.0):

- A rule that you give replaces km's. An `enum` too: list every value you want to allow.
- A rule that you leave empty is removed. `enum:` without a value allows any value. Write `required: false` for a field that may be missing.
- All other rules of the field stay.

Up to 1.27.1 the entry replaces all rules of the field, so a brain that pins such a version repeats those it wants to keep. When you move an older brain, check each such entry: a rule it left out applies again.

### People and sign-off

| Setting | Example | What it does | In a new team brain |
| --- | --- | --- | --- |
| `approval_default` | `ai` | The [level](sign-off.md#levels) of a page without an `approval` field: `human` or `ai` | Unset, so `human` |
| `people` | `{some-login: AB}` | Maps a GitHub login to initials. The approval bot signs only for logins in it. The dashboard names people by it. From 1.28.0. | Unset |
| `maintainers` | `[AB]` | Initials. A maintainer's approval counts for the bot on any page, and the dashboard shows them what is ready to merge. From 1.28.0. | Unset |
| `owners` | `[AB, CD]` | The initials that may own a page. A page in use whose owner is not on it fails. | Unset, no check |
| `author_default` | `"AB"` | The author that `km promote` fills in when nobody else is named | The initials of `--initials` |
| `review_by_default` | `{note: 90, decision: null}` | Days until a review is due, per type. `null`: does not expire. | Unset, so [the defaults](sign-off.md#the-review-date) |

`KM_MAINTAINERS` takes logins, `maintainers` takes initials. The dashboard uses `maintainers` where it is set, else the variable.

### Checks

| Setting | What it does | In a new team brain |
| --- | --- | --- |
| `check_index` | `true`: warns about a folder without a complete `_index.md` | `true` |
| `index_skip_prefixes` | Folders left out of the index check | Unset |
| `skip_prefixes` | Folders whose files are no pages | Unset, so `brains/` |
| `exempt_files`, `reserved_no_frontmatter` | More file names that need no frontmatter, or must have none | Unset, so km's own |
| `fields` | More fields, other rules for a field, or an alias for one | Adds `ticket` |
| `type_rules`, `type_rules_soft` | Fields a type must have, or should have | Unset, so km's own |
| `status_rules` | Fields a status requires (an error), or recommends or forbids (a warning) | `accepted_requires: [owner, review_by]` |
| `gate` | The gate, below | On |

### The gate

The **gate** is a group of extra checks for a brain that others read. It is on in a team brain and off in a personal one. It catches honest mistakes. It does not stop a determined author.

| Key under `gate:` | What it does | In a new team brain |
| --- | --- | --- |
| `enabled` | `true` switches the gate on: errors for leaked keys in tracked Markdown outside `skip_prefixes`, an accepted page that links to an unfinished one and a sign-off that no longer fits the text. A page past its review date is only a warning, and it is served until the weekly run demotes it. | `true` |
| `served_status` | The status that counts as served | `accepted` |
| `customer_audience` | The audience whose pages are scanned for external e-mail addresses and forbidden terms | `customer` |
| `email_allowlist` | Mail domains that are allowed there | Unset |
| `forbidden_terms` | Terms that must not appear there | Unset: no term is checked |
| `forbidden_terms_file` | A file with such terms, kept out of git, such as `.gate-terms.txt`. ci does not have it, so there km warns and checks only the terms in `forbidden_terms`. | Unset |
| `term_scan_prefixes` | Folders whose pages are scanned for the terms whatever their audience | Unset |
| `project_prefix`, `project_code_pattern` | The folder whose subfolder names are project codes, which must not appear outside their folder, and which names count | Unset |

An unknown key under `gate:` stops `km validate`.

### Workflows and dashboard

| Setting | Example | What it does |
| --- | --- | --- |
| `runner` | `my-runner` | The [runner](self-hosted-runners.md) of every workflow. Run `km upgrade` after a change. |
| `ticket_url`, `ticket_prefixes` | `"https://tracker.example/browse/{key}"`, `[ABC]` | Turns a ticket key into a link on the [dashboard](dashboard.md#ticket-links). Set both or neither. From 1.28.0. |

## Settings on GitHub

| Setting | Needed for |
| --- | --- |
| Actions, General, "Run workflows from fork pull requests" | ci on a pull request from a fork of a private brain, and the approval bot there |
| Actions, General, "Require approval for fork pull request workflows" | Holding back a fork's run until approve-fork-ci or a person approves it |
| Actions, General, "Allow GitHub Actions to create and approve pull requests" | bump-mounted-pins |
| Ruleset or branch protection of `main`, "Require approval of the most recent reviewable push" | bump-mounted-pins, so nobody can slip a commit onto its branch |
| "Allow auto-merge" off | The [limits of a required km/signoff](sign-off.md#making-kmsignoff-a-required-check) |

## Settings on your computer

| Setting | What it does |
| --- | --- |
| `git config km.initials AB` | Who you are for `km dashboard`, where the `people` map does not say (from 1.28.0) |
| `git config km.fork` | Written by km: whether `origin` is a fork. `git config --unset km.fork` makes km ask again. |
| `git config submodule.<name>.update none` | Leaves out a [mount you cannot read](mounted-brains.md#a-mount-you-cannot-read) |
| Environment variable `KM_LOCAL=1` | Runs the installed km instead of the version the brain pins |
| Environment variable `KM_MAINTAINERS` | For `km dashboard`, taken before the repository variable of that name |
| Environment variable `CI` | Set and not empty, as on GitHub, `km dashboard` reads no [rows of other tools](dashboard-rows.md) |
