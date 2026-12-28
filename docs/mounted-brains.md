# Mounted brains, sync and setup check

A **mounted brain** is another brain that is connected to yours as a git submodule under `brains/`. You can ask it and cite it, but you do not edit it there.

## Mount and ask

```text
/km brain add https://github.com/org/team-brain.git
/km What do we know about the lamp?
/km @team-brain Which bulb fits?
/km @all Which bulb fits?
```

- A plain question covers your brain and every mounted brain.
- `@<name>` asks one of them.
- `@all` also covers the **shared resources**, which are submodules outside `brains/`.
- `/km brain list` shows what is mounted. `/km brain remove <name>` takes a mount away.

Each brain keeps its own access permissions.

## Pins

Your brain stores one commit for each mounted brain, its **pin**. A mounted brain is read from its checkout, and `km sync` brings the checkout to the pin. A pin moves only through a pull request. In a team brain the workflow [bump-mounted-pins](workflows.md#bump-mounted-pins) opens that pull request.

An answer cites:

- a mounted brain as `[brain@commit]`, with the commit that is checked out
- an open pull request as `[owner/repo#N, not merged, ...]`

## Correct a mounted brain

A correction goes through a pull request against that brain, made in a throwaway clone:

- `/km brain fix @<name> ...` corrects a page.
- `/km contribute @<name> ...` proposes a page of yours. It works with read access too, through a fork.

The plugin refuses the file-edit tools (Edit, Write, MultiEdit, NotebookEdit) inside a mounted brain, and in a mount that is not checked out yet. It finds a mounted brain through git (a brain checked out as a submodule of a brain), not by its path. An edit made with a shell command is not caught.

## km sync

`km sync` keeps your copy from going stale. It follows the **upstream** of the copy, which is the first of these:

1. the remote named `upstream`
2. the parent of a fork, which it asks `gh` for
3. `origin`

It fetches, and then only ever fast-forwards:

| What | When it moves |
| --- | --- |
| Your default branch | It is checked out and no tracked file has uncommitted changes |
| A fork's default branch on GitHub | Through `gh repo sync`. Only where `gh` is not installed, a plain push, which git refuses unless it is a fast-forward. |
| The mounted brains | To the commit the brain pins, when they are behind it |

It never rebases, resets or moves anything back, and it never moves a pin. That stays with the workflow and a reviewed pull request. It only reports these, with how far behind they are: a work branch, a tree with uncommitted changes, a branch that diverged, a mount moved past its pin.

- `--quiet` prints only what changed or needs attention.
- `--max-age 15m` makes a repeated run free.
- A remote that cannot be reached is a message (`note`), not a failure.

### At the start of a session

The plugin runs `km sync --quiet --no-init --max-age 15m` when a Claude Code session starts in a brain (`hooks/hooks.json`). So the assistant knows from your first question what the sync reported. A mounted brain that is not checked out is named, not cloned.

The hook is silent outside a brain and where km cannot run. Without network it compares with the last fetch: it is silent when there is nothing to report, else its line says that the fetch failed.

## km doctor

`km doctor` checks this computer for the brain. In Claude Code, ask `/km check my setup`. Each check that fails names its fix. It needs no PyYAML, so it also runs on a computer that is half set up. `--offline` skips the checks that need the network.

It takes what it expects from the brain alone:

- its origin and upstream, the same upstream `km sync` follows. On a fork, both the checked-out branch and the fork's default branch on GitHub must have everything the upstream brain has. A brain without any remote and without workflows, so a personal one that is only on this computer, gets a note (from 1.28.0). Any other brain without an origin fails.
- the brains it mounts (`.gitmodules`)
- the km version it pins
- the plugins its `.claude/settings.json` enables (`enabledPlugins`, with the marketplaces in `extraKnownMarketplaces`). A brain lists its plugins there for Claude Code anyway, which offers to add the marketplace when the folder is trusted.

It also checks:

- the pre-commit hook is installed
- text files keep LF line endings
- for a brain on GitHub: `gh` is signed in, git pushes to an https origin with the login of `gh` (`gh auth setup-git`), and whether you push to the brain or through a fork
- for a team brain: its [runner](self-hosted-runners.md) and the [environments of its GitHub Apps](github-apps.md)

### A mount you cannot read

A brain may mount a repository that some of its readers cannot read. Leave it out on this computer:

```sh
git config submodule.brains/team-brain.update none
```

`brains/team-brain` stands for the name of the submodule in `.gitmodules`.

- `km doctor` then gives a message, not a failure, and `km sync` does not check the mount out. A mount set inactive counts the same.
- A mount that was never initialised and cannot be read is a message too, which names this setting. `km sync` would try to check it out.
