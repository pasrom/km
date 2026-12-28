# Sign-off

To **sign off** a page means: a person, or an AI where that is allowed, has checked this version of the text and takes responsibility for it. This page says who may do that, how km records it, what the ci check enforces, and what the approval bot does.

How to write and sign off a page step by step is in [Write and approve a page](writing-and-approving.md).

> **A green check is not a sign-off.** ci also passes a page at level human that waits in review with its AI review recorded. And a page that the [approval bot](#the-approval-bot) signed is merged with `status: review`: it becomes `accepted` only with a later `km approve`.

## Levels

Every page has a level, which says who may sign it off.

| Level | Who signs off | When a page has it |
| --- | --- | --- |
| **level human** | A person | The default |
| **level ai** | An AI review alone, or a person | The page says `approval: ai`, or it has no `approval` field and `schema.local.yaml` sets `approval_default: ai`. The page must also be marked `audience: internal` and must not be a `verbatim-block`. |

So a customer page, any other audience and a page without an audience always need a person. This is metadata, not authentication: it catches mistakes, not somebody who wants to cheat.

## Three ways to record a person's sign-off

| Way | Who counts | What it leaves |
| --- | --- | --- |
| `km approve PAGE --by INITIALS`, in a commit | Any team member who knows the subject: one of the page's owners, or added to them first. The command itself does not check that. | The page is `accepted`, with `approved_by`, `approved_at` and `approved_digest` |
| `/km pr`, after the person approved the pull request on GitHub (from 1.28.0) | The same. The assistant takes only an approval from an owner, and checks that the approval covers the current text. | The same, in a commit of its own |
| The [approval bot](#the-approval-bot), off by default (from 1.28.0) | An owner of the page or a maintainer | The check `km/signoff` on the pull request. The page stays in `review`. |

## km approve

`km approve` signs off a page in `status: review` and gates the result with `km validate`. Commit the sign-off on its own, after the commits with the content. Then the history shows apart what was written and who signed it off.

It records a digest of the body and the content fields. The content fields are `title`, `description`, `type`, `audience`, `claim_category`, `valid_for`, `evidence`, `participants`, `resource`, `language` and `license`. A later change to that content makes the sign-off stale, and `km validate` reports it. So a change to an accepted page sends it back to review in the same commit (`km demote PAGE`). Tags, dates, owners, links in `related:`, pins and cites do not count as content.

### The review date

A page without `review_by` gets the default of its type, counted from the sign-off:

| Type | Days |
| --- | --- |
| `reference`, `concept` | 365 |
| `note`, `summary` and any type not listed | 182 |
| `decision`, `transcript`, `verbatim-block`, `artifact` | Does not expire |

`review_by_default` in `schema.local.yaml` changes single types. A page whose date has passed is refused until you give a new one: `km approve PAGE --by INITIALS --review-by YYYY-MM-DD`.

## The sign-off check in ci

On a pull request, ci runs `km validate --signoff-since` against the base branch. It does so too on a run that a workflow started with `workflow_dispatch`. Every page that the pull request adds or changes must be one of these, or the check fails:

- signed off at its level with `km approve`
- at level human, with `status: review` and the AI review recorded in `reviewed_by`
- `superseded` or `obsolete`

The check reads metadata. It cannot tell who typed a sign-off, or whether an AI really made the review that `reviewed_by` names. A page whose status and approved content are unchanged needs no new sign-off. `km upgrade` adds this check to a km ci workflow that lacks it.

### New, copied and moved pages

- A new page goes in review first and is signed off in a separate commit.
- A copy of an approved page at a new path needs a sign-off of its own in the pull request. A sign-off binds the text, not the path.
- A moved page keeps its sign-off while its approved text is the one it had and the old path no longer holds it. A stub at the old path belongs in a commit of its own after the move.

### Lowering a page from level human to level ai

A page whose level the pull request lowers needs a person's sign-off in that pull request.

From 1.28.0 the level is compared with the page's path at the base: as git pairs a rename over the whole pull request, or, where it does not, as the page's renames lead back commit by commit. The check then also catches, within one pull request:

- a page at level human that is removed, moved out of the pages (under `skip_prefixes`, or to an exempt name) or retired (superseded or obsolete, also after a move), while a new page at level ai appears that git does not pair with it. A rename with a rewrite looks just like that.
- a page at level human that is rewritten in place, with its old text put in a new page at level ai.

In both cases, change the old page in a pull request of its own.

### Changing the default

`approval_default: ai` lowers every page that has no `approval` field and may take an AI sign-off, also the pages the pull request does not touch. ci fails until each of them has one of these, in the same pull request:

- `approval: human`, which keeps its level
- a new sign-off by a person: `km demote PAGE` in one commit, `km approve PAGE --by INITIALS` in the next

### What the check does not see

These are for the reviewer to catch:

- text copied into a page that already exists at level ai
- a page at level human sent back to review with a `reviewed_by` an AI wrote, while its text goes into a new page at level ai that an AI signed off
- a change split across pull requests: a copy first, the removal later

### When schema.local.yaml at the base cannot be read

This is from 1.28.0. Examples are YAML that does not parse, or a date such as 2026-02-30.

- The branch is compared with km's own settings (`approval_default: human`), never with its own.
- A pull request fails that also changes a page, keeps `approval_default: ai` or adds a field alias.
- Repair the file in a pull request of its own. Where the repair keeps `approval_default: ai` or a field alias, a person reviews it and a maintainer merges it past this check.

### Field aliases

`schema.local.yaml` can declare another name for a field:

```yaml
fields:
  audience:
    alias: aud
    enum: [internal, customer]
```

From 1.28.0 `alias` alone is enough: the field keeps its other rules. Up to 1.27.1 the entry replaces them, so repeat them: without `enum` any value passes. See [schema.local.yaml](settings.md#schemalocalyaml).

The sign-off check fails a pull request that adds or changes an alias, since no level can be compared. Make that change alone: a person reviews it, and a maintainer merges it past the check.

`km validate` reads the alias as its field in its checks. From 1.28.0 these read it too:

- the level, for every command
- the audience and the timestamp `km serve` takes
- the audience `km list --audience` filters by
- the content that a sign-off binds, so a change to a content field through its alias makes the sign-off stale

A page that uses no such alias keeps its recorded digest. An approved page that gives a content field only by its alias was signed off without it and needs `km approve` again.

## The approval bot

From 1.28.0. Two workflows, `signoff` and its trigger `signoff-review`, let a person sign off a page at level human by approving the pull request on GitHub, with no text. The bot records that as the check run `km/signoff` on the head commit. A GitHub App writes the check, so the author cannot forge it in the frontmatter. Setup, triggers and jobs are in [Workflows](workflows.md#signoff-and-signoff-review).

The bot decides with `km signoff`, by fixed rules and without a model. It reads GitHub's records as data.

### When an approval counts

The bot judges a page that is at level human at the head or, where it exists there, at the tip of the default branch. All of these must hold:

1. The reviewer's latest approving, change-requesting or dismissed review approves, with no text and no inline comments.
2. The reviewer's account is a person's, not a bot or an App.
3. The reviewer's login is in the `people` map of `schema.local.yaml` at the tip of the default branch.
4. The initials the map gives own the page, or are among the `maintainers`. The owner is read at the tip for a page that is there, else at the head. A review request grants nothing: whoever can request one could pick the signer.
5. The reviewer is not the pull request's author, and authored or committed none of its commits.
6. Every commit is linked to an account for its author and its committer, else no approval counts. A commit whose author is GitHub's web-flow, or whose committer is web-flow without GitHub's verification, counts as linked to no account.
7. The review was given after the base last changed.
8. The pull request had changed the page at the commit the review was given on, so the reviewer was shown it.
9. The page there is the page at the head, byte for byte. Any change after the review ends it. The sign-off is the check, so nothing needs to change after it.
10. If the pull request also changes a file that is no page, such as an image, only an approval given at the head counts. That is the one commit that shows the file. The summary lists such a file as not judged. It does not fail the check.

These hold for the whole pull request:

- It goes into the default branch. Any other gets a failure.
- No file it changes was changed on the default branch since its branch point. Else the merge would land a text no reviewer saw, and the check fails until the branch is brought up to date.
- No other open pull request has the same head commit. The check belongs to the commit, so both get a failure.

### What the check says

| Result | When |
| --- | --- |
| success | Everything could be read, every changed page at level human is covered, and a GitHub approval signs off at least one of them |
| neutral, "nothing for the bot" | No page at level human changed, or every one carries a sign-off committed in the pull request |
| failure | A page at level human has neither, the pull request changes something that [stays with a person](#what-stays-with-a-person), or something could not be read |

- A page at level ai is left to the sign-off check in ci.
- A **committed sign-off** is what `km approve` writes: the served status, a person's `approved_by`, and an `approved_digest` of the text at the head. Frontmatter is what the author wrote, so the bot lists it as ci's to judge, not as signed off. Its line names no signer and no review, so automerge never counts it and leaves the pull request to a person. The maintainer who merges judges it, with ci's sign-off check on its history (a sign-off in a commit of its own, not copied).
- The text of the check names the pull request and the commit of the default branch it judged at. Automerge requires that commit to be the tip, or an older one the tip descends from with no path of the pull request and no control file changed since.
- The summary has one line per changed file: its path JSON-quoted, with the signer, the review and its commit, or why nobody signed. It never shows page text. An index whose generated list alone changed gets no line. Where the bot could not decide, only the reasons are there.

### What stays with a person

The bot lists these as not judged, and the check is a failure:

- a [control file](review-queue.md#control-files)
- a removed page, or a page moved into or out of the pages
- a moved index, an index changed beyond its list, or one under `index_skip_prefixes`

The maintainer merges such a pull request. Where a missing sign-off is all that fails, `/km pr` can commit that sign-off instead: the check is then neutral, or a success where approvals sign the other pages.

### Making km/signoff a required check

Where the GitHub plan offers rulesets, `km/signoff` may be a required check, with the App as its source and the App off the bypass list.

- Neutral counts as passing, so the check does not hold up merges where the bot has nothing to sign.
- It does block a person's merge of what the bot fails: a control file, a removed page, a page at level human with no sign-off or only an approval with text. A page signed by a committed `km approve` does not block: the check is then neutral, or a success where approvals sign the other pages. Give a bypass to the maintainers' role or team alone.
- Or leave it unrequired and rely on [automerge](workflows.md#automerge), which checks it itself.
- It does not stop a person with merge rights from merging a pull request whose sign-off its author wrote, since neutral passes. The same holds for GitHub's own auto-merge, where the repository allows it. Keep "Allow auto-merge" off if that matters. This was so before the bot too.

### Residual risk

The commit authors and committers the bot checks are text that the pusher writes. So someone who can push to the head branch can pose as another account and then approve. The ruleset option "Require approval of the most recent reviewable push" is a candidate against that. It is not verified with this bot, and it counts only approvals from people with write access, which a fork contributor lacks.

### After the merge

The page lands with `status: review`, and its sign-off is in the check. `km approve` in a later pull request makes it `accepted`, and only then can it be [served](../README.md#words).
