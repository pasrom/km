# What km refuses to read

The YAML header at the top of a page is called frontmatter. A crafted or broken header must not hang a command or be read in two ways. So km checks it, by the parser's events alone, before it parses it.

The limits on this page and the error `duplicate-key` are from 1.28.0. In 1.27.1, `km validate` already reports YAML that does not parse, and `km ready` already holds a page it reads from a pull request to limits of this kind.

## Limits

A header is not read when it has:

| Problem | Limit |
| --- | --- |
| A large block | Over 64 KiB |
| Deep nesting | Deeper than 20 levels. No km field nests past 3. |
| A long integer | More than 3000 characters. Python turns no integer of more than 4300 digits into text. |
| YAML aliases that grow when expanded | Expanded, they would nest deeper than the limit, stand for more than 100 000 nodes or about 1 MB of text, or stand for a node that holds them. An alias bomb in `owner` or `title` would otherwise expand without end when the field is turned into text. |
| A value YAML cannot build | For example `!!bool maybe`, or a date such as 2026-02-30 |

A merge key (`<<: *defaults`) in a page of the checkout is still read.

A page read from a pull request (`km ready`, `km dashboard`) is held to more: any YAML alias, and a page over 1 MB, is not read either. `km ready` then counts the page as [level human](sign-off.md#levels) and names it.

## What each command does with such a page

| Command | What happens |
| --- | --- |
| `km validate` | Reports it as `unparseable` with the reason and goes on |
| `km validate --signoff-since` | Where an earlier version of a page had such a header, that version counts as level human, never as none, if its path was a page then |
| `km approve`, `km repin`, `km promote` | Refuse it by name |
| `km list` | Leaves it out (with `--all`: lists it without fields), and says how many pages it could not parse, with one as an example |
| `km gen-index` | Lists it by its file name and names it |
| `km serve` | Leaves it out and names it |
| `km dashboard` | Names it in a message |

## A key given twice

YAML keeps the last value of a key that is given twice in one mapping, while an edit line by line changes the first. The file would say two things.

| Command | What happens |
| --- | --- |
| `km validate` | Error `duplicate-key`. Its other checks read the value YAML keeps, the last. |
| `km approve` | Refuses the page |
| `km upgrade` | Records no digest for it |
| `km serve` | Leaves it out and names it |
| `km demote PAGE` | Still sends it back to review. It rewrites every served status line, keeps the result only where it no longer reads as served, and fails, so a person removes the second key. |

## km approve reads back what it writes

`km approve` reads back what it is about to write. Where that is not the sign-off it meant, it refuses and writes nothing. Examples are a quoted key it did not find, or a block list it would leave half.
