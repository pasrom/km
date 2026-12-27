# Contributing to km

Bugs and ideas: open an [issue](https://github.com/pasrom/km/issues). Changes: open a pull request.

## Rules

- English for code, comments, documentation and commit messages.
- This repository is public. No employer, customer, host or ticket names in code, examples, tests or history.
- [Conventional Commits](https://www.conventionalcommits.org), `type(scope): description`, one logical change per commit.
- Python 3.11 or newer, with PyYAML as the only dependency. Shell scripts are `bash` and run on macOS and Linux.
- Run all smoke tests before you push. Add a case for every behaviour change, and check that it fails without the change.
- Brains pin a km version, but their `schema.local.yaml`, pages and templates from earlier versions stay. Keep new versions working on them, and keep `km upgrade` able to move an older brain forward.
- A change to a template that `km upgrade` replaces (a workflow, or `bump-mounted-pins.py`) adds its new hash to `SHIPPED` in `src/km/upgrade.py` and keeps the old ones. A test checks that the current one is listed.

[CLAUDE.md](CLAUDE.md) has the same rules for an AI assistant, with more detail.

## Layout

```text
.claude-plugin/        plugin and marketplace manifests
.github/workflows/     the tests and the release
.pre-commit-hooks.yaml pre-commit hooks km-validate and km-gen-index
action.yml             GitHub Action: installs km at the action's version
action/install.sh      the action's install step
docs/                  the documentation, and the pictures with their sources
hooks/                 the plugin's hooks: km sync when a session starts in a brain, no edit in a mounted brain
src/km/                the package: one module per command (km --help lists them) and what they share
src/km/templates/      what km init writes
skills/km/SKILL.md     the skill's core: rules, a dispatch table, what every flow shares
skills/km/reference/   the flows the core dispatches to, read on demand
skills/km/bin/km       runs the package from the installed plugin
tests/                 smoke tests
evals/                 plugin evals for the skill (evals/README.md)
e2e/                   end-to-end test on a sandbox team brain on GitHub (e2e/README.md)
```

## Tests

The smoke tests need Bash, git, Python 3.11 or newer, PyYAML and jq. With pre-commit and uv installed they also run the hook and launcher cases, which are skipped otherwise. Run them in a git checkout, not in an export.

```sh
failed=0
for t in tests/*_smoke.sh; do bash "$t" || { echo "FAILED: $t"; failed=1; }; done
[ "$failed" = 0 ]
```

- The head of each script says what it covers. Those that need GitHub run against a stand-in `gh`. Two names are easy to mix up: `signoff_smoke.sh` tests the sign-off check of `km validate`, `signoff_check_smoke.sh` the approval bot.
- `.github/workflows/test.yml` is the list of what ci runs, for each platform. It runs the suites on Linux, some of them on Windows, and the GitHub Action once in GitHub's tool cache and once in another.
- `tests/e2e_smoke.sh` covers the seed generator of the e2e driver and its check that `e2e/` names no repository but km's and the two tools the agent image downloads.
- `team_smoke.sh` runs the encoding test on macOS under locales that are not UTF-8.
- A change under `skills/km/` also runs the plugin evals before the merge. ci does not run them, since they cost money. [evals/README.md](evals/README.md) says which cases and how to report them.

## Documentation

- One page for each task or topic under `docs/`. State a rule once and link to it.
- Mark what is not in the last release as "from X.Y.Z".
- The templates and messages of km link to two sections of the README, "GitHub Apps for the team workflows" and "Running on your own runners". Keep both headings.
- `tests/docs_smoke.sh` checks that links and anchors between the pages lead somewhere.
- The two pictures are rendered from `docs/overview.html` and `docs/how-it-works.html`. After a change to a page run `docs/render.sh` (it needs Node), look at the images, and commit them with it.

## Release

1. Move the version in `src/km/__init__.py`, in `.claude-plugin/plugin.json` and in the examples of the README and `docs/` together. A test checks that they agree.
2. In [CHANGELOG.md](CHANGELOG.md), give the section "Unreleased" its version. Remove the marks "from X.Y.Z" of that version.
3. Merge that to `main`. This is the release: ci tags `vX.Y.Z` once `main` is green.

`km init` and `km upgrade` look up the commit of a release by its tag, once. So a release tag here must never be moved or deleted. A repository ruleset on `v*` makes sure of it.

## History

km started inside [dotclaude](https://github.com/pasrom/dotclaude) and was moved here with its history.
