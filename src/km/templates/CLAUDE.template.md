# CLAUDE.md

## About This Repository

<!-- Describe what this knowledge base is for and who uses it -->

## How to Contribute

Knowledge management via the `/km` skill ([km](https://github.com/pasrom/km); install the plugin once with `/plugin marketplace add pasrom/km` and `/plugin install km@km`), then use natural language or explicit commands:

- **Save:** "save this", "save this as a decision", `/km save ...`
- **Query:** "what do we know about X", `/km what is X`
- **Update:** "update the X document", `/km update ...`
- **Brain search:** a question also covers the mounted brains; prefix it with `@<name>` for one of them, or with `@all` for the shared resources too
- **Brain management:** `/km brain add <url>`, `/km brain list`, `/km brain remove <name>`

See [CONVENTIONS.md](CONVENTIONS.md) for document structure, frontmatter schema, and naming rules.

## Repository Conventions

- Every doc must have YAML frontmatter (`title`, `type`, `timestamp`, `author`, `status`, `tags`; CONVENTIONS.md names the exempt files)
- Use your initials as `author` (e.g., `<MAINTAINER>`)
- Use `inbox/` for unsorted content
- One idea per file — never duplicate, link instead
- Never delete documents — set `status: obsolete` or `status: superseded`

## Git Workflow

Conventional Commits format: `type(scope): description`. Commit after every logical unit of work.

## Language

- All content: English
- Code comments: English
