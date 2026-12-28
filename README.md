# km

km keeps what a team knows as Markdown pages in a git repository, called a **brain**. You tell your AI assistant a fact. km files it as a page, checks it and has it signed off. In a team's brain, it also sends the page back to review when it gets old. Anyone can then ask, and gets the answer with its source.

It is for teams, and for one person's own notes. km is a plugin for Claude Code (`/km`), a command line tool (`km`) and a GitHub Action. The checks are plain code without AI, the same on your computer and on GitHub.

## Start here

| You want to | Do this |
| --- | --- |
| Try it alone | [Install](#install) the plugin. Make a folder, run `git init` in it, open it in Claude Code and type `/km init`. |
| Write or approve a page in a team's brain | [Write and approve a page](docs/writing-and-approving.md) |
| Set up a brain for a team | [Set up a team brain](docs/team-brain-setup.md) |
| Look up a command | [Commands](docs/commands.md) |
| Work on km itself | [Contributing](CONTRIBUTING.md) |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/overview-dark.png">
  <img src="docs/overview-light.png" alt="km at a glance. You tell the AI assistant a fact, it makes a draft, automation runs checks, the assistant reviews the facts, people approve, the assistant answers questions with the source, and a weekly check sends old notes back to review.">
</picture>

## Install

You need [Claude Code](https://claude.com/claude-code), git, and [uv](https://docs.astral.sh/uv/) (or Python 3.11 or newer with PyYAML). A brain on GitHub also needs [`gh`](https://cli.github.com), signed in. [pre-commit](https://pre-commit.com) runs the checks when you commit.

Type this in Claude Code:

```text
/plugin marketplace add pasrom/km
/plugin install km@km
```

Then open a brain and type `/km check my setup`. It names what is missing, with the fix. A brain that is only on your computer gets a note about the missing remote, not a failure (from 1.28.0; 1.27.1 reports a failure, which you can ignore).

This documentation describes the main branch. The last release is v1.27.1, and what is marked "from 1.28.0" is not in it. The plugin differs: Claude Code installs it from the main branch, so a plugin that you install today has those parts, although it says 1.27.1. A plugin that you installed earlier stays as it is until the version number changes.

For `km` in a terminal, [install a release](docs/commands.md#install) by its commit: the last one is `pasrom/km` v1.27.1.

## What you can ask for

Say it in your own words, or type the short form.

| Group | You type | What happens |
| --- | --- | --- |
| **Ask** | `/km What do we know about thermal management?` | An answer with its sources, also from open pull requests and [mounted brains](docs/mounted-brains.md) |
| | `/km @all Which bulb fits?` | The same, and the shared resources too |
| **Save** | `/km We decided to use LTC6813` | Files a note, a decision or a meeting transcript in the right folder |
| | `/km update sensor-fusion: add calibration` | Changes a page |
| **Check** | `/km lint`, `/km review lamp` | Rules and links by code, facts by AI |
| **Approve** | `/km approve lamp`, `/km pr` | Records a sign-off, prepares a pull request |
| | `/km queue` | Shows what waits for review |
| **Share** | `/km brain add https://github.com/org/team-brain.git` | Mounts another brain |
| | `/km contribute @team-brain ...` | Proposes a page to a brain that you can only read |
| **Keep fresh** | `/km sync`, `/km sweep` (from 1.28.0) | Brings your copy up to date, finds copied facts that no longer match the original |
| **Set up** | `/km init`, `/km init --team` | Creates a personal or a team brain |
| | `/km upgrade`, `/km help` | Moves the brain to a newer km, lists all commands |

## How it works

Who does what, in which order, and which status a page has. Click the picture to enlarge it.

<a href="docs/how-it-works-light.png"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/how-it-works-dark.png">
  <img src="docs/how-it-works-light.png" alt="The way of one piece of knowledge in nine steps. A person says it, the AI drafts the page, the person confirms, the AI reviews it and opens a pull request, a teammate signs it off, automation checks it, the maintainer merges it, automation publishes it, and a weekly run sends old pages back to review. Below: what you can ask for, with the short commands.">
</picture></a>

| Status | Meaning |
| --- | --- |
| `draft` | Work in progress |
| `review` | Submitted, waits for a sign-off |
| `accepted` | Signed off. Rely on it until its review date. |
| `superseded`, `obsolete` | Replaced by another page, or no longer valid. Kept, not deleted. |

**Who may sign off:** a person who knows the subject, by default. An AI review alone may do it only for an internal page, where the brain allows it. A green check does not mean that a person has signed off. The rules are in [Sign-off](docs/sign-off.md).

## Words

| Word | Meaning |
| --- | --- |
| Brain | A git repository of Markdown pages that follows a `CONVENTIONS.md` |
| Page | One Markdown file about one thing. The commands call it a doc. |
| Frontmatter | The YAML header at the top of a page: title, status, owner and so on |
| Owner | The person who keeps a page true |
| Maintainer | A person who may merge into a team brain |
| Sign off | To confirm that this version of a page is right |
| Level human, level ai | Who may sign a page off: a person, or an AI review alone |
| Audience | Who a page is for: `internal` or `customer` |
| Served | In the bundle that ci builds for AI tools. Only accepted pages on `main` get there. |
| Mounted brain | Another brain, connected as a git submodule under `brains/` |
| Shared resource | A git submodule outside `brains/`. `/km @all` reads it too. |
| Pin | The exact commit of a mounted brain, or of km, that a brain uses |
| The gate | Extra checks of a team brain, for example for leaked keys |
| Control file | A file that ci runs or that steers a tool, such as `.github/`. A change to one needs a person. |
| People map | The list in a brain that says which GitHub login has which initials |

## Team brain in short

The team reads the repository, everybody proposes changes by pull request, and maintainers merge. Two opt-in workflows can merge a page without them, or record a person's approval on GitHub as its sign-off. `km init --team` writes these [workflows](docs/workflows.md):

| Workflow | What it does | Switch | Needs km |
| --- | --- | --- | --- |
| [ci](docs/workflows.md#ci) | Checks every pull request, builds the served bundle | On | - |
| [staleness](docs/workflows.md#staleness) | Sends pages past their review date back to review, weekly | On | - |
| [main-guard](docs/workflows.md#main-guard) | Reports a push to `main` without a pull request | On | - |
| [approve-fork-ci](docs/workflows.md#approve-fork-ci) | Approves the waiting ci run of a fork's pull request that changes no control file | On | 1.11.0 |
| [review-request-guide](docs/workflows.md#review-request-guide) | Comments when a maintainer is asked too early | `KM_MAINTAINERS` | - |
| [automerge](docs/workflows.md#automerge) | Merges a pull request that needs nobody's judgement ([the conditions](docs/workflows.md#conditions)) | `KM_AUTOMERGE` | 1.20.0 |
| [signoff](docs/workflows.md#signoff-and-signoff-review) | Records an approval on GitHub as a sign-off ([its rules](docs/sign-off.md#the-approval-bot)) | `KM_SIGNOFF_APP_ID` | 1.28.0 |
| [dashboard](docs/workflows.md#dashboard) | Publishes what waits for whom ([its cost](docs/workflows.md#cost)) | `KM_DASHBOARD` | 1.28.0 |
| [bump-mounted-pins](docs/workflows.md#bump-mounted-pins) | Opens a pull request when a mounted brain has news | A mount, and its App | - |

The switches are repository variables. "Needs km" is the oldest version that the brain may pin. With `KM_SIGNOFF_APP_ID` set, automerge needs 1.28.0 too. Everything else you can set is in [Settings](docs/settings.md).

### GitHub Apps for the team workflows

bump-mounted-pins, automerge and signoff each use a GitHub App of their own: see [GitHub Apps](docs/github-apps.md).

### Running on your own runners

Set `runner:` in `schema.local.yaml`. A pull request from a fork then runs on your hardware, so use ephemeral, isolated runners only: see [Self-hosted runners](docs/self-hosted-runners.md).

## More documentation

- [Search](docs/search.md), and [mounted brains, sync and setup check](docs/mounted-brains.md)
- [Review queue, km:ready and control files](docs/review-queue.md)
- [Dashboard](docs/dashboard.md) and [dashboard rows](docs/dashboard-rows.md)
- [What km refuses to read](docs/frontmatter-limits.md)
- [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE)
