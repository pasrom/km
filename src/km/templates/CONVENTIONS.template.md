# CONVENTIONS.md

This file defines the rules every AI assistant must follow when working with this repository.

## Frontmatter Schema

The machine-readable schema is [km's base schema](https://github.com/pasrom/km/blob/<KM_SHA>/src/km/schema.base.yaml) (km <KM_VERSION>), a strict profile of the [Open Knowledge Format (OKF) v0.1](https://github.com/GoogleCloudPlatform/knowledge-catalog/tree/main/okf) that versions with km (`/km upgrade` moves the pin). Repo-specific scope lives in [`schema.local.yaml`](schema.local.yaml), merged over the base at runtime. Both are enforced by `km validate` (run manually, in CI, or via the pre-commit hook). The block below is the human summary; the base schema and `schema.local.yaml` are authoritative.

Every doc must have YAML frontmatter. Exempt are `CLAUDE.md`, `README.md`, `CONVENTIONS.md`, `SKILL.md`, everything under `brains/`, and what `schema.local.yaml` adds; an `index.md` or `log.md` must have none. An `_index.md` has frontmatter too, but `km validate` does not check it.

```yaml
---
type: <note|concept|decision|transcript|artifact|summary|reference|verbatim-block>  # required (OKF)
title: "Descriptive title"                          # required
timestamp: 2026-01-15T09:00:00Z                     # required (OKF); legacy `date: YYYY-MM-DD` still accepted
author: <initials>                                  # required
status: <draft|review|accepted|superseded|obsolete> # required
tags: [tag1, tag2, tag3]                             # required
# Optional (OKF base):
description: "One-sentence summary."
resource: "https://…"                               # URI of the underlying asset (datasheet / repo / API)
# Optional (governance), or required where the comment says so:
owner: <name>                                       # responsible for keeping the fact true; a new doc: its author unless named; required for type: verbatim-block
review_by: 2027-01-15                               # review-by date; `km approve` sets the type's default
project: <project-name>
supersedes: <path.md>
superseded_by: <path.md>                             # required once superseded
related: [path1.md, path2.md]
participants: [name1, name2]                         # required for type: transcript
sources: [path.md@abc1234def0]                       # provenance pinning (recommended for type: summary); `km repin` writes it
language: <en|de>                                    # required for type: verbatim-block
translates: <path.md@abc1234def0>                    # linked translation source; `km repin` writes it
cites: [{url: "https://…", sha256: <hex>, retrieved: 2026-11-04}]  # external files; `km cite add --file` writes it
---
```

A new doc's `owner` is its author unless someone else is named (`km promote --owner`). An optional roster in `schema.local.yaml`, `owners: [AB, CD]`, makes `km validate` fail a doc not superseded or obsolete whose owner is not on it.

## Document Types

| Type | Purpose | Template |
|------|---------|----------|
| `concept` | Ideas, designs, evaluations, architecture | Problem → Solution → Implementation |
| `decision` | Architecture Decision Record (ADR) | Context → Options → Decision → Rationale |
| `note` | Unstructured notes, observations | Free-form, no template required |
| `transcript` | Meeting transcripts | Summary → Decisions → Actions → Raw transcript |
| `artifact` | Deliverables, specs, formal documents | Structured per content |
| `summary` | AI-generated summaries | Auto-generated with pinned `sources:` |
| `reference` | Reference material, lookups, how-tos, manuals | Structured per content |
| `verbatim-block` | Approved prose reused **verbatim** in customer materials | Verbatim; change only via supersede |

## Status Lifecycle

```
draft → review → accepted → superseded | obsolete
```

- `draft`: Work in progress
- `review`: Submitted for review, not yet approved
- `accepted`: Reviewed, current, valid. `km approve` and `km promote` give a doc without `review_by` its type's default: 365 days for `reference` and `concept`, 182 days for `note`, `summary` and any other type; none for `decision` (superseded, not stale), `transcript`, `verbatim-block` and `artifact` (fixed records); a `review_by` such a doc already carries is ignored. `review_by_default` in `schema.local.yaml` overrides single types, in days or `null` for no expiry.
- `superseded`: Replaced by newer document (set `superseded_by:` field)
- `obsolete`: No longer relevant, no replacement

Obsolete/superseded documents are **never deleted** — they remain for historical context. AI ignores them in standard queries but can surface them when explicitly asked about history.

## Folder Structure

| Folder | Purpose |
|--------|---------|
| `inbox/` | Unsorted content — temporary landing zone |
<FOLDER_ROWS>

<!-- Add domain-specific folders here, e.g.:
| `concepts/` | Core domain knowledge |
| `projects/` | Time-bound project work |
| `decisions/` | Architecture Decision Records |
| `topics/` | Cross-cutting themes |
-->

## Ownership

Where each kind of fact lives: a doc that states such a fact links its home instead of restating it, and `/km review` looks the home up here first. One row per topic; the home is a link to the doc, folder or mounted repository that holds it, or the URL of the source outside the brain.

| Topic | Home | Notes |
|-------|------|-------|

### Mounted repositories

What each mounted brain or shared resource holds. `km gen-index` writes this table from `.gitmodules` and `km validate` reports it when stale: do not edit it here. To say what a mount holds, run `git config -f .gitmodules submodule.<name>.km-owns "<topics>"`, then `km gen-index`, and commit `.gitmodules` with `CONVENTIONS.md`.

<!-- km:ownership:begin: generated by km gen-index from .gitmodules -->

_None mounted._

<!-- km:ownership:end -->

## Generated Files

An image or diagram made from a source that can be rerun (a script, a `.drawio` file, small input data) is committed with that source in the same folder, and the doc says how to regenerate it, so the next change edits the source instead of redrawing the output. A draw.io export with the diagram embedded is its own source (the doc says to edit it in draw.io); a screenshot or an instrument capture has none. Large input data, or data kept out of git on purpose, stays in an external store: the doc names where it is (`resource:`).

## Naming Conventions

- **Concepts:** `kebab-case.md` (e.g., `sensor-fusion.md`)
- **Dated documents:** `YYYY-MM-DD-kebab-case.md` (e.g., `2026-01-15-kickoff.md`)
- **Decisions:** `NNN-kebab-case.md` (e.g., `001-tech-selection.md`)
- **Folders:** `kebab-case/`

## Folder Navigation

Each main folder should have an `_index.md` with:
- What this folder contains
- Current status/overview
- Key documents listed

## Language

- All content: English
- Code comments: English

## Audience

Documents have different audiences. Set the optional `audience:` field to `customer` for customer-shippable content; omit it (or set `internal`) otherwise. AI assistants can apply stricter rules to `audience: customer` documents (e.g. no internal identifiers, no build-system specifics) — define the exact rules for this repository here if needed.

## Cross-References

- Use relative markdown links: `[Title](../path/to/file.md)`
- `related:`, `supersedes:`, `superseded_by:` frontmatter fields use **repo-root-relative** paths (e.g., `concepts/foo.md`), not paths relative to the linking file
- Never duplicate content — link instead

## Obsolescence

- Never delete documents, set `status: obsolete` or `status: superseded`
- Set `superseded_by: new-file.md` when replacing
- AI filters out obsolete/superseded by default

## Git Workflow

- Conventional Commits: `type(scope): description`
- Commit after every logical unit of work
- Main branch for regular work, branches for experiments

If [dotclaude](https://github.com/pasrom/dotclaude) is installed, the `git-workflow` skill enforces these rules automatically — no manual commit prompts needed.
