# Set up a team brain

A **team brain** is one git repository with the knowledge of a team. The team reads it, everybody proposes changes by pull request, and maintainers merge. This guide goes from an empty repository to the first merged pull request. Later parts are optional.

You need git that knows your name and e-mail, Python 3.11 or newer or uv, [pre-commit](https://pre-commit.com), and `gh`, signed in (`gh auth login`, then `gh auth setup-git`). On GitHub you must be allowed to create the repository and change its settings. If a step below says "in Claude Code", you also need the [plugin](../README.md#install).

Words such as level human and gate are in the [glossary](../README.md#words).

## Part 1: Create the brain

In Claude Code you can do step 1, open the folder and type `/km init --team`. It asks for the names and does steps 2 to 4 with you. In a terminal, with the `km` command [installed](commands.md#install):

1. Create an empty private repository on GitHub. Create it in an organisation if some members shall only read: in a repository of a personal account every collaborator can push. Let GitHub add no README: `km init` refuses to overwrite a file. Clone it, with your organisation in place of `your-org`, and go into the folder.

   ```sh
   git clone https://github.com/your-org/qa-brain.git
   cd qa-brain
   ```

2. Write the files. Name each top-level folder with its purpose.

   ```sh
   km init . --team --name QA-Brain --desc "the QA team" --initials AB \
     --folder process="How we work" \
     --folder reference="Look-ups and how-tos"
   ```

   `AB` stands for the initials of the maintainer. km needs the network here, to look up the commit of its own release.

3. Fill the folder lists and check. `km gen-index` reads only files that git tracks, so add them first. Without this step the first ci run fails.

   ```sh
   git add -A
   km gen-index
   git add -A
   km validate          # expect ERRORS: 0 and WARNINGS: 0
   ```

4. Commit.

   ```sh
   git commit -m "chore: initialize QA-Brain"
   ```

   The branch must be `main`. If your git named it otherwise, run `git branch -M main`.

5. Push `main`. Do it before the next step: the hooks refuse a push to `main`, also the first one.

   ```sh
   git push -u origin main
   ```

   If the hooks are installed already, push once with `--no-verify`. The [main-guard](workflows.md#main-guard) workflow lets the first push into an empty repository through. Wait until its run is done before you push another branch: it checks that `main` is the only one.

6. Install the hooks and check your computer.

   ```sh
   pre-commit install
   km doctor
   ```

   `km doctor` ends with "Everything needed is set up." or names what is missing, with the fix.

## Part 2: Give access

1. Give the maintainers write access and everybody else read access. Members with read access propose changes from a fork. They cannot set labels or ask for a review on GitHub: agree who does that.
2. Allow those forks. A new organisation forbids forks of private repositories: an owner turns on "Allow forking of private repositories" in the organisation's settings. Then allow forking in the repository's settings.
3. In a private repository, open Settings, Actions, General, "Fork pull request workflows":
   - Turn on "Run workflows from fork pull requests". Without it, a pull request from a fork gets no ci.
   - Turn on "Require approval for fork pull request workflows". Without it, every such run starts at once, also one whose author changed the workflow. No km workflow can stop that.
   - Leave the two options that send write tokens and secrets off.
4. Allow rebase merging. [automerge](workflows.md#automerge) uses it.
5. Branch protection for a private repository needs a paid GitHub plan. Without it, only the access rights keep others from merging, and [main-guard](workflows.md#main-guard) reports a push past a pull request. With it, read [staleness](workflows.md#staleness) first: its weekly push goes to `main` directly.
6. Set the repository variable `KM_MAINTAINERS` to the GitHub logins of the maintainers. Then [review-request-guide](workflows.md#review-request-guide) tells an author what is still missing.
7. Send the team to [Write and approve a page](writing-and-approving.md).

## Part 3: The first pull request

In Claude Code, `/km` does this with you: say what to save, then type `/km pr`. In a terminal it goes as below. The example is a page that you write, own and know to be right, so you sign it off yourself. Use your own initials for `AB`. Never sign off with the initials of somebody else: for that, follow [Approve a page](writing-and-approving.md#approve-a-page).

1. Start a branch. The hook refuses a commit on `main`.

   ```sh
   git switch -c first-page
   ```

2. Write `reference/lamp.md`:

   ```markdown
   ---
   type: reference
   title: "Test bench lamp"
   timestamp: 2026-12-28
   author: AB
   owner: AB
   status: review
   audience: internal
   tags: [bench]
   ---

   # Test bench lamp

   The lamp takes an E14 bulb, by its type plate.
   ```

3. Commit it. The hook adds the page to the folder's list and stops the first commit. Add the list and commit again.

   ```sh
   git add reference/lamp.md
   git commit -m "docs(reference): add the test bench lamp"    # stops: "stage them and commit again"
   git add -A
   git commit -m "docs(reference): add the test bench lamp"
   ```

4. Read the page once more and sign it off, in a commit of its own.

   ```sh
   km approve reference/lamp.md --by AB
   git commit -am "docs(reference): approve lamp (AB)"
   ```

   km sets the page to `accepted` and gives it a review date. The other ways to sign off are in [Sign-off](sign-off.md#three-ways-to-record-a-persons-sign-off).

5. Run the checks that ci will run.

   ```sh
   km validate --signoff-since main
   km gen-index --check
   ```

6. Push the branch and open the pull request.

   ```sh
   git push -u origin first-page
   gh pr create --base main --fill
   ```

7. Wait for the check `ci` to pass. Then a maintainer merges, by rebase. A merge by hand needs no label. ci runs again on `main` and builds the served bundle.
8. Bring your copy up to date.

   ```sh
   git switch main
   km sync
   km list            # shows reference/lamp.md as accepted
   ```

The brain now works. The rest is optional.

## Part 4: Switch on what you need

| You want | Do this |
| --- | --- |
| An AI review alone may sign off internal pages | `approval: ai` on a single page, or `approval_default: ai` in `schema.local.yaml` for all. The second lowers every page without an `approval` field, `reference/lamp.md` too, and ci fails until each is signed off again or says `approval: human`. See [Changing the default](sign-off.md#changing-the-default). |
| Pull requests that need no person merge by themselves | [automerge](workflows.md#automerge) |
| People sign off by approving on GitHub | [The approval bot](sign-off.md#the-approval-bot) (from 1.28.0) |
| See what waits for whom | [Dashboard](dashboard.md) (from 1.28.0) |
| Read other brains from this one | [Mounted brains](mounted-brains.md), and before the first mount the App for [bump-mounted-pins](workflows.md#bump-mounted-pins) |
| Keep customer names out of customer pages | `forbidden_terms` in [the gate](settings.md#the-gate). No term is set at the start. |
| Run the workflows on your own machines | [Self-hosted runners](self-hosted-runners.md). Read the security note. |

All switches are in one place: [Settings](settings.md).

## What km init writes

`km init` for a personal brain writes `CONVENTIONS.md`, `CLAUDE.md`, `schema.local.yaml`, `inbox/`, a `.gitattributes` that keeps text files LF, and a pre-commit hook pinned to a km version. It keeps a `CLAUDE.md` and a `.gitattributes` that are there.

`km init --team` writes the folders you name in place of `inbox/`, each with an `_index.md` whose list the first `km gen-index` fills. It also writes a README, a `.gitignore`, a Dependabot config, the hooks that guard `main`, and the [workflows](workflows.md). It does not add, commit or push anything.

A brain carries km's workflow files and one script, not the km package: see [What holds for all of them](workflows.md#what-holds-for-all-of-them).

## The local hooks

`pre-commit install` installs them on one computer, so everybody who commits runs it once.

| Hook | When | What it does |
| --- | --- | --- |
| `km-validate` | At a commit | Checks the Markdown files you commit |
| `km-gen-index` (team brain) | At a commit | Rewrites a stale `_index.md` list or table of mounted repositories, or creates a missing `_index.md`, and so fails the commit. Stage the file and commit again. Else ci's `km gen-index --check` would fail later. |
| `no-commit-to-branch` (team brain) | At a commit | Refuses a commit on `main`. It comes from `pre-commit/pre-commit-hooks`. |
| `no-push-to-main` (team brain) | At a push | Refuses `git push origin main` |

The config names both hook types, so one `pre-commit install` installs both. It needs pre-commit 3.2 or newer.

The push hook is a guard against mistakes, not a boundary. pre-commit looks at one ref of a push only, so a push of several refs at once can get past it. It also skips a push that creates `main` from commits that the remote already has on another branch. Behind it stands [main-guard](workflows.md#main-guard).

## Versions and pins

A brain pins the km that checks it, in its workflows and in its pre-commit config:

```yaml
- repo: https://github.com/pasrom/km
  rev: <commit>  # frozen: v1.27.1
  hooks:
    - id: km-validate
    - id: km-gen-index
```

- Every pin names a commit: a release's, unless `--pin <commit>` chose an unreleased one. So a tag that is moved later cannot change what a brain runs. The version stands beside it as a comment, and `km upgrade` checks that the commit is that release's.
- km's own dependencies are pinned to exact versions.
- Dependabot and `pre-commit autoupdate --freeze` propose newer versions.
- `/km upgrade`, or `km upgrade` in a terminal, moves all pins and brings the workflows that km shipped up to date. It also turns a brain from the time when km's scripts were copied into it into one that pins km. Read `git diff` before you commit. `km upgrade` adds the hooks and the [main-guard](workflows.md#main-guard) workflow that an older team brain lacks. It adds `km-gen-index` once the pin moves to a km that has it.
