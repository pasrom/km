# Workflows of a team brain

`km init --team` writes these GitHub Actions workflows into a brain, ten files in all. This page has one section for each, with the same headings. How to switch them on is also in one table: [Settings](settings.md).

| Workflow | What it does | State after `km init --team` | Minimum km pinned in `ci.yml` |
| --- | --- | --- | --- |
| [ci](#ci) | Checks every pull request, builds the served bundle | On | - |
| [staleness](#staleness) | Sends pages past their review date back to review, weekly | On | - |
| [main-guard](#main-guard) | Reports a push to `main` without a pull request | On | - |
| [approve-fork-ci](#approve-fork-ci) | Approves the waiting ci run of a fork's pull request that changes no control file | On | 1.11.0 |
| [review-request-guide](#review-request-guide) | Comments when a maintainer is asked too early | Off until `KM_MAINTAINERS` is set | - |
| [automerge](#automerge) | Merges a pull request that needs nobody's judgement | Off until `KM_AUTOMERGE` is `1` | 1.20.0, or the version signoff needs once `KM_SIGNOFF_APP_ID` is set |
| [signoff and signoff-review](#signoff-and-signoff-review) | Records an approval on GitHub as a sign-off | Off until `KM_SIGNOFF_APP_ID` is set | 1.28.0 |
| [dashboard](#dashboard) | Publishes what waits for whom as JSON | Off until `KM_DASHBOARD` is `1` | 1.28.0 |
| [bump-mounted-pins](#bump-mounted-pins) | Opens a pull request when a mounted brain has news | Off until the brain has a mount, and its App | - |

km 1.27.1 writes seven of them. Before the release of 1.28.0, a km from the main branch already writes signoff, signoff-review and dashboard too, into a brain that it pins to 1.27.1. They do nothing there until the pin moves.

## What holds for all of them

**A brain does not carry the km package.** The workflows that run km install it through this repository's GitHub Action, at the commit that the brain pins. The brain carries km's workflow files and one script, `.github/scripts/bump-mounted-pins.py`.

**`km upgrade` keeps them up to date.** It adds a workflow that is missing. It replaces a copy that is still a version km shipped, so fixes reach the brain. A copy that the brain changed is the brain's own: it stays, with a message. To take km's version, delete the copy and run `km upgrade`. This does not hold for `ci.yml` and `staleness.yml`: they belong to the brain, and `km upgrade` moves their pins and makes the changes named in their sections.

**One switch stops the bots.** While the repository variable `KM_BOTS_OFF` is `1`, automerge, signoff and dashboard start no new work (from 1.28.0). A run that has started goes on to its end: an automerge run can still merge, and a signoff run can still post its check. The other workflows go on, approve-fork-ci and staleness too.

**`GITHUB_TOKEN` starts almost no workflow.** GitHub starts none for a push, a merge or a label that another workflow makes with this token. Two things do start: a workflow that is started by `workflow_dispatch`, and the checks of a pull request that is opened or updated, which then wait for a person's approval ([GitHub's rules](https://docs.github.com/en/actions/concepts/security/github_token)). The sections say where that matters.

**The code of a pull request is not run.** approve-fork-ci, review-request-guide, automerge and signoff run from the default branch and never check out the pull request's code. ci and signoff-review are different: a fork's pull request runs its own copy of them, and the author can change that copy. On your own hardware, read [Security](self-hosted-runners.md#security) first.

## ci

**What it does.** It checks the brain:

- `km validate`, on a pull request with the [sign-off check](sign-off.md#the-sign-off-check-in-ci). So a page that is not signed off, and not in review with its AI review recorded, fails.
- `km gen-index --check`: the lists in the `_index.md` files are up to date.
- After a push to `main`, `km serve` builds the served bundle, and the workflow uploads it as the artifact `served-bundle`.

**When it runs.** On a push to `main`, on every pull request, and on `workflow_dispatch`. The last one is for a pull request that a workflow opens with `GITHUB_TOKEN`: its own run waits for a person. Such a workflow (a pin bump, say) starts ci on its branch, and the pull request gets its check.

**What turns it on.** Nothing, it is on. For a pull request from a fork of a private brain, GitHub needs the setting "Run workflows from fork pull requests".

**What it never does.** As km ships it, it runs nothing from the checkout, only km on the pages, with a read-only token. A fork can change that in its copy: see [approve-fork-ci](#approve-fork-ci).

**In your own workflow** you can use the same action:

```yaml
- uses: pasrom/km@<commit> # v1.27.1, installs the km CLI at that commit
- run: km validate
- run: km gen-index --check
```

The action has one input, `python-version`, for the Python km runs on (3.11 or newer, default 3.11). The job's own Python is left as it is.

**km upgrade** adds the `workflow_dispatch` trigger and the sign-off check to a km ci workflow that lacks them.

## staleness

**What it does.** It keeps old knowledge out of the served set:

1. It runs `km demote --apply`: every accepted page whose `review_by` has passed goes back to `status: review` and loses its sign-off. Types that do not expire are left alone.
2. It commits the changes to `main` as `brain-ci` and pushes them. This is the one workflow that commits to `main` by itself, without a pull request.
3. It builds the served bundle again and uploads it. The push starts no ci run, so the demoted page would else stay served.
4. It runs `km validate`. An accepted page that links to a demoted one is now an error, so a red run tells the maintainer before the next pull request fails.

A page that `km demote` could not rewrite fails the run, and the others are still committed. The output names the owner of each page, who reviews it again. How to renew a page is in [Write and approve a page](writing-and-approving.md#renew-a-page-that-is-overdue).

**When it runs.** Mondays at 06:00 UTC, and by hand.

**What turns it on.** Nothing, it is on. It pushes to `main` with `GITHUB_TOKEN`. A ruleset or branch protection that refuses direct pushes to `main` refuses this one too, and the run fails. GitHub's bypass list takes roles, teams, GitHub Apps and Dependabot, and names no entry for `GITHUB_TOKEN`. This was not tested.

**What it never does.** It deletes no page and does not touch a page without a review date.

**km upgrade** adds `fetch-depth: 0` to the checkout step where it is missing, since the check of source pins needs the full history.

## main-guard

**What it does.** It makes a direct push to `main` visible, for a brain where GitHub does not enforce the rule: a private repository on a free plan. Every commit pushed to `main` must belong to a merged pull request, and a force push never passes. On a violation the run fails and opens an issue.

The first push into an empty repository is let through. It creates `main`, which is then the only branch, and no pull request was ever opened.

**When it runs.** On a push to `main`. A push made with `GITHUB_TOKEN`, such as the commit of the staleness workflow, starts no run and is not checked.

**What turns it on.** Nothing, it is on.

**What it never does.** It does not undo a push. And it has a known gap: a push that moves `main` to the head of an open pull request marks that request as merged, so it passes.

The local hooks that refuse such a push on your computer are in [Set up a team brain](team-brain-setup.md#the-local-hooks).

## approve-fork-ci

**What it does.** GitHub can hold the ci run of a fork's pull request until a person approves it ("Approve and run", also labelled "Approve workflows to run"). This workflow approves such a waiting run when the pull request touches no control file.

**What it cannot do.** It does not hold a run back. Which runs wait is a setting on GitHub: in a private repository "Require approval for fork pull request workflows". While that is off, a fork's run starts at once, with the workflow as its author changed it.

Its rule is nearly the one for [control files](review-queue.md#control-files), but without the brain's schema. It stops at:

- a path with a segment that starts with a dot (`.github/`, `.gitignore`, `.claude/`, ...)
- a file at the top that is not Markdown
- agent instructions or `CODEOWNERS` at any depth
- anything under `scripts/` or `dist/`
- a changed symlink or submodule
- 300 changed files or more

A script or another file in a page folder (a generator in `_media/`) does not stop it. km's ci runs nothing from the checkout, and from km 1.11.0 on, km keeps the checkout off `sys.path`.

It approves only when all of these hold. Anything else waits for a person.

- Every pull request from the branch targets the default branch, and exactly one is open.
- The ci run was made for this event, and at least 5 minutes after the last change of base of any of these pull requests. A fork's run names no pull request, so a closed one or an older base could share it.

**When it runs.** When a pull request from a fork into the default branch is opened, reopened or gets a new push (`pull_request_target`).

**What turns it on.** Nothing, it is on. In a private brain, both settings of [part 2 of the setup](team-brain-setup.md#part-2-give-access) must be on.

**What it never does.** It does not check out the fork's code.

**km init and km upgrade.** Beside a pin to a km older than 1.11.0, `km init` leaves the workflow out. `km upgrade` then does not add it, removes km's copy, keeps an earlier copy that approves data files only, and warns about one the brain changed. `km upgrade` adds it only where `ci.yml` is km's as YAML reads it, but for its action pins and branch name. A ci with steps of the brain's own would run a fork's code unreviewed, so that brain gets a message instead. It also notes a copy that sits beside a `ci.yml` that is not km's.

## review-request-guide

**What it does.** The maintainer merges pull requests labelled `km:ready`. The AI review and the sign-off of each page come first. When a maintainer is asked for a review of a pull request that is not `km:ready`, this workflow posts one comment. It lists:

- the changed pages with no AI review recorded (`reviewed_by`)
- the changed pages that are not signed off, with their level
- the next steps

Later requests update the comment. Once the pull request is labelled `km:ready`, it becomes a short message.

**When it runs.** When a review is requested, when a draft is marked ready, and when the label `km:ready` is set or removed. A fork author can request a reviewer only with the triage role or higher.

**What turns it on.** The repository variable `KM_MAINTAINERS`, with the GitHub logins of the maintainers, separated by spaces or commas.

**What it never does.** It leaves the review request in place. It reads the pages of the head commit from the API, without checking them out or running them, and parses only their frontmatter.

## automerge

**What it does.** It merges a pull request that needs no person's judgement, without the maintainer. It asks `km automerge`, and merges by rebase, at exactly the head it judged, only when every condition below holds. Where it looked at a pull request and did not merge, it posts one comment, updated in place, with one line for each condition that does not hold.

**When it runs.** After ci passes on a pull request (after a failed run it does not look at it, and posts nothing), when `km:ready` is applied, when a draft is marked ready, after the signoff workflow posted a success (from 1.28.0), or by hand with a number.

**What turns it on.** The repository variable `KM_AUTOMERGE` set to `1`, and km 1.20.0 or later pinned in `ci.yml`. Once `KM_SIGNOFF_APP_ID` is set, it needs the version that [signoff](#signoff-and-signoff-review) needs. The version is the one the pin's comment names, else the one `src/km/__init__.py` names at that commit. With an older or unknown one it merges nothing, with a notice.

### Conditions

The pull request:

1. It is open and not a draft. Its base is the default branch and was never changed.
2. It is labelled `km:ready` and, from 1.28.0, not `km:blocked`. `km:blocked` is a person's stop and is read again right before the merge.
3. No reviewer's latest review requests changes. A later comment does not take a request back.

What it changes, at least one page:

4. No [control file](review-queue.md#control-files) changed.
5. Every changed page is at [level ai](sign-off.md#levels), at its head and at the tip of the default branch, whoever set the label. Levels and `schema.local.yaml` are read there. A label that counts for the queue only because another person set it, on a page at level human or a control file, stays the maintainer's merge. The approval bot adds one exception, [below](#with-the-approval-bot).
6. Every other changed file is a media file: images, PDF, CSV or TSV. So a script beside a page, a hook or a Makefile waits for a person. SVG counts as media. ci and the workflows never render it; only a person who opens the file in a browser would run what it holds.
7. The last `Last reviewed:` line of its body is the full sha of the head. That line is the marker of the AI review.

The checks:

8. The `ci.yml` of the default branch runs the sign-off check, and the head carries the same `ci.yml` (the same blob). A branch from before a change to `ci.yml` is brought up to date first.
9. On exactly the head commit, every check run of `ci` passed, its sign-off job `validate` among them, and every other check passed, was skipped or is neutral. What counts are the commit's check runs and statuses, not the checks of the pull request, which follow a later push. Only the newest run of each check name in a check suite counts.
10. The ci run comes from a `pull_request` event, not from `workflow_dispatch`.
11. From 1.28.0: no `pull_request` run of `ci` on the head commit is queued or waits for approval. Such a run counts as pending, even beside another run that passed on the same commit. It blocks until it finishes or a new push moves the head. This includes the run of another pull request that shares the head, since a fork's run names no pull request.

And nothing of this moved while it was read.

What the conditions do not cover:

- ci does not run again when the default branch moves. Two pull requests that each passed can still be wrong together.
- GitHub's list of runs can leave out a fork's waiting run for minutes, and a run that ended before any job started leaves no check. In both cases, another run's pass on the same commit counts.
- Right before the merge, the head, the default branch, the labels and the reviews are read again, but not the checks.
- A failed ci check run of another check suite on the same commit keeps blocking until a new push.

### With the approval bot

From 1.28.0, with the [signoff](#signoff-and-signoff-review) workflow set up, a changed page at level human no longer waits for the maintainer. The pull request merges when all of these hold:

- The head carries a successful `km/signoff` check written by the sign-off App, whose id is in `KM_SIGNOFF_APP_ID`. A check of that name by another App or by a workflow does not count.
- The check lists the page as signed off. It names this pull request and the commit of the default branch it judged at: the tip, or an older one the tip descends from with no path of the pull request and no control file changed since.
- Each review it rests on is still its reviewer's latest approving, change-requesting or dismissed review, and approves with no text. This is read again right before the merge.

A moved page at level human stays the maintainer's. Every other condition stays, with one exception: the `Last reviewed:` line is not needed when the check signs off every changed page and none is at level ai. Each person approved the very text at the head.

**What it never does.** It never checks out or runs the pull request's code. `km` runs at the commit that the default branch's `ci.yml` pins, in a job with a read-only token. A separate job, which runs no km, reads the pull request, its reviews and the default branch again right before the merge, and merges.

### Merging with a GitHub App

- A merge made with `GITHUB_TOKEN` starts no workflow. So no push run of ci (the served bundle) and no main-guard follows it, until a person pushes to `main` the next time. A `km:ready` label that a workflow applies with `GITHUB_TOKEN` starts no run either.
- Optionally automerge merges with the token of a GitHub App. That merge starts ci and main-guard on `main`. Set `KM_AUTOMERGE_APP` to `1` once the App and its environment are set up as in [GitHub Apps](github-apps.md).
- Only the job that merges uses that environment, and only to merge. It mints a token for this repository alone, with Contents: write only. Comments are still made with `GITHUB_TOKEN`.
- With the secrets missing or no token minted, it merges nothing, says so in its comment and fails the run, since a merge with `GITHUB_TOKEN` would start no push run. This is from 1.28.0. In 1.27.1 it merges with `GITHUB_TOKEN` and then fails the run.
- The push runs end there: ci on a push starts no automerge run.

**km upgrade** adds the workflow only beside km's own `ci.yml`.

The header of `automerge.yml` lists more known limits.

## signoff and signoff-review

From 1.28.0.

**What they do.** They are the approval bot. A person signs off a page at level human by approving the pull request on GitHub. The bot records that as the check run `km/signoff`, written by a GitHub App. When an approval counts, what the check says and what stays with a person is in [The approval bot](sign-off.md#the-approval-bot), with its [residual risk](sign-off.md#residual-risk).

**When they run.**

- A review event of a fork's pull request runs that pull request's copy of the workflows with a read-only token, and it can wait for "Approve and run". So a review starts only `signoff-review`, which as km ships it does nothing.
- `signoff` starts when that run is requested, also while it waits. It runs from the default branch, with the secrets.
- `signoff` also runs on each push to the pull request, when it is opened, reopened or marked ready, and by hand.

**What turns them on.** The repository variable `KM_SIGNOFF_APP_ID`, with the App's id, after the setup in [GitHub Apps](github-apps.md). They also need:

- the `people` map in `schema.local.yaml`
- km 1.28.0 or later pinned in `ci.yml`. With an older one the workflow posts nothing, with a notice.
- in a private brain, the setting "Run workflows from fork pull requests". Else a fork's review starts no run.

**What they never do.** They never check out or run the pull request's code.

- The decide job installs the km that `ci.yml` pins and has a read-only token.
- The act job runs no km and holds the App's token (Checks: write, this repository only). It always posts a failure on the judged head. It posts a success or a neutral only while the pull request is open at that head, its base is still the default branch and its reviews are the ones the decide job read. Automerge checks the base commit itself. After a success it starts automerge.

## dashboard

From 1.28.0.

**What it does.** It publishes `km dashboard --all --json`, one page of rows for each person in the `people` map, as `dashboard.json` on the branch `km-dashboard`. The branch is one orphan commit that each run replaces, so it keeps no history. The rows are explained in [Dashboard](dashboard.md).

Next to km's rows the file holds:

- the people map, the time and commit of the data, and the km version
- for each open pull request, a count of the check runs and commit statuses of its head: passed, failed, running, other, and the names of up to ten failing ones. They are read with `gh` outside km, for at most 100 open pull requests and the first 100 of each.

The page that reads `dashboard.json` and shows it is not part of km. That page must treat every string in it (pull request titles, check names) as text.

**When it runs.**

- On a push to `main`, by hand, and on a schedule that asks for a run every 15 minutes from 06:07 to 18:52 UTC on weekdays (cron `7-59/15 6-18 * * 1-5`).
- All runs share one queue, one at a time. A newer run replaces a waiting one but never cancels a running one, so runs publish in the order they read. Every run reads the whole state anew, so a replaced run loses nothing.
- A run by hand on another branch or a tag publishes nothing, starts no job and has a group of its own, so it never replaces a waiting run.
- The push trigger names `main`, as in `ci.yml` and `main-guard.yml`. Where the default branch has another name, only the schedule and a run by hand publish, and a push to a `main` beside it starts no job either. The default branch is read through the API, since the event of a scheduled run may not name it.
- A merge made with `GITHUB_TOKEN`, automerge's default, starts no push run. The data then follows at the next scheduled run: after a merge on a Friday evening, on Monday. With automerge's App a merge starts one.

**What turns it on.** The repository variable `KM_DASHBOARD` set to `1`, a `people:` map in `schema.local.yaml`, and km 1.28.0 or later pinned in `ci.yml`. Without the map or the version it publishes nothing and says so. While it is off, it starts no runner.

**What it never does.** The job with the write token runs no km and no code from the checkout.

- The `build` job installs the km that `ci.yml` pins on the default branch and runs it with a read-only token. It hands the repository variable `KM_MAINTAINERS` to km, since the workflow's token cannot read repository variables.
- The `publish` job holds the only write token (Contents: write). It checks the file: JSON of the expected shape, at most 1 MB. It force-pushes the file from a fresh folder under the runner's temp folder. Git hooks and the runner's global and system git config are off, and the token reaches git through the environment, for `github.com` only. It publishes for the default branch only.

### Waiting for merge states

A push to `main` makes GitHub compute anew whether each open pull request conflicts, and it does so only when asked. A run right after a merge would publish without the rows that need the answer, and nothing would run again. So `build` passes `--wait-mergeable`:

1. km asks for those states first. While one is unknown, it waits 60 seconds and asks again, at most twice.
2. Then it reads everything once, so the time of the data is after the wait.
3. A state that is still unknown is published as it is, with a message.

This adds one to three small GraphQL requests to a run, and no REST request. Each costs 1 point of the 1000 points an hour that a repository's `GITHUB_TOKEN` has for GraphQL.

### Cost

| | Number |
| --- | --- |
| Runs the schedule asks for | Up to 52 a weekday. About 1130 in an average month, 1196 in one with 23 weekdays. |
| Extra runs | One for each push to `main` |
| Billed minutes of a run | 2 for its two jobs, 3 with one wait, 4 with both |
| The schedule alone, without waits | At most about 104 minutes a weekday: 2260 in an average month, 2392 in one with 23 weekdays |

- The number of runs is an upper bound. GitHub often starts fewer scheduled runs, or starts them later.
- The minutes come from measured durations: `build` about 30 seconds, `publish` about 6. Billing rounds each job up to a minute. A large brain may take longer.
- A pull request whose state GitHub never computes costs every run both waits, so twice as much.
- In a private repository these minutes count against the compute usage the plan includes each month: $12 on GitHub Free and $18 on GitHub Team. That is 2000 and 3000 minutes at $0.006 a minute on a standard Linux runner ([GitHub's prices](https://docs.github.com/en/billing/concepts/product-billing/github-actions) of December 2026). So the schedule alone, about $13.60, can use up more than the first and three quarters of the second.
- A [self-hosted runner](self-hosted-runners.md) is not billed (same source).
- While `KM_DASHBOARD` is unset, the Actions list still shows up to 52 skipped runs a weekday. That is expected and free: a schedule cannot read a variable, and a skipped run starts no runner.

### Limits

- In a public repository GitHub switches schedules off after 60 days without activity.
- At four runs an hour, a brain with many open pull requests can come near the 1000 requests an hour its `GITHUB_TOKEN` has. It shares them with ci, signoff and automerge.
- Anybody with write access can also write the branch `km-dashboard`.
- A ruleset or branch protection that covers every branch blocks the force-push.

## bump-mounted-pins

**What it does.** It moves the [pins](mounted-brains.md#pins) of the mounted brains by pull request. It stands in for Dependabot's submodule updates, which need an organisation-wide grant for private submodules and stop every submodule of a group on one refusal.

1. For each submodule, shared resources too, it takes the tracked branch: its `branch =` in `.gitmodules`, else the repository's default branch.
2. It walks back from the tip, over at most the last 100 commits, to the newest commit whose CI on that branch did not fail. A run that is still going counts as failed. Runs of a side branch or a tag do not count. A commit without a run of its own, such as a bot's, inherits the state of the nearest older commit that has runs. A pin never moves backwards.
3. It sets the pins without cloning, force-pushes `chore/bump-mounted-pins` with a lease, opens or updates the pull request, and starts ci on it. The pull request lists short shas only.

**When it runs.** On weekday mornings (06:25 UTC) and by hand.

**What turns it on.** A mount that belongs to the brain's owner. Without one it stops after reading `.gitmodules`. Without its App it moves nothing and warns. Beside such a mount, a public mount of another owner still resolves, and a private one fails the run. Before the first mount, set up:

- its GitHub App, which reads the mounts (Contents and Actions: read), with its secrets in the environment `mounted-pins`, restricted to `main`. See [GitHub Apps](github-apps.md).
- the two repository settings that page names

Its jobs run in a container, so its runner needs Docker. The variable `MOUNTED_PINS_RUNNER` names another runner: see [Self-hosted runners](self-hosted-runners.md#what-a-runner-needs).

**What it never does.** The job that holds the App's token installs git but neither km nor a Python package. That is why its script, `.github/scripts/bump-mounted-pins.py`, is the one Python script of km's that a brain carries.

**km upgrade** handles the workflow and the script. A copy still counts as km's when only the action pins changed, which Dependabot moves, and a pin moved past the template's version is kept.
