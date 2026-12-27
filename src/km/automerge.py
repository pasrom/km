"""Whether the automerge workflow may merge a pull request by itself: `km automerge OWNER/NAME NUMBER`.

A team brain's contributors have no write access; the maintainer merges. A pull request that needs no
person's judgement can land without one: the team workflow automerge (opt-in, the repository variable
KM_AUTOMERGE=1) asks this command and merges, by rebase and only at the head it judged, when every
condition holds:

- it is open, not a draft, and its base is the default branch, never changed since it was opened (a
  green ci may have run against another base);
- it is labelled `km:ready`, and the label counts on the levels path of `km ready` whoever set it: no
  control file changed and every changed doc at level `ai` at its head and base (km.ready, AI_ONLY), the
  base levels and schema.local.yaml read at the default branch's tip; and, narrower than the queue,
  every other changed file a media file (ready.MEDIA: images including SVG, PDF, CSV, TSV; an SVG is never rendered by CI or the bot): a script beside a page,
  a hook or a Makefile is for a person to merge. A label that counts only because another person set
  it, on a doc at level human or a control file, stays the maintainer's merge. With --signoff-app ID
  (the human-approval bot set up, see the team workflow signoff), a changed doc at level human does
  not stop it when the head carries a successful `km/signoff` check run written by the GitHub App with
  that id whose text lists the doc as signed off, by a review that is still its reviewer's latest
  decisive one approving with no text, and names this pull request, the default branch and a commit
  of it the tip descends from, the default branch having changed since no path of the pull request
  and no control file (km.signoff); a check run of
  that name by any other App or by a workflow does not count;
- it is not labelled `km:blocked` (the label a person sets to stop a merge; the queue ranks it above
  `km:ready`);
- the last `Last reviewed: <sha>` line of its body names the full head commit (the AI review's marker,
  `/km pr`); waived only where --signoff-app's km/signoff check signs off every changed doc, none at
  level ai: each person approved the very text at the head (km.signoff), so the marker adds nothing;
  a doc at level ai beside them keeps it;
- the base's ci.yml runs the sign-off check (`km validate --signoff-since`), and on exactly the head
  commit (its check runs and commit statuses, not the pull request's checks, which follow a push) every
  check run of km's ci workflow passed, its sign-off job `validate` among them, and every other check
  passed or was skipped; any pull_request run of ci.yml on the head commit that has not run yet (queued,
  or waiting for a person's approval, as a fork's run may), another pull request's that shares the head
  included (a fork's run names no pull request), counts as a pending ci check, even beside another
  run's pass on the same commit, and blocks until it finishes or a new push moves the head. Checks
  still pending other than ci are waited for (--wait); a pending ci is not, since its completion runs
  the workflow again. Of a check name, only its newest run in a check suite counts. The ci run is the
  pull request's own, not a dispatched one. The workflow's own runs (--self) are left out, and so are
  the human-approval bot's jobs and its km/signoff check
  (judged above where a doc needs it). The head carries the tip's ci.yml (the same blob), so its run used
  the ci.yml the tip has;
- no reviewer's latest review requests changes;
- nothing of the above moved while it was read (the pull request, its reviews and the default branch
  read again at the end; with --tip, the default branch is still at the commit the workflow read
  ci.yml at, the pin of the km it runs).

Fails closed: anything it cannot read or decide is a reason not to merge. Prints `merge` or `no merge`
with one line per failed condition; never a frontmatter value or a body line, only names through
paths.printable. Exit 0 to merge, 1 not, 2 on a usage error. --github-output FILE also appends the
workflow's step outputs (merge, labelled, head, tip and the pull request comment, base64).
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
import urllib.parse

from km.paths import printable
from km.ready import BASE_CHANGES, LABEL, MAX_FILES, SHA, base_schema, control, lines, raw, terms_file, verdict
from km.signoff import CHECK as SIGNOFF_CHECK, judged_for, live_reasons, reviews_of, signed_rows

MARKER = "<!-- km:automerge -->"   # the workflow's own comment starts with it
BLOCKED = "km:blocked"             # a person's stop: no merge while it is set, whatever else holds
CI_PATH = ".github/workflows/ci.yml"   # km's ci workflow, whose passing check a merge needs
CI_JOB = "validate"                    # its job that runs the sign-off check
LAST_REVIEWED = re.compile(r"(?m)^[ \t]*Last reviewed:(.*)$")
REVIEWED_SHA = re.compile(r"`?([0-9a-f]{40})`?")
SIGNOFF = re.compile(r"(?m)^[^#\n]*\bkm validate\b[^#\n]*--signoff-since")   # not in a comment
# the human-approval bot's own workflows: their jobs on the head are not checks of the pull request
SIGNOFF_PATHS = (".github/workflows/signoff.yml", ".github/workflows/signoff-review.yml")
EVENTS = ", ".join(f'"{e}"' for e in BASE_CHANGES)
EVERY = 15                         # seconds between two reads of pending checks


def one(*args: str) -> object | None:
    got = lines(*args)
    return got[0] if got and len(got) == 1 else None


def pull(repo: str, number: str) -> dict | None:
    pr = one("api", f"repos/{repo}/pulls/{number}", "--jq",
             "{state, merged, draft, base: .base.ref, head: .head.sha, labels: [.labels[].name], body} | tojson")
    return pr if isinstance(pr, dict) else None


def tip(repo: str, branch: str) -> str | None:
    sha = one("api", f"repos/{repo}/git/ref/heads/{urllib.parse.quote(branch)}", "--jq", ".object.sha | tojson")
    return sha if isinstance(sha, str) and SHA.fullmatch(sha) else None


def last_reviewed(body: str | None) -> str | None:
    """The full sha the last `Last reviewed:` line names; "" when that line names none, None without one."""
    found = LAST_REVIEWED.findall(body or "")
    if not found:
        return None
    m = REVIEWED_SHA.fullmatch(found[-1].strip().lower())
    return m.group(1) if m else ""


def requested_changes(repo: str, number: str) -> list[str] | None:
    """The reviewers whose latest approving, change-requesting or dismissed review requests changes (the
    workflow's act job repeats this rule in jq: keep the two in step)."""
    got = lines("api", "--paginate", f"repos/{repo}/pulls/{number}/reviews?per_page=100", "--jq",
                '.[] | {login: .user.login, state} | tojson')
    if got is None:
        return None
    last: dict[str, str] = {}
    for r in got:
        if isinstance(r, dict) and r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            last[str(r.get("login"))] = r["state"]
    return sorted(who for who, st in last.items() if st == "CHANGES_REQUESTED")


def base_changed(repo: str, number: str) -> bool | None:
    got = lines("api", "--paginate", f"repos/{repo}/issues/{number}/timeline?per_page=100", "--jq",
                f".[] | select(.event | IN({EVENTS})) | .event | tojson")
    return None if got is None else bool(got)


def bucket(status: object, conclusion: object) -> str:
    """A check run's or a commit status's outcome: pass, skipping, pending or fail (anything else)."""
    if status in ("queued", "in_progress", "waiting", "requested", "pending", "expected") or conclusion is None:
        return "pending"
    return {"success": "pass", "skipped": "skipping", "neutral": "skipping"}.get(str(conclusion), "fail")


def checks(repo: str, sha: str, own: str) -> list[dict] | None:
    """The checks of exactly commit SHA, not of whatever the pull request's head is by then: its check
    runs with the workflow run each belongs to, only the newest of each name in a check suite (a
    re-run's pass replaces the failure before it in its own run; another run on the same commit, of
    another pull request, stays a row of its own), and its commit statuses, as {workflow, path, event,
    name, bucket}; the check runs of workflow OWN left out. None when a read fails."""
    runs = lines("api", "--paginate", f"repos/{repo}/commits/{sha}/check-runs?per_page=100", "--jq",
                 ".check_runs[] | {id, name, status, conclusion, suite: .check_suite.id, app: .app.slug} | tojson")
    flows = lines("api", "--paginate", f"repos/{repo}/actions/runs?head_sha={sha}&per_page=100", "--jq",
                  ".workflow_runs[] | {suite: .check_suite_id, name, path, event, status, conclusion} | tojson")
    status = lines("api", "--paginate", f"repos/{repo}/commits/{sha}/status?per_page=100", "--jq",
                   ".statuses[] | {context, state} | tojson")
    if runs is None or flows is None or status is None:
        return None
    suites = {f.get("suite"): f for f in flows if isinstance(f, dict)}
    newest: dict[tuple, tuple[int, dict]] = {}
    for r in runs:
        if not isinstance(r, dict) or not isinstance(r.get("id"), int):
            return None
        flow = (suites.get(r.get("suite")) or {}) if r.get("app") == "github-actions" else {"name": r.get("app")}
        row = {"workflow": flow.get("name") or "(an unlisted workflow run)", "path": flow.get("path"), "event": flow.get("event"),
               "name": r.get("name"),
               # an unlisted run (the listing lags) is waited for like a pending one
               "bucket": bucket(r.get("status"), r.get("conclusion")) if flow else "pending"}
        key = (r.get("app"), r.get("suite"), row["name"])
        if key not in newest or r["id"] > newest[key][0]:
            newest[key] = (r["id"], row)
    rows = [row for _, row in newest.values()]
    # a ci run of the pull request that has not run (queued, or waiting for a person's approval) has no
    # check run to show it: a pending row of its own, so another run's pass on the commit does not count
    for f in flows:
        if isinstance(f, dict) and f.get("path") == CI_PATH and f.get("event") == "pull_request" \
                and (f.get("status") != "completed" or "action_required" in (f.get("status"), f.get("conclusion"))):
            rows.append({"workflow": f.get("name") or "ci", "path": CI_PATH, "event": "pull_request",
                         "name": "(a run that has not run)", "bucket": "pending"})
    for st in status:
        if not isinstance(st, dict):
            return None
        state = st.get("state")
        rows.append({"workflow": "status", "path": None, "event": None, "name": st.get("context"),
                     "bucket": "pass" if state == "success" else "pending" if state == "pending" else "fail"})
    return [r for r in rows if not (r["path"] and r["workflow"] == own)]


def check_reasons(rows: list[dict]) -> list[str]:
    """The queue's rule, strictly: every check run of km's ci workflow passed and among them its sign-off
    job (`validate`); every other check passed or was skipped."""
    why = []
    ci = [r for r in rows if r["path"] == CI_PATH]
    if any(r["bucket"] == "pending" for r in ci):
        why.append("ci has not finished on the head or waits for a person's approval (a pull request's ci run runs "
                   "this check again when it completes)")
    elif not any(r["name"] == CI_JOB and r["bucket"] == "pass" for r in ci):
        why.append("no passing ci check on the head (a fork's ci run may wait for a person's approval)")
    elif bad := [r for r in ci if r["bucket"] != "pass"]:
        why += [f"the ci check {printable(str(r['name']))} is {r['bucket']}, not pass" for r in bad]
    for r in rows:
        # the bot's own jobs and its check (which signoff_reasons judges where a doc needs it) stay out
        if r["path"] in SIGNOFF_PATHS or (r["path"] is None and r["workflow"] != "status" and r["name"] == SIGNOFF_CHECK):
            continue
        if r["path"] != CI_PATH and r["bucket"] not in ("pass", "skipping"):
            name = printable(f"{r['workflow']}/{r['name'] or ''}")
            why.append(f"the check {name} is {r['bucket']}, not pass or skipping")
    return why


def settled_checks(repo: str, sha: str, own: str, wait: float) -> list[dict] | None:
    """The checks once none but ci's is pending, or after WAIT seconds; a pending ci is not waited for."""
    end = time.monotonic() + wait
    while True:
        rows = checks(repo, sha, own)
        pending = [r for r in rows or [] if r["bucket"] == "pending"]
        if not pending or any(r["path"] == CI_PATH for r in pending) or time.monotonic() + EVERY > end:
            return rows
        time.sleep(EVERY)


def signoff_reasons(repo: str, number: str, head: str, app: int, docs: list[str], default: str, at: str,
                    rows: list[dict]) -> list[str]:
    """Why the km/signoff check on exactly HEAD does not sign off DOCS: its newest check run written by
    App APP must have passed, name this pull request, the default branch DEFAULT and its commit AT (the
    tip this judges at) as what it was judged for, and list each of them, by a review that is still its
    reviewer's latest decisive one and still approves with no text (km.signoff.live_reasons). The rows
    of the docs are appended to ROWS."""
    got = lines("api", "--paginate", f"repos/{repo}/commits/{head}/check-runs?check_name={urllib.parse.quote(SIGNOFF_CHECK, safe='')}"
                "&filter=all&per_page=100", "--jq", ".check_runs[] | {id, status, conclusion, app: .app.id, text: .output.text} | tojson")
    if got is None or not all(isinstance(r, dict) and isinstance(r.get("id"), int) for r in got):
        return [f"the {SIGNOFF_CHECK} check could not be read"]
    own = [r for r in got if r.get("app") == app]
    if not own:
        return [f"no {SIGNOFF_CHECK} check by the sign-off App on the head, which a doc at level human needs"]
    newest = max(own, key=lambda r: r["id"])
    if newest.get("status") != "completed" or newest.get("conclusion") != "success":
        return [f"the {SIGNOFF_CHECK} check on the head is {newest.get('conclusion') or newest.get('status')}, not success"]
    meta = judged_for(newest.get("text"))
    if meta.get("pr") != int(number) or meta.get("base_ref") != default:
        return [f"the {SIGNOFF_CHECK} check on the head was not given for this pull request into {printable(default)}"]
    signed = {r["doc"]: r for r in signed_rows(newest.get("text"))}
    if missing := [f"{SIGNOFF_CHECK} does not list {printable(d)} as signed off" for d in docs if d not in signed]:
        return missing
    # judged at an earlier tip: it holds while the default branch only moved on from it
    if (judged := meta.get("base_sha")) != at:
        names = "{status, n: (.files | length), files: [.files[] | .filename, (.previous_filename // empty)]} | tojson"
        since = one("api", f"repos/{repo}/compare/{judged}...{at}?per_page=1", "--jq", names) \
            if isinstance(judged, str) and SHA.fullmatch(judged) else None
        if not isinstance(since, dict) or since.get("status") != "ahead":
            return [f"the {SIGNOFF_CHECK} check judged {printable(default)} at {str(judged)[:7]}, which its tip {at[:7]} "
                    f"does not descend from: run the signoff workflow again (Actions, signoff, Run workflow)"]
        # what the default branch changed since must touch no path of the pull request (docs, other files,
        # both sides of a rename) and no control file (the schema, the people map, the workflows)
        mine = one("api", f"repos/{repo}/compare/{at}...{head}?per_page=1", "--jq", names)
        schema = base_schema(repo, at)
        if not (isinstance(mine, dict) and isinstance(mine.get("files"), list) and isinstance(mine.get("n"), int)
                and mine["n"] < MAX_FILES and isinstance(since.get("files"), list) and isinstance(since.get("n"), int)
                and since["n"] < MAX_FILES and schema is not None):
            return [f"what {printable(default)} changed since the {SIGNOFF_CHECK} check judged it at {judged[:7]} could not be "
                    f"read in full: run the signoff workflow again (Actions, signoff, Run workflow)"]
        terms = terms_file(schema)
        if hit := sorted(p for p in map(str, since["files"]) if p in set(map(str, mine["files"])) or control(p, schema, terms)):
            return [f"{printable(default)} changed {printable(hit[0])} after the {SIGNOFF_CHECK} check judged it at "
                    f"{judged[:7]}: bring the branch up to date and run the signoff workflow again"]
    reviews = reviews_of(repo, number)
    if reviews is None:
        return ["its reviews could not be read"]
    if stale := live_reasons([signed[d] for d in docs], reviews):
        return stale
    rows += [signed[d] for d in docs]
    return []


def decide(repo: str, number: str, own: str, wait: float, expect_tip: str | None = None,
           signoff_app: int | None = None) -> dict:
    """{merge, labelled, head, tip, reasons}: whether to merge, and every condition that does not hold.
    EXPECT_TIP: the default branch's commit the caller read its ci.yml at (the km it installed).
    SIGNOFF_APP: the id of the App whose km/signoff check signs off a doc at level human."""
    out: dict = {"merge": False, "labelled": False, "head": "", "tip": "", "reasons": [], "reviews": ""}
    why = out["reasons"]
    default = one("api", f"repos/{repo}", "--jq", ".default_branch | tojson")
    pr = pull(repo, number)
    if not isinstance(default, str) or not default or pr is None:
        why.append("the pull request or the repository could not be read")
        return out
    if pr.get("state") != "open" or pr.get("merged"):
        why.append("it is not open")
        return out
    head = pr.get("head")
    if not (isinstance(head, str) and SHA.fullmatch(head)):
        why.append("its head commit could not be read")
        return out
    out["head"] = head
    out["labelled"] = LABEL in (pr.get("labels") or [])
    if not out["labelled"]:
        why.append(f"it is not labelled {LABEL}")
        return out
    if BLOCKED in (pr.get("labels") or []):
        why.append(f"it is labelled {BLOCKED}")
    if pr.get("draft") is not False:
        why.append("it is a draft")
    if pr.get("base") != default:
        why.append(f"its base is {printable(str(pr.get('base')))}, not the default branch {printable(default)}")
    t = tip(repo, default)
    out["tip"] = t or ""
    if expect_tip and t != expect_tip:
        why.append("the default branch moved after the workflow read its ci.yml")
    ci_yml = raw(repo, f"contents/.github/workflows/ci.yml?ref={t}")[0] if t else None
    if not t:
        why.append("the default branch could not be read")
    elif ci_yml is None:
        why.append("the default branch's ci.yml could not be read")
    elif not SIGNOFF.search(ci_yml):
        why.append("the default branch's ci.yml does not run the sign-off check (km validate --signoff-since)")
    changed = base_changed(repo, number)
    if changed is None:
        why.append("its timeline could not be read")
    elif changed:
        why.append("its base was changed after it was opened (ci may have passed against another base)")
    lr = last_reviewed(pr.get("body"))
    marker = []                          # the AI review's marker: waived below where km/signoff signs every doc
    if lr is None:
        marker.append("its body has no `Last reviewed:` line")
    elif lr == "":
        marker.append("the last `Last reviewed:` line of its body names no full commit sha")
    elif lr != head.lower():
        marker.append(f"Last reviewed {lr[:7]} is not the head {head[:7]}")
    # the base judged at the tip the workflow runs at; a pull request against another branch at its own
    signers: list[dict] = []             # the km/signoff rows the merge rests on
    if t:                                # without a tip: its own reason above, no merge
        humans: list[str] | None = [] if signoff_app is not None else None
        ais: list[str] = []
        counts, line = verdict(repo, number, head, ai_only=True, base=t if pr.get("base") == default else None,
                               humans=humans, ais=ais)
        if not counts:
            why.append(f"the label does not count without a person: {line}")
        elif humans and signoff_app is not None:
            signed = signoff_reasons(repo, number, head, signoff_app, humans, default, t, signers)
            why += signed
            # every changed doc signed off by a person's approval of the head's text, none at level ai
            if not signed and not ais:
                marker = []
    why += marker
    asked = requested_changes(repo, number)
    if asked is None:
        why.append("its reviews could not be read")
    elif asked:
        why.append(f"changes requested by {', '.join(printable(a) for a in asked)}")
    rows = settled_checks(repo, head, own, 0 if why else wait)   # already declined: no wait
    if rows is None:
        why.append("its checks could not be read")
    else:
        why += check_reasons(rows)
    # a pull request's ci run uses the ci.yml of the base it merged with then; a dispatched one, the branch's
    ci_runs = [r for r in rows or [] if r["path"] == CI_PATH and r["name"] == CI_JOB]
    if any(r["event"] != "pull_request" for r in ci_runs):
        why.append("a ci check on the head comes from a run that is not the pull request's (a dispatched run uses the branch's ci.yml)")
    # the head carries the tip's ci.yml (the same blob): the pull request changes no control file, so its
    # merge with any base since its branch point ran that ci.yml, not one the default branch has replaced
    if t:
        blobs = [one("api", f"repos/{repo}/contents/.github/workflows/ci.yml?ref={c}", "--jq", ".sha | tojson") for c in (t, head)]
        if not all(isinstance(b, str) and SHA.fullmatch(b) for b in blobs):
            why.append("the ci.yml of the default branch or of the head could not be read")
        elif blobs[0] != blobs[1]:
            why.append("ci.yml on the default branch differs from the head's: bring the branch up to date with it, "
                       "so ci runs the ci.yml the default branch has now")
    # the checks may have been waited for: the body and the reviews too are read again
    again = pull(repo, number)
    if again is None or tip(repo, default) != t \
            or any(again.get(k) != pr.get(k) for k in ("state", "draft", "base", "head", "body")) \
            or LABEL not in (again.get("labels") or []) \
            or (BLOCKED in (again.get("labels") or [])) != (BLOCKED in (pr.get("labels") or [])) \
            or requested_changes(repo, number) != asked:
        why.append("the head, the base, the body, the reviews or the label changed while it was read")
    elif signers and ((live := reviews_of(repo, number)) is None or live_reasons(signers, live)):
        why.append("a review a sign-off rests on changed while it was read")
    # the act job reads these reviews again right before the merge
    out["reviews"] = ",".join(f"{r['review']}:{r['by']}" for r in signers)
    out["merge"] = not why
    return out


def comment(result: dict) -> str:
    """The pull request comment on a merge that does not happen: each reason quoted in a code block."""
    rows = "\n".join(json.dumps(r) for r in result["reasons"])
    return (f"{MARKER}\nNot merged by the automerge workflow. It merges a `{LABEL}` pull request by itself only "
            f"when every changed doc is at level ai or, where the sign-off bot is set up, signed off by a person's "
            f"approval ({SIGNOFF_CHECK}), no control file changed, `Last reviewed` names the head (not needed where "
            f"{SIGNOFF_CHECK} signs off every changed doc), "
            f"ci passed and nothing else stops it. These do not hold at {result['head'][:7]}:\n\n"
            f"```\n{rows}\n```\n\n"
            f"It checks again when ci completes on a new push, when `{LABEL}` is applied again, or when the pull "
            f"request is marked ready for review. One that needs a person (a doc at level human without a sign-off, "
            f"a control file) waits for the maintainer's merge.")


def main() -> int:
    ap = argparse.ArgumentParser(prog="km automerge", allow_abbrev=False,
                                 description="Whether the automerge workflow may merge a pull request by itself.")
    ap.add_argument("repo", metavar="OWNER/NAME")
    ap.add_argument("number", metavar="NUMBER")
    ap.add_argument("--self", dest="own", default="automerge", metavar="WORKFLOW",
                    help="the name of the workflow that asks, whose own checks are left out (default automerge)")
    ap.add_argument("--wait", type=float, default=300, metavar="SECONDS",
                    help="how long to wait for pending checks other than ci (default 300)")
    ap.add_argument("--tip", metavar="SHA", help="the default branch's commit the caller read ci.yml at; another one is a reason")
    ap.add_argument("--signoff-app", metavar="ID", help="the id of the GitHub App whose km/signoff check signs off "
                    "a doc at level human (the signoff workflow's App); unset, such a doc is the maintainer's merge")
    ap.add_argument("--github-output", metavar="FILE", help="append the workflow's step outputs to FILE")
    args = ap.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo) or not args.number.isdigit():
        ap.error("OWNER/NAME and a pull request NUMBER")
    if args.signoff_app is not None and not args.signoff_app.isdigit():
        ap.error("--signoff-app takes the App's numeric id")
    result = decide(args.repo, args.number, args.own, args.wait, args.tip,
                    int(args.signoff_app) if args.signoff_app else None)
    print("merge" if result["merge"] else "no merge")
    for r in result["reasons"]:
        print(f"- {r}")
    if args.github_output:
        text = "" if result["merge"] else comment(result)
        with open(args.github_output, "a", encoding="utf-8") as f:
            f.write(f"merge={'1' if result['merge'] else ''}\nlabelled={'1' if result['labelled'] else ''}\n"
                    f"head={result['head']}\ntip={result['tip']}\nreviews={result['reviews']}\n"
                    f"comment={base64.b64encode(text.encode()).decode()}\n")
    return 0 if result["merge"] else 1


if __name__ == "__main__":
    sys.exit(main())
