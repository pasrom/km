"""What waits for a person in this brain: `km dashboard [--as INITIALS | --all] [--out DIR] [--open] [--json] [--wait-mergeable]`.

A static HTML page per person with three groups: "Your turn" (open pull requests where the next step
is the viewer's), "Waiting on others" (the viewer's pull requests where it is someone else's) and
"Your pages" (docs the viewer owns on the local checkout: review overdue or due, still in review or
draft, or calling a merged or closed pull request open). Every line is the result of a fixed rule over data from `gh` and from the brain's frontmatter;
no language model, so the same data gives the same page.

Identity: GitHub knows logins, frontmatter knows initials. The optional `people:` map in
schema.local.yaml (login -> initials) joins them; without it the page is for the login `gh` is signed
in as, with `--as INITIALS` (or the git config `km.initials`) for the "Your pages" group, and other
people are shown by login (`km.initials` the map gives another login make no one of two people: the
page is then for the signed-in login only, with a note). Every rule compares and every row names a person by the initials the map
gives their login, else as @login, with or without a map: a login never reads or counts as someone's
initials, and a viewer known by login only owns no pages. Initials never start with `@` or `team:`:
schema.local.yaml, `--as` and `km.initials` refuse them, and a page `owner: "@zed"` names nobody. Logins
compare in any case, as on GitHub (a login the map lacks is named as first seen). `maintainers:` (initials) in schema.local.yaml says who sees the "Ready to merge" rows: only a
viewer with those initials; without it, the repository variable KM_MAINTAINERS (logins; the environment
variable KM_MAINTAINERS where set and not empty, as a workflow passes it, else read through the API): only the
person the map makes of such a login, or the signed-in login itself in any case (a snapshot without
`maintainers_kind`, from an older km, names no maintainer and says so). An approval on GitHub
(A7) counts only from a login in the people map; without a map, one from an owner, member or
collaborator counts but names no initials; any other approver is shown as @login. Its initials appear
with `km approve --by` only for an approval that covers an unsigned human-level page in review that
the approver owns (of the current head, or of an older commit at which the page's body and content
fields are the same as at the head and the page was in review, at level human and owned by the
approver), and only as what `/km pr` runs after checking that the approval covers the text; one
command per approver, each page once. An older approval where the page changed
asks the person to approve again, one where it was not compared goes to `/km pr`, and once the author
asked that person again after the push it waits on them (W1). On the author's row an approval leads
over a new comment (A4): it names the next step.

Data, all reads, each loop with a fixed upper bound, no `--paginate`, and no waiting without `--wait-mergeable`:
  - with `--wait-mergeable` (the dashboard workflow passes it) first the merge state alone of the open pull
    requests, one small GraphQL query. GitHub computes that state anew after the default branch moves, when
    it is asked for; while it is unknown for one of them, km waits MERGE_WAIT seconds and asks again, at
    most MERGE_WAITS times. Everything below is read after that, once, so the time of the data is after the
    wait; a state still unknown then stays a note, as without the option;
  - open pull requests: one GraphQL query per PAGE pull requests, at most MAX_PAGES pages;
  - per open, non-draft pull request its changed files (first page of 100; more counts as not read);
  - the frontmatter of the changed docs at the head: GraphQL batches of BLOB_BATCH blobs;
  - for an approval of an older commit that A7 counts, the pages waiting for a sign-off at that commit
    (GraphQL batches of BLOB_BATCH, at most MAX_REVIEW_BATCHES, a note on a cut), to compare their
    content, status, owners and level with the head;
  - per non-draft pull request without a check run of the `ci` workflow, its workflow runs (at most MAX_RUNS);
  - per conflicting pull request its merge base (one compare each, at most MAX_COMPARES), and in GraphQL
    batches the blob ids of its files (but the generated `_index.md`) at the merge base and on the
    default branch: a file both changed is a conflict in content, none means only the index conflicts;
  - the docs of the local checkout (no request), and the state of the pull requests they call open
    (D4): GraphQL batches of MENTION_BATCH numbers, at most MAX_MENTIONS.
A failed read marks the affected rows with a "not read" chip; it never drops them, and a page whose frontmatter
cannot be read (one with a YAML alias or nested too deeply, or one that makes the parser fail) is a page not read, with a note. MAX_REQUESTS caps a run.
The footer shows the time of the data and the number of requests.

Read-only: no label, comment, review, push, commit or git config write. The page goes to `dashboard/`
in the brain's git directory (never tracked) or `--out DIR`. Exit 0 when the page was written (an empty
page too), 1 on a broken schema.local.yaml, 2 on a usage error (an unknown option, `--as` initials the
people map lacks, a snapshot that cannot be read or lacks the shapes `--save` writes), 3 when GitHub
could not be read: who is signed in to `gh`, or the open pull requests (no page is written then). An
error past the snapshot's check is a bug in km and shows Python's traceback.
`--json` prints the rows instead. `--snapshot FILE` renders from a saved snapshot (`--save FILE`
writes one) without any request.

`--json`: besides the keys km's page reads, each row km builds (origin "km") carries `kind`, the step it
asks for as a stable code (KINDS; a rule with variants that ask for different steps carries one kind per
variant, KIND_OF; the prefixes `wait_` and `page_` are stable families a reader may group by), `action`,
the label of the row's one button by where `link` goes (at most four words, null without a link), and
`check_failed`, whether a failed ci check was read on the head, whichever rule leads the row (false does
not mean passed: the check may be running, waiting, cancelled or without a result; null where the check
was not read, and on a page row). A draft carries `check_failed` and no kind. The `link` of every row
km builds, drafts included, is a https://github.com/ URL or null: one a snapshot gives otherwise (or not
at all) is replaced by the pull request's URL built from the repository and the number. That is a
host-only guarantee: the link goes to some page on github.com, not necessarily this repository's, since
with --snapshot the repository and the number come from the same file (snapshot_problem checks only
that the repository is owner/name). Rows from other tools carry none of these. The JSON has no version
number: a reader detects a key by its presence and takes an unknown kind as a generic step.

`line`, `todo` and `detail`: `line` says what is the case and `todo` what to do next, in plain words that
stand alone; a row km builds may add `detail`, one or two sentences with the reason or the exception
(which files conflict, why a pull request is not prepared, what a last look covers, a control file).
The key is absent where there is none, never an empty string; km's page shows it below the todo. A
renderer must show it where a row has one: some rows put part of the step there (the points of a last
look before a merge, the control files to look at). Rows from other tools carry no detail.

Rows from other tools (km.dashboard_rows): the `*.json` files in km-dashboard-rows/ in the git directory
(on a live run) and each `--rows FILE`, kept in the snapshot; none where the CI environment variable is
set (a note says so). km reads them and runs nothing; each source
is its own section. Ticket links: `ticket_url` and `ticket_prefixes` in schema.local.yaml turn a key in
a pull request title or a page's `ticket:` field into a link, with no request to the tracker.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from km import dashboard_rows as rows_src
from km.common import (ROOT, SCHEMA, SERVED_STATUS, approval_level, approved_digest, frontmatter_problem, is_ai_approver, is_article,
                       not_initials, owners_of, people_problem, read, review_due, split_frontmatter, ticket_problem, tracked_md,
                       unread_reason)
from km.automerge import last_reviewed
from km.paths import git, git_path
from km.ready import GHOST, SCHEMA_BROKEN, control, is_doc, is_index, level, terms_file
from km.remotes import find_upstream, github_repo, gh_run

PAGE = 25                 # pull requests per GraphQL page: the nested connections make a large page slow
MAX_PAGES = 4             # so at most 100 open pull requests are read; more are reported as cut
MAX_FILES = 100           # changed files read per pull request (one page); more: not read
MAX_FILE_LISTS = 100
BLOB_BATCH = 40
MAX_BLOB_BATCHES = 10
MAX_REVIEW_BATCHES = 5    # pages at the commit of an older approval, BLOB_BATCH a batch
MAX_RUNS = 30             # workflow-run lookups
MAX_COMPARES = 30         # overlap lookups for conflicting pull requests
MAX_MENTIONS = 100        # D4: pull requests that pages call open, looked up per run (MENTION_BATCH a request)
MENTION_BATCH = 50
MERGE_WAITS = 2           # --wait-mergeable: waits for GitHub to compute the merge states, at most
MERGE_WAIT = 60           # seconds of each
MAX_REQUESTS = 300        # hard cap per run, whatever the loops above add up to
TIMEOUT = 60
CI_WORKFLOW = "ci"
NUDGE_DAYS = 5            # W1: after this many days the wait is marked overdue
DUE_SOON_DAYS = 30        # D2
READY = "km:ready"
FAILED = {"FAILURE", "TIMED_OUT", "STARTUP_FAILURE"}
NO_RESULT = {"CANCELLED", "STALE"}     # a ci check that ran to no result: no pass, no failure
NOT_CHECKED = "not checked"
GITHUB_UNREAD = 3        # the exit code when GitHub could not be read; 2 is argparse's, for usage errors
ROWS_DIR = "km-dashboard-rows"   # the drop folder for rows files, in the git directory (never tracked)

QUERY = """
query($owner:String!,$name:String!,$page:Int!,$cursor:String){
  repository(owner:$owner,name:$name){
    defaultBranchRef{name target{oid}}
    pullRequests(states:OPEN,first:$page,after:$cursor,orderBy:{field:CREATED_AT,direction:ASC}){
      totalCount
      pageInfo{hasNextPage endCursor}
      nodes{
        number title url isDraft createdAt body mergeable baseRefName headRefOid
        author{__typename login}
        labels(first:30){nodes{name}}
        reviewRequests(first:20){nodes{requestedReviewer{__typename ... on User{login} ... on Team{slug}}}}
        latestReviews(first:30){nodes{author{__typename login} authorAssociation state submittedAt commit{oid}}}
        reviews(last:30){nodes{author{__typename login} state submittedAt url}}
        reviewThreads(first:50){nodes{isResolved
          first:comments(first:1){nodes{author{__typename login} createdAt url}}
          last:comments(last:1){nodes{author{__typename login} createdAt url}}}}
        comments(last:30){nodes{author{__typename login} createdAt url}}
        commits(last:1){nodes{commit{oid committedDate statusCheckRollup{contexts(first:50){nodes{__typename
          ... on CheckRun{name status conclusion detailsUrl checkSuite{workflowRun{workflow{name}}}}}}}}}}
        timelineItems(last:40,itemTypes:[HEAD_REF_FORCE_PUSHED_EVENT,REVIEW_REQUESTED_EVENT,LABELED_EVENT,UNLABELED_EVENT]){
          nodes{__typename
            ... on HeadRefForcePushedEvent{createdAt actor{__typename login}}
            ... on ReviewRequestedEvent{createdAt actor{__typename login} requestedReviewer{__typename ... on User{login}}}
            ... on LabeledEvent{createdAt label{name} actor{__typename login}}
            ... on UnlabeledEvent{createdAt label{name} actor{__typename login}}}}
      }
    }
  }
}
"""

# the merge states alone, of the pull requests QUERY reads (the same order, at most the 100 GitHub gives a
# page): 1 point of GitHub's GraphQL budget, where a page of QUERY costs 27
MERGE_STATES = f"""
query mergeStates($owner:String!,$name:String!){{
  repository(owner:$owner,name:$name){{
    pullRequests(states:OPEN,first:{min(100, PAGE * MAX_PAGES)},orderBy:{{field:CREATED_AT,direction:ASC}}){{nodes{{number mergeable}}}}
  }}
}}
"""


# --- reading GitHub -----------------------------------------------------------------------------------

class Api:
    """Every `gh` call goes through here: counted, capped at MAX_REQUESTS, a failure as None."""

    def __init__(self, limit: int = MAX_REQUESTS):
        self.count, self.limit, self.capped = 0, limit, False
        self._lock = threading.Lock()

    def __call__(self, *args: str, cost: int = 1, partial: bool = False):
        """The JSON answer, or None. PARTIAL: also the JSON a failed call printed (a GraphQL answer with
        errors for some aliases and data for the rest)."""
        with self._lock:
            if self.count + cost > self.limit:
                self.capped = True
                return None
            self.count += cost
        res = gh_run(*args, timeout=TIMEOUT)
        if res is None or (res.returncode and not partial):
            return None
        try:
            return json.loads(res.stdout.decode("utf-8", errors="replace") or "null")
        except ValueError:
            return None


def read_prs(api: Api, owner: str, name: str) -> tuple[dict | None, list, bool]:
    """(the repository part of the first page, all pull request nodes, whether the list was cut);
    None when a page could not be read."""
    nodes, cursor, repo = [], None, None
    for _ in range(MAX_PAGES):
        args = ["api", "graphql", "-f", f"query={QUERY}", "-f", f"owner={owner}", "-f", f"name={name}",
                "-F", f"page={PAGE}"] + (["-f", f"cursor={cursor}"] if cursor else [])
        got = api(*args)
        r = ((got or {}).get("data") or {}).get("repository")
        if not r or not isinstance((r.get("pullRequests") or {}).get("nodes"), list):
            return None, [], False
        repo = repo or r
        nodes += r["pullRequests"]["nodes"]
        info = r["pullRequests"].get("pageInfo") or {}
        if not info.get("hasNextPage"):
            return repo, nodes, False
        cursor = info.get("endCursor")
    return repo, nodes, True


def wait_mergeable(api: Api, owner: str, name: str) -> None:
    """Return once GitHub has computed the merge state of every open pull request, after MERGE_WAITS waits
    of MERGE_WAIT seconds, or when the states cannot be read: collect() reads what there is, and notes
    a state still unknown. Asking is what makes GitHub compute it."""
    for left in range(MERGE_WAITS, -1, -1):
        got = api("api", "graphql", "-f", f"query={MERGE_STATES}", "-f", f"owner={owner}", "-f", f"name={name}")
        prs = objs((((got or {}).get("data") or {}).get("repository") or {}).get("pullRequests"))
        unknown = sum(1 for p in prs if conflicts(p) is None)
        if not unknown or not left:
            return
        print(f"km dashboard: GitHub has not yet computed whether {plural(unknown, 'pull request')} conflict: "
              f"asking again in {MERGE_WAIT} s", file=sys.stderr)
        time.sleep(MERGE_WAIT)


def read_files(api: Api, repo: str, number: int) -> list | None:
    got = api("api", f"repos/{repo}/pulls/{number}/files?per_page={MAX_FILES}")
    if not isinstance(got, list) or len(got) >= MAX_FILES:
        return None
    return [{"filename": f.get("filename"), "previous_filename": f.get("previous_filename"),
             "status": f.get("status"), "sha": f.get("sha")} for f in got if isinstance(f, dict)]


def read_blobs(api: Api, owner: str, name: str, shas: list[str]) -> dict:
    """{blob id: text}; a blob that could not be read is left out."""
    out = {}
    batches = [shas[i:i + BLOB_BATCH] for i in range(0, len(shas), BLOB_BATCH)][:MAX_BLOB_BATCHES]
    for batch in batches:
        parts = " ".join(f'b{i}:object(oid:"{s}"){{... on Blob{{text isTruncated}}}}' for i, s in enumerate(batch))
        q = f"query($owner:String!,$name:String!){{repository(owner:$owner,name:$name){{{parts}}}}}"
        got = api("api", "graphql", "-f", f"query={q}", "-f", f"owner={owner}", "-f", f"name={name}")
        r = ((got or {}).get("data") or {}).get("repository") or {}
        for i, s in enumerate(batch):
            b = r.get(f"b{i}") or {}
            if isinstance(b.get("text"), str) and not b.get("isTruncated"):
                out[s] = b["text"]
    return out


def read_runs(api: Api, repo: str, sha: str) -> list | None:
    got = api("api", f"repos/{repo}/actions/runs?head_sha={sha}&per_page=50")
    runs = (got or {}).get("workflow_runs") if isinstance(got, dict) else None
    if not isinstance(runs, list):
        return None
    return [{"name": r.get("name"), "status": r.get("status"), "conclusion": r.get("conclusion"),
             "event": r.get("event"), "url": r.get("html_url")} for r in runs if isinstance(r, dict)]


def read_merge_base(api: Api, repo: str, head: str, default: str) -> str | None:
    got = api("api", f"repos/{repo}/compare/{default}...{head}?per_page=1", "--jq", "{mb: .merge_base_commit.sha}")
    mb = got.get("mb") if isinstance(got, dict) else None
    return mb if isinstance(mb, str) and re.fullmatch(r"[0-9a-f]{40,64}", mb) else None


def read_changed_since(api: Api, owner: str, name: str, asks: list[tuple[str, str]], default: str) -> dict:
    """{(merge base, path): whether the default branch changed the path since that merge base}, by the
    blob id at both commits; a pair that could not be read is left out."""
    out = {}
    batches = [asks[i:i + BLOB_BATCH] for i in range(0, len(asks), BLOB_BATCH)][:MAX_BLOB_BATCHES]
    for batch in batches:
        parts = " ".join(f"m{i}:object(expression:{json.dumps(mb + ':' + path)}){{oid}} "
                         f"d{i}:object(expression:{json.dumps(default + ':' + path)}){{oid}}" for i, (mb, path) in enumerate(batch))
        q = f"query($owner:String!,$name:String!){{repository(owner:$owner,name:$name){{{parts}}}}}"
        got = api("api", "graphql", "-f", f"query={q}", "-f", f"owner={owner}", "-f", f"name={name}")
        r = ((got or {}).get("data") or {}).get("repository")
        if not isinstance(r, dict):
            continue
        for i, key in enumerate(batch):
            out[key] = (r.get(f"m{i}") or {}).get("oid") != (r.get(f"d{i}") or {}).get("oid")
    return out


def content_digest(text: str | None) -> str | None:
    """The digest `km approve` records of a doc's content (its body and content fields, DIGEST_FIELDS),
    so two versions compare as an approval sees them; None without parsable frontmatter."""
    if text is None:
        return None
    fm, _, body = split_frontmatter(text.lstrip("\ufeff").replace("\r\n", "\n"))
    try:
        return approved_digest(fm, body) if isinstance(fm, dict) else None
    except (TypeError, ValueError, RecursionError):     # RecursionError: a YAML alias that holds itself
        return None


def doc_facts(text: str | None) -> dict:
    """What the rules need of a doc at the head: its level, whether a person signed it off, status, owners,
    the digest of its content."""
    if text is None:
        return {"level": "human", "signed": False, "status": None, "owners": [], "read": False, "digest": None}
    fm = split_frontmatter(text.lstrip("\ufeff").replace("\r\n", "\n"))[0]
    fm = fm if isinstance(fm, dict) else {}
    by, digest = fm.get("approved_by"), content_digest(text)
    # a person's approval bound to this text: the digest km approve records, as km validate compares it
    signed = bool(fm.get("status") == SERVED_STATUS and by and not is_ai_approver(by) and digest
                  and str(fm.get("approved_digest")) == digest)
    return {"level": level(text, SCHEMA), "signed": signed, "status": fm.get("status"),
            "owners": owners_of(fm), "read": True, "digest": digest}


def safe_facts(text: str | None) -> dict | None:
    """doc_facts of a page read from a pull request, or None where it is not read: a frontmatter that
    common.frontmatter_problem refuses (a YAML alias, nested past MAX_DEPTH, past the size limits),
    refused before parsing, or one that makes the parser or the digest raise (RecursionError among
    them, caught). No frontmatter km writes uses an alias."""
    if text is not None:
        text = text.lstrip("\ufeff").replace("\r\n", "\n")     # the text every parser below sees, once
        if frontmatter_problem(text):
            return None
    try:
        return doc_facts(text)
    except Exception:     # noqa: BLE001 - RecursionError and whatever else a crafted frontmatter raises
        return None


def page_then(text: str | None) -> dict | None:
    """What A7 needs of a page at an approval's commit: its digest, status, owners and level; None where
    the commit has no such file; {} where its text cannot be read."""
    if text is None:
        return None
    f = safe_facts(text)
    return {k: f[k] for k in ("digest", "status", "owners", "level")} if f else {}


def read_at_commits(api: Api, owner: str, name: str, asks: list[tuple[str, str]]) -> dict:
    """{(commit, path): the file's text there, or None where the commit has no such file}; a pair that
    could not be read (a failed or capped batch, a truncated blob) is left out."""
    out = {}
    batches = [asks[i:i + BLOB_BATCH] for i in range(0, len(asks), BLOB_BATCH)][:MAX_REVIEW_BATCHES]
    for batch in batches:
        parts = " ".join(f"c{i}:object(expression:{json.dumps(oid + ':' + path)}){{... on Blob{{text isTruncated}}}}"
                         for i, (oid, path) in enumerate(batch))
        q = f"query($owner:String!,$name:String!){{repository(owner:$owner,name:$name){{{parts}}}}}"
        got = api("api", "graphql", "-f", f"query={q}", "-f", f"owner={owner}", "-f", f"name={name}")
        r = ((got or {}).get("data") or {}).get("repository")
        if not isinstance(r, dict):
            continue
        for i, key in enumerate(batch):
            b = r.get(f"c{i}")
            if b is None:
                out[key] = None
            elif isinstance(b, dict) and isinstance(b.get("text"), str) and not b.get("isTruncated"):
                out[key] = b["text"]
    return out


def review_asks(prs: list, docs: dict, who: People) -> list[tuple[str, str]]:
    """(commit, path) of every page that waits for a person's sign-off in review, at the commit of each
    approval of an older commit on its pull request that A7 counts (approvals): what A7 compares with
    the head. An approval that does not count (an outsider, a bot, the author) asks nothing."""
    asks = set()
    for p in prs:
        head = str(p.get("headRefOid") or "")
        pages = [d["path"] for d in docs.get(p["number"]) or [] if d["level"] == "human" and not d["signed"] and d.get("status") == "review"]
        for oid, _ in approvals(objs(p.get("latestReviews")), login(p), who, head)[1].values():
            if re.fullmatch(r"[0-9a-f]{40,64}", oid):
                asks |= {(oid, path) for path in pages}
    return sorted(asks)


def collect(root: Path, repo: str, now: dt.datetime, api: Api | None = None) -> dict | None:
    """The snapshot: everything the rules read. None when the open pull requests could not be read. API:
    the one an earlier read of this run went through, so its requests count."""
    api = api or Api()
    owner, name = repo.split("/", 1)
    head, nodes, cut = read_prs(api, owner, name)
    if head is None:
        return None
    notes = []
    if cut:
        notes.append(f"only the first {PAGE * MAX_PAGES} open pull requests were read")
    default = (head.get("defaultBranchRef") or {})
    default_name, default_oid = default.get("name") or "main", (default.get("target") or {}).get("oid")
    open_prs = sorted((p for p in nodes if isinstance(p, dict) and isinstance(p.get("number"), int)),
                      key=lambda p: p["number"])
    live = [p for p in open_prs if not p.get("isDraft")][:MAX_FILE_LISTS]

    with ThreadPoolExecutor(max_workers=8) as pool:
        files = dict(zip([p["number"] for p in live], pool.map(lambda p: read_files(api, repo, p["number"]), live)))
    shas = sorted({f["sha"] for fl in files.values() if fl for f in fl
                   if isinstance(f.get("sha"), str) and f.get("status") != "removed"
                   and is_doc(str(f.get("filename")), SCHEMA) and not is_index(str(f.get("filename")))})
    texts = read_blobs(api, owner, name, shas) if shas else {}
    docs, broken = {}, []
    for n, fl in files.items():
        if fl is None:
            docs[n] = None
            continue
        docs[n] = []
        for f in fl:
            if f.get("status") == "removed" or not is_doc(str(f["filename"]), SCHEMA) or is_index(str(f["filename"])):
                continue
            got = safe_facts(texts.get(f["sha"]))
            if got is None:
                broken.append(f"#{n} {f['filename']}")
            docs[n].append({"path": f["filename"], **(got or doc_facts(None))})
    if broken:
        notes.append(f"the frontmatter of {plural(len(broken), 'page')} could not be read, marked not read: {', '.join(broken[:5])}")

    asks = review_asks(live, docs, People(people_map()))
    if len(asks) > BLOB_BATCH * MAX_REVIEW_BATCHES:
        notes.append(f"pages at the commit of older approvals: only {BLOB_BATCH * MAX_REVIEW_BATCHES} of {len(asks)} were compared (A7)")
    review_pages = {f"{oid}:{path}": then for (oid, path), text in (read_at_commits(api, owner, name, asks) if asks else {}).items()
                    if (then := page_then(text)) != {}}

    need_runs = [p for p in open_prs if not p.get("isDraft") and not ci_checks(p)][:MAX_RUNS]   # a draft's row reads no runs
    with ThreadPoolExecutor(max_workers=8) as pool:
        runs = dict(zip([p["number"] for p in need_runs], pool.map(lambda p: read_runs(api, repo, p["headRefOid"]), need_runs)))

    # a conflict: which of the pull request's files (outside the generated indexes) the default branch
    # changed too since the merge base; None where that could not be read
    conflicting = [p for p in open_prs if p.get("mergeable") == "CONFLICTING" and p["number"] in files][:MAX_COMPARES]
    with ThreadPoolExecutor(max_workers=8) as pool:
        mbs = list(pool.map(lambda p: read_merge_base(api, repo, p["headRefOid"], default_oid) if default_oid else None,
                            conflicting))
    asks = sorted({(mb, path) for p, mb in zip(conflicting, mbs) if mb and files[p["number"]]
                   for f in files[p["number"]] for path in {f["filename"], f.get("previous_filename") or f["filename"]}
                   if not is_index(path)})
    changed = read_changed_since(api, owner, name, asks, default_oid) if asks else {}
    overlap = {}
    for p, mb in zip(conflicting, mbs):
        fl = files[p["number"]]
        keys = [(mb, path) for f in fl or [] for path in {f["filename"], f.get("previous_filename") or f["filename"]}
                if not is_index(path)]
        overlap[p["number"]] = None if not mb or fl is None or any(k not in changed for k in keys) else \
            sorted({path for k, path in ((k, k[1]) for k in keys) if changed[k]})

    pages, not_read = local_pages()
    if not_read:
        notes.append(f"the frontmatter of {plural(len(not_read), 'local page')} could not be read, left out of Your pages: {', '.join(not_read[:5])}")
    open_numbers = {p["number"] for p in open_prs}
    named = sorted({n for pg in pages if pg.get("owners") for n in pg["open_mentions"]} - open_numbers)
    mentions = {n: "OPEN" for n in sorted({n for pg in pages for n in pg["open_mentions"]} & open_numbers)}
    if named[MAX_MENTIONS:]:
        notes.append(f"pages call {len(named)} pull requests open: only the first {MAX_MENTIONS} were looked up (D4)")
    mentions |= read_states(api, owner, name, named[:MAX_MENTIONS]) if named else {}
    if unread := [n for n in named[:MAX_MENTIONS] if n not in mentions]:
        notes.append(f"whether {plural(len(unread), 'pull request')} that pages call open still are could not be read (D4)")

    maintainers = SCHEMA.get("maintainers")
    if not isinstance(maintainers, list):
        # the environment's KM_MAINTAINERS where it is set and not empty (a workflow passes the variable
        # there: its token may not read repository variables; an unset variable reaches it as ""), else
        # the repository variable through the API
        if os.environ.get("KM_MAINTAINERS", "").strip():
            value = os.environ["KM_MAINTAINERS"]
        else:
            got = api("api", f"repos/{repo}/actions/variables/KM_MAINTAINERS")
            value = got.get("value") if isinstance(got, dict) else None
        maintainers = [m for m in re.split(r"[\s,]+", value or "") if m]
        if value is None:
            notes.append("who the maintainers are could not be read: no \"Ready to merge\" rows")
    if api.capped:
        notes.append(f"the request cap ({MAX_REQUESTS}) was reached: some rows are marked not read")
    return {"repo": repo, "now": now.isoformat(timespec="seconds"), "today": now.astimezone().date().isoformat(), "default_branch": default_name, "default_oid": default_oid,
            "prs": open_prs, "files": {str(k): v for k, v in files.items()},
            "docs": {str(k): v for k, v in docs.items()}, "runs": {str(k): v for k, v in runs.items()},
            "overlap": {str(k): v for k, v in overlap.items()}, "review_pages": review_pages,
            "maintainers": sorted(map(str, maintainers)),
            "maintainers_kind": "initials" if isinstance(SCHEMA.get("maintainers"), list) else "logins",
            "pages": pages, "mentions": {str(k): v for k, v in sorted(mentions.items())}, "local_commit": git("rev-parse", "-q", "--verify", "HEAD", cwd=root).stdout.strip(),
            "requests": api.count, "notes": notes}


def _keys_as_text(x):
    """X with every mapping key as text (str(): None and True become "None" and "True", and keys of the
    same text merge, the last wins): a frontmatter value may be a mapping with keys of mixed types
    ({a: 1, 1: x}), which sort_keys cannot order."""
    if isinstance(x, dict):
        return {str(k): _keys_as_text(v) for k, v in x.items()}
    return [_keys_as_text(v) for v in x] if isinstance(x, (list, tuple)) else x


def local_pages() -> tuple[list[dict], list[str]]:
    """Every doc of the local checkout with the fields "Your pages" reads, and the docs whose frontmatter
    is not read (common.unread_reason: nested aliases, too deep, too large, YAML that does not parse)."""
    out, unread = [], []
    for rel in sorted(tracked_md()):
        if not is_article(rel):
            continue
        fm, _, body = split_frontmatter(text := read(rel))
        if fm is None and unread_reason(text):
            unread.append(rel)
        if not isinstance(fm, dict) or not fm:
            continue
        due = review_due(fm)
        out.append({"path": rel, "status": fm.get("status"), "owners": owners_of(fm), "signoff": approval_level(fm),
                    "review_by": due.isoformat() if due else None,
                    "title": str(fm.get("title") or ""), "ticket": ticket_text(fm.get("ticket")),
                    "open_mentions": [] if fm.get("status") in ("superseded", "obsolete") else open_mentions(body)})
    return out, unread


# D4: a pull request a page calls open: "#12 open", "PR #12 is still open", "#12 (open)", "#12 noch offen",
# "open PR #12", "offene PR #12", in any case, on one line, also inside emphasis (** or _), where the clause ends after "open" (a
# punctuation mark, the line's end, or and/but/since/for/yet/still and their German words). Not
# "owner/repo#12", "issue #12", a URL's "#12", a link's text, "#12 open questions", "to open PR #12",
# "please open PR #12", "then-open PR #12"; nothing in code (inline, fenced, indented by four spaces
# after a blank line), struck through (~~) or an HTML comment. A heuristic: the page's owner judges the row.
_H = r"[^\S\n]"
_EM = r"[*_]{0,3}"     # emphasis marks (not ~~, a struck-through mention is no claim) around the number or "open": **PR #12 is still open**, _#12 open_
_END = rf"(?={_EM}{_H}*(?:[.,;:!?)\]]|$)|{_EM}{_H}+(?:and|und|but|aber|since|seit|for|für|yet|still|noch)\b)"
MENTION = re.compile(
    rf"(?<![^\W_])(?<!\w_)(?<![/#&-])(?<!issue )(?:(?:PR|pull request){_H}*)?#(\d{{1,7}})(?![^\W_]){_EM}(?:{_H}+(?:is|ist|still|noch|now|jetzt|weiterhin)\b)*"
    rf"{_H}*\(?{_H}*{_EM}(?:open|offen)(?![^\W_]){_END}"
    rf"|(?<![^\W_])(?<!\w_)(?<!-)(?<!to )(?<!please )(?<!bitte )(?:open|offen(?:e[nrs]?)?){_H}+(?:PR|pull request){_H}*#(\d{{1,7}})(?![^\W_])",
    re.IGNORECASE | re.MULTILINE)
CODE = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?(?:^[ \t]*\1[^\n]*$|\Z)"     # a fence, indented or never closed
                  r"|<!--.*?(?:-->|\Z)"                                            # an HTML comment
                  r"|(?:(?<=\n\n)|\A)(?:(?: {4}|\t)[^\n]*(?:\n|\Z))+"               # an indented block after a blank line
                  r"|``[^\n]*?``|`[^`\n]*`"                                         # inline code, also with double backticks
                  r"|~~[^\n]*?~~"                                                   # struck through: no longer claimed
                  r"|\[[^\]\n]*\]\([^)\n]*\)", re.MULTILINE | re.DOTALL)           # a link: its text may name another repository


def open_mentions(body: str) -> list[int]:
    """The pull request numbers BODY calls open (MENTION), outside code, comments and links, at most 20."""
    nums = {int(a or b) for a, b in MENTION.findall(CODE.sub(" ", body or ""))}
    return sorted(n for n in nums if n > 0)[:20]


def read_states(api: Api, owner: str, name: str, numbers: list[int]) -> dict:
    """{number: OPEN | MERGED | CLOSED, or None for an issue or a number that does not exist (NOT_FOUND)};
    a number that could not be read is left out, also one whose alias failed for another reason. A number
    GitHub does not know fails its alias only (partial)."""
    out = {}
    for i in range(0, len(numbers), MENTION_BATCH):
        batch = numbers[i:i + MENTION_BATCH]
        parts = " ".join(f"n{n}:issueOrPullRequest(number:{n}){{__typename ... on PullRequest{{state}}}}" for n in batch)
        q = f"query($owner:String!,$name:String!){{repository(owner:$owner,name:$name){{{parts}}}}}"
        got = api("api", "graphql", "-f", f"query={q}", "-f", f"owner={owner}", "-f", f"name={name}", partial=True)
        r = ((got or {}).get("data") or {}).get("repository") if isinstance(got, dict) else None
        if not isinstance(r, dict):
            continue
        # an alias GitHub failed for another reason than an unknown number (a timeout, a rate limit) is not read
        failed = {str(e["path"][-1]) for e in got.get("errors") or [] if isinstance(e, dict) and e.get("type") != "NOT_FOUND"
                  and isinstance(e.get("path"), list) and e["path"]}
        for n in batch:
            if f"n{n}" in r and f"n{n}" not in failed:
                x = r[f"n{n}"]
                out[n] = x.get("state") if isinstance(x, dict) and x.get("__typename") == "PullRequest" else None
    return out


def ticket_text(v) -> str:
    """The `ticket:` field as text (a list joined), for the keys in it."""
    return " ".join(map(str, v)) if isinstance(v, list) else str(v) if isinstance(v, (str, int)) else ""


class Tickets:
    """Links to the tracker for the keys (PREFIX-123) in a text, from ticket_url and ticket_prefixes;
    nothing is fetched."""

    def __init__(self, url: str | None, prefixes: list | None):
        ok = url and prefixes and not ticket_problem(url, prefixes)
        self.url = url if ok else None
        self.pattern = re.compile(r"(?<![A-Za-z0-9-])((?:" + "|".join(map(re.escape, prefixes)) + r")-[0-9]{1,9})(?![A-Za-z0-9])") \
            if ok else None

    def __call__(self, text: str) -> list[dict]:
        if not self.pattern:
            return []
        keys = list(dict.fromkeys(self.pattern.findall(text or "")))[:3]
        return [{"key": k, "url": self.url.replace("{key}", k)} for k in keys]


# --- facts --------------------------------------------------------------------------------------------

def t(s: str | None) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
    except ValueError:
        return None


def login(node) -> str:
    return str(((node or {}).get("author") or {}).get("login") or "") if isinstance(node, dict) else ""


def is_bot(node) -> bool:
    a = (node or {}).get("author") or (node or {}).get("actor") or {}
    return a.get("__typename") == "Bot" or str(a.get("login") or "").endswith("[bot]")


def objs(conn) -> list[dict]:
    """The entries of a GraphQL connection's nodes that are objects (GitHub types each entry as nullable)."""
    return [x for x in (conn or {}).get("nodes") or [] if isinstance(x, dict)]


def conflicts(pr: dict) -> bool | None:
    """Whether it conflicts with its base; None while GitHub has not computed it."""
    return {"CONFLICTING": True, "MERGEABLE": False}.get(pr.get("mergeable"))


def ci_checks(pr: dict) -> list:
    """The check runs of the brain's ci workflow on the head; never the rollup's overall state."""
    commits = objs(pr.get("commits")) or [{}]
    roll = ((commits[-1].get("commit") or {}).get("statusCheckRollup") or {}).get("contexts")
    return [c for c in objs(roll) if c.get("__typename") == "CheckRun"
            and ((((c.get("checkSuite") or {}).get("workflowRun") or {}).get("workflow") or {}).get("name")) == CI_WORKFLOW]


def ci_state(pr: dict, runs: list | None) -> tuple[str, str]:
    """(fail | pass | running | waiting | none | not checked, reason when none). A check that waits for
    a maintainer's approval is waiting, a cancelled or stale one is no result (reason cancelled): neither
    is a pass, whatever another job of the workflow concluded."""
    checks = ci_checks(pr)
    if any(c.get("conclusion") in FAILED for c in checks):
        return "fail", ""
    if checks:
        if any(c.get("conclusion") is None for c in checks):
            return "running", ""
        if any(c.get("conclusion") == "ACTION_REQUIRED" for c in checks):
            return "waiting", ""
        if any(c.get("conclusion") in NO_RESULT for c in checks):
            return "none", "cancelled"
        return ("pass", "") if any(c.get("conclusion") == "SUCCESS" for c in checks) else ("none", "unknown")
    if runs is None:
        return NOT_CHECKED, ""
    ci = [r for r in runs if r.get("name") == CI_WORKFLOW]
    if any("action_required" in (r.get("conclusion") or "", r.get("status") or "") for r in ci):
        return "waiting", ""
    if any(str(r.get("conclusion") or "").upper() in NO_RESULT for r in ci):
        return "none", "cancelled"
    return "none", "no-record" if not runs else ""


class People:
    """Logins to initials (the people map; a login matches its entry in any case). A login without an
    entry is @login, never initials (see __call__).
    ROSTER: whether schema.local.yaml has a people map (default: whether MAPPING is not empty); a map
    that holds only the viewer's own `--as` or `km.initials` is no roster."""

    def __init__(self, mapping: dict[str, str], roster: bool | None = None):
        self.map = {str(k).lower(): str(v) for k, v in mapping.items()}
        self.roster = bool(self.map) if roster is None else roster
        self.spelling: dict[str, str] = {}     # a login the map lacks, in lower case -> as first seen

    def __call__(self, who: str) -> str:
        """A person as the rules compare them and a line names them: the initials the map gives a login,
        else "@" + the login, with or without a map (so it never equals someone's initials); GitHub logins
        compare in any case, so a login is spelled as this People first saw it. A team request
        ("team:slug") and "" as they are."""
        if not who or who.startswith("team:"):
            return who
        return self.map.get(who.lower()) or "@" + self.spelling.setdefault(who.lower(), who)

    def initials(self, who: str) -> str | None:
        """The initials the people map gives a login; None for a login it lacks (never the login itself)."""
        return self.map.get(who.lower()) if who else None


MEMBERS = ("OWNER", "MEMBER", "COLLABORATOR")    # without a people map, approvals that count for A7


def approvals(latest: list, author_login: str, who: People, head: str) -> tuple[list[str], dict, list[str]]:
    """The latest APPROVED reviews (but the author's) as (counted, counted but not of HEAD: {name: (its
    commit, its time)}, not counted).
    Counted: a login the people map gives initials (shown as those); without a people map, a login whose
    authorAssociation is OWNER, MEMBER or COLLABORATOR (shown as @login, no initials known). Of HEAD: the
    review's commit is the pull request's head; an approval of an older or unknown commit may not cover
    the text as it is. Everything else, an outsider on a public repository or a login that only looks
    like initials, is not counted and shown as @login."""
    counted, stale, other = set(), {}, set()
    for r in latest:
        lg = login(r)
        if r.get("state") != "APPROVED" or not lg or lg.lower() == author_login.lower():
            continue
        if ini := who.initials(lg):
            name = ini
        elif not who.roster and not is_bot(r) and r.get("authorAssociation") in MEMBERS:
            name = "@" + lg
        else:
            other.add("@" + lg)
            continue
        oid = (r.get("commit") or {}).get("oid")
        if oid and head and oid == head:
            counted.add(name)
        else:
            stale[name] = (str(oid or ""), t(r.get("submittedAt")))
    return sorted(counted), dict(sorted(stale.items())), sorted(other)


def facts(pr: dict, snap: dict, who: People) -> dict:
    n = str(pr["number"])
    author = who(login(pr))
    labels = sorted({str(x.get("name")) for x in objs(pr.get("labels"))})
    conflict = conflicts(pr)
    files = snap["files"].get(n)
    docs = snap["docs"].get(n)
    overlap = snap["overlap"].get(n)
    paths = {f["filename"] for f in files} | {f["previous_filename"] for f in files if f.get("previous_filename")} \
        if files is not None else None
    if conflict and overlap is not None:     # the PR's files (but indexes) the default branch changed too
        index_only, conflict_pages = not overlap, sorted(overlap)
    else:
        index_only, conflict_pages = False, []
    ci, reason = ci_state(pr, snap["runs"].get(n))
    controls = sorted(p for p in (paths or ()) if control(p, SCHEMA, terms_file(SCHEMA)))
    if ci == "none" and not reason:
        reason = "conflict" if conflict else "control-file" if controls else "unknown"
    live_docs = [d for d in docs or [] if d.get("status") not in ("superseded", "obsolete")]
    human_open = sorted(d["path"] for d in live_docs if d["level"] == "human" and not d["signed"])
    if docs is None:
        human_open = [NOT_CHECKED]
    nodes = lambda key: objs(pr.get(key))
    timeline = nodes("timelineItems")
    requested = sorted({who(str((r.get("requestedReviewer") or {}).get("login") or
                                ("team:" + str((r.get("requestedReviewer") or {}).get("slug") or "")))) for r in nodes("reviewRequests")})
    req_events, asked_events = {}, set()     # req_events: the last request to each reviewer that counts (by_person)
    for e in timeline:
        if e.get("__typename") == "ReviewRequestedEvent" and (lg := (e.get("requestedReviewer") or {}).get("login")):
            asked_events.add(who(lg))
            if by_person(e, author, who):
                req_events[who(lg)] = max(filter(None, [req_events.get(who(lg)), t(e.get("createdAt"))]), default=None)
    reviews = nodes("reviews")
    reviewers = {who(login(r)) for r in reviews if not is_bot(r)}
    asked = sorted((set(requested) | asked_events | reviewers) - {author, ""})
    latest = nodes("latestReviews")
    head = str(pr.get("headRefOid") or "")
    approved, approved_stale, approved_other = approvals(latest, login(pr), who, head)
    threads, said = [], []          # said: (who, when) of every non-bot comment, review and review comment
    for th in nodes("reviewThreads"):
        first = (objs(th.get("first")) or [{}])[0]
        last = (objs(th.get("last")) or [{}])[-1]
        threads.append({"resolved": bool(th.get("isResolved")), "first": who(login(first)), "last": who(login(last)),
                        "url": first.get("url") or pr.get("url")})
        said += [(who(login(x)), t(x.get("createdAt"))) for x in (first, last) if isinstance(x, dict) and not is_bot(x)]
    open_threads = [x for x in threads if not x["resolved"] and x["last"] != author]
    comments = nodes("comments")
    commenters = sorted({who(login(c)) for c in comments if not is_bot(c)} - {author, ""})
    commit = ((objs(pr.get("commits")) or [{}])[-1].get("commit") or {})
    pushes = [t(commit.get("committedDate"))]
    pushes += [t(e.get("createdAt")) for e in timeline if e.get("__typename") == "HeadRefForcePushedEvent" and not is_bot(e)]
    last_push = max(filter(None, pushes), default=None)
    in_review = sorted(d["path"] for d in live_docs if d["level"] == "human" and not d["signed"] and d.get("status") == "review")
    # an approval of an older commit covers a page whose content (body and content fields) is the same
    # there as at the head, and which was already in review at level human and owned by the approver
    # there; unknown where either side was not read (an older snapshot, the cap)
    head_digest, saved = {d["path"]: d.get("digest") for d in live_docs}, snap.get("review_pages") or {}

    def cover(x: str, oid: str, path: str) -> str:
        if not oid or f"{oid}:{path}" not in saved or not head_digest.get(path):
            return "unknown"
        then = saved[f"{oid}:{path}"] or {}
        held = then.get("level") == "human" and then.get("status") == "review" and x in persons(then.get("owners"))
        return "same" if held and then.get("digest") == head_digest[path] else "changed"
    stale_cover = {x: {path: cover(x, oid, path) for path in in_review} for x, (oid, _) in approved_stale.items()}
    # asked again: the author pushed after the approval and asked its reviewer again since (W1, R1)
    asked_again = sorted(x for x, (_, at) in approved_stale.items() if x in requested and at and last_push and last_push > at
                         and req_events.get(x) and req_events[x] > last_push)
    # changes requested, but not by a reviewer the author pushed to and asked again since: that waits on them
    changes = sorted({w for r in latest if r.get("state") == "CHANGES_REQUESTED" and (w := who(login(r))) != author
                      and not (w in requested and (at := t(r.get("submittedAt"))) and last_push and last_push > at
                               and req_events.get(w) and req_events[w] > at)})
    said += [(who(login(c)), t(c.get("createdAt"))) for c in comments if not is_bot(c)]
    said += [(who(login(r)), t(r.get("submittedAt"))) for r in reviews if not is_bot(r)]
    mine = [last_push] + [at for w, at in said if w == author]
    last_author = max(filter(None, mine), default=None)
    # rule A: a requested reviewer who said something after the author's last push, last comment and
    # the request to them has answered; the next step is the author's
    answered = sorted(r for r in requested if (lr := max((at for w, at in said if w == r and at), default=None))
                      and all(lr > x for x in (last_author, req_events.get(r)) if x))
    news = [(t(x.get(k)), who(login(x)), x.get("url")) for x, k in [(c, "createdAt") for c in comments] + [(r, "submittedAt") for r in reviews]
            if who(login(x)) not in (author, "") and not is_bot(x) and t(x.get(k)) and (last_author is None or t(x.get(k)) > last_author)]
    news.sort(key=lambda z: (z[0], z[1]))
    body = pr.get("body") or ""
    # the last `Last reviewed:` line names the head in full, as km automerge reads it
    prepared = any(lb.startswith("km:") for lb in labels) and bool(head) and last_reviewed(body) == head.lower()
    ready_counts, ready_why = label_counts(pr, labels)
    failed = next((c.get("detailsUrl") for c in ci_checks(pr) if c.get("conclusion") in FAILED), None)
    # the ci run that waits for a maintainer's approval, the one "Approve and run" is pressed on; a finished
    # run is no link for a step (a run left unapproved was seen to end 30 days later as a failure without jobs)
    run_url = next((r.get("url") for r in snap["runs"].get(n) or [] if r.get("name") == CI_WORKFLOW
                    and "action_required" in (r.get("conclusion") or "", r.get("status") or "")), None)
    owners = sorted({o for d in live_docs for o in persons(d.get("owners"))})
    return {"number": pr["number"], "title": str(pr.get("title") or ""), "url": str(pr.get("url") or ""), "repo": snap["repo"],
            "author": author, "draft": bool(pr.get("isDraft")), "created": pr.get("createdAt"),
            "base_is_default": pr.get("baseRefName") == snap.get("default_branch"),
            "labels": labels, "conflict": conflict, "conflict_index_only": bool(conflict and index_only),
            "conflict_pages": conflict_pages, "ci": ci, "ci_none_reason": reason if ci == "none" else "",
            "controls": controls, "human_open": human_open, "requested": requested, "asked": asked,
            "approved_by_reviewer": approved, "approved_stale": list(approved_stale), "approved_not_counted": approved_other,
            "stale_cover": stale_cover, "asked_again": asked_again,
            "doc_owners": {d["path"]: persons(d.get("owners")) for d in live_docs},
            "human_in_review": in_review, "changes_requested": changes, "threads": threads,
            "threads_open": open_threads, "last_author_activity": last_author.isoformat() if last_author else None,
            "new_from_others": [{"who": w, "at": a.isoformat(), "url": u} for a, w, u in news],
            "prepared": prepared, "reviewed_line": last_reviewed(body), "ready_counts": ready_counts, "ready_why": ready_why,
            "request_times": {k: v.isoformat() for k, v in sorted(req_events.items()) if v},
            "last_push": last_push.isoformat() if last_push else None, "answered": answered,
            "pages_unread": any(not x.get("read", True) for x in live_docs), "overlap_unread": overlap is None,
            "commenters": commenters, "failed_check_url": failed, "run_url": run_url, "owners": owners}


def by_person(event: dict, author: str, who: People) -> bool:
    """Whether a review request counts as asking again (rule A, the A3 exception, W1's days): made by the
    author or by a person in the people map, never by a bot, an app or another login. An event saved
    without its actor (an older snapshot) counts, as it did then."""
    if "actor" not in event:
        return True
    a = event.get("actor")
    if not isinstance(a, dict) or not a.get("login") or is_bot(event):
        return False
    return who(a["login"]) == author or who.initials(a["login"]) is not None


def persons(owners) -> list[str]:
    """A page's owners as the rules match them: initials only. An `owner` that starts with `@` or `team:`
    (not_initials) names nobody, so a viewer known by login (`@login`) never owns a page."""
    return [o for o in owners or [] if not not_initials(o)]


def label_counts(pr, labels) -> tuple[bool, str]:
    """Whether the km:ready label counts here: only when a person other than the author applied it last,
    the first way `km ready` accepts it. Set by the author, a bot or an app, `km ready` reads the levels
    at the base and the head, the index text and the trees, which this page does not: such a label does
    not count here, and the row says that `km ready` decides. Not seen here: a person who set the label
    through an app (`km ready` reads that from the REST events, this page from GraphQL actors only)."""
    if READY not in labels:
        return False, "no label"
    events = [e for e in objs(pr.get("timelineItems"))
              if e.get("__typename") in ("LabeledEvent", "UnlabeledEvent") and (e.get("label") or {}).get("name") == READY]
    if not events or events[-1].get("__typename") != "LabeledEvent":
        return False, "who applied the label could not be read"
    actor, author = str((events[-1].get("actor") or {}).get("login") or "").lower(), login(pr).lower()
    if not (actor and author) or GHOST in (actor, author):
        return False, "who applied the label is unknown"
    if actor != author and not is_bot(events[-1]):
        return True, "applied by another person"
    return False, "set by the author, a bot or an app"


# --- signals ------------------------------------------------------------------------------------------

def days(snap_now: dt.datetime, since: str | None) -> int | None:
    s = t(since)
    return None if s is None else max(0, (snap_now - s).days)


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def listed(items: list[str], most: int = 5) -> str:
    """ITEMS joined, at most MOST of them, the rest counted."""
    return ", ".join(items[:most]) + (f", and {len(items) - most} more" if len(items) > most else "")


def author_matches(f: dict, now: dt.datetime) -> list[dict]:
    """Every author rule that matches, in the order of precedence (A1, A2, A3, A7, A4, A5, A6, W1, A8, A9, W2, W3)."""
    m, url = [], f["url"]
    if f["conflict"] is True and not f["conflict_index_only"]:
        n = len(f["conflict_pages"])
        m.append(sig("A1", "Your branch conflicts with the default branch" + (f" ({plural(n, 'file')} changed on both sides)" if n else ""),
                     "Ask Claude to update your branch: `/km sync`. Accept the rebase, then check the files it names.", url, "sync",
                     f"Changed on both sides: {listed(f['conflict_pages'])}." if n else ""))
    if f["ci"] == "fail":
        m.append(sig("A2", "The check failed", "Open the failed check and read why it failed.",
                     f["failed_check_url"] or url + "/checks", "fix_ci",
                     "If it lists errors from `km validate`, ask Claude to fix them on this branch: `/km validate`."))
    if f["changes_requested"] or f["threads_open"]:
        n = len(f["threads_open"])
        line = f"{plural(n, 'review comment')} {'is' if n == 1 else 'are'} open" if n else \
            f"{', '.join(f['changes_requested'])} requested changes"
        m.append(sig("A3", line, "Ask Claude to work through the review of this pull request: `/km pr`.",
                     f["threads_open"][0]["url"] if f["threads_open"] else url, "answer",
                     "It replies to each open review comment and resolves it." if n else ""))
    # A7 before A4: an approval names the next step (`/km pr`, or ask again); a comment only asks to read
    if f["human_open"] and f["human_open"] != [NOT_CHECKED] and (f["approved_by_reviewer"] or f["approved_stale"] or f["approved_not_counted"]):
        if a := a7(f, url):
            m.append(a)
    reply = "Read it. If it asks for a change, make the change and push it. If not, reply."
    if f["answered"]:
        names = ", ".join(f["answered"])
        m.append(sig("A4", f"{names} replied to your review request", reply,
                     next((x["url"] for x in reversed(f["new_from_others"]) if x["who"] in f["answered"]), None) or url, "answer",
                     "The reply came after your last push and your last comment."))
    elif f["new_from_others"]:
        whos = sorted({x["who"] for x in f["new_from_others"]})
        m.append(sig("A4", f"New comment from {', '.join(whos)}", reply, f["new_from_others"][-1]["url"] or url, "answer",
                     "It came after your last push and your last comment."))
    if not f["prepared"]:
        # prepared needs both a km: label and a `Last reviewed:` line that names the head: say which one is missing
        why = "It has no label that starts with `km:` yet." if not any(lb.startswith("km:") for lb in f["labels"]) else \
            "Its description has no `Last reviewed:` line yet." if f["reviewed_line"] is None else \
            "The `Last reviewed:` line in its description does not name the latest commit."
        m.append(sig("A5", "Not prepared for the merge yet", "Ask Claude to prepare this pull request: `/km pr`.", url, "prepare_pr",
                     why + " `/km pr` reviews the changes, adds the sign-offs an AI may give, and sets the label."))
    if f["human_open"] and not f["asked"] and READY not in f["labels"]:
        if f["human_open"] == [NOT_CHECKED]:
            line = "No reviewer yet, and pages may need a person's sign-off"
        else:
            n = len(f["human_open"])
            line = f"No reviewer yet for {plural(n, 'page')} that {'needs' if n == 1 else 'need'} a person's sign-off"
        owners = [o for o in f["owners"] if o != f["author"]]
        m.append(sig("A6", line, "Ask a colleague who knows the subject to review this pull request.", url, "ask_review",
                     f"Ask an owner of the changed pages first: {', '.join(owners)}." if owners else ""))
    if pending := [r for r in f["requested"] if r not in f["answered"]]:
        w = [(r, waited(f, r, now)) for r in pending]
        d = max((x for _, x in w if x is not None), default=None)
        late = d is not None and d > NUDGE_DAYS
        names = ", ".join(r for r, _ in w)
        m.append(sig("W1", f"Waits for a review from {names}" + (f" for {plural(d, 'day')}" if d is not None else "") + (" (overdue)" if late else ""),
                     f"Remind {names}." if late else "", url, "remind" if late else "wait_review"))
    if f["conflict_index_only"]:
        m.append(sig("A8", "Only the generated index conflicts with the default branch",
                     "Ask Claude to update your branch: `/km sync`. Accept the rebase. "
                     "For the index, take the default branch's file, then run `km gen-index`.", url, "sync"))
    if f["ci"] == "none" and f["conflict"] is False:
        line, kind, detail = "No check result for your last push", "rerun_ci", ""
        if f["ci_none_reason"] == "control-file":
            kind, todo = "ask_maintainer", "Ask a maintainer to start the check."
            detail = f"It changes control files: {listed(f['controls'])}. That may be why no check ran."
        elif f["ci_none_reason"] == "cancelled":
            line, todo = "The check was cancelled and gave no result", "Run the check again, or push again."
        else:
            todo = "Push again to start the check. Closing and reopening the pull request also starts it."
        m.append(sig("A9", line, todo, url + "/checks", kind, detail))
    if READY in f["labels"] and f["ci"] == "pass" and f["conflict"] is False and f["prepared"]:
        if not f["base_is_default"]:     # M1 and M3 need the default branch: no maintainer gets a row, the author must act
            m.append(sig("W2", ("Ready" if f["ready_counts"] else "Labelled ready") + ", but its base is not the default branch",
                         "Change the base to the default branch, or merge the base pull request first. "
                         "Then push again so the check runs against the default branch.", url, "wait_maintainer",
                         "No maintainer sees a pull request on another base as ready to merge."))
        elif f["ready_counts"]:
            m.append(sig("W2", "Ready: waits for a maintainer to merge it", "", url, "wait_maintainer"))
        else:
            m.append(sig("W2", "Labelled ready: waits for a maintainer to check the label", "", url, "wait_maintainer",
                         f"{LABEL_SET_BY} A maintainer runs `km ready` to decide if it counts."))
    if f["ci"] == "waiting":
        m.append(sig("W3", "The check waits for a maintainer's approval", "", url, "wait_maintainer"))
    return m


def a7(f: dict, url: str) -> dict | None:
    """A7: an approval and a page that waits for a person's sign-off. `km approve --by` is named only for
    an approver with initials whose approval covers an unsigned human-level page in review that the
    approver owns: an approval of the current head, or of an older commit at which the page's content
    (its body and content fields, as `km approve` digests them) is the same as at the head and the page
    was already in review, at level human and owned by the approver; and only as what `/km pr` runs
    after its own check. One command per approver, paths quoted; a page two owners approved is named
    once, for an approval of the head first. An older approval where the page changed asks for a new
    one; where this page could not compare it (an older snapshot, a failed read), `/km pr` compares it. One on no such page, or
    without initials, goes to `/km pr` with no `--by`; an approver the people map lacks is shown as
    @login and is no sign-off. None where every approver to ask again was asked again after the push:
    then the author waits (W1) and the reviewer has R1."""
    n, fresh, stale, other = f["number"], f["approved_by_reviewer"], f["approved_stale"], f["approved_not_counted"]
    own = lambda by: [p for p in f["human_in_review"] if by in f["doc_owners"].get(p, [])]
    state = lambda by, p: "same" if by in fresh else f["stale_cover"].get(by, {}).get(p, "unknown")
    covered: dict[str, str] = {}      # page -> the approver it is recorded for: an approval of the head first
    for by in fresh + stale:
        for p in own(by):
            if state(by, p) == "same":
                covered.setdefault(p, by)
    fresh_own = [x for x in fresh if own(x)]
    same_own = [x for x in stale if any(state(x, p) == "same" for p in own(x))]
    left = lambda x: [p for p in own(x) if state(x, p) != "same" and p not in covered]     # x's pages not covered
    ask = [x for x in stale if left(x)]
    # the exceptions beside the row's step: older approvals that cover nothing, approvers outside the people map
    extra = " ".join([f"{x} approved an older commit, which does not cover {', '.join(left(x))}." for x in (ask if covered else [])]
                     + ([f"{', '.join(other)} approved too, but {'is' if len(other) == 1 else 'are'} not in the people map: no sign-off."] if other else []))
    if covered:
        said = " and ".join(f"{', '.join(xs)} approved {what}" for xs, what in (
            (fresh_own, "the latest commit"), (same_own, "an older commit with the same content")) if xs)
        runs = ", ".join(f"`km approve {' '.join(shlex.quote(p) for p in covered if covered[p] == by)} --by {shlex.quote(by)}`"
                         for by in dict.fromkeys(covered.values()))
        return sig("A7", f"{said}, but the sign-off is not recorded yet",
                   f"Ask Claude to record the sign-off: `/km pr {n}`. It runs {runs}.", url, "prepare_pr",
                   " ".join(filter(None, ["`/km pr` records it only after it checks that the approval covers the current text.", extra])))
    if ask:
        todo_ask = [x for x in ask if x not in f["asked_again"]]      # the author asked the others again already
        if not todo_ask:
            return None
        changed = [x for x in todo_ask if all(state(x, p) == "changed" for p in left(x))]
        unsure = [x for x in todo_ask if x not in changed]
        line = f"{', '.join(ask)} approved an older commit, and " + \
            ("the page changed since" if not unsure else "km could not compare the page")
        if not unsure:
            todo, why = f"Ask {', '.join(changed)} to approve again.", \
                "The page changed after the approval: its text, owner, status or sign-off level changed, or the page is new."
        elif not changed:
            todo, why = f"Ask Claude to check the approval: `/km pr {n}`. If the page changed, ask {', '.join(unsure)} to approve again.", \
                "km could not compare the page at the approved commit with the page now."
        else:
            todo, why = (f"Ask {', '.join(changed)} to approve again. For {', '.join(unsure)}, ask Claude to check the approval: `/km pr {n}`.",
                         f"The page changed after {', '.join(changed)} approved. km could not compare it for {', '.join(unsure)}.")
        return sig("A7", line, todo, url, "ask_review" if changed else "prepare_pr", " ".join(filter(None, [why, extra])))
    if fresh or stale:      # on no page in review the approver owns, or no people map gives initials
        said = " and ".join(f"{', '.join(xs)} approved {what}" for xs, what in ((fresh, "the latest commit"), (stale, "an older commit")) if xs)
        logins = [x.startswith("@") for x in fresh + stale]
        why = "No people map gives the initials." if all(logins) else "No page in review here is theirs." if not any(logins) else \
            "No page in review here is theirs, or no people map gives the initials."
        todo = f"Ask Claude to check what the approval covers: `/km pr {n}`." if fresh else \
            f"Ask Claude to check the approval: `/km pr {n}`. If it no longer covers a page, ask {', '.join(stale)} to approve again."
        then = "`/km pr` records a sign-off only for a page the approval covers." if fresh else ""
        return sig("A7", f"{said}, but no sign-off is recorded", todo, url, "prepare_pr", " ".join(filter(None, [why, then, extra])))
    are = "is" if len(other) == 1 else "are"
    return sig("A7", f"{', '.join(other)} approved, but {are} not in the people map",
               "Ask a colleague in the people map to review this pull request.", url, "ask_review",
               "An approval from a login outside the people map is no sign-off.")


def other_matches(f: dict, v: str, maintainer: bool, now: dt.datetime) -> list[dict]:
    """The rules for a viewer who is not the author: R1, R2, M2, M1, R3, W4."""
    m, url = [], f["url"]
    if v in f["requested"] and v not in f["answered"]:
        d = waited(f, v, now)
        m.append(sig("R1", f"{f['author']} asks for your review" + (f" ({plural(d, 'day')})" if d is not None else ""),
                     "Read the changes. If they are right, approve on GitHub. If not, comment on the line.", url + "/files", "review_pr"))
    answered = [x for x in f["threads"] if not x["resolved"] and x["first"] == v and x["last"] != v]
    if answered:
        n = len(answered)
        m.append(sig("R2", f"{n} of your review comments got a reply", "Read each reply. Then resolve the thread or reply.", answered[0]["url"], "answer"))
    if maintainer:
        m += merge_matches(f)
    engaged = v in f["asked"] or v in f["commenters"] or any(x["first"] == v for x in f["threads"])
    if v in f["owners"] and not engaged:
        m.append(sig("R3", "A pull request changes a page that names you as owner",
                     "Look at the changes. If something is wrong, comment on the pull request.", url + "/files", "owner_look"))
    if v in f["answered"]:
        m.append(sig("W5", f"Waits for {f['author']} to reply to you", "", url, "wait_author"))
    waiting = [x for x in f["threads"] if not x["resolved"] and x["first"] == v and x["last"] == v]
    if waiting and not answered:
        m.append(sig("W4", f"Waits for {f['author']} to reply to your comment", "", url, "wait_author"))
    return m


def waited(f: dict, r: str, now: dt.datetime) -> int | None:
    """Days reviewer R has been waited for: since the later of the request to R and the author's last push."""
    since = [x for x in (t(f["request_times"].get(r)), t(f["last_push"])) if x]
    return days(now, max(since).isoformat()) if since else days(now, f["last_author_activity"])


def mergeable(f: dict) -> bool:
    """Labelled km:ready, the check passed, no conflict, on the default branch, prepared."""
    return READY in f["labels"] and f["ci"] == "pass" and f["conflict"] is False and f["base_is_default"] and f["prepared"]


def ready_to_merge(f: dict) -> bool:
    return f["ready_counts"] and mergeable(f)


def merge_matches(f: dict) -> list[dict]:
    """A maintainer's rules M2, then M1 or M3, for any pull request, their own too."""
    m, url = [], f["url"]
    if f["ci"] == "waiting" or (f["ci"] == "none" and f["ci_none_reason"] == "control-file"):
        # whose pull request it is, a fork or not, is not read here: the text says neither
        waiting = f["ci"] == "waiting"
        m.append(sig("M2", "The check waits for your approval to run" if waiting else f"The {CI_WORKFLOW} check has no result",
                     "Review all changed files. If anything is unclear, stop and ask another maintainer. If not, "
                     + ('press "Approve and run".' if waiting else "start the check: close and reopen the pull request.")
                     + " That may run code from this pull request.",
                     f["run_url"] or url, "approve_ci" if waiting else "start_ci",
                     f"It changes control files: {listed(f['controls'])}. They can change what the check or an AI agent does."
                     if f["controls"] else ""))
    if ready_to_merge(f):
        m.append(sig("M1", "Ready to merge", 'Check the points below, then press "Rebase and merge".', url, "merge",
                     "Neither this page nor `km ready` checks these points. Look for open change requests and for unsigned pages "
                     "that need a person. Look for a push after the label that moved the `Last reviewed:` line."))
    elif mergeable(f):
        m.append(sig("M3", "Labelled ready, but the label may not count",
                     f'Run `km ready {f["repo"]} {f["number"]}`. Press "Rebase and merge" only if it says the label counts.', url, "check_ready",
                     LABEL_SET_BY))
    return m


# kind: the step a row asks for, a stable code for other renderers (km's own page does not show it).
# Per rule id the kinds it may carry; where one rule has variants with different steps, the variant
# picks its kind beside the sig() call. A rule id or a kind outside this table raises: no row leaves
# without one.
KIND_OF = {
    "A1": {"sync"}, "A2": {"fix_ci"}, "A3": {"answer"}, "A4": {"answer"}, "A5": {"prepare_pr"},
    "A6": {"ask_review"}, "A7": {"prepare_pr", "ask_review"}, "A8": {"sync"}, "A9": {"rerun_ci", "ask_maintainer"},
    "R1": {"review_pr"}, "R2": {"answer"}, "R3": {"owner_look"},
    "M1": {"merge"}, "M2": {"approve_ci", "start_ci"}, "M3": {"check_ready"},
    "W1": {"wait_review", "remind"}, "W2": {"wait_maintainer"}, "W3": {"wait_maintainer"}, "W4": {"wait_author"}, "W5": {"wait_author"},
    "D1": {"page_overdue"}, "D2": {"page_due"}, "D3": {"page_signoff", "page_ask_review"}, "D4": {"page_update"}, "D5": {"page_draft"},
}
KINDS = sorted(set().union(*KIND_OF.values()))


def kind_of(sid: str, kind: str) -> str:
    """KIND, once KIND_OF allows it for the rule SID; else a bug in km, raised."""
    if kind not in KIND_OF[sid]:
        raise ValueError(f"rule {sid} has no kind {kind}")
    return kind


def sig(sid: str, line: str, todo: str, link: str, kind: str, detail: str = "") -> dict:
    """A rule's row: DETAIL, the reason or the exception beside the step, only where there is one."""
    return {"id": sid, "line": line, "todo": todo, "link": link, "kind": kind_of(sid, kind), **({"detail": detail} if detail else {})}


# A link km builds goes to github.com, the only host github_repo() accepts: https, that host, then only
# the characters of a URL (RFC 3986, no quote, backslash, space or control character). One from a
# snapshot that is not (a crafted --snapshot file) is replaced by the pull request's URL built from the
# repository and the number, or dropped where that fails as well. A host-only guarantee: with --snapshot
# the repository and the number come from the same file, so the link may be any page on github.com. Rows from other tools keep their own
# rule (km.dashboard_rows: any https link).
SAFE_LINK = re.compile(r"https://github\.com/[A-Za-z0-9\-._~:/?#\[\]@!$&()*+,;=%]{1,2000}")


def safe_link(*links: str | None) -> str | None:
    """The first of LINKS that SAFE_LINK takes whole, else None."""
    return next((x for x in links if isinstance(x, str) and SAFE_LINK.fullmatch(x)), None)


def action_for(link: str | None) -> str | None:
    """The label of a row's one button, by where its (safe) link goes; None without a link."""
    if not link:
        return None
    path, _, fragment = link[len("https://github.com/"):].partition("#")
    rest = path.partition("?")[0].split("/")[2:]      # after owner/name
    if rest[:2] == ["actions", "runs"]:
        return "Open the check run"
    if rest[:1] == ["blob"]:
        return "Open the page"
    if rest[:1] == ["pull"] and len(rest) >= 2:
        if rest[2:3] == ["files"]:
            return "Look at the changes"
        if rest[2:3] == ["checks"]:
            return "Open the checks"
        return "Open the comment" if fragment and len(rest) == 2 else "Open the pull request"
    return "Open on GitHub"


def pr_rows(f: dict, v: str, maintainer: bool, now: dt.datetime) -> dict | None:
    """The one row of a pull request for viewer V: the first matching rule, up to three later ones as chips."""
    if f["draft"]:
        return None
    if f["author"] == v:
        m = author_matches(f, now)
        # the maintainer's own PR: the merge, the approval or the start of the check is theirs, not another maintainer's
        if maintainer and m and (m[0]["id"] in ("W2", "W3") or m[0]["kind"] == "ask_maintainer"):
            own = {x["id"]: x for x in merge_matches(f)}
            m[0] = (own.get("M1") or own.get("M3") if m[0]["id"] == "W2" else own.get("M2")) or m[0]   # else: not on the default branch
    else:
        m = other_matches(f, v, maintainer, now)
    if not m:
        return None
    first = m[0]
    group = "wait" if first["id"].startswith("W") else "turn"
    notes = []
    if f["conflict"] is None and f["author"] == v:
        notes.append("not known yet if it conflicts")
    if f["ci"] == NOT_CHECKED:
        notes.append("check result not read")
    if f["human_open"] == [NOT_CHECKED]:
        notes.append("changed files not read")
    elif f["pages_unread"] and f["author"] == v:
        notes.append("some pages not read")
    if f["conflict"] and f["overlap_unread"] and f["author"] == v:
        notes.append("conflicting files not read")
    if READY in f["labels"] and not f["ready_counts"]:
        notes.append(READY_WHY.get(f["ready_why"], f["ready_why"]))
    link = safe_link(first["link"], pr_link(f))
    return {"origin": "km", "group": group, "id": first["id"], "number": f["number"], "title": f["title"], "author": f["author"],
            "yours": f["author"] == v, "line": first["line"], "todo": first["todo"], "link": link,
            "age_days": days(now, f["created"]), "also": [x["line"] for x in m[1:4]], "notes": notes,
            "kind": first["kind"], "action": action_for(link), "check_failed": None if f["ci"] == NOT_CHECKED else f["ci"] == "fail",
            **({"detail": first["detail"]} if first.get("detail") else {})}


LABEL_SET_BY = "The author, a bot or an app set the label, or km could not see who set it."
# the chip on a row whose km:ready label does not count here, by label_counts' reason
READY_WHY = {"set by the author, a bot or an app": "ready label set by the author, a bot or an app",
             "who applied the label could not be read": "who set the ready label could not be read",
             "who applied the label is unknown": "who set the ready label is unknown"}


def pr_link(f: dict) -> str:
    """The pull request's URL from the repository and the number, not from the snapshot's url (on a live
    run both are GitHub's; with --snapshot they come from the same file: still a page on github.com)."""
    return f"https://github.com/{f['repo']}/pull/{f['number']}"


def page_rows(pages: list[dict], v: str, today: dt.date, repo: str, branch: str, mentions: dict | None = None) -> list[dict]:
    """D1, D2, D3 and D5, one of them per page; and D4 beside it: the page calls a pull request open
    (MENTION) that MENTIONS (the states looked up, by number) has as merged or closed. A number not
    looked up, an issue or an unknown number raises no D4."""
    rows = []
    for p in pages:
        if v not in persons(p.get("owners")):
            continue
        due = dt.date.fromisoformat(p["review_by"]) if p.get("review_by") else None
        link = safe_link(f"https://github.com/{repo}/blob/{urllib.parse.quote(branch)}/{urllib.parse.quote(p['path'])}")
        base = {"origin": "km", "group": "pages", "path": p["path"], "title": p.get("title", ""), "link": link, "ticket": p.get("ticket") or "",
                "action": action_for(link), "check_failed": None}
        if p.get("status") == SERVED_STATUS and due and due < today:
            ai = p.get("signoff") == "ai"     # only then may Claude sign it off, as for D3
            rows.append({**base, "id": "D1", "kind": kind_of("D1", "page_overdue"), "line": f"Review overdue since {due.isoformat()}",
                         "todo": "Read the page. If it is still true, ask " + ("Claude" if ai else "a colleague")
                         + " to review it again and sign it off. If not, update it in a pull request.",
                         **({} if ai else {"detail": "This page needs a person's sign-off. Claude may not give it."}),
                         "sort": (0, due.isoformat(), p["path"])})
        elif p.get("status") == SERVED_STATUS and due and (due - today).days <= DUE_SOON_DAYS:
            rows.append({**base, "id": "D2", "kind": kind_of("D2", "page_due"), "line": f"Review due on {due.isoformat()}", "todo": "",
                         "sort": (2, due.isoformat(), p["path"])})
        elif p.get("status") == "review":
            ai = p.get("signoff") == "ai"
            rows.append({**base, "id": "D3", "kind": kind_of("D3", "page_signoff" if ai else "page_ask_review"),
                         "line": "Waits for a sign-off (an AI may give it)" if ai else "Waits for a person's sign-off",
                         "todo": f"Ask Claude to review it and sign it off: `/km review {p['path']}`." if ai else
                         "Ask a colleague to review it and sign it off.",
                         "sort": (1, "", p["path"])})
        elif p.get("status") == "draft":
            rows.append({**base, "id": "D5", "kind": kind_of("D5", "page_draft"), "line": "Still a draft", "todo": "Finish it and set it to review in a pull request, or retire it.",
                         "sort": (3, "", p["path"])})
        gone = [(n, st) for n in p.get("open_mentions") or [] if (st := (mentions or {}).get(str(n))) in ("MERGED", "CLOSED")]
        if gone:
            rows.append({**base, "id": "D4", "kind": kind_of("D4", "page_update"), "line": "Says " + ", ".join(f"#{n}" for n, _ in gone) + (" is" if len(gone) == 1 else " are") + " open, but "
                         + ", ".join(f"#{n} was {st.lower()}" for n, st in gone),
                         "todo": "Update the page in a pull request. Say what became of the pull request.", "sort": (1, "", p["path"], "D4")})
    rows.sort(key=lambda r: r.pop("sort"))
    return rows


def run_day(snap: dict, now: dt.datetime) -> dt.date:
    """The date "Your pages" counts from: the local date of the run that read the data, kept in the
    snapshot so a page renders the same anywhere; an older snapshot without it: the local date here."""
    try:
        return dt.date.fromisoformat(snap["today"])
    except (KeyError, TypeError, ValueError):
        return now.astimezone().date()


REPO_RE = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")     # a snapshot's repo: owner/name, nothing more
SNAPSHOT_TYPES = {"repo": str, "now": str, "default_branch": str, "prs": list, "files": dict, "docs": dict, "runs": dict,
                  "overlap": dict, "notes": list, "requests": int}
SNAPSHOT_OPTIONAL = {"sources": list, "maintainers": list, "maintainers_kind": str, "viewer_login": str, "pages": list,
                     "today": str, "review_pages": dict, "mentions": dict}


def snapshot_problem(snap) -> str:
    """Why SNAP is not a snapshot `--save` wrote, by its top level ('' when it looks like one)."""
    if not isinstance(snap, dict):
        return "not a JSON object"
    for k, want in SNAPSHOT_TYPES.items():
        if k not in snap:
            return f"{k} is missing"
        if not isinstance(snap[k], want) or isinstance(snap[k], bool):
            return f"{k} is not {want.__name__}"
    for k, want in SNAPSHOT_OPTIONAL.items():
        if snap.get(k) is not None and not isinstance(snap[k], want):
            return f"{k} is not {want.__name__}"
    if not REPO_RE.fullmatch(snap["repo"]) or any(x in (".", "..") for x in snap["repo"].split("/")):
        return "repo is not owner/name"
    if t(snap["now"]) is None or t(snap["now"]).tzinfo is None:
        return "now is not a time"
    if snap.get("maintainers_kind") not in (None, "initials", "logins"):
        return "maintainers_kind is neither initials nor logins"
    return nested_problem(snap)


# a pull request as QUERY gives it: these keys hold an object, these a string (each may be null)
PR_OBJECTS = {"author", "actor", "requestedReviewer", "label", "commit", "statusCheckRollup", "contexts", "checkSuite",
              "workflowRun", "workflow", "labels", "reviewRequests", "latestReviews", "reviews", "reviewThreads",
              "first", "last", "comments", "commits", "timelineItems"}
PR_STRINGS = {"title", "url", "body", "createdAt", "submittedAt", "committedDate", "login", "slug", "name", "state",
              "conclusion", "status", "__typename", "mergeable", "baseRefName", "headRefOid", "detailsUrl",
              "authorAssociation", "oid"}
PR_TIMES = {"createdAt", "submittedAt", "committedDate"}     # a time GitHub gives carries its offset


def nested_problem(snap: dict) -> str:
    """Why SNAP's nested data does not have the shapes `--save` writes ('' when it has). With this check
    passed, an error while building the page is a bug in km, not in the snapshot."""
    def strs(x, nullable=True) -> bool:
        return (nullable and x is None) or isinstance(x, list) and all(isinstance(y, str) for y in x)

    def dicts(x, nulls=False) -> bool:
        return isinstance(x, list) and all(isinstance(y, dict) or (nulls and y is None) for y in x)

    def text(d: dict, *keys: str) -> bool:
        return all(d.get(k) is None or isinstance(d[k], str) for k in keys)

    for k in ("notes", "maintainers"):
        if not strs(snap.get(k)):
            return f"{k} is not a list of strings"
    for k in ("sources", "pages"):
        if snap.get(k) is not None and not dicts(snap[k]):
            return f"{k} is not a list of objects"
    if not text(snap, "default_oid", "local_commit"):
        return "default_oid or local_commit is not a string"
    for n, v in snap["files"].items():
        if v is not None and not (dicts(v) and all(isinstance(f.get("filename"), str) and text(f, "previous_filename") for f in v)):
            return f"files of #{n} is not a list of files"
    for n, v in snap["docs"].items():
        if v is not None and not (dicts(v) and all(isinstance(x.get("path"), str) and {"level", "signed"} <= x.keys()
                                                    and strs(x.get("owners")) and text(x, "digest") for x in v)):
            return f"docs of #{n} is not a list of docs"
    for n, v in snap["runs"].items():
        if v is not None and not (dicts(v) and all(text(r, "name", "url") for r in v)):
            return f"runs of #{n} is not a list of runs"
    for n, v in snap["overlap"].items():
        if not strs(v):
            return f"overlap of #{n} is not a list of paths"
    for k, v in (snap.get("review_pages") or {}).items():
        if v is not None and not (isinstance(v, dict) and text(v, "digest", "status", "level") and strs(v.get("owners"))):
            return f"review_pages of {k} is not a page"
    if not text(snap.get("mentions") or {}, *(snap.get("mentions") or {})):
        return "mentions is not a map of pull request states"
    for x in snap.get("pages") or []:
        if not (isinstance(x.get("path"), str) and strs(x.get("owners", []), False) and text(x, "title", "ticket", "review_by")
                and isinstance(x.get("open_mentions", []), list) and all(type(n) is int for n in x.get("open_mentions", []))):
            return "pages holds a page that is not one"
        try:
            x.get("review_by") and dt.date.fromisoformat(x["review_by"])
        except ValueError:
            return f"review_by of {x['path']} is not a date"
    if not dicts(snap["prs"]):
        return "prs holds an entry that is no object"
    for pr in snap["prs"]:
        todo = [("", pr)]
        while todo:
            where, node = todo.pop()
            for k, v in node.items():
                at = where + k
                if v is None:
                    continue
                if k == "nodes":     # GitHub types each entry as nullable; the page skips a null one
                    if not dicts(v, nulls=True):
                        return f"#{pr.get('number')} {at} is not a list of objects"
                    todo += [(f"{at}.{j}.", y) for j, y in enumerate(v) if y is not None]
                elif k in PR_OBJECTS:
                    if not isinstance(v, dict):
                        return f"#{pr.get('number')} {at} is not an object"
                    todo.append((at + ".", v))
                elif k in PR_STRINGS and not isinstance(v, str):
                    return f"#{pr.get('number')} {at} is not a string"
                elif k in PR_TIMES and (when := t(v)) and when.tzinfo is None:
                    return f"#{pr.get('number')} {at} is a time without its offset"
    return ""


def build(snap: dict, viewer: str, people: dict, maintainers: list[str], own_pages: bool = True,
          known: set[str] | None = None, tickets: Tickets | None = None, roster: bool | None = None,
          maintainer_logins: bool = False) -> dict:
    """The rows of one viewer's page, from a snapshot. OWN_PAGES: whether the viewer's initials are known
    (else "Your pages" is not checked). KNOWN: the people map's initials, to count source rows for
    nobody it knows (None: not counted). TICKETS: the ticket links, if the schema sets them. ROSTER:
    whether schema.local.yaml has a people map (see People; default: whether PEOPLE is not empty).
    MAINTAINERS: initials (`maintainers:` in the schema), which only a viewer with initials can be, or
    with MAINTAINER_LOGINS logins (KM_MAINTAINERS), each the person the people map makes of it."""
    who = People(people, roster)
    tickets = tickets or Tickets(None, None)
    now = t(snap["now"])
    facts_all = [facts(p, snap, who) for p in snap["prs"] if isinstance(p, dict) and type(p.get("number")) is int]
    me = viewer if own_pages else who(viewer)     # a viewer known by login only, as the rules compare them
    is_maint = me in {who(m) for m in maintainers} if maintainer_logins else own_pages and viewer in maintainers
    rows = [r for f in facts_all if (r := pr_rows(f, me, is_maint, now))]
    for r in rows:
        r["tickets"] = tickets(r["title"])
    order = {"M1": 0, "M2": 0, "M3": 0, "R1": 1, "R2": 1}
    turn = sorted((r for r in rows if r["group"] == "turn"),
                  key=lambda r: (order.get(r["id"], 2), -(r["age_days"] or 0), r["number"]))
    wait = sorted((r for r in rows if r["group"] == "wait"), key=lambda r: (-(r["age_days"] or 0), r["number"]))
    drafts = []
    for f in facts_all:
        if f["draft"] and f["author"] == me:
            chips = (["conflict"] if f["conflict"] else []) + (["check failed"] if f["ci"] == "fail" else [])
            drafts.append({"origin": "km", "number": f["number"], "title": f["title"], "link": safe_link(f["url"], pr_link(f)),
                           "age_days": days(now, f["created"]), "also": chips, "check_failed": None if f["ci"] == NOT_CHECKED else f["ci"] == "fail"})
    pages = page_rows(snap.get("pages") or [], viewer, run_day(snap, now), snap["repo"], snap["default_branch"],
                      snap.get("mentions")) if own_pages else []
    for r in pages:
        r["tickets"] = tickets(r.pop("ticket", ""))
    taken, parsed = set(), []
    for entry in snap.get("sources") or []:
        src = rows_src.parse(entry, now, taken)
        if src["state"] != rows_src.NOT_CHECKED:
            taken.add(src["source"])
        parsed.append(src)
    parsed.sort(key=lambda x: (x["source"], x["file"]))
    sources = rows_src.for_viewer(parsed, viewer, who, known, now, {p["number"] for p in snap["prs"] if isinstance(p.get("number"), int)},
                                  viewer_login=None if own_pages else viewer)
    notes = list(snap["notes"])
    if own_pages and snap.get("default_oid") and snap.get("local_commit") != snap["default_oid"]:
        notes.append(f"\"Your pages\" reads this copy at {str(snap.get('local_commit'))[:8]}, not the default branch on GitHub "
                     f"({snap['default_oid'][:8]}): `km sync` brings it up to date")
    if unknown := sum(1 for f in facts_all if f["conflict"] is None):
        notes.append(f"GitHub had not yet computed whether {plural(unknown, 'pull request')} conflict "
                     "(it does so after the default branch moves): run again in a minute")
    return {"viewer": viewer, "own_pages": own_pages, "repo": snap["repo"], "now": snap["now"], "requests": snap["requests"],
            "notes": notes, "turn": turn, "wait": wait, "pages": pages, "drafts": drafts, "sources": sources}


# --- the page -----------------------------------------------------------------------------------------

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1c2330;--muted:#5d6878;--line:#dfe3ea;--turn:#b3261e;--turn-bg:#fdeceb;
--wait:#8a5a00;--wait-bg:#fdf3dc;--page:#1f5fa8;--page-bg:#e8f1fb;--chip:#eef0f4}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--card:#1d2128;--ink:#e8ebf0;--muted:#9aa5b5;--line:#2f3540;
--turn:#ff8a80;--turn-bg:#3a1f1d;--wait:#f2c46a;--wait-bg:#3a2f17;--page:#8fc0ff;--page-bg:#1a2b40;--chip:#2a2f39}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:860px;margin:0 auto;padding:20px 16px 48px}
header h1{font-size:22px;margin:8px 0 4px}header p{margin:0;color:var(--muted);font-size:14px}
.counts{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0 8px}
.count{flex:1 1 160px;border-radius:10px;padding:12px 14px;text-decoration:none}
.count b{display:block;font-size:28px;line-height:1.1}.count span{font-size:14px}
.c-turn{background:var(--turn-bg);color:var(--turn)}.c-wait{background:var(--wait-bg);color:var(--wait)}
.c-page{background:var(--page-bg);color:var(--page)}
h2{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:28px 0 8px}
.row{position:relative;display:block;background:var(--card);border:1px solid var(--line);border-left-width:5px;border-radius:10px;
padding:12px 14px;margin:8px 0;color:inherit}
.row:hover{border-color:var(--muted)}
.turn{border-left-color:var(--turn)}.wait{border-left-color:var(--wait)}.page{border-left-color:var(--page)}.info{border-left-color:var(--muted)}
.what{font-weight:650;color:inherit;text-decoration:none}.what::after{content:"";position:absolute;inset:0}
a.chip{position:relative;z-index:1;color:var(--page)}
.num{color:var(--muted);font-weight:500;margin-right:6px}
.meta{color:var(--muted);font-size:14px;margin-top:2px}
.do{margin-top:8px}.do::before{content:"\\2192\\00a0";color:var(--muted)}
.detail{margin-top:4px;color:var(--muted);font-size:14px}
code{background:var(--chip);border-radius:4px;padding:1px 5px;font-size:14px}
.chips{margin-top:8px;display:flex;gap:6px;flex-wrap:wrap}
.chip{background:var(--chip);color:var(--muted);border-radius:999px;padding:2px 10px;font-size:13px}
.empty{color:var(--muted)}details{margin-top:20px;color:var(--muted)}
table{border-collapse:collapse;width:100%;background:var(--card)}td,th{border:1px solid var(--line);padding:6px 10px;text-align:left}
footer{margin-top:28px;color:var(--muted);font-size:13px;border-top:1px solid var(--line);padding-top:12px}
"""


# no script, nothing fetched; the page's own <style> only. Links still open on a click.
CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def text(s: str) -> str:
    """Escaped, with `code` spans as <code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(s))


def href(link: str) -> str:
    return esc(link) if re.match(r"https://", link or "") else "#"


def row_html(r: dict, cls: str, meta: str | None = None, todo_html: str | None = None) -> str:
    """A row: the line links to its target (the whole card is clickable), the todo and the detail below
    it (escaped, `code` spans as code: the text is km's); ticket links are chips."""
    num = f'<span class="num">#{esc(r["number"])}</span>' if "number" in r else ""
    if meta is None and "number" in r:
        meta = r["title"] + (", yours" if r.get("yours") else f", by {r['author']}") + \
            (f", {plural(r['age_days'], 'day')} old" if r.get("age_days") is not None else "")
    elif meta is None:
        meta = r["path"]
    if todo_html is None:
        todo_html = text(r["todo"]) if r.get("todo") else ""
    chips = "".join(f'<a class="chip" href="{href(x["url"])}">{esc(x["key"])}</a>' for x in r.get("tickets") or [])
    chips += "".join(f"<span class=chip>{esc(c)}</span>" for c in [f"also: {c}" for c in r.get("also", [])] + list(r.get("notes", [])))
    line = f'<a class="what" href="{href(r["link"])}">{num}{esc(r["line"])}</a>' if r.get("link") else \
        f'<span class="what">{num}{esc(r["line"])}</span>'
    return (f'<div class="row {cls}"><div>{line}</div><div class="meta">{esc(meta)}</div>'
            + (f'<div class="do">{todo_html}</div>' if todo_html else "")
            + (f'<div class="detail">{text(r["detail"])}</div>' if r.get("detail") else "")
            + (f'<div class="chips">{chips}</div>' if chips else "")
            + "</div>")


GROUP_NAMES = {"turn": ("turn", "your turn"), "waiting": ("wait", "waiting"), "info": ("info", "for information")}


def source_html(src: dict, now: str) -> str:
    """One source's section: its rows (escaped, no code spans: the text is the source's, not km's), and
    its state. A source never shows as empty when it was not read."""
    name = src["source"]
    head = f'<h2 id="source-{esc(name)}">From {esc(name)}</h2>'
    state = []
    if src["state"] == rows_src.NOT_CHECKED:
        return head + f'<p class="empty">Not checked: {esc(src["reason"])} ({esc(src["file"])}).</p>'
    if src["state"] == "incomplete":
        state.append("incomplete: the source says its data is incomplete")
    if src["stale"]:
        state.append(f"stale: data from {stamp(src['generated_at'])}")
    if src["unknown"]:
        state.append(f"{plural(src['unknown'], 'row')} for a person the people map does not know")
    if src["duplicates"]:
        state.append(f"{plural(src['duplicates'], 'repeated row')} left out")
    chips = "".join(f"<span class=chip>{esc(c)}</span>" for c in state)
    body = ""
    for r in src["rows"]:
        cls, label = GROUP_NAMES[r["group"]]
        meta = f"{label}, {plural(r['age_days'], 'day')}" + (f", about #{r['pr']}" if r.get("pr") and r.get("pr_open") else "")
        notes = ["link dropped: not https"] if r["link_dropped"] else []
        body += row_html({"line": r["line"], "link": r["link"], "notes": notes}, cls, meta, esc(r["todo"]) if r["todo"] else "")
    body = body or '<p class="empty">Nothing for you.</p>'
    return (head + f'<p class="meta">Rows from a file another tool wrote (data as of {esc(stamp(src["generated_at"]))}); '
            "km checks their form, not their content.</p>"
            + (f'<div class="chips">{chips}</div>' if chips else "") + body)


def section(title: str, anchor: str, rows: list, cls: str) -> str:
    body = "".join(row_html(r, cls) for r in rows) or '<p class="empty">Nothing to do.</p>'
    return f'<h2 id="{anchor}">{esc(title)}</h2>{body}'


def stamp(now: str) -> str:
    when = t(now)
    return when.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if when else now


def render(page: dict, brain: str) -> str:
    v = page["viewer"]
    counts = "".join(f'<a class="count c-{c}" href="#{a}"><b>{len(page[k])}</b><span>{esc(lbl)}</span></a>'
                     for k, c, a, lbl in (("turn", "turn", "turn", "your turn"), ("wait", "wait", "wait", "waiting on others"),
                                          ("pages", "page", "pages", "your pages")))
    pages = section("Your pages", "pages", page["pages"], "page") if page["own_pages"] else \
        '<h2 id="pages">Your pages</h2><p class="empty">Not checked: give your initials with <code>--as</code>, or add the people map.</p>'
    drafts = ""
    if page["drafts"]:
        drafts = (f'<details><summary>Your drafts ({len(page["drafts"])})</summary>'
                  + "".join(row_html({**d, "line": "Draft", "author": v, "yours": True, "todo": "Drafts raise no tasks."}, "")
                            for d in page["drafts"]) + "</details>")
    notes = "".join(f"<p>Note: {esc(n)}</p>" for n in page["notes"])
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">" + CSP +
            f"<title>{esc(brain)}: what waits for {esc(v)}</title><style>{CSS}</style></head><body><main>"
            f"<header><h1>{esc(brain)}: what waits for {esc(v)}</h1>"
            f"<p>Data as of {esc(stamp(page['now']))}, {esc(page['requests'])} requests. Refresh: <code>km dashboard --open</code></p></header>"
            f'<div class="counts">{counts}</div>'
            + section("Your turn", "turn", page["turn"], "turn") + section("Waiting on others", "wait", page["wait"], "wait")
            + pages + "".join(source_html(x, page["now"]) for x in page.get("sources") or []) + drafts
            + f"<footer>{notes}<p>Every line "
            + ("outside the \"From\" sections " if page.get("sources") else "")
            + "is the result of a fixed rule over GitHub and frontmatter data"
            + ("; the rows of a \"From\" section come from files another tool wrote, which km reads and runs nothing for"
               if page.get("sources") else "")
            + ". Nothing here is judged by an AI, and nothing here says whether a page is correct. "
              "Rules: <code>km dashboard --help</code>.</p>"
              "</footer></main></body></html>\n")


def render_index(pages: list[dict], brain: str, snap: dict) -> str:
    def oldest(p):
        return max((r["age_days"] or 0 for r in p["turn"]), default=-1)
    rows = sorted(pages, key=lambda p: (-oldest(p), p["viewer"]))
    body = "".join(f'<tr><td><a href="{esc(file_name(p["viewer"]))}">{esc(p["viewer"])}</a></td><td>{len(p["turn"])}</td>'
                   f'<td>{len(p["wait"])}</td><td>{len(p["pages"])}</td>'
                   f'<td>{"" if oldest(p) < 0 else plural(oldest(p), "day")}</td></tr>' for p in rows)
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">" + CSP +
            f"<title>{esc(brain)}: the team</title><style>{CSS}</style></head><body><main>"
            f"<header><h1>{esc(brain)}: the team</h1><p>Data as of {esc(stamp(snap['now']))}, {esc(snap['requests'])} requests.</p></header>"
            "<table><tr><th>Person</th><th>Your turn</th><th>Waiting</th><th>Pages</th><th>Oldest turn</th></tr>"
            f"{body}</table></main></body></html>\n")


def file_name(viewer: str) -> str:
    return re.sub(r"[^\w.-]", "_", viewer) + ".html"


# --- command ------------------------------------------------------------------------------------------

def people_map() -> dict[str, str]:
    p = SCHEMA.get("people")
    return {str(k): str(v) for k, v in p.items()} if isinstance(p, dict) else {}


def open_file(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    elif os.name == "nt":
        os.startfile(str(path))   # noqa: S606 - the page this command wrote
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def bad_snapshot(path: str, why: str) -> int:
    """A --snapshot that is not one --save wrote: one line, exit 2 (a usage error), no page. WHY may echo
    the snapshot's text: a character that is not printable is shown escaped, and WHY is cut at 200 characters."""
    one = lambda x: "".join(c if c.isprintable() else ascii(c)[1:-1] for c in x)
    why = one(why)
    why = why if len(why) <= 200 else why[:200] + "..."
    print(f"km dashboard: --snapshot {one(path)}: not a snapshot km dashboard --save wrote ({why})", file=sys.stderr)
    return 2


def main() -> int:
    ap = argparse.ArgumentParser(prog="km dashboard", allow_abbrev=False, description=__doc__.split("\n\n")[0],
                                 epilog="Rules: " + RULES, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as", dest="as_", metavar="INITIALS", help="the page for this person")
    ap.add_argument("--all", action="store_true", help="one page per person in the people map, and index.html")
    ap.add_argument("--out", metavar="DIR", help="where the pages go (default: dashboard/ in the git directory)")
    ap.add_argument("--open", action="store_true", help="open the page after writing it")
    ap.add_argument("--json", action="store_true", help="print the rows instead of writing HTML")
    ap.add_argument("--repo", metavar="OWNER/NAME", help="the brain's GitHub repository (default: its upstream)")
    ap.add_argument("--snapshot", metavar="FILE", help="render from a saved snapshot, without requests")
    ap.add_argument("--save", metavar="FILE", help="also save the snapshot of this run")
    ap.add_argument("--wait-mergeable", action="store_true",
                    help=f"while GitHub has not computed whether an open pull request conflicts (after a merge), wait {MERGE_WAIT} s "
                         f"and ask again, at most {MERGE_WAITS} times, before reading (nothing to wait for with --snapshot)")
    ap.add_argument("--rows", metavar="FILE", action="append", default=[],
                    help=f"rows another tool wrote (repeatable), besides the files in {ROWS_DIR}/ in the git directory")
    a = ap.parse_args()
    if why := SCHEMA_BROKEN or people_problem() or ticket_problem():
        print(f"km dashboard: {why.splitlines()[0]}", file=sys.stderr)
        return 1
    root, people = ROOT, people_map()
    if a.as_ and people and a.as_ not in people.values():
        ap.error(f"--as {a.as_}: not in the people map of schema.local.yaml")
    initials = a.as_ or git("config", "--get", "km.initials", cwd=root).stdout.strip()
    if initials and not_initials(initials):
        ap.error(f"{'--as' if a.as_ else 'git config km.initials'} {initials}: initials never start with @ or team:")
    if a.all and not people:
        ap.error("--all needs the people map (people: in schema.local.yaml)")
    # where CI is set, a job may run on what a pull request brought: no rows files are read there
    in_ci = bool(os.environ.get("CI"))
    extra = (rows_src.load(Path(f)) for f in a.rows)     # read only where a path below uses it: never under CI
    if a.snapshot:
        try:
            snap = json.loads(Path(a.snapshot).read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):     # RecursionError: nested too deeply to decode
            return bad_snapshot(a.snapshot, "not a readable JSON file")
        if why := snapshot_problem(snap):
            return bad_snapshot(a.snapshot, why)
        snap["sources"] = [] if in_ci else [*(snap.get("sources") or []), *extra]
    else:
        up = find_upstream(root, offline=True)
        repo = a.repo or ("/".join(r) if up and (r := github_repo(up.url)) else None)
        if not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            ap.error("the brain's GitHub repository is unknown: give --repo OWNER/NAME")
        me = ""
        if not a.all and not (a.as_ and a.as_ in people.values()):    # who is asking: a login to match PR authors
            res = gh_run("api", "user", "--jq", ".login", timeout=TIMEOUT)
            me = res.stdout.decode("utf-8", errors="replace").strip() if res is not None and not res.returncode else ""
            if not me:
                print("km dashboard: could not ask GitHub who you are (`gh auth status`)", file=sys.stderr)
                return GITHUB_UNREAD
        api = Api()
        if a.wait_mergeable:
            wait_mergeable(api, *repo.split("/", 1))
        snap = collect(root, repo, dt.datetime.now(dt.timezone.utc), api)     # the time of the data: after the wait
        if snap is None:
            print("km dashboard: the open pull requests could not be read; no page written", file=sys.stderr)
            return GITHUB_UNREAD
        snap["viewer_login"] = me
        snap["requests"] += 1 if me else 0
        snap["sources"] = [] if in_ci else [*rows_src.drop_folder(git_path(root, ROWS_DIR)), *extra]
        if a.save:
            Path(a.save).write_text(json.dumps(_keys_as_text(snap), indent=1, sort_keys=True, default=str), encoding="utf-8")
    if in_ci:
        snap = {**snap, "notes": list(snap["notes"]) + ["rows files from other tools are not read where CI is set"]}
    maintainers = snap.get("maintainers") or []
    # initials from the schema, else logins from KM_MAINTAINERS, as the run that saved them read them. A
    # snapshot without the kind (an older km wrote it) names no maintainer: read by today's schema, a
    # login could pass for initials with the same letters, or the reverse
    by_login = snap.get("maintainers_kind") == "logins"
    if maintainers and snap.get("maintainers_kind") is None:
        maintainers = []
        snap = {**snap, "notes": list(snap["notes"]) + [
            "the snapshot does not say whether its maintainers are initials or logins (an older km saved it): "
            "no \"Ready to merge\" rows"]}
    if a.all:
        viewers = [(v, True) for v in sorted(set(people.values()))]
    elif a.as_ and a.as_ in people.values():
        viewers = [(a.as_, True)]
    else:
        me = snap.get("viewer_login") or ""
        if not me:
            ap.error("the snapshot names no viewer: give --as INITIALS with a people map")
        if ini := People(people).initials(me):
            viewers = [(ini, True)]
        elif initials and (theirs := sorted(k for k, v in people.items() if v == initials)):
            # km.initials that the people map gives another login: two people would merge into one
            snap = {**snap, "notes": list(snap["notes"]) + [
                f"git config km.initials {initials} are the initials the people map gives {', '.join(theirs)}, not {me}: "
                f"this page is for the login {me} only; add {me} to people: in schema.local.yaml, or fix km.initials"]}
            viewers = [(me, False)]
        elif initials:
            people = {**people, me: initials}
            viewers = [(initials, True)]
        else:
            viewers = [(me, False)]
    known = set(people_map().values()) or None
    tickets = Tickets(SCHEMA.get("ticket_url"), SCHEMA.get("ticket_prefixes"))
    # a saved snapshot was checked down to the shapes `--save` writes: an error from here on is a bug in km
    pages = [build(snap, v, people, maintainers, own, known, tickets, roster=bool(people_map()), maintainer_logins=by_login)
             for v, own in viewers]
    brain = snap["repo"].split("/")[-1]
    html_of = {} if a.json else {file_name(p["viewer"]): render(p, brain) for p in pages}
    if a.all and not a.json:
        html_of["index.html"] = render_index(pages, brain, snap)
    if a.json:
        print(json.dumps(pages if a.all else pages[0], indent=1, sort_keys=True))
        return 0
    out = Path(a.out) if a.out else git_path(root, "dashboard")
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in html_of.items():
        f = out / name
        f.write_text(text, encoding="utf-8")
        written.append(f)
    for f in written:
        print(f)
    if len(pages) == 1:
        p = pages[0]
        print(f"km dashboard: {len(p['turn'])} your turn, {len(p['wait'])} waiting on others, {len(p['pages'])} your pages; "
              f"{snap['requests']} requests", file=sys.stderr)
    if a.open:
        open_file(written[-1] if a.all else written[0])
    return 0


RULES = """
Your turn (author, first match wins, later matches are chips; drafts raise nothing):
  A1 conflict in content  A2 the ci check failed  A3 open review comments or changes requested (not by a reviewer
  asked again after the author's push that followed the change request: that waits on them, W1)
  A7 a reviewer approved, the sign-off is not recorded (only a login in the people map counts;
  without a map an OWNER/MEMBER/COLLABORATOR counts, initials unknown; any other approver is shown as
  @login, no sign-off; the todo is `/km pr`, which checks that the approval covers the current text,
  with `km approve PAGE... --by INITIALS` named once per approver only for an approval that covers a
  page in review the approver owns: of the latest commit, or of an older commit at which the page's body
  and content fields (as `km approve` digests them) are the same as at the head and the page was in
  review, at level human and owned by the approver; an older approval where the page changed asks
  the person to approve again, one this page could not compare goes to
  `/km pr`; neither once the author asked the person again after the push (W1); ahead of A4, since
  it names the next step)  A4 a requested reviewer replied, or a comment from someone else,
  since your last push or comment  A5 not prepared (no km: label, or the 'Last reviewed:' line does not name the latest commit)
  A6 pages need a person's sign-off and no reviewer was asked  [W1]  A8 only the generated index
  conflicts  A9 no check result for the head (reason: no-record, conflict, control-file, cancelled,
  unknown; a check that waits for approval is W3, never a pass)
Your turn (others): R1 your review is requested  R2 your review comments got a reply
  R3 it changes a page you own  M1 ready to merge (maintainer; the km:ready label applied last by a
  person other than the author; one who applied it through an app counts as that person, as GitHub's
  label event does not name the app, and `km ready` judges that stricter; a last look before the
  merge: open change requests, unsigned human pages and a push after the label that moved the
  'Last reviewed:' line along are checked neither here nor by `km ready`, which accepts another
  person's label as it stands; a push that left the line behind drops M1)  M2 the check waits for approval, or no check result where a
  control file changed (also on the maintainer's own pull request, in place of W3 or A9; W2 gives M1 or M3)  M3 as M1, but the label was set by
  the author, a bot or an app, or who set it could not be read: `km ready` decides, which reads the levels this page does not
Waiting on others: W1 a review is requested (overdue after 5 days; counted from the later of the
  request and the last push)  W2 labelled ready, waits for the merge (on another base: no
  maintainer sees it, the author changes the base)  W3 the check waits for a maintainer
  W4 you commented, waits for the author  W5 your review was requested and you replied (a comment,
  review or review comment after the author's last push, last comment and the request): it waits
  for the author, whose row says so (A4) and no longer waits for you (W1); a request counts only when
  the author or a person in the people map made it, never a bot, an app or a login the map lacks
Your pages (owner), against the local date of the run that read the data: D1 review_by passed
  D2 review_by within 30 days  D3 status review  D5 status draft; and beside any of them D4 the page
  calls a pull request of this repository open that was merged or closed ("#12 open", "PR #12 is still
  open", "#12 (open)", "#12 noch offen", "open PR #12", "offene PR #12", on one line, also inside
  emphasis ("**PR #12 is still open**", "_#12 open_", "**#12** is open"), the clause ending after "open"; not "owner/repo#12", "issue #12", a link's text, "#12 open questions", "to open PR
  #12", code, struck-through text or an HTML comment; not on a superseded or obsolete page or one without an owner; an
  issue, an unknown number or one not looked up raises nothing; at most 100 numbers a run)
From <source>: rows from a file another tool wrote (km reads, runs nothing), one section per source,
  sorted by km (group turn/waiting/info, oldest first, id); not checked, incomplete or stale is shown;
  `for` as {"login": ...} or {"initials": ...}, a bare string is a login first; a login the people map
  lacks is no one's initials (counted as unknown), and initials are no viewer's known by login only;
  "@login" is that login, {"initials": "@..."} and "team:..." name nobody; none where CI is set
Initials never start with @ or team: (schema.local.yaml, --as and km.initials refuse them; a page
  owner "@zed" owns nothing)
Exit: 0 the page was written, 1 a broken schema.local.yaml, 2 a usage error (an unknown option, --as or
  km.initials, a snapshot that cannot be read or lacks the shapes --save writes), 3 GitHub could not be read
  (who is signed in, or the open pull requests): no page; a traceback is a bug in km
"""

if __name__ == "__main__":
    sys.exit(main())
