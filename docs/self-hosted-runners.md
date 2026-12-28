# Running on your own runners

By default the [workflows](workflows.md) of a team brain run on GitHub's runners. You can run them on your own. Read the security note first.

## Security

**With this setting, a pull request from a fork runs on your hardware, in the network the runner sits in.** ci runs on a fork's pull request, and with the runner setting it runs on your runner.

- **A fork can change the workflow.** It runs its own copy of `ci.yml` and `signoff-review.yml`, with the steps and the `runs-on` its author wrote. So it can run any command on a runner that the repository can reach, also where `runner:` is unset.
- **Only GitHub can hold such a run back.** In a private repository, turn on "Require approval for fork pull request workflows". In a public one, choose which outside contributors need approval. GitHub advises against self-hosted runners for public repositories.
- approve-fork-ci then approves a waiting ci run only when the pull request changes no [control file](review-queue.md#control-files). `ci.yml` is unchanged there: ci runs km on the fork's pages, and nothing from the checkout. A person decides on every other run, and must read the changed workflow first.
- approve-fork-ci, review-request-guide, automerge and signoff run from the default branch and never check out the pull request's code.

So use **ephemeral, isolated runners only**: one job per fresh VM, with a network that gives the job no more than it needs, and let only the repositories and workflows that need the runner reach it. `km doctor` names the runner the setting names, with this note.

## The setting

The runner is a setting of the brain, in `schema.local.yaml`:

```yaml
runner: my-runner
```

- It is one runner label. Unset, it is `ubuntu-latest`, GitHub's runners.
- `--runner my-runner` with `km init --team` writes it. To change it later, edit the line and run `km upgrade`.
- km writes the label into the `runs-on` line of every job of the team workflows: ci, staleness, main-guard, approve-fork-ci, review-request-guide, automerge, signoff, signoff-review, dashboard, bump-mounted-pins.
- bump-mounted-pins reads its own repository variable `MOUNTED_PINS_RUNNER` before the setting. It runs on a schedule and by hand, never on a pull request, so the variable always reaches it.

### Why it is a label in the file and not a variable

A fork's pull request runs `ci.yml` as the pull request has it: the base branch's, unless the fork changes it. GitHub passes that run no repository or organisation variables, unless "Send secrets and variables to workflows from fork pull requests" is on, and that sends the secrets as well. This was observed on 2026-11-18: a fork's ci run in a private repository, with that option off, ran on `ubuntu-latest` although the repository had `KM_RUNNER` set.

### What km upgrade does with a label

- The shipped workflows stay km's on any label.
- `ci.yml` is km's on the brain's runner, on `ubuntu-latest`, or with the line of km 1.22. With the setting, `km upgrade` moves km's `ci.yml` from another label to it.
- Without the setting, a label set by hand makes `ci.yml` the brain's own. `km upgrade` then neither adds nor widens approve-fork-ci and automerge beside it, and says how to take the label into the setting.
- An expression km did not write stays the brain's own until it is replaced by hand.
- A `staleness.yml` with a job besides km's `demote` keeps every `runs-on`, with a message.

## What a runner needs

A plain Ubuntu 24.04 VM with git, curl and tar is enough for a brain without Apps and dashboard. The table says what else needs more.

| For | The runner needs |
| --- | --- |
| Every workflow | git, curl, tar, and access to GitHub and PyPI |
| bump-mounted-pins | Docker, usable by the runner's user, since its jobs run in a container. Without Docker, set the repository variable `MOUNTED_PINS_RUNNER` to `ubuntu-latest`, and it stays on GitHub's runners. Its files in the workspace belong to the container's user, root: on a runner that keeps its workspace, the next workflow's checkout can fail on them. Use an ephemeral runner, or the same variable. |
| automerge with its App (`KM_AUTOMERGE_APP`), and signoff | `gh` and `jq` in the image, see below |
| dashboard | A `python3` for its publish job, which runs no km |

For km itself the runner needs no `AGENT_TOOLSDIRECTORY`, no system Python, no `python3-venv` and no sudo.

Every job has a `timeout-minutes` (20 at most), so a stuck job does not hold a runner for GitHub's default 6 hours.

### gh, jq and yq

- Each job that runs `gh`, `jq` or `yq` first fetches the ones the runner lacks, pinned by version and sha256, into the job's temp folder, without sudo. That step runs only on a self-hosted runner (`runner.environment`), never on GitHub's.
- `yq` is mikefarah's yq v4. Ubuntu's `yq` package is another program.
- A runner image that has all three saves those downloads.
- Where the step fetches `gh`, that `gh` runs in jobs that hold a write `GITHUB_TOKEN` (the act job of automerge without the App, the issue of main-guard), as a pinned action would.
- Two jobs that hold an App's token never fetch them, since that token is not handed to a downloaded tool: the act job of automerge where it merges with the App, and the act job of signoff. There the image must have `gh` and `jq`, or nothing is merged or posted and the run fails.

### Python for km

The km action installs its Python with `actions/setup-python`. That needs:

- a writable tool cache
- network access to GitHub and PyPI
- a system its builds are made for: the Ubuntu versions of GitHub's runners, x64 or arm64. Ubuntu 24.04 is one.

Those Linux builds find their `libpython` through a path into GitHub's tool cache, `/opt/hostedtoolcache`, fixed when they were built. In another tool cache, such as a runner's own `_work/_tool`, they start only with their `lib` folder on `LD_LIBRARY_PATH`. setup-python sets that for the whole job. The km action keeps the job's environment as it is, so it sets the path in the `km` command alone (km and what it starts), where the interpreter needs it.

On a macOS runner, setup-python's builds need its tool cache at `/Users/runner/hostedtoolcache`. See setup-python's advanced usage, "Using setup-python with a self-hosted runner".

## Moving from km 1.22

km 1.22 read the repository variable `KM_RUNNER` instead of the setting, so a fork's ci fell back to GitHub's runners. No workflow reads that variable now. `km doctor` and `km upgrade` only look at it to say how to move it into the setting.

If your brain set `KM_RUNNER`:

1. Put its value into `schema.local.yaml` as `runner:`.
2. Run `km upgrade` (again).
3. Delete the variable.

What `km upgrade` does:

- It rewrites the line `runs-on: ${{ vars.KM_RUNNER || 'ubuntu-latest' }}` of km's `ci.yml` and `staleness.yml`, and the shipped workflows, to the brain's runner, and says so.
- Where that line was in use and no setting exists, its first line says that every job now runs on `ubuntu-latest`. Where `gh` can read it, it also gives the variable's value and the `runner:` line to add.
- A `ci.yml` or `staleness.yml` that names a label by hand, while `schema.local.yaml` names none, is left as it is, with a message to move the label into the setting.

`km doctor` notes a `KM_RUNNER` it can still read, a workflow that still reads it, and a team workflow on another runner than the setting.
