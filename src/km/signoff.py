"""Whether a person's approval on GitHub signs off a pull request's docs: `km signoff OWNER/NAME NUMBER`.

The human-approval bot (the team workflow signoff) asks this command after a review is submitted or
dismissed and after each push, and posts its answer as the check run `km/signoff` on the head commit,
written by a GitHub App, so only the bot can write it. Deterministic: no model, only GitHub's records.
A doc at approval level human (km.ready.level, at the head and at the base) is signed off when one
reviewer's approval counts for it:

- the reviewer's latest approving, change-requesting or dismissed review approves, with no text and no
  inline comments (an approval with conditions is for a person to sign: `/km pr`);
- the reviewer's login is in the base's `people` map (schema.local.yaml), and the initials it maps to
  are among the doc's owners (at the base for a doc there, else at the head) or among the base's
  `maintainers`; a review request grants nothing, since anyone who can request one could pick the signer;
- the reviewer is not the pull request's author and authored or committed none of its commits, and
  every commit of the pull request is linked to an account for its author and committer (a commit
  linked to none hides who made it, so no approval counts);
- the doc was changed by the pull request at the commit the review was given on (compared with the
  default branch's tip), so the reviewer was shown it, and the doc there is the doc at the head, blob
  for blob (nothing needs to change after a review: the sign-off is the check, not a commit);
- no file the pull request changes was changed on the default branch since its branch point (else
  the merge lands a combination no reviewer saw: a failure until the branch is brought up to date);
- the reviewer's account is a person's (user type User, not a bot or an App), and the review was given
  after the pull request's base last changed;
- every commit's author and committer is linked to an account, GitHub's web-flow only as the committer
  of a commit GitHub verified (a web edit).

A file that is no doc (an image next to a page) leaves only an approval at the head counting, the one
commit that shows it; a control file, a removed or moved doc, or an index changed beyond its list or
under index_skip_prefixes makes the check a failure (a person merges).

Only a pull request into the default branch is signed: one against another branch gets a failure. The
base is the default branch's tip; schema.local.yaml, the people map, the maintainers, the levels and the
owners are read there. The check's text names the pull request, the base branch and the commit judged
at, which `km automerge --signoff-app` requires to be the ones it merges. A doc at level ai is
listed and left to ci's sign-off check (`km validate --signoff-since`). Files that are no doc (an image,
a control file), a removed doc, a doc moved into or out of the docs and an index changed beyond its
list are listed as not judged: they are not docs this check signs, and the automerge workflow leaves
them to a person. The conclusion is success when every changed doc at level human is signed off (also
when there is none), failure otherwise, and failure when anything could not be read (fail closed).

Reads the pull request as data through `gh`, never checks it out, and prints no doc text: paths are
JSON-quoted, logins, review ids and commit ids are GitHub's. Prints the conclusion and the summary.
--github-output FILE appends the workflow's step outputs: post (1 to post a check), conclusion, head,
seen (what the decision rests on, which the act job reads again: seen()), and title, summary and text
base64-encoded. The text holds one JSON line per signed-off doc, which
`km automerge --signoff-app` reads. Exit 0 on success, 1 on failure, 2 on a usage error.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import urllib.parse

from km.common import owners_of, people_problem, split_frontmatter
from km.paths import printable
from km.gen_index import scaffolds
from km.ready import (MAX_FILES, SHA, base_changes, base_schema, control, index_skipped, is_doc, is_index, kept, level,
                      lines, raw, terms_file)

CHECK = "km/signoff"               # the check run's name; km automerge looks for it
MAX_COMMITS = 250                  # the pull request commits API lists at most 250
MAX_SUMMARY = 60_000               # GitHub caps a check run's summary and text at 65535 characters each
DECIDING = ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")


def one(*args: str) -> object | None:
    got = lines(*args)
    return got[0] if got and len(got) == 1 else None


def pull(repo: str, number: str) -> dict | None:
    pr = one("api", f"repos/{repo}/pulls/{number}", "--jq",
             "{state, author: .user.login, head: .head.sha, base: .base.ref, base_sha: .base.sha, changed_files} | tojson")
    return pr if isinstance(pr, dict) else None


def tip(repo: str, branch: str) -> str | None:
    sha = one("api", f"repos/{repo}/git/ref/heads/{urllib.parse.quote(branch)}", "--jq", ".object.sha | tojson")
    return sha if isinstance(sha, str) and SHA.fullmatch(sha) else None


def reviews_of(repo: str, number: str) -> list[dict] | None:
    """Every review of the pull request: {id, login, type, state, commit, body, at}; None when a read fails."""
    got = lines("api", "--paginate", f"repos/{repo}/pulls/{number}/reviews?per_page=100", "--jq",
                ".[] | {id, login: .user.login, type: .user.type, state, commit: .commit_id, body, at: .submitted_at} | tojson")
    return got if got is not None and all(isinstance(r, dict) and isinstance(r.get("id"), int) for r in got) else None


def seen(head: str, reviews: list[dict]) -> str:
    """What a decision rests on, as the workflow's act job reads it again before it posts: the head and
    each review's id, state and the length of its text, by id. The act job builds the same line with jq
    (`"\\(.id):\\(.state):\\(.body | length)"`, joined by commas): keep the two in step."""
    return head + " " + ",".join(f"{r['id']}:{r.get('state')}:{len(r.get('body') or '')}" for r in sorted(reviews, key=lambda r: r["id"]))


def latest(got: list[dict]) -> dict[str, dict]:
    """Each reviewer's (login in lower case) latest approving, change-requesting or dismissed review."""
    last: dict[str, dict] = {}
    for r in sorted(got, key=lambda r: r["id"]):
        if r.get("state") in DECIDING and isinstance(r.get("login"), str):
            last[r["login"].lower()] = r
    return last


def live_reasons(rows: list[dict], got: list[dict]) -> list[str]:
    """Why a sign-off ROWS name ({doc, by, review}) no longer stands on the reviews GOT: the review must
    still be its reviewer's latest decisive one, and still approve with no text."""
    last, why = latest(got), []
    for row in rows:
        r = last.get(str(row.get("by")).lower())
        if not r or r["id"] != row.get("review") or r.get("state") != "APPROVED" or str(r.get("body") or "").strip():
            why.append(f"the review {row.get('review')} by {printable(str(row.get('by')))} that signed off "
                       f"{printable(str(row.get('doc')))} is no longer its latest approval with no text")
    return why


def approvals(repo: str, number: str, got: list[dict]) -> list[dict] | None:
    """Of the reviews GOT, each reviewer's latest approving, change-requesting or dismissed one, where it
    approves: {id, login, type, commit, plain} (plain: no text, no inline comments); None when a read fails."""
    inline = lines("api", "--paginate", f"repos/{repo}/pulls/{number}/comments?per_page=100", "--jq",
                   ".[] | .pull_request_review_id | tojson")
    if inline is None:
        return None
    with_comments = {c for c in inline if isinstance(c, int)}
    return [{"id": r["id"], "login": r["login"], "type": r.get("type"), "commit": r.get("commit"),
             "plain": not str(r.get("body") or "").strip() and r["id"] not in with_comments}
            for r in latest(got).values() if r.get("state") == "APPROVED" and isinstance(r.get("id"), int)]


def pushers(repo: str, number: str) -> tuple[set[str], bool] | None:
    """(the logins that authored or committed a commit of the pull request, in lower case; whether a
    commit's author or committer cannot be told: linked to no account, or GitHub's web-flow anywhere but
    as the committer of a commit GitHub verified, a web edit); None when a read fails or the list may be cut."""
    got = lines("api", "--paginate", f"repos/{repo}/pulls/{number}/commits?per_page=100", "--jq",
                ".[] | [.author.login // null, .committer.login // null, .commit.verification.verified == true] | tojson")
    if got is None or len(got) >= MAX_COMMITS or not all(isinstance(g, list) and len(g) == 3 for g in got):
        return None
    who, unlinked = set(), False
    for author, committer, verified in got:
        for login, web_ok in ((author, False), (committer, verified is True)):
            if not (isinstance(login, str) and login) or (login == "web-flow" and not web_ok):
                unlinked = True
            elif login != "web-flow":
                who.add(login.lower())
    return who, unlinked


def changed_at(repo: str, base: str, commit: str, cache: dict) -> set[str] | None:
    """The paths the pull request had changed at COMMIT, against BASE (both sides of a rename); None
    when the list could not be read in full."""
    if commit not in cache:
        got = one("api", f"repos/{repo}/compare/{base}...{commit}?per_page=1", "--jq",
                  "{n: (.files | length), files: [.files[] | .filename, (.previous_filename // empty)]} | tojson")
        ok = isinstance(got, dict) and isinstance(got.get("files"), list) and isinstance(got.get("n"), int) and got["n"] < MAX_FILES
        cache[commit] = {str(f) for f in got["files"]} if ok else None
    return cache[commit]


def blob_at(repo: str, commit: str, path: str) -> tuple[str | None, bool]:
    """(the blob id of `path` at `commit`, whether the read failed); a path not there: (None, False)."""
    q = urllib.parse.quote(path)
    blob = one("api", f"repos/{repo}/contents/{q}?ref={commit}", "--jq", ".sha | tojson")
    if isinstance(blob, str) and SHA.fullmatch(blob):
        return blob, False
    return None, not raw(repo, f"contents/{q}?ref={commit}")[1]


def owners(text: str | None) -> list[str]:
    fm = split_frontmatter(text.removeprefix("\ufeff"))[0] if text else None
    return owners_of(fm) if isinstance(fm, dict) else []


def judge(doc: dict, reviews: list[dict], people: dict[str, str], maintainers: set[str], author: str,
          pushed: tuple[set[str], bool], repo: str, schema: dict, base: str, cache: dict) -> dict:
    """The first approval that signs DOC off ({path, blob, now, then, new}), or why none does."""
    if pushed[1]:
        return {"signed": False, "why": ["a commit of the pull request is linked to no account for its author or "
                                          "committer, so who made it cannot be told: no approval counts"]}
    why = []
    doc_owners = set(owners(doc["now"] if doc["new"] else doc["then"]))
    for r in sorted(reviews, key=lambda r: -r["id"]):
        login, low = r["login"], r["login"].lower()
        initials = people.get(low)
        if r.get("type") != "User":
            why.append(f"{login}: not a person's account ({printable(str(r.get('type')))})")
        elif low == author:
            why.append(f"{login}: the pull request's author")
        elif low in pushed[0]:
            why.append(f"{login}: authored or committed a commit of this pull request")
        elif initials is None:
            why.append(f"{login}: not in the people map of schema.local.yaml")
        elif not r["plain"]:
            why.append(f"{login}: the approval has text or inline comments, so a person signs it (/km pr)")
        elif initials not in doc_owners and initials not in maintainers:
            why.append(f"{login} ({initials}): neither an owner of the doc nor a maintainer")
        elif not (isinstance(r["commit"], str) and SHA.fullmatch(r["commit"])):
            why.append(f"{login}: the commit the review was given on is unknown")
        else:
            blob, failed = (doc["blob"], False) if r["commit"] == doc["head"] else blob_at(repo, r["commit"], doc["path"])
            if failed:
                why.append(f"{login}: the doc at the commit reviewed ({r['commit'][:7]}) could not be read")
                continue
            if blob is None:
                why.append(f"{login}: the doc was not there at the commit reviewed ({r['commit'][:7]})")
                continue
            if r["commit"] != doc["head"] and doc.get("head_only"):
                why.append(f"{login}: the pull request also changes files that are no doc, which only an approval "
                           f"at the head covers (this one is at {r['commit'][:7]})")
                continue
            if r["commit"] != doc["head"]:
                shown = changed_at(repo, base, r["commit"], cache)
                if shown is None:
                    why.append(f"{login}: what the pull request changed at {r['commit'][:7]} could not be read")
                    continue
                if doc["path"] not in shown:
                    why.append(f"{login}: the pull request had not changed the doc at the commit reviewed ({r['commit'][:7]})")
                    continue
            if blob != doc["blob"]:
                why.append(f"{login}: the doc at the commit reviewed ({r['commit'][:7]}) is not the doc at the head: "
                           f"an approval counts only for the text it was given on")
                continue
            return {"signed": True, "by": login, "initials": initials, "review": r["id"], "commit": r["commit"],
                    "how": "the same text"}
    return {"signed": False, "why": why or ["no approving review"]}


def decide(repo: str, number: str) -> dict:
    """{post, conclusion, head, title, rows, reasons}: rows are (path, level, verdict dict or a note)."""
    out: dict = {"post": False, "conclusion": "failure", "head": "", "title": "", "rows": [], "reasons": [], "seen": "",
                 "pr": int(number), "base_ref": "", "base_sha": ""}
    why = out["reasons"]
    default = one("api", f"repos/{repo}", "--jq", ".default_branch | tojson")
    pr = pull(repo, number)
    if not isinstance(default, str) or not default or pr is None:
        why.append("the pull request or the repository could not be read")
        return out
    head = pr.get("head")
    if pr.get("state") != "open" or not (isinstance(head, str) and SHA.fullmatch(head)):
        why.append("it is not open, or its head could not be read: nothing to post")
        return out
    out["head"], out["post"], out["base_ref"] = head, True, str(pr.get("base") or "")
    if pr.get("base") != default:
        why.append(f"its base is {printable(str(pr.get('base')))}, not the default branch: only a pull request into "
                   f"the default branch is signed off here")
        return out
    got = reviews_of(repo, number)
    if got is None:
        why.append("its reviews could not be read")
        return out
    out["seen"] = seen(head, got)
    # the check is the head's: with another open pull request on the same head, a person merges
    sharing = lines("api", "--paginate", f"repos/{repo}/pulls?state=open&per_page=100", "--jq",
                    f'.[] | select(.head.sha == "{head}") | .number | tojson')
    if sharing is None:
        why.append("the open pull requests could not be listed")
        return out
    if [str(n) for n in sharing] != [str(int(number))]:
        why.append("another open pull request has the same head commit, and the check is the commit's: a person merges")
        return out
    changes = base_changes(repo, number)
    if changes is None:
        why.append("its timeline (base changes) could not be read")
        return out
    # a review given before the base last changed was given on another comparison: it counts for nothing
    current = [r for r in got if not changes or (isinstance(r.get("at"), str) and r["at"] > changes[-1])]
    author = str(pr.get("author") or "").lower()
    base = tip(repo, default)
    if not (author and isinstance(base, str) and SHA.fullmatch(base)):
        why.append("the author or the default branch could not be read")
        return out
    out["base_sha"] = base
    cmp = one("api", f"repos/{repo}/compare/{base}...{head}?per_page=1", "--jq",
              "{mb: .merge_base_commit.sha, files: [.files[] | {filename, previous_filename, status, sha}]} | tojson")
    files = cmp.get("files") if isinstance(cmp, dict) else None
    if not isinstance(files, list) or len(files) != pr.get("changed_files") or len(files) >= MAX_FILES:
        why.append("its file list could not be read in full")
        return out
    # the merge lands the pull request's change on the tip: a file the default branch also changed since
    # the branch point merges into a text no reviewer saw
    mb = cmp.get("mb")
    if not (isinstance(mb, str) and SHA.fullmatch(mb)):
        why.append("its merge base could not be read")
        return out
    for p in sorted({str(f.get(k)) for f in files for k in ("filename", "previous_filename") if f.get(k)}):
        (was, bad1), (now, bad2) = blob_at(repo, mb, p), blob_at(repo, base, p)
        if bad1 or bad2:
            why.append(f"{printable(p)} at the branch point or at the tip of {printable(default)} could not be read")
        elif was != now:
            why.append(f"{printable(default)} changed {printable(p)} since this pull request's branch point, so the merge "
                       f"would land a text no reviewer saw: bring the branch up to date with {printable(default)}")
    if why:
        return out
    schema = base_schema(repo, base)
    if schema is None:
        why.append("schema.local.yaml at the base could not be read")
        return out
    people_map = schema.get("people")
    if people_map is not None and people_problem(people_map, []):
        why.append("the people map in schema.local.yaml at the base is not usable")
        return out
    people = {str(k).lower(): str(v) for k, v in (people_map or {}).items()}
    maintainers = schema.get("maintainers")
    maintainers = {str(m) for m in maintainers} if isinstance(maintainers, list) else set()
    terms = terms_file(schema)
    docs = []
    for f in files:
        path, status = str(f.get("filename") or ""), f.get("status")
        old = str(f.get("previous_filename") or path)
        if control(path, schema, terms) or control(old, schema, terms):
            out["rows"].append((path, "", "a control file: not judged here"))
        elif not (is_doc(path, schema) or is_doc(old, schema)):
            out["rows"].append((path, "", "no doc: not judged here"))
        elif is_doc(path, schema) != is_doc(old, schema) or status == "removed" or (is_index(path) and old != path):
            out["rows"].append((path, "", "removed, or moved into or out of the docs: not judged here"))
        else:
            docs.append({"path": path, "blob": f.get("sha"), "old": None if status == "added" else old, "head": head})
    for d in docs:
        d["new"] = d["old"] is None
        d["head_only"] = any(note == "no doc: not judged here" for _, _, note in out["rows"])
        d["now"] = raw(repo, f"git/blobs/{d['blob']}")[0] if isinstance(d["blob"], str) and SHA.fullmatch(d["blob"]) else None
        d["then"] = None if d["new"] else raw(repo, f"contents/{urllib.parse.quote(d['old'])}?ref={base}")[0]
        if d["now"] is None or (not d["new"] and d["then"] is None):
            why.append(f"{printable(d['path'])} could not be read")
    if why:
        return out
    humans = []
    for d in docs:
        if index_skipped(d["path"], schema):
            out["rows"].append((d["path"], "", "an index under index_skip_prefixes, whose list nothing checks: not judged here"))
        elif is_index(d["path"]):
            if (k := kept(d["now"])) is not None and (k == kept(d["then"]) if not d["new"] else k in map(kept, scaffolds(d["path"]))):
                continue                                 # only the generated list: km gen-index --check in ci
            out["rows"].append((d["path"], "", "an index changed beyond its list: not judged here"))
        elif level(d["now"], schema) == "ai" and (d["new"] or level(d["then"], schema) == "ai"):
            out["rows"].append((d["path"], "ai", "level ai: its sign-off in the pull request is ci's check"))
        else:
            humans.append(d)
    if humans:
        reviews, pushed, cache = approvals(repo, number, current), pushers(repo, number), {}
        if reviews is None or pushed is None:
            why.append("its reviews or commits could not be read in full")
            return out
        for d in humans:
            out["rows"].append((d["path"], "human", judge(d, reviews, people, maintainers, author, pushed, repo, schema, base, cache)))
    again = pull(repo, number)
    if again is None or again.get("head") != head or again.get("base") != pr.get("base") or reviews_of(repo, number) != got \
            or base_changes(repo, number) != changes:
        out["post"] = False
        why.append("the head, the base or the reviews changed while it was read: the next run decides")
        return out
    signed = sum(1 for _, lv, v in out["rows"] if lv == "human" and v["signed"])
    # a file km does not judge here (a control file, a moved or removed doc, an index beyond its list or
    # under index_skip_prefixes) is a person's merge: no success
    unjudged = [p for p, lv, v in out["rows"] if lv == "" and v != "no doc: not judged here"]
    out["conclusion"] = "success" if signed == len(humans) and not unjudged else "failure"
    out["title"] = (f"{signed} of {len(humans)} docs at level human signed off" if humans
                    else "no doc at level human changed")
    return out


def summary(result: dict) -> str:
    """The check's summary: one line per changed file, its path JSON-quoted, never doc text."""
    if result["reasons"]:
        body = "\n".join(json.dumps(r) for r in result["reasons"])
        return (f"Not decided at {result['head'][:7]}: the bot fails closed.\n\n```\n{body}\n```\n\n"
                "It decides again on the next review, push, or a run by hand (Actions, signoff, Run workflow).")
    out = []
    for path, _, v in result["rows"]:
        name = json.dumps(path, ensure_ascii=False)
        if isinstance(v, str):
            out.append(f"{name}: {v}")
        elif v["signed"]:
            out.append(f"{name}: signed off by {v['by']} ({v['initials']}), review {v['review']} "
                       f"at {v['commit'][:7]}; {v['how']} at the head")
        else:
            out.append(f"{name}: not signed off: " + "; ".join(printable(str(w)) for w in v["why"]))
    body = "\n".join(out)
    if len(body) > MAX_SUMMARY:
        body = body[:MAX_SUMMARY] + "\n(cut)"
    return (f"{result['title']} at {result['head'][:7]}.\n\n```\n{body}\n```\n\n"
            "A doc at level human is signed off by an approving review with no text, from a login in the people "
            "map that owns the doc or is a maintainer, not the author or a committer of the pull request, given on "
            "a commit where the pull request had changed the doc and whose doc is the head's, blob for blob. km's README has "
            "the rules (the signoff workflow).")


def text(result: dict) -> str:
    """The machine part km automerge reads: a JSON line naming the pull request, the base branch and the
    commit it was judged at, then one JSON line per signed-off doc."""
    rows = [json.dumps({"pr": result["pr"], "base_ref": result["base_ref"], "base_sha": result["base_sha"]})]
    rows += [json.dumps({"doc": p, "by": v["by"], "initials": v["initials"], "review": v["review"], "commit": v["commit"]},
                       ensure_ascii=False)
            for p, lv, v in result["rows"] if lv == "human" and isinstance(v, dict) and v.get("signed")]
    body = "\n".join(rows)
    return f"```\n{body}\n```" if len(body) <= MAX_SUMMARY else "```\n```"


def judged_for(check_text: str | None) -> dict:
    """The pull request, base branch and commit a km/signoff check's text names ({} without them)."""
    for line in (check_text or "").split("\n"):
        if line.startswith("{"):
            try:
                row = json.loads(line)
            except ValueError:
                return {}
            return row if isinstance(row, dict) and "pr" in row else {}
    return {}


def signed_rows(check_text: str | None) -> list[dict]:
    """The rows a km/signoff check's text lists as signed off, {doc, by, review, ...} (km automerge's read
    of `text`); a row without a doc, a login and a review id is left out."""
    found = []
    for line in (check_text or "").split("\n"):
        if line.startswith("{"):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("doc"), str) and isinstance(row.get("by"), str) \
                    and isinstance(row.get("review"), int):
                found.append(row)
    return found


def main() -> int:
    ap = argparse.ArgumentParser(prog="km signoff", allow_abbrev=False,
                                 description="Whether a person's approval on GitHub signs off a pull request's docs.")
    ap.add_argument("repo", metavar="OWNER/NAME")
    ap.add_argument("number", metavar="NUMBER")
    ap.add_argument("--github-output", metavar="FILE", help="append the workflow's step outputs to FILE")
    args = ap.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo) or not args.number.isdigit():
        ap.error("OWNER/NAME and a pull request NUMBER")
    result = decide(args.repo, args.number)
    s = summary(result)
    print(result["conclusion"] if result["post"] else "nothing to post")
    print(s)
    if args.github_output:
        b64 = lambda v: base64.b64encode(v.encode()).decode()
        with open(args.github_output, "a", encoding="utf-8") as f:
            f.write(f"post={'1' if result['post'] else ''}\nconclusion={result['conclusion']}\nhead={result['head']}\n"
                    f"base_ref={result['base_ref']}\nbase_sha={result['base_sha']}\n"
                    f"seen={b64(result['seen'])}\n"
                    f"title={b64(result['title'] or 'not decided')}\nsummary={b64(s)}\ntext={b64(text(result))}\n")
    return 0 if result["conclusion"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
