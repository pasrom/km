# Write and approve a page

This page is for people who write or approve pages in a team's brain. You do not need to know how to program. You talk to the assistant, Claude Code, in your own words and in your own language.

A **page** is one Markdown file about one thing. A **pull request** is a proposal to change the brain, which others can read and discuss on GitHub before it counts. Words such as owner and maintainer are in the [glossary](../README.md#words).

The picture [How it works](../README.md#how-it-works) shows the whole way of a page.

## Once: get ready

If you only approve pages, you need nothing but GitHub: go to [Approve a page](#approve-a-page).

1. Install the [plugin](../README.md#install).
2. Ask the maintainer for the address of the brain, and whether you may push to it.
   - **You may push:** ask the assistant to clone the brain.
   - **You may only read,** as most members: you need a brain of your own. Make one (`/km init` in a new git repository). Then type `/km brain add` there, followed by the address. You write in your own brain and propose the page from there.
3. Open the folder of the brain you write in with Claude Code and type:

   ```text
   /km check my setup
   ```

   The assistant names what is missing and helps you to fix it.

## Ask

```text
/km Which bulb does the test bench lamp take?
```

The answer names the pages it comes from. It also says when something could not be searched, so "nothing found" really means that.

## Write a page

1. Say what you know. If you may push to the team's brain, first say "start a new branch": nothing is saved on `main`.

   ```text
   /km Save this: the test bench lamp takes an E14 bulb. It says so on the type plate.
   ```

   Name where you know it from. The review reports every claim without a source.

2. The assistant shows you the page: its text, its folder, its owner. Read it and say yes, or say what to change. It then saves the page as a **draft**.
3. Ask for the pull request. If you may only read the team's brain, type the second line, with the name that `/km brain list` shows:

   ```text
   /km pr
   /km contribute @qa-brain my page about the lamp
   ```

   The assistant first checks each fact against its source and tells you what it found. Then it opens the pull request. It shows you things before it does them.
4. The assistant proposes who should sign off. That is normally somebody else than you, who knows the subject and is an **owner** of the page. For a new page, name that person as an owner next to you.
5. Check on GitHub that this person was asked. With read access you cannot ask for a review there: send them the link.

Good to know:

- To change a page, say `/km update lamp: ...`.
- A page is not deleted. An old one becomes `superseded` (another page replaces it) or `obsolete`.
- The **owner** keeps the page true. A new page belongs to its author, unless you name somebody else.
- After `/km contribute`, keep the page in your own brain until the pull request is merged. Then type `/km contribute --finish` with its address.

## Approve a page

You were asked to approve because you know the subject. Your approval says: this text is right.

1. Open the pull request on GitHub. The tab "Files changed" shows the text.
2. Read the page. Check the facts, not the style.
3. If something is wrong, write a comment on that line. Choose "Request changes" if the page must not go in like this.
4. If all is right, choose "Review changes", then "Approve", **leave the text box empty**, and choose "Submit review". Do not add a comment on a line to this review either. An approval with a condition ("fine, once the number is fixed") does not count as a sign-off.

What happens next depends on the brain:

| The brain | After your approval |
| --- | --- |
| Without the approval bot (the default) | The author types `/km pr` again, and the assistant records your sign-off in the page (from 1.28.0). You must be one of its owners. The page becomes `accepted`. |
| With the approval bot (from 1.28.0) | The bot records it as the check `km/signoff` on the pull request. You must be a maintainer or an owner of the page. For a page that exists already, being added as owner in this pull request does not count. A maintainer or automerge merges it. The page then stays in `review` until a later pull request writes a sign-off into it. |

If you see no check `km/signoff`, the brain has no bot. If the text changes after your approval, you are asked again.

You can also sign off from Claude Code, in the brain, when a page is there in review: `/km approve lamp`. The rules behind all this are in [Sign-off](sign-off.md).

## Is my page live?

A merge alone does not make a page official. Look at its `status` and its `review_by` date.

| Status | Meaning |
| --- | --- |
| `draft` | Work in progress |
| `review` | Submitted, waits for a sign-off |
| `accepted` | Signed off. Rely on it until its review date. |
| `superseded` | Another page replaces it |
| `obsolete` | No longer valid |

`/km queue` lists the pages and pull requests that still wait, and what for.

## Renew a page that is overdue

Most pages have a date by which somebody must look at them again: a note after half a year, a reference page after a year. Decisions do not expire. Once a week the brain sends the pages whose date has passed back to `review`.

If you own such a page:

1. Look at its status. If it is still `accepted`, tell the assistant to send it back to review first. km refuses to renew an accepted page whose text is unchanged.
2. Correct what is out of date, and type `/km review lamp`. The assistant checks the page against its sources.
3. Sign it off again with a new date: "Approve lamp as EF, review it again by 2027-12-31." Use your own initials. Without a new date, km refuses the page.
4. Send it as a pull request with `/km pr`.

## When something stops

| You see | What it means |
| --- | --- |
| The check `ci` is red | Open its details. The last lines name the page and what is missing. Or ask the assistant: "Why does ci fail?" |
| "is review, not signed off" | The AI review is missing, or on a page at level ai the sign-off. Run `/km pr`. |
| "stage them and commit again" | The folder list was brought up to date. Commit once more. |
| A comment says that the pull request is not ready | A maintainer was asked too early. The comment lists the next steps. |
| The check waits for approval | The pull request comes from a fork. A maintainer looks at it and starts the check. |
