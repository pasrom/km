# km reference: Drift sweep

## Contents

- Drift sweep (`/km sweep [<topic>]`): topics, home, holders, classes, report, afterwards

## Drift sweep (`/km sweep [<topic>]`)

For the facts the brain's Ownership table names a home for: every other place that states them, and whether each copy still agrees with the home. A review sees only the docs of one branch; the sweep sees the copies nobody touched since the home, or the source behind it, changed. Read-only from start to end: it edits, commits, pushes and posts nothing. The one thing written is `km search`'s cache of pull-request diffs, in the brain's git directory.

1. **Topics.** Read the `## Ownership` section of the brain's `CONVENTIONS.md`. A bare `/km sweep` takes every row of its hand-written Topic table; `/km sweep <topic>` takes the row that matches, or, where no row does, the topic as the user names it, with its home found as "link, don't restate" (`${CLAUDE_SKILL_DIR}/reference/review-and-pr.md`) finds one, and the report says that the table has no row for it. The generated mounted-repositories table below is no list of topics. Without the section (`km upgrade` adds it), or with no row and no topic named, say so and stop. With more rows than one run can sweep with care, take them in the table's order and name the rows left for the next run: never thin out the search to fit them all.
2. **Home.** Read what the row names, in full: a doc, a folder, a path in a mounted brain or shared resource (as checked out, at its pin), or the source outside the brain (code, a datasheet, a cited file) where a copy of it can be read. Where the home doc itself names a source behind it that can be read, compare the two first: a home that disagrees with its own source is that topic's first finding. List the facts the home states, each with file and line: item, quantity, value with its unit, and condition (continuous or peak, hardware revision, variant). Note every earlier value the home tells of ("since <date>", "was"), and those `git log -p -- <home>` shows, with the date of the change. A home that cannot be read (a mount not checked out, a file with no synced copy, a page behind a login) makes the topic "not compared": list its holders, classify none, never guess the home's value.
3. **Holders.** Find every other place that states one of these facts, with `km search`, which covers the brain, its mounted brains and their open PRs (grep does not). One call takes several terms and finds any of them:
   - the item's names and identifiers;
   - each value, in every way it is written: with and without the space before the unit, another unit prefix (`3.5 A`, `3500 mA`), the unit spelt out or abbreviated (`85 °C`, `85 degrees Celsius`, `85 degC`), a decimal comma (`3,5 A`), the bare number beside the item's name. A search for one spelling does not find the others;
   - each earlier value from step 2, the same way: a copy that still carries it is what the sweep is for.

   Raise `--max-hits` where a result ends a brain's list with `N more files`; the coverage lines go into the report as gaps. `km search` covers neither shared resources nor cited files: read those directly where the topic lives there. Read each hit at its line with enough around it to see the item, the condition and the tense, and drop a hit whose number belongs to something else. A doc with `status: obsolete` or `superseded` is no holder. A hit in an open pull request (a `pr` line) is a holder too: read the file at the PR's head, class it like any other, name it as `<owner>/<repo>#<N>` with its file and line, and suggest the fix as a finding for that PR's author, never as an edit of yours.
4. **Classify** each holder, per fact, by reading it, not by the search line:

   | Class | When | Suggested fix |
   | :- | :- | :- |
   | agrees | same item, quantity and condition, same value | none; a link to the home where it has none |
   | disagrees | an undated page, same condition, another value | "the two disagree, one must change", with both lines; which one is the author's call |
   | different condition | the value holds for another condition than the home's row (peak, another revision or variant) | none; name the condition in the holder where it does not |
   | record, correct or marked | a record of a moment (a `decision` or `transcript`, or a doc whose body says it records a state at a date) whose figure is what the home now says, or that tells it as past or as of its date ("was", "as measured on"), or that carries an update note | none |
   | record, outdated and unmarked | a record of a moment that states as current (present tense: "the board has", "the set is", "is to be decided") what the home now states differently, with no note | an update note at that line with the date and a link to the home; the recorded text stays, history is not rewritten |
   | cannot tell | item or condition not clear from the text, or the source that would decide it not readable | what is missing to decide |

   For each holder also say whether it links the home: a body link, `resource:`, `sources:` or `cites:` (`related:` alone is no link for a value). A record that differs from the home where nothing shows when the home's value changed (no date in the home, none in its history) is still "outdated and unmarked", with "cannot tell since when" beside it: the note is the fix either way. An `artifact` or `verbatim-block` stands alone: no link asked, a differing figure reported as "disagrees".
5. **Report.** Per topic: the Ownership row (`CONVENTIONS.md` and its line) and the home's facts with file and line, then one table of all holders, the problem ones first:

   | Holder (file:line) | States | Class | Links home | Suggested fix |
   | :- | :- | :- | :- | :- |

   Below it, the count per class and how many holders do not link the home. List every holder, also the ones that agree: an agreeing copy without a link is the next one to drift. End with what was not searched or not compared, and the topics you met that the table has no row for, as rows to add. A sweep that finds nothing to fix says so with its counts.
6. **Afterwards.** Offer the fixes, and start none without the user's OK. They go through the flows that exist: edits in this brain on a new branch and through `/km pr` (`${CLAUDE_SKILL_DIR}/reference/review-and-pr.md`), where an edited accepted doc goes back to review (`km demote`, an update note included); a holder in a mounted brain through `brain fix` (`${CLAUDE_SKILL_DIR}/reference/brains.md`); a home whose source moved on is its owner's to correct first, the copies follow.
