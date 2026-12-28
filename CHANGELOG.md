# Changelog

What users of km notice, newest first. The dates are those of the tagged commits. A brain moves to a new version with `km upgrade`.

## Unreleased (1.28.0)

New:

- `km dashboard`: a page of what waits for a person, with rows from other tools, ticket links and JSON output. The settings `people`, `maintainers`, `ticket_url` and `ticket_prefixes` belong to it.
- The approval bot: `km signoff` and the workflows `signoff` and `signoff-review`. A person signs off a page by approving the pull request on GitHub. Off until `KM_SIGNOFF_APP_ID` is set.
- The `dashboard` workflow publishes the rows as JSON. Off until `KM_DASHBOARD` is `1`.
- `/km sweep` finds copies of facts that drifted from the original.
- `km search --all-lines` shows every matching line.
- `KM_BOTS_OFF` keeps automerge, signoff and the dashboard workflow from starting.
- `/km pr` asks the owner of a page for the sign-off, and records an approval given on GitHub.

Changed:

- Automerge merges a page at level human when the approval bot signed it off. It then needs km 1.28.0 in the brain's pin.
- Automerge stops at `km:blocked`, and while a ci run of the head is queued or waits for approval. When its App is set up and no token was minted, it merges nothing. Before, it merged with `GITHUB_TOKEN` and then failed the run.
- The sign-off check compares a lowered level across renames, and catches a page at level human that a new page at level ai replaces.
- A key given twice, an impossible date, a frontmatter that expands without end, a `reviewed_by` entry that is not text and a file argument that is not there are errors.
- The level, the audience in `km serve` and `km list --audience`, and the sign-off digest read a field through its alias.
- `km search` names shared resources in its coverage.
- An entry under `fields:` in `schema.local.yaml` for a field that km knows is merged rule by rule. Before, it replaced the field's rules, so an entry with only an `alias` switched off the check of the values. An entry that left out a rule to drop it now says so: `enum:` without a value, or `required: false`.

Fixed:

- `km doctor` gives a personal brain that is only on this computer a note, not a failure.
- `km gen-index` skips examples in code fences, and escapes `#` and `?` in links.
- `km promote` never overwrites a temporary file of yours.
- bump-mounted-pins runs git without the runner's config and hooks, and empties the workspace first, which a self-hosted runner may keep from an earlier job.
- `/km pr` records another person's approval only for a page without uncommitted changes.
- `km serve` fills `updated` for a page that gives `date`. Before, it was empty.
- Automerge's comment says that it checks again when ci passes, not when ci completes.
- `km promote` from another repository says when `--author` is needed.
- In a brain that pins another km version, the plugin's `km` runs that version. Before, it said so but ran its own code, so results could differ from ci. A brain on an old pin now gets that version's checks: `km upgrade` moves it. `--help` always comes from the installed km. On a pin before v1.11.0, `validate`, `gen-index`, `demote` and `serve` stop with exit 2 on an argument that version would ignore.

## 1.27.1 (2026-11-27)

- The generated table of mounted repositories no longer counts as a leaked project code.

## 1.27.0 (2026-11-27)

- `CONVENTIONS.md` gets an ownership section: where each kind of fact lives. `km gen-index` writes its table of mounted repositories, and `km upgrade` adds the section.

## 1.26.0 (2026-11-27)

- `/km review` asks to link a value that another page holds, not to repeat it. A label line such as `[Status]: open` is no longer read as a link.

## 1.25.0 (2026-11-25)

- `km search` over the pages and open pull requests of every brain, with coverage for each. `km validate` warns about dead links.

## 1.24.0 (2026-11-24)

- `km gen-index` creates a missing `_index.md`, and `km ready` accepts one as it was created.

## 1.23.0 (2026-11-18)

- The runner is a setting of the brain, `runner:` in `schema.local.yaml`. It replaces the variable `KM_RUNNER`: see [Moving from km 1.22](docs/self-hosted-runners.md#moving-from-km-122).

## 1.22.1 (2026-11-18)

- The GitHub Action starts on self-hosted runners with a tool cache of their own.

## 1.22.0 (2026-11-18)

- The team workflows run on the runner that the variable `KM_RUNNER` names.

## 1.21.0 (2026-11-15)

- Automerge can merge with a GitHub App (`KM_AUTOMERGE_APP`), so that its merge starts ci.

## 1.20.0 (2026-11-14)

- `km automerge` and the `automerge` workflow. Off until `KM_AUTOMERGE` is `1`.

## 1.19.0 (2026-11-14)

- A copy of an approved page needs a sign-off of its own. The queue counts a pull request as ready to merge only with a passing ci check.

## 1.18.0 (2026-11-14)

- approve-fork-ci starts ci unless the pull request touches a control file. `--pin` takes an unreleased commit.

## 1.17.0 (2026-11-13)

- Your own `km:ready` label counts unless the change touches a control file or a page at level human. main-guard lets the first push into an empty repository through.

## 1.16.0 (2026-11-13)

- Your own `km:ready` label counts when every changed page is at level ai.

## 1.15.0 (2026-11-12)

- A pull request that lowers a page from level human to level ai needs a person's sign-off.

## 1.14.0 (2026-11-12)

- A new page belongs to its author by default. `owners:` in `schema.local.yaml` lists who may own a page.

## 1.13.1 (2026-11-11)

- The `review-request-guide` workflow, and fixes to the sign-off check, required fields, approve-fork-ci and `km upgrade`.

## 1.13.0 (2026-11-11)

- `/km` answers and resolves review comments. `km approve` always records the person you name.

## 1.12.0 (2026-11-11)

- `km validate --signoff-since`: ci checks that every changed page is signed off. The `approve-fork-ci` workflow. A warning for file names that Windows cannot hold.

## 1.11.0 (2026-11-10)

- A sign-off binds the text: `km validate` reports a later change. Default review dates for each page type. A pre-commit hook brings the indexes up to date. km keeps the checkout off `sys.path`.

## 1.10.1 (2026-11-08)

- bump-mounted-pins holds its pull request only while its head is the workflow's own commit.

## 1.10.0 (2026-11-07)

- The `bump-mounted-pins` workflow. ci also runs on `workflow_dispatch`.

## 1.9.0 (2026-11-07)

- `km sync`, also at the start of a session. Hooks refuse an edit in a mounted brain and a push to `main`.

## 1.8.1 (2026-11-06)

- `/km approve` commits a sign-off on its own.

## 1.8.0 (2026-11-05)

- `/km queue`, `km list`, `km cite add` and `km cites check`. `/km` posts reviews on GitHub, and reads GitHub through MCP tools where `gh` is not signed in.

## 1.7.0 (2026-11-03)

- `km doctor` checks the hooks, line endings, `gh` and the fork. A team brain keeps direct pushes off `main`.

## 1.6.0 (2026-11-02)

- `/km pr`. A question also covers open pull requests.

## 1.5.0 (2026-10-29)

- An AI sign-off needs a page marked `audience: internal`. `km promote --audience`. Faster checks.

## 1.4.0 (2026-10-28)

- `/km review`, `km repin` and `approval_default: ai`.

## 1.3.0 (2026-10-07)

- `km doctor`.

## 1.2.0 (2026-09-30)

- `km approve`, and a level for each page that says who may sign it off.

## 1.1.0 (2026-09-29)

- The gate can scan chosen folders for forbidden terms, and finds project codes outside their folder.

## 1.0.3 (2026-09-24)

- Brains get a `.gitattributes` that keeps text files LF.

## 1.0.2 (2026-09-24)

- File names that are not ASCII work on Windows.

## 1.0.1 (2026-09-24)

- Newer versions of the pinned GitHub Actions.

## 1.0.0 (2026-09-24)

- First release as a package, with a command line tool, a GitHub Action and a pre-commit hook.
