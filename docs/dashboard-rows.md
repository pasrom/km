# Dashboard rows

From 1.28.0. For people who write a tool that adds rows to [`km dashboard`](dashboard.md), or a page that shows its JSON.

## Add rows from another tool

Another tool, such as a script for a ticket tracker, writes a JSON file. km reads it and executes nothing. There is no command, script path or hook for this in the brain or its schema. The producer belongs to a tool that the user installs and runs.

Where km reads rows files:

- every `*.json` in `km-dashboard-rows/` in the brain's git directory, on a run that reads GitHub. The folder is never tracked, so no pull request can put a file there.
- each `--rows FILE`

With `--snapshot`, only the snapshot's rows and `--rows` are read. Where the `CI` environment variable is set, none are read, and a message says so.

### The file

```json
{
  "km_rows": 1,
  "source": "tracker",
  "generated_at": "2026-12-28T07:00:00Z",
  "complete": true,
  "rows": [
    {
      "id": "ABC-1:done",
      "for": {"login": "some-login"},
      "group": "turn",
      "line": "ABC-1 is done, its pull request is open",
      "todo": "Merge or close the pull request.",
      "link": "https://tracker.example/ABC-1",
      "since": "2026-12-20",
      "pr": 12
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `km_rows` | The version of the format, `1` |
| `source` | A short name (`a-z`, `0-9`, `-`), the same as the file name: `tracker.json` holds `"source": "tracker"` |
| `generated_at` | The UTC time at which your tool wrote the file. A time in the future makes the whole source invalid. |
| `complete` | `false` marks the source as incomplete |
| `rows` | At most 200 |

A row has:

| Field | Meaning |
| --- | --- |
| `id` | Stable within the source |
| `for` | Who it is for, see below |
| `group` | `turn`, `waiting` or `info` |
| `line` | What is the case |
| `todo` | Optional. What to do next. |
| `link` | Optional. https only, else it is dropped and the row is marked. |
| `since` | A UTC date or time |
| `pr` | Optional. A pull request number. |

### Who a row is for

| `for` | Meaning |
| --- | --- |
| `{"login": "..."}` | A GitHub login. One that the people map lacks never stands for initials with the same letters: it counts as a person the map does not know. Without a map it matches the signed-in login in any case. |
| `{"initials": "..."}` | Initials. Such a row is never on the page of a viewer known by login only. |
| A bare string | Looked up as a GitHub login through the people map first, else taken as initials |
| `@login` | That login |

### What km does with it

- It computes the age, sorts the rows itself, escapes all text, and shows each source in its own section, never among its own rows.
- A file over 256 KiB or 200 rows, not JSON, of another version, or with an invalid row shows the whole source as not checked, with the reason.
- Data older than 24 hours is marked stale.
- Rows for a person the people map does not know are counted.

## The JSON of km dashboard

`km dashboard --json` prints the rows instead of a page. It tags each row with its origin. Rows from other tools carry none of the fields below but their own https `link`, even when their file sends them. km's own page does not show the first three.

| Field | Meaning |
| --- | --- |
| `kind` | The step the row asks for, as a stable code (below) |
| `action` | The label of the row's one button, chosen by where `link` goes: at most four words, such as "Look at the changes". Null without a link. |
| `check_failed` | Whether a failed ci check was read on the pull request's head, whichever rule leads the row. False does not mean passed: the check may be running, waiting for approval, cancelled or without a result. Null where the check was not read, and on a page row. A draft carries only this one. |
| `link` | A `https://github.com/` URL or null |
| `detail` | One or two sentences with the reason or the exception beside the `todo` |

The JSON has no version number. A reader detects the fields by their presence and treats an unknown `kind` as a generic step.

### kind

| Family | Codes |
| --- | --- |
| Your turn | `approve_ci`, `start_ci`, `fix_ci`, `rerun_ci`, `ask_maintainer`, `sync`, `answer`, `prepare_pr`, `ask_review`, `review_pr`, `owner_look`, `merge`, `check_ready`, `remind` |
| Waiting, prefix `wait_` | `wait_review`, `wait_maintainer`, `wait_author` |
| Your pages, prefix `page_` | `page_overdue`, `page_due`, `page_signoff`, `page_ask_review`, `page_update`, `page_draft` |

- The prefixes `wait_` and `page_` are stable families that a reader may group by.
- A rule whose variants ask for different steps carries one code for each variant. For example, W1 is `remind` once the wait is overdue.

### link

This is about the rows that km builds. A link that a snapshot gives otherwise, or none, is replaced by the pull request's URL, built from the repository and the number. This guarantees only the host (some page on github.com), since with `--snapshot` the repository and the number come from the same file.

### detail

`detail` says, for example, which files conflict, why a pull request is not prepared yet, what the last look before a merge covers, or which control file a check waits on. The key is absent where there is none, and never an empty string. km's own page shows it below the todo.

**A renderer must show `detail` where a row has one.** Some rows put part of the step there: the points of the last look before a merge, the control files to look at.
