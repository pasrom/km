"""The rules of `km dashboard`, from a recorded snapshot with invented data
(tests/fixtures/dashboard/brain.json): every signal at least once, the order of precedence, the
negative cases, and per rule a mutation check (flip the one input the rule keys on and the row
changes). Also the page itself: self-contained, escaped, the same for the same data.

    python3 tests/dashboard_check.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["KM_ROOT"] = tempfile.mkdtemp()   # km.common reads a brain at import: an empty one
from km import dashboard as d  # noqa: E402
from km import common  # noqa: E402
from km.common import people_problem  # noqa: E402

SNAP = json.loads((Path(__file__).parent / "fixtures" / "dashboard" / "brain.json").read_text(encoding="utf-8"))
PEOPLE = SNAP["people"]
fails = 0


def check(cond: bool, what: str) -> None:
    global fails
    print(("  ok:   " if cond else "  FAIL: ") + what)
    fails += not cond


def page(viewer: str, snap: dict | None = None) -> dict:
    s = snap or SNAP
    return d.build(s, viewer, PEOPLE, s["maintainers"])


def row(viewer: str, number: int, snap: dict | None = None) -> dict | None:
    p = page(viewer, snap)
    return next((r for g in ("turn", "wait") for r in p[g] if r["number"] == number), None)


def rid(viewer: str, number: int, snap: dict | None = None) -> str | None:
    r = row(viewer, number, snap)
    return r["id"] if r else None


def mutate(number: int, fn) -> dict:
    s = copy.deepcopy(SNAP)
    fn(next(p for p in s["prs"] if p["number"] == number), s, str(number))
    return s


# --- every signal ---------------------------------------------------------------------------------
expect = [("ALI", 101, "A1"), ("ALI", 102, "A2"), ("ALI", 103, "A3"), ("ALI", 104, "A4"), ("ALI", 105, "A5"),
          ("ALI", 106, "A6"), ("ALI", 107, "A7"), ("ALI", 108, "W1"), ("ALI", 109, "A8"), ("ALI", 110, "A9"),
          ("ALI", 111, "W2"), ("ALI", 112, "W3"), ("ALI", 114, "R1"), ("BOB", 108, "R1"), ("BOB", 115, "R2"),
          ("BOB", 114, "R3"), ("BOB", 103, "W4"), ("DAV", 111, "M1"), ("DAV", 112, "M2"), ("DAV", 119, "M2"),
          ("ALI", 116, "A3"), ("ALI", 117, "W1"), ("ALI", 119, "A9"), ("BOB", 123, "W5"), ("ALI", 123, "A4"),
          ("ALI", 126, "W2"), ("DAV", 126, "M3"), ("ALI", 129, "A7"), ("ALI", 130, "W1"), ("BOB", 130, "R1"),
          ("ALI", 131, "A7"), ("ALI", 132, "A7")]
for viewer, n, sid in expect:
    got = rid(viewer, n)
    check(got == sid, f"#{n} for {viewer}: {sid} (got {got})")
check(row("ALI", 101)["line"] == "Your branch conflicts with the default branch (1 file changed on both sides)" and row("ALI", 101)["detail"] == "Changed on both sides: plant/page-0.md.",
      f"A1 names the count of files in conflict, and which ({row('ALI', 101).get('detail')})")
many_files = mutate(101, lambda p, s, n: s["overlap"].update({n: [f"plant/p{i}.md" for i in range(7)]}))
check(row("ALI", 101, many_files)["detail"] == "Changed on both sides: plant/p0.md, plant/p1.md, plant/p2.md, plant/p3.md, plant/p4.md, and 2 more."
      and row("ALI", 101, many_files)["line"].endswith("(7 files changed on both sides)"), "A1 names at most five files and counts the rest")
A5_THEN = " `/km pr` reviews the changes, adds the sign-offs an AI may give, and sets the label."
for what, fn, why in (("a km: label and no Last reviewed: line", lambda p, s, n: None, "Its description has no `Last reviewed:` line yet."),
                      ("no km: label", lambda p, s, n: p["labels"]["nodes"].clear(), "It has no label that starts with `km:` yet."),
                      ("a Last reviewed: line of an older commit", lambda p, s, n: p.update(body="Last reviewed: " + "1" * 40 + "\n"),
                       "The `Last reviewed:` line in its description does not name the latest commit."),
                      ("a Last reviewed: line that names no commit", lambda p, s, n: p.update(body="Last reviewed: pending\n"),
                       "The `Last reviewed:` line in its description does not name the latest commit.")):
    r = row("ALI", 105, mutate(105, fn))
    check(r["id"] == "A5" and r["detail"] == why + A5_THEN, f"A5 with {what}: the detail names what is missing ({r['detail']})")
check(row("ALI", 110)["todo"].startswith("Push again"), "A9 without a run record: push again")
check(row("ALI", 119)["todo"] == "Ask a maintainer to start the check." and ".github/workflows/x.yml" in row("ALI", 119)["detail"],
      "A9 for a control file asks a maintainer and names the file")
check(row("ALI", 102)["link"].endswith("/job/1"), "A2 links the failed check")
check(row("BOB", 108)["link"].endswith("/files"), "R1 links the files view")
check("(overdue)" in row("ALI", 117)["line"] and row("ALI", 117)["todo"] == "Remind BOB.", "W1 after the nudge limit: overdue, remind")
check("(overdue)" not in row("ALI", 108)["line"] and not row("ALI", 108)["todo"], "W1 before the nudge limit: no reminder")
check(row("ALI", 114)["line"] == "CAR asks for your review (6 days)", "R1 shows the author's initials and the days since the request")

# --- precedence -----------------------------------------------------------------------------------
r = row("ALI", 116)
check(r["also"] == ["No reviewer yet for 1 page that needs a person's sign-off",
                    "Only the generated index conflicts with the default branch"], f"A3 + A6 + A8 shows A3 with two chips ({r['also']})")
check(row("ALI", 117)["also"] == ["Only the generated index conflicts with the default branch"], "W1 + A8 shows W1, A8 as a chip")
check(row("ALI", 117)["group"] == "wait" and row("ALI", 101)["group"] == "turn", "W rows wait, A rows are your turn")
ali = page("ALI")
check([x["id"] for x in ali["turn"]][:1] == ["R1"], "someone waiting for you comes first in your turn")
dav = page("DAV")
ids = [x["id"] for x in dav["turn"]]
check(sorted(ids[:4]) == ["M1", "M2", "M2", "M3"] and all(not i.startswith("M") for i in ids[4:]), f"a maintainer's merge and approval rows come first ({ids})")

# --- negative cases -------------------------------------------------------------------------------
check(all(x["number"] != 113 for v in PEOPLE.values() for g in ("turn", "wait") for x in page(v)[g]), "a draft raises no row for anyone")
bob = page("BOB")
check([x["number"] for x in bob["drafts"]] == [113] and bob["drafts"][0]["also"] == ["conflict"], "a draft is listed for its author with its chips")
check(rid("ALI", 105) == "A5" and "New comment" not in " ".join(row("ALI", 105)["also"]), "a bot's comment is no A4")
check(d.facts(SNAP["prs"][17], SNAP, d.People(PEOPLE))["ci"] == "none", "green from another workflow alone is ci none, not pass")
check(rid("ALI", 120) == "A5" or "No reviewer yet" not in (row("ALI", 120) or {}).get("line", ""), "a reviewer who already reviewed still counts as asked")
check("No reviewer yet" not in " ".join([row("ALI", 120)["line"], *row("ALI", 120)["also"]]), "... and raises no A6")
r = row("ALI", 121)
check(r is not None and "changed files not read" in r["notes"] and "check result not read" in r["notes"], "a failed read marks the row not checked, it is not dropped")
r = row("ALI", 122)
check(r["id"] == "A1" and "conflicting files not read" in r["notes"] and "some pages not read" in r["notes"] and "detail" not in r,
      f"unread blobs and an unread overlap are marked not checked ({r['id']}, {r['notes']})")
check("conflicting files not read" not in row("ALI", 101)["notes"] and "some pages not read" not in row("ALI", 101)["notes"],
      "... and only then")
check("states:OPEN" in d.QUERY.replace(" ", ""), "only open pull requests are read: a merged one never appears")
q = "".join(d.QUERY.split())
check("latestReviews(first:30){nodes{author{__typename login}authorAssociation state submittedAt commit{oid}}}".replace(" ", "") in q.replace(" ", ""),
      "the query reads the commit of each latest review (A7 tells the current head from an older commit by it)")
check('"--paginate"' not in Path(d.__file__).read_text(encoding="utf-8"), "no --paginate in any call")
s = mutate(108, lambda p, s, n: p.update(mergeable="UNKNOWN"))
check("not known yet if it conflicts" in row("ALI", 108, s)["notes"] and any("had not yet computed" in x for x in page("ALI", s)["notes"]),
      "a merge state GitHub has not computed is marked, not read as no conflict")
check("not known yet if it conflicts" not in row("BOB", 108, s)["notes"], "... on the author's row only")

# --- mutation checks: flip the one input, the row changes -----------------------------------------
def gone(viewer, n, sid, fn, what):
    after = rid(viewer, n, mutate(n, fn))
    check(rid(viewer, n) == sid and after != sid, f"{sid} keys on {what} (#{n}: {sid} -> {after})")

def ci(conclusion):
    def fn(p, s, n):
        p["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"][0]["conclusion"] = conclusion
    return fn

def second_job(conclusion):     # one more check run of the ci workflow next to the succeeded one
    def fn(p, s, n):
        nodes = p["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
        nodes.append({**nodes[0], "name": "other", "conclusion": conclusion})
    return fn


for concl, want, sid in (("CANCELLED", ("none", "cancelled"), "A9"), ("STALE", ("none", "cancelled"), "A9"),
                         ("ACTION_REQUIRED", ("waiting", ""), "W3")):
    for how, fn in (("alone", ci(concl)), ("next to a success", second_job(concl))):
        s = mutate(107, lambda p, s, n: (p["latestReviews"]["nodes"].clear(), fn(p, s, n)))
        f = d.facts(next(p for p in s["prs"] if p["number"] == 107), s, d.People(PEOPLE))
        check((f["ci"], f["ci_none_reason"]) == want, f"ci: a {concl} check {how} is {want}, never a pass ({f['ci']}, {f['ci_none_reason']})")
        s111 = mutate(111, fn)
        check(rid("DAV", 111, s111) != "M1" and rid("ALI", 111, s111) != "W2", f"... and no Ready to merge with a {concl} check {how}")
s = mutate(110, lambda p, s, n: s["runs"].update({n: [{"name": "ci", "status": "completed", "conclusion": "cancelled", "url": "https://github.com/o/brain/actions/runs/110"}]}))
r = row("ALI", 110, s)
check(r["id"] == "A9" and r["line"] == "The check was cancelled and gave no result" and r["todo"] == "Run the check again, or push again.",
      f"A9: a cancelled ci run says so and asks for a re-run ({r['line']})")
r = row("ALI", 107, mutate(107, lambda p, s, n: (p["latestReviews"]["nodes"].clear(), ci("ACTION_REQUIRED")(p, s, n))))
check(r["id"] == "W3" and r["line"] == "The check waits for a maintainer's approval", f"a ci check waiting for approval: W3 ({r['id']})")
check(rid("DAV", 112, mutate(112, lambda p, s, n: None)) == "M2" and rid("DAV", 107, mutate(107, ci("ACTION_REQUIRED"))) == "M2",
      "... and M2 for the maintainer")
gone("ALI", 101, "A1", lambda p, s, n: p.update(mergeable="MERGEABLE"), "the conflict")
gone("ALI", 101, "A1", lambda p, s, n: s["overlap"].update({n: []}), "a page both sides changed")
gone("ALI", 102, "A2", ci("SUCCESS"), "a failed ci check")
gone("ALI", 103, "A3", lambda p, s, n: p["reviewThreads"]["nodes"][0].update(isResolved=True), "an open thread")
gone("ALI", 104, "A4", lambda p, s, n: p["commits"]["nodes"][0]["commit"].update(committedDate="2031-03-06T10:00:00Z"), "a comment after the last push")
gone("ALI", 105, "A5", lambda p, s, n: p.update(body=f"Last reviewed: {p['headRefOid']}"), "the Last reviewed line")
gone("ALI", 106, "A6", lambda p, s, n: s["docs"][n][0].update(signed=True), "an unsigned human-level page")
gone("ALI", 106, "A6", lambda p, s, n: p["reviewRequests"]["nodes"].append({"requestedReviewer": {"__typename": "User", "login": "bob"}}), "nobody asked")
gone("ALI", 107, "A7", lambda p, s, n: p["latestReviews"]["nodes"][0].update(state="COMMENTED"), "a reviewer's approval")

# --- A7: an approval of the current head, on a page in review the approver owns -------------------------
PR107 = "Ask Claude to record the sign-off: `/km pr 107`. "
COVERS = "`/km pr` records it only after it checks that the approval covers the current text."
r = row("ALI", 107)
check(r["todo"] == PR107 + "It runs `km approve plant/page-0.md --by BOB`." and r["line"] == "BOB approved the latest commit, but the sign-off is not recorded yet"
      and r["detail"] == COVERS,
      "A7: a fresh approval on a page in review the approver owns goes through /km pr, naming --by with their initials")
r = row("ALI", 131)
check(r["id"] == "A7" and r["todo"] == PR107.replace("107", "131") + "It runs `km approve plant/page-0.md --by BOB`."
      and len(r["also"]) == 1 and r["also"][0].startswith(("New comment from ", "BOB replied to your review request")),
      f"an approval after the author's last push and comment (the usual case): A7 leads with its todo, A4 is a chip ({r})")
r = row("ALI", 107, mutate(107, lambda p, s, n: p["comments"]["nodes"].clear()))
check(r["id"] == "A7" and r["todo"].startswith(PR107) and len(r["also"]) == 1 and r["also"][0].startswith(("New comment from ", "BOB replied to your review request")),
      f"... and so on #107 once the author's later comment is gone ({r})")
r = row("ALI", 129, mutate(129, lambda p, s, n: p["comments"]["nodes"].append(
    {"author": {"__typename": "User", "login": "bob"}, "createdAt": "2031-03-06T10:00:00Z", "url": "https://github.com/o/brain/pull/129#c"})))
check(r["id"] == "A7" and r["todo"].startswith("Ask BOB to approve again") and r["also"] == ["New comment from BOB"],
      f"an older approval and a new comment: A7 (ask again) leads, A4 is a chip ({r})")
r = row("ALI", 129)
check(r["id"] == "A7" and "--by" not in r["todo"] + r["detail"] and "/km pr" not in r["todo"] + r["detail"]
      and r["line"] == "BOB approved an older commit, and the page changed since"
      and r["todo"] == "Ask BOB to approve again."
      and r["detail"] == "The page changed after the approval: its text, owner, status or sign-off level changed, or the page is new.",
      f"A7: an approval of an older commit where the page's content changed asks again, no --by ({r})")
r = row("ALI", 132)
check(r["id"] == "A7" and r["line"] == "BOB approved an older commit with the same content, but the sign-off is not recorded yet"
      and r["todo"] == PR107.replace("107", "132") + "It runs `km approve plant/page-0.md --by BOB`.",
      f"A7: an older approval where the page's content (body and content fields) is the same at the head: /km pr records it ({r})")
for what, fn in (("an older snapshot without the comparison", lambda p, s, n: s.pop("review_pages")),
                 ("a comparison that could not be read", lambda p, s, n: s["review_pages"].pop(f"{'0' * 36}{9132:04x}:plant/page-0.md")),
                 ("a page unread at the head", lambda p, s, n: s["docs"][n][0].update(digest=None)),
                 ("a page absent at the approval's commit", lambda p, s, n: s["review_pages"].update({f"{'0' * 36}{9132:04x}:plant/page-0.md": None})),
                 ("a review without its commit", lambda p, s, n: p["latestReviews"]["nodes"][0].pop("commit"))):
    r = row("ALI", 132, mutate(132, fn))
    check(r["id"] == "A7" and "--by" not in r["todo"] + r["detail"] and r["line"].startswith("BOB approved an older commit, and "),
          f"A7 with {what}: no --by, the older approval does not count as covering ({r['line']} / {r['todo']})")
for what, then in (("a draft owned by ALI", {"status": "draft", "owners": ["ALI"]}), ("owned by someone else", {"owners": ["ALI"]}),
                   ("a draft", {"status": "draft"}), ("at level ai", {"level": "ai"}), ("owned by @bob", {"owners": ["@bob"]})):
    r = row("ALI", 132, mutate(132, lambda p, s, n: s["review_pages"][f"{9132:040x}:plant/page-0.md"].update(then)))
    check(r["id"] == "A7" and "--by" not in r["todo"] + r["detail"] and r["todo"].startswith("Ask BOB to approve again"),
          f"A7: same content, but at the approval's commit the page was {what}: ask again, no --by ({r['todo']})")
r = row("ALI", 132, mutate(132, lambda p, s, n: (s["docs"][n][0].update(digest=None), s["review_pages"].update({f"{9132:040x}:plant/page-0.md": None}))))
check("--by" not in r["todo"] + (r.get("detail") or ""), "A7: a page with no digest on either side (frontmatter that does not parse) is not the same content")
r = row("ALI", 132, mutate(132, lambda p, s, n: s.pop("review_pages")))
check(r["line"] == "BOB approved an older commit, and km could not compare the page"
      and r["todo"] == "Ask Claude to check the approval: `/km pr 132`. If the page changed, ask BOB to approve again."
      and r["detail"] == "km could not compare the page at the approved commit with the page now.",
      f"A7: where this page could not compare the content it says so and sends to /km pr, which compares it ({r})")
check(d.content_digest("---\ntitle: T\nstatus: review\nowner: BOB\n---\nbody\n") == d.content_digest("---\ntitle: T\nstatus: accepted\nowner: CAR\nreviewed_by: x\n---\nbody\n")
      != d.content_digest("---\ntitle: T2\nstatus: review\n---\nbody\n") and d.content_digest("no frontmatter") is None
      and d.content_digest("---\ntitle: T\n---\nbody\n") != d.content_digest("---\ntitle: T\n---\nbody 2\n"),
      "the content digest: bookkeeping (status, owner, reviewed_by) aside; a content field or the body changes it")
nocommit = mutate(107, lambda p, s, n: p["latestReviews"]["nodes"][0].pop("commit"))
check("--by" not in row("ALI", 107, nocommit)["todo"] and "older commit" in row("ALI", 107, nocommit)["line"],
      "A7: an approval without a commit (an older snapshot) is not of the head")
nohead = mutate(107, lambda p, s, n: (p.update(headRefOid=""), p["latestReviews"]["nodes"][0].update(commit={"oid": ""})))
f = d.facts(next(p for p in nohead["prs"] if p["number"] == 107), nohead, d.People(PEOPLE))
check(f["approved_by_reviewer"] == [] and f["approved_stale"] == ["BOB"], "A7: no head read and no review commit is no approval of the head")
for what, fn in [("a draft", lambda d0: d0.update(status="draft")), ("someone else's", lambda d0: d0.update(owners=["ALI"])),
                 ("an accepted (unsigned)", lambda d0: d0.update(status="accepted")), ("a page of unknown status", lambda d0: d0.pop("status"))]:
    r = row("ALI", 107, mutate(107, lambda p, s, n: fn(s["docs"][n][0])))
    check(r["id"] == "A7" and r["todo"] == "Ask Claude to check what the approval covers: `/km pr 107`." and "--by" not in r["detail"]
          and r["line"] == "BOB approved the latest commit, but no sign-off is recorded"
          and r["detail"] == "No page in review here is theirs. `/km pr` records a sign-off only for a page the approval covers.",
          f"A7 on {what} page: /km pr, no --by ({r['todo']})")
    r = row("ALI", 129, mutate(129, lambda p, s, n: fn(s["docs"][n][0])))
    check(r["line"] == "BOB approved an older commit, but no sign-off is recorded" and "--by" not in r["todo"] + r["detail"]
          and r["todo"] == "Ask Claude to check the approval: `/km pr 129`. If it no longer covers a page, ask BOB to approve again." and r["detail"].startswith("No page in review here is theirs."),
          f"... and an older approval of {what} page says so and goes to /km pr ({r['todo']})")
two = mutate(107, lambda p, s, n: (s["docs"][n].append({**s["docs"][n][0], "path": "plant/page-1.md", "owners": ["CAR"]}),
                                   p["latestReviews"]["nodes"].append({"author": {"__typename": "User", "login": "carol"}, "authorAssociation": "MEMBER",
                                                                        "state": "APPROVED", "submittedAt": "2031-03-04T11:00:00Z", "commit": {"oid": p["headRefOid"]}})))
r = row("ALI", 107, two)
check(r["line"].startswith("BOB, CAR approved the latest commit") and r["todo"].endswith(
      "It runs `km approve plant/page-0.md --by BOB`, `km approve plant/page-1.md --by CAR`."), f"A7: each approver on the page they own ({r['todo']})")
signed = mutate(129, lambda p, s, n: (s["docs"][n][0].update(signed=True), s["docs"][n].append({**s["docs"][n][0], "path": "plant/page-1.md", "signed": False, "owners": ["ALI"]})))
check(row("ALI", 129, signed)["todo"] .startswith("Ask Claude to check the approval: `/km pr 129`."),
      "A7: once the approver's page is signed (a new head), an older approval goes to /km pr, not straight to approve again")
for n, at in ((127, "@mallory"), (128, "@car")):
    r = row("ALI", n)
    check(r["id"] == "A7" and "km approve" not in r["todo"] + r["detail"] and "--by" not in r["todo"] + r["detail"]
          and r["line"] == f"{at} approved, but is not in the people map" and r["detail"] == "An approval from a login outside the people map is no sign-off.", f"#{n}: an unmapped approver is {at}, no --by ({r})")
    f = d.facts(next(p for p in SNAP["prs"] if p["number"] == n), SNAP, d.People(PEOPLE))
    check(f["approved_by_reviewer"] == [] and f["approved_not_counted"] == [at], f"#{n}: {at} is not counted as an approval")
check("CAR" not in row("ALI", 128)["line"] + row("ALI", 128)["todo"], "a login that looks like initials is never shown as them")
two_out = mutate(127, lambda p, s, n: p["latestReviews"]["nodes"].append({**p["latestReviews"]["nodes"][0], "author": {"__typename": "User", "login": "zed"}}))
check(row("ALI", 127, two_out)["line"] == "@mallory, @zed approved, but are not in the people map", f"A7: two outsiders take 'are' ({row('ALI', 127, two_out)['line']})")
member = mutate(127, lambda p, s, n: p["latestReviews"]["nodes"][0].update(authorAssociation="MEMBER"))
check("--by" not in row("ALI", 127, member)["todo"], "with a people map, an unmapped member's approval is not counted either")
both = mutate(107, lambda p, s, n: p["latestReviews"]["nodes"].append(
    {"author": {"__typename": "User", "login": "mallory"}, "authorAssociation": "NONE", "state": "APPROVED", "submittedAt": "2031-03-04T11:00:00Z",
     "commit": {"oid": p["headRefOid"]}}))
r = row("ALI", 107, both)
check(r["todo"].endswith("--by BOB`.") and r["detail"] == COVERS + " @mallory approved too, but is not in the people map: no sign-off." and "mallory" not in r["line"],
      "a mapped and an unmapped approval: --by the mapped initials, the other named as @login")
mixed = mutate(107, lambda p, s, n: (s["docs"][n].append({**s["docs"][n][0], "path": "plant/page-1.md", "owners": ["CAR"]}),
                                     p["latestReviews"]["nodes"].append({"author": {"__typename": "User", "login": "carol"}, "authorAssociation": "MEMBER",
                                                                          "state": "APPROVED", "submittedAt": "2031-03-02T11:00:00Z", "commit": {"oid": "9" * 40}})))
r = row("ALI", 107, mixed)
check(r["line"] == "BOB approved the latest commit, but the sign-off is not recorded yet"
      and r["detail"] == COVERS + " CAR approved an older commit, which does not cover plant/page-1.md."
      and r["todo"].endswith("It runs `km approve plant/page-0.md --by BOB`."),
      f"A7: a fresh and an older approval, each on a page its approver owns: --by only for the fresh one, the older named in the line ({r})")
carol_head = lambda p: p["latestReviews"]["nodes"].append({"author": {"__typename": "User", "login": "carol"}, "authorAssociation": "MEMBER",
                                                            "state": "APPROVED", "submittedAt": "2031-03-04T11:00:00Z", "commit": {"oid": p["headRefOid"]}})
both_own = mutate(107, lambda p, s, n: (s["docs"][n][0].update(owners=["BOB", "CAR"]), carol_head(p)))
r = row("ALI", 107, both_own)
check(r["line"].startswith("BOB, CAR approved the latest commit") and r["todo"].endswith("It runs `km approve plant/page-0.md --by BOB`."),
      f"A7: two owners of one page who both approved: one km approve for the page ({r['todo']})")
two_pages = mutate(107, lambda p, s, n: s["docs"][n].append({**s["docs"][n][0], "path": "plant/page-1.md"}))
check(row("ALI", 107, two_pages)["todo"].endswith("It runs `km approve plant/page-0.md plant/page-1.md --by BOB`."),
      "A7: one approver's pages go into one km approve (gated together)")
def again(at, actor="alice"):     # bob requested again on #129 at AT, by ACTOR (the approval was on 03-04, the push on 03-05)
    def fn(p, s, n):
        p["reviewRequests"]["nodes"].append({"requestedReviewer": {"__typename": "User", "login": "bob"}})
        p["timelineItems"]["nodes"].append({"__typename": "ReviewRequestedEvent", "createdAt": at, "actor": {"__typename": "User", "login": actor},
                                            "requestedReviewer": {"__typename": "User", "login": "bob"}})
    return fn
s = mutate(129, again("2031-03-06T08:00:00Z"))
r = row("ALI", 129, s)
check(r["id"] == "W1" and r["group"] == "wait" and not any("approve" in x for x in r["also"]) and rid("BOB", 129, s) == "R1",
      f"an older approval, the author pushed and asked the approver again: the author waits (W1), the approver's turn (R1), one turn ({r['id']}, {r['also']})")
s = mutate(132, lambda p, s, n: (s.pop("review_pages"), again("2031-03-06T08:00:00Z")(p, s, n)))
check(rid("ALI", 132, s) == "W1", "... also where the content was not compared")
def no_longer_requested(p, s, n):
    again("2031-03-06T08:00:00Z")(p, s, n)
    p["reviewRequests"]["nodes"].clear()
check(rid("ALI", 129, mutate(129, no_longer_requested)) == "A7", "... but not once the request is gone again: A7 stays")
def two_stale(p, s, n):     # bob and carol approved an older commit of page-0, both own it; only carol was asked again
    s["docs"][n][0]["owners"] = ["BOB", "CAR"]
    p["latestReviews"]["nodes"].append({"author": {"__typename": "User", "login": "carol"}, "authorAssociation": "MEMBER", "state": "APPROVED",
                                        "submittedAt": "2031-03-04T11:00:00Z", "commit": {"oid": "9" * 40}})
    again("2031-03-06T08:00:00Z")(p, s, n)
    p["reviewRequests"]["nodes"][-1]["requestedReviewer"]["login"] = "carol"
    p["timelineItems"]["nodes"][-1]["requestedReviewer"]["login"] = "carol"
r = row("ALI", 129, mutate(129, two_stale))
check(r["id"] == "A7" and r["line"].startswith("BOB, CAR approved an older commit") and r["todo"].startswith("Ask BOB to approve again")
      and "CAR" not in r["todo"], f"A7: of two approvers to ask again, the todo names only the one not asked again yet ({r['todo']})")
for what, fn in (("before the push", again("2031-03-04T12:00:00Z")), ("by a bot", again("2031-03-06T08:00:00Z", "review-helper[bot]"))):
    check(rid("ALI", 129, mutate(129, fn)) == "A7", f"... but not asked again {what}: A7 stays")
K132 = f"{9132:040x}"
def page1(p, s, n, owners=("BOB",), then=True):     # a second page in review on #132, the same (THEN) at the approval's commit or not
    s["docs"][n].append({**s["docs"][n][0], "path": "plant/page-1.md", "owners": list(owners)})
    s["review_pages"][f"{K132}:plant/page-1.md"] = {**s["review_pages"][f"{K132}:plant/page-0.md"], "owners": list(owners),
                                                  **({} if then else {"digest": "0badc0de0badc0de"})}
r = row("ALI", 132, mutate(132, lambda p, s, n: page1(p, s, n, then=False)))
check(r["line"] == "BOB approved an older commit with the same content, but the sign-off is not recorded yet"
      and r["detail"] == COVERS + " BOB approved an older commit, which does not cover plant/page-1.md." and r["todo"].endswith("`km approve plant/page-0.md --by BOB`."),
      f"A7: one approver, one page the same and one changed: the line names the page the approval does not cover ({r['line']})")
fresh_car = lambda p: p["latestReviews"]["nodes"].append({"author": {"__typename": "User", "login": "carol"}, "authorAssociation": "MEMBER",
                                                          "state": "APPROVED", "submittedAt": "2031-03-06T11:00:00Z", "commit": {"oid": p["headRefOid"]}})
r = row("ALI", 132, mutate(132, lambda p, s, n: (s["docs"][n][0].update(owners=["BOB", "CAR"]), fresh_car(p))))
check(r["todo"].endswith("It runs `km approve plant/page-0.md --by CAR`.") and "does not cover" not in r["line"] + (r.get("detail") or ""),
      f"A7: a page two owners approved goes to the approval of the head first, and the older one is not asked again ({r['todo']})")
r = row("ALI", 129, mutate(129, lambda p, s, n: (s["docs"][n][0].update(owners=["BOB", "CAR"]), fresh_car(p))))
check("does not cover" not in r["line"] + (r.get("detail") or "") and "approve again" not in r["todo"],
      f"A7: an older approval of a page another approval covers asks nobody again ({r['line']})")
r = row("ALI", 107, mutate(107, lambda p, s, n: s["docs"][n][0].update(path="plant/a b;c.md")))
check(r["todo"].endswith("It runs `km approve 'plant/a b;c.md' --by BOB`."), f"A7: a path in the command is quoted for the shell ({r['todo']})")
owned = mutate(107, lambda p, s, n: (s["docs"][n][0].update(owners=["ALI"]), s["docs"][n].append({**s["docs"][n][0], "path": "plant/page-1.md", "owners": ["BOB"]})))
check(row("ALI", 107, owned)["todo"].endswith("It runs `km approve plant/page-1.md --by BOB`."), "A7 names only the open page the approver owns")
nomap = lambda s, n: d.build(s, "alice", {}, [], own_pages=False)["turn"]
r = next(x for x in nomap(SNAP, 127) if x["number"] == 127)
check("--by" not in r["todo"] + (r.get("detail") or "") and r["line"].startswith("@mallory approved, but is not in"), "no people map: an outsider (NONE) is not counted")
r = next(x for x in nomap(member, 127) if x["number"] == 127)
check(r["line"] == "@mallory approved the latest commit, but no sign-off is recorded" and r["detail"].startswith("No people map gives the initials.")
      and "--by" not in r["todo"] + r["detail"] and "`/km pr 127`" in r["todo"],
      "no people map: a member's approval counts, goes to /km pr, and km approve gets no login as initials")
r = next(x for x in d.build(SNAP, "ALI", {"alice": "ALI"}, [], roster=False)["turn"] if x["number"] == 107)
check(r["line"].startswith("@bob approved the latest commit, but no sign-off") and r["detail"].startswith("No people map") and "/km pr 107" in r["todo"]
      and "--by" not in r["todo"] + r["detail"],
      "only the viewer's own initials (no roster): the association fallback still applies")
r = next(x for x in nomap(SNAP, 129) if x["number"] == 129)
check(r["line"] == "@bob approved an older commit, but no sign-off is recorded" and r["detail"] == "No people map gives the initials."
      and r["todo"].endswith("ask @bob to approve again."),
      "no people map: a member's approval of an older commit asks again")
check("--by" not in next(x for x in nomap(mutate(127, lambda p, s, n: p["latestReviews"]["nodes"][0].pop("authorAssociation")), 127)
                         if x["number"] == 127)["todo"], "no people map and no authorAssociation (an older snapshot): not counted")
evil = mutate(127, lambda p, s, n: p["latestReviews"]["nodes"][0]["author"].update(login='<b>x"y`z'))
h = d.render(d.build(evil, "ALI", PEOPLE, []), "brain")
check("<b>x" not in h and "&lt;b&gt;x&quot;y" in h, "an approver's login is escaped on the page")
gone("ALI", 108, "W1", lambda p, s, n: p["reviewRequests"]["nodes"].clear(), "a pending request")
gone("ALI", 109, "A8", lambda p, s, n: p.update(mergeable="MERGEABLE"), "an index-only conflict")
gone("ALI", 110, "A9", lambda p, s, n: s["runs"].update({n: [{"name": "ci", "status": "completed", "conclusion": "action_required"}]}), "no ci run")
gone("ALI", 111, "W2", lambda p, s, n: p["labels"]["nodes"].clear(), "the km:ready label")
gone("ALI", 112, "W3", lambda p, s, n: s["runs"].update({n: []}), "a run waiting for approval")
gone("BOB", 108, "R1", lambda p, s, n: p["reviewRequests"]["nodes"].clear(), "the request to the viewer")
gone("BOB", 115, "R2", lambda p, s, n: p["reviewThreads"]["nodes"][0]["last"]["nodes"][0]["author"].update(login="bob"), "an answer by someone else")
gone("BOB", 114, "R3", lambda p, s, n: s["docs"][n][0].update(owners=["CAR"]), "the viewer owning a changed page")
gone("BOB", 103, "W4", lambda p, s, n: p["reviewThreads"]["nodes"][0].update(isResolved=True), "the viewer's open thread")
gone("DAV", 111, "M1", ci("FAILURE"), "a passing check")
gone("DAV", 112, "M2", lambda p, s, n: s["runs"].update({n: []}), "a waiting run")
check(rid("BOB", 103, mutate(103, lambda p, s, n: p["reviewThreads"]["nodes"][0]["last"]["nodes"][0]["author"].update(login="alice"))) == "R2",
      "W4 gives way to R2 once the author answered")
label_by_bob = mutate(111, lambda p, s, n: s["docs"][n][0].update(level="human"))
check(rid("DAV", 111, label_by_bob) == "M1", "a label another person applied counts whatever the levels")
check(row("DAV", 111)["todo"] == 'Check the points below, then press "Rebase and merge".'
      and row("DAV", 111)["detail"] == "Neither this page nor `km ready` checks these points. Look for open change requests and for "
      "unsigned pages that need a person. Look for a push after the label that moved the `Last reviewed:` line.",
      "M1 asks for a last look: neither this row nor km ready checks these")
check(rid("DAV", 111, mutate(111, lambda p, s, n: p.update(headRefOid="9" * 40))) != "M1",
      "M1: a push after the label that left the Last reviewed: line behind drops the row, as its todo says")
check(rid("DAV", 111, mutate(111, lambda p, s, n: p.update(body=(p.get("body") or "") + "\nLast reviewed: pending"))) != "M1",
      "M1: a `Last reviewed:` line after the one naming the head, which names none, drops the row as km automerge reads it")

# --- km:ready set by the author, a bot or an app: km ready decides, never "Ready to merge" -------------
def self_label(fn):
    def go(p, s, n):
        fn(p["timelineItems"]["nodes"][0]["actor"])
    return go

for what, fn in [("its author", lambda a: None), ("its author, in other case", lambda a: a.update(login="Alice")),
                 ("a bot", lambda a: a.update(login="helper[bot]", __typename="Bot")),
                 ("an app's bot account", lambda a: a.update(login="some-app", __typename="Bot")),
                 ("a deleted account", lambda a: a.update(login="ghost")), ("nobody known", lambda a: a.update(login=None))]:
    s = mutate(126, self_label(fn))
    r_dav, r_ali = row("DAV", 126, s), row("ALI", 126, s)
    check(r_dav["id"] == "M3" and "Ready to merge" not in [r_dav["line"], *r_dav["also"]] and not r_dav["todo"].startswith("Merge (rebase) once")
          and "km ready o/brain 126" in r_dav["todo"], f"km:ready set by {what}: the maintainer runs km ready, no Ready to merge")
    check(r_ali["id"] == "W2" and r_ali["line"] == "Labelled ready: waits for a maintainer to check the label" and "`km ready`" in r_ali["detail"]
          and any("ready label" in x for x in r_ali["notes"]), f"... and the author's row says km ready decides ({what}: {r_ali['notes']})")
# the self-promotion case: a doc that was `approval: human` at the base is `ai` at the head; the page reads
# only the head, so its own label never makes it Ready to merge
promo = mutate(126, lambda p, s, n: s["docs"][n][0].update(level="ai"))
check(rid("DAV", 126, promo) == "M3" and "Ready to merge" not in d.render(page("DAV", promo), "brain").split("#126")[1].split("</div>")[0],
      "a self-labelled pull request whose pages read ai at the head is not Ready to merge")
check(not any("ready label" in x for x in row("ALI", 111)["notes"]) and "detail" not in row("ALI", 111),
      "... and a label another person set has no such chip, and no detail on the default branch")
gone("DAV", 126, "M3", lambda p, s, n: p["labels"]["nodes"].clear(), "the label")
gone("DAV", 126, "M3", lambda p, s, n: p.update(baseRefName="other"), "the default branch as base")

# --- the maintainer's own pull request: the merge or the approval is theirs ---------------------------
own = mutate(111, lambda p, s, n: p["author"].update(login="dave"))
check(rid("DAV", 111, own) == "M1", "the maintainer's own ready pull request is theirs to merge")
check(rid("DAV", 111, mutate(111, lambda p, s, n: (p["author"].update(login="dave"), p.update(baseRefName="other")))) == "W2",
      "... only onto the default branch, as every M1")
own126 = mutate(126, lambda p, s, n: (p["author"].update(login="dave"), p["timelineItems"]["nodes"][0]["actor"].update(login="dave")))
check(rid("DAV", 126, own126) == "M3", "the maintainer's own label on their own pull request: km ready decides")
own119 = mutate(112, lambda p, s, n: p["author"].update(login="dave"))
check(rid("DAV", 112, own119) == "M2", "the maintainer's own pull request waiting for approval: theirs to approve")
ctl = mutate(119, lambda p, s, n: p["author"].update(login="dave"))
r = row("DAV", 119, ctl)
check((r["id"], r["kind"]) == ("M2", "start_ci") and "maintainer must" not in r["todo"] and "Ask a maintainer" not in r["todo"]
      and (rid("ALI", 119), row("ALI", 119)["kind"]) == ("A9", "ask_maintainer"),
      f"the maintainer's own pull request that changes a control file: theirs to start, not to ask a maintainer ({r['id']} {r['kind']})")
r = row("DAV", 119, mutate(119, lambda p, s, n: (p["author"].update(login="dave"), p.update(body=""))))
check(r["id"] == "A5" and "No check result for your last push" in r["also"],
      f"... while a rule before A9 still leads the maintainer's own row, with A9 as a chip ({r['id']}, {r['also']})")
def wf(p, s, n):
    s["files"][n].append({"filename": ".github/workflows/y.yml", "previous_filename": None, "status": "modified", "sha": "e" * 40})
theirs, mine = mutate(112, wf), mutate(112, lambda p, s, n: (wf(p, s, n), p["author"].update(login="dave")))
check((row("DAV", 112, mine)["line"], row("DAV", 112, mine)["todo"], row("DAV", 112, mine)["detail"])
      == (row("DAV", 112, theirs)["line"], row("DAV", 112, theirs)["todo"], row("DAV", 112, theirs)["detail"])
      and ".github/workflows/y.yml" in row("DAV", 112, mine)["detail"] and "outside" not in str(row("DAV", 112, mine)).lower(),
      "... with the same text as on anyone's, naming the control file, never calling it an outside change")
check(rid("DAV", 111, mutate(111, lambda p, s, n: p.update(baseRefName="other"))) != "M1", "M1 needs the default branch as base")

# --- guards each rule keeps --------------------------------------------------------------------------
for st in ("superseded", "obsolete"):
    gone("ALI", 106, "A6", lambda p, s, n, st=st: s["docs"][n][0].update(status=st), f"a page that is not {st}")
unknown_merge = mutate(110, lambda p, s, n: p.update(mergeable="UNKNOWN"))
r = row("ALI", 110, unknown_merge)
check(r is None or "No check result" not in " ".join([r["line"], *r["also"]]), "A9 waits until GitHub knows there is no conflict")
gone("BOB", 114, "R3", lambda p, s, n: p["comments"]["nodes"].append(
    {"author": {"__typename": "User", "login": "bob"}, "createdAt": "2031-03-09T10:00:00Z", "url": "https://github.com/o/brain/pull/114#c"}),
     "the owner not having taken part yet")
many = mutate(116, lambda p, s, n: (ci("FAILURE")(p, s, n), p.update(body="A change."), p["comments"]["nodes"].append(
    {"author": {"__typename": "User", "login": "carol"}, "createdAt": "2031-03-09T10:00:00Z", "url": "https://github.com/o/brain/pull/116#c"})))
r = row("ALI", 116, many)
check(r["id"] == "A2" and r["also"] == ["1 review comment is open", "New comment from CAR", "Not prepared for the merge yet"],
      f"at most three later matches become chips ({r['also']})")

# --- a login the people map lacks is named @login, never as bare letters -------------------------------
def line_of(viewer, n, snap=None, people=None, own=True):
    s = snap or SNAP
    p = d.build(s, viewer, PEOPLE if people is None else people, s["maintainers"], own_pages=own)
    return next(((r["line"], r["author"]) for g in ("turn", "wait") for r in p[g] if r["number"] == n), None)


def changes_by(login):
    def fn(p, s, n):
        p["reviewThreads"]["nodes"] = []
        p["latestReviews"]["nodes"] = [{"author": {"__typename": "User", "login": login}, "authorAssociation": "MEMBER",
                                        "state": "CHANGES_REQUESTED", "submittedAt": "2031-03-05T10:00:00Z"}]
    return fn


AB = {**PEOPLE, "abby": "AB"}
check(line_of("ALI", 103, mutate(103, changes_by("AB")), AB)[0] == "@AB requested changes",
      "A3: an unmapped login that looks like initials is named @AB")
check(line_of("ALI", 103, mutate(103, changes_by("abby")), AB)[0] == "AB requested changes", "A3: a mapped login keeps its initials")
check(line_of("ALI", 104)[0] == "New comment from BOB", "A4: a mapped commenter is named by initials")
NO_MAP: dict = {}
check(line_of("alice", 104, people=NO_MAP, own=False)[0] == "New comment from @bob", "A4: no people map, the commenter is @bob")
check(line_of("alice", 123, people=NO_MAP, own=False)[0] == "@bob replied to your review request",
      "A4 (answered): no people map, @bob")
check(line_of("alice", 108, people=NO_MAP, own=False)[0] == "Waits for a review from @bob for 2 days", "W1: no people map, @bob")
check(line_of("bob", 108, people=NO_MAP, own=False) == ("@alice asks for your review (2 days)", "@alice"),
      "R1 and the row's author: no people map, @alice")
check(line_of("bob", 103, people=NO_MAP, own=False)[0] == "Waits for @alice to reply to your comment", "W4: no people map, @alice")
check(line_of("bob", 123, people=NO_MAP, own=False)[0] == "Waits for @alice to reply to you", "W5: no people map, @alice")
h = d.render(d.build(SNAP, "bob", NO_MAP, [], own_pages=False), "brain")
check("by @alice" in h and "by alice" not in h, "the page names an unmapped author @alice")
lt = mutate(103, changes_by("a<b"))
check("@a&lt;b requested changes" in d.render(d.build(lt, "ALI", PEOPLE, []), "brain"), "an @login is escaped on the page")

# an unmapped login with the same letters as someone's initials is another person, in every rule
def author_is(login):
    return lambda p, s, n: p["author"].update(login=login)


def comment_by(*logins):
    def fn(p, s, n):
        p["comments"]["nodes"] += [{"author": {"__typename": "User", "login": lg}, "createdAt": f"2031-03-05T1{i + 1}:00:00Z",
                                    "url": f"https://github.com/o/brain/pull/{n}#issuecomment-{lg}"} for i, lg in enumerate(logins)]
    return fn


out_dav = mutate(104, author_is("DAV"))
r = row("DAV", 104, out_dav)
check(r is None or not r["yours"], f"a PR by the outsider DAV is not dave's own ({r})")
f = d.facts(next(p for p in out_dav["prs"] if p["number"] == 104), out_dav, d.People(PEOPLE))
check(f["author"] == "@DAV", f"the outsider DAV is compared and named as @DAV ({f['author']})")
own_only = d.build(out_dav, "DAV", {"dave": "DAV"}, [], roster=False)
check(not any(x["number"] == 104 and x["yours"] for g in ("turn", "wait") for x in own_only[g]),
      "only the viewer's own initials (no roster): the outsider DAV's PR is still not dave's")
dav_changes = mutate(103, lambda p, s, n: (author_is("DAV")(p, s, n), changes_by("dave")(p, s, n)))
f = d.facts(next(p for p in dav_changes["prs"] if p["number"] == 103), dav_changes, d.People(PEOPLE))
check(f["changes_requested"] == ["DAV"], f"dave's changes requested on the outsider DAV's PR count ({f['changes_requested']})")
check(line_of("DAV", 103, dav_changes, own=False) == ("DAV requested changes", "@DAV"),
      "the outsider DAV's own row (by login) is A3 'DAV requested changes'")
r = row("DAV", 103, dav_changes)
check(r is None or not r["yours"], "... and it is not on dave's page as his own")
line = lambda n, snap: (line_of("ALI", n, snap) or (None,))[0]     # None: the row is gone
ali_too = mutate(104, comment_by("ALI"))
check(line(104, ali_too) == "New comment from @ALI, BOB",
      "an outsider comment by ALI is not alice's activity: A4 stays and names @ALI")
one, two = mutate(104, comment_by("carol", "CAR")), mutate(104, comment_by("CAR", "carol"))
check(line(104, one) == line(104, two) == "New comment from @CAR, BOB, CAR",
      f"carol and the outsider CAR are two people, named the same in either order ({line(104, one)})")
check(line(104, mutate(104, comment_by("Carol"))) == "New comment from BOB, CAR",
      "a mapped login in another case is still its person, named by the initials")
team = mutate(108, lambda p, s, n: p["reviewRequests"]["nodes"].append({"requestedReviewer": {"__typename": "Team", "slug": "docs"}}))
check(line_of("ALI", 108, team)[0].startswith("Waits for a review from BOB, team:docs"), f"W1 names a team request as team:slug ({line_of('ALI', 108, team)[0]})")
erin = mutate(104, author_is("erin"))
check(next(x for x in d.build(erin, "erin", PEOPLE, [], own_pages=False)["turn"] if x["number"] == 104)["yours"],
      "with a people map, a viewer it lacks (by login) still has their own PR")
erin_draft = mutate(113, author_is("erin"))
check([x["number"] for x in d.build(erin_draft, "erin", PEOPLE, [], own_pages=False)["drafts"]] == [113],
      "with a people map, a viewer it lacks (by login) still has their own draft")
check([x["number"] for x in d.build(SNAP, "bob", NO_MAP, [], own_pages=False)["drafts"]] == [113],
      "no people map: the viewer (by login) has their own draft")
for v in ("Bob", "BOB"):
    p, q = d.build(SNAP, v, NO_MAP, [], own_pages=False), d.build(SNAP, "bob", NO_MAP, [], own_pages=False)
    check((p["turn"], p["wait"], p["drafts"]) == (q["turn"], q["wait"], q["drafts"]) and q["turn"] and q["drafts"],
          f"no people map: the viewer's login in another case ({v}) gets the same rows and draft")
check(next(x for x in d.build(erin, "ERIN", PEOPLE, [], own_pages=False)["turn"] if x["number"] == 104)["yours"],
      "with a people map, a viewer it lacks, by login in another case, still has their own PR")
check([x["number"] for x in d.build(erin_draft, "Erin", PEOPLE, [], own_pages=False)["drafts"]] == [113],
      "with a people map, a viewer it lacks, by login in another case, still has their own draft")
one, two = mutate(104, comment_by("Eve", "eve")), mutate(104, comment_by("eve", "Eve"))
check(line(104, one) == "New comment from @Eve, BOB" and line(104, two) == "New comment from @eve, BOB",
      f"one login in two cases is one person, named as first seen ({line(104, one)} / {line(104, two)})")
# no people map: a login is still @login, never the initials of a page's owner
bob_login = d.build(SNAP, "BOB", NO_MAP, [], own_pages=False)
check(not any(x["id"] == "R3" for x in bob_login["turn"]), "no people map: the login BOB does not own BOB's pages (no R3)")
check(rid("BOB", 114) == "R3", "... while the initials BOB do")

# maintainers: `maintainers:` (initials) only for a viewer with initials, KM_MAINTAINERS (logins) only for logins
def m_rows(viewer, people, maintainers, own=True, logins=False):
    p = d.build(SNAP, viewer, people, maintainers, own_pages=own, maintainer_logins=logins)
    return sorted(x["id"] for g in ("turn", "wait") for x in p[g] if x["id"].startswith("M"))


M_ALL = m_rows("DAV", PEOPLE, ["DAV"])
check(M_ALL and m_rows("DAV", PEOPLE, ["DAV"], own=False) == [], "maintainers: [DAV]: an outsider whose login is DAV is no maintainer")
check(m_rows("DAV", NO_MAP, ["DAV"], own=False) == [], "... nor without a people map")
XY = {**PEOPLE, "ab": "XY", "abby": "AB"}
check(m_rows("AB", XY, ["AB"]) == M_ALL and m_rows("XY", XY, ["AB"]) == [],
      "maintainers: [AB] are the initials AB, not the person whose login is ab")
check(m_rows("AB", {**PEOPLE, "abby": "AB"}, ["AB"], logins=True) == [] and m_rows("ab", PEOPLE, ["AB"], own=False, logins=True) == M_ALL,
      "KM_MAINTAINERS AB is the login ab in any case, not the person with initials AB")
check(m_rows("DAV", PEOPLE, ["Dave"], logins=True) == M_ALL and m_rows("dave", NO_MAP, ["DAVE"], own=False, logins=True) == M_ALL,
      "KM_MAINTAINERS: a mapped login is its person; without a map the signed-in login, in any case")

# --- the order of the rows -------------------------------------------------------------------------
def aged(ages: dict) -> dict:
    x = copy.deepcopy(SNAP)
    for p in x["prs"]:
        if p["number"] in ages:
            p["createdAt"] = ages[p["number"]]
    return x
old = aged({103: "2031-02-01T09:00:00Z", 101: "2031-03-10T09:00:00Z", 115: "2031-01-01T09:00:00Z", 114: "2031-01-01T09:00:00Z",
            117: "2031-02-01T09:00:00Z", 126: "2031-02-15T09:00:00Z", 119: "2031-01-01T09:00:00Z"})
check([r["number"] for r in page("ALI", old)["turn"]] == [114, 115, 119, 103, 102, 104, 105, 106, 107, 109, 110, 116, 118, 120, 121, 122, 123, 125, 127, 128, 129, 131, 132, 101],
      "your turn: someone waiting for you first, then the oldest, then by number")
check([r["number"] for r in page("ALI", old)["wait"]] == [117, 126, 108, 111, 112, 124, 130], "waiting on others: the oldest first, then by number")
check([r["number"] for r in page("BOB", old)["turn"]] == [115, 117, 108, 124, 125, 130, 114],
      "a request or an answer to you comes before an older page you own")
check([r["id"] for r in page("DAV", old)["turn"]] == ["M2", "M3", "M1", "M2"], "the maintainer's rows: the oldest first")

# --- your pages: the status and the 30-day edge -------------------------------------------------------
def pages_of(**changes) -> list:
    x = copy.deepcopy(SNAP)
    x["pages"][0].update(changes)        # plant/overdue.md, bob's
    return [(r["id"], r["path"]) for r in page("BOB", x)["pages"] if r["path"] == "plant/overdue.md"]
check(pages_of(status="review") == [("D3", "plant/overdue.md")] and pages_of(status="draft") == [("D5", "plant/overdue.md")]
      and pages_of(status="superseded") == [], "a passed review_by is overdue only on a page in service")
check(pages_of(review_by="2031-04-13") == [("D2", "plant/overdue.md")] and pages_of(review_by="2031-04-14") == [],
      "due soon is within 30 days, and not on the 31st")
check(pages_of(review_by="2031-03-14") == [("D2", "plant/overdue.md")] and pages_of(review_by="2031-03-13") == [("D1", "plant/overdue.md")],
      "due today is not yet overdue")

# --- the request cap and the file list's cut-off, against a stand-in gh ---------------------------
class Ran:
    def __init__(self, out):
        self.returncode, self.stdout = 0, json.dumps(out).encode()
calls = []
real_gh = d.gh_run
d.gh_run = lambda *a, **k: (calls.append(a), Ran([]))[1]
api = d.Api(limit=2)
got = [api("api", "a"), api("api", "b"), api("api", "c")]
check(len(calls) == 2 and got == [[], [], None] and api.capped and api.count == 2, "the request cap holds: no call past it")
check(d.Api().limit == d.MAX_REQUESTS == 300, "a run is capped at 300 requests")
files = [{"filename": f"p/{i}.md", "status": "modified", "sha": "a" * 40} for i in range(100)]
d.gh_run = lambda *a, **k: (calls.append(a), Ran(files[:100]))[1]
check(d.read_files(d.Api(), "o/brain", 1) is None, "a file list of 100 (one full page) counts as not read")
d.gh_run = lambda *a, **k: (calls.append(a), Ran(files[:99]))[1]
check(len(d.read_files(d.Api(), "o/brain", 1)) == 99 and "per_page=100" in calls[-1][1], "99 files are read, from one page of 100")
d.gh_run = lambda *a, **k: (calls.append(a), Ran({"data": {"repository": {"c0": {"text": "---\ntitle: T\n---\nx\n", "isTruncated": False},
                                                                          "c1": None, "c2": {"text": "x", "isTruncated": True}}}}))[1]
asks = [("a" * 40, "p/0.md"), ("a" * 40, "p/1.md"), ("b" * 40, "p/0.md")]
got = d.read_at_commits(d.Api(), "o", "brain", asks)
check(got == {asks[0]: "---\ntitle: T\n---\nx\n", asks[1]: None} and 'c0:object(expression:"' + "a" * 40 + ':p/0.md")' in calls[-1][3],
      f"a page at an approval's commit: its text, None where the commit has no such file, left out where truncated ({got})")
d.gh_run = lambda *a, **k: None
check(d.read_at_commits(d.Api(), "o", "brain", asks) == {}, "... and nothing where the read failed: the comparison is unknown, never equal")
api = d.Api()
d.gh_run = lambda *a, **k: Ran({"data": {"repository": {}}})
d.read_at_commits(api, "o", "brain", [("a" * 40, f"p/{i}.md") for i in range(d.BLOB_BATCH * d.MAX_REVIEW_BATCHES + 1)])
check(api.count == d.MAX_REVIEW_BATCHES == 5, f"the pages at older approvals' commits take at most {d.MAX_REVIEW_BATCHES} requests ({api.count})")
asked = d.review_asks([p for p in SNAP["prs"] if p["number"] in (107, 129, 132, 127)], {int(k): v for k, v in SNAP["docs"].items()}, d.People(PEOPLE))
check(asked == [(f"{9129:040x}", "plant/page-0.md"), (f"{9132:040x}", "plant/page-0.md")],
      f"only approvals of an older commit, on pages in review at level human, are compared ({asked})")
outsiders = copy.deepcopy(next(p for p in SNAP["prs"] if p["number"] == 132))
outsiders["latestReviews"]["nodes"] = [{"author": {"__typename": "User", "login": f"out{i}"}, "authorAssociation": "NONE", "state": "APPROVED",
                                        "commit": {"oid": f"{i:040x}"}} for i in range(1, 30)] + \
    [{"author": {"__typename": "Bot", "login": "x[bot]"}, "state": "APPROVED", "commit": {"oid": "f" * 40}}]
check(d.review_asks([outsiders], {132: SNAP["docs"]["132"]}, d.People(PEOPLE)) == [] == d.review_asks([outsiders], {132: SNAP["docs"]["132"]}, d.People({})),
      "approvals A7 does not count (outsiders, a bot) ask for no page at their commit: they cannot push a counted one out")
# collect reads the page at the older approval's commit and keeps its digest in the snapshot
PAGE = "---\ntype: note\ntitle: T\naudience: internal\napproval: human\nowner: BOB\nstatus: review\n---\nbody\n"
pr132 = copy.deepcopy(next(p for p in SNAP["prs"] if p["number"] == 132))
real = d.read_prs, d.read_files, d.read_blobs, d.local_pages
d.local_pages = lambda: ([], [])
d.read_prs = lambda api, o, n: ({"defaultBranchRef": {"name": "main", "target": {"oid": "0" * 40}}}, [pr132], False)
d.read_files = lambda api, repo, n: [{"filename": "plant/page-0.md", "previous_filename": None, "status": "modified", "sha": "e" * 40}]
d.read_blobs = lambda api, o, n, shas: {"e" * 40: PAGE}
for at_review, want in ((PAGE.replace("status: review", "status: review\nreviewed_by: x\ntags: [a]"), "--by BOB"),
                        (PAGE.replace("body", "body 2"), "approve again"),
                        (PAGE.replace("owner: BOB\nstatus: review", "owner: ALI\nstatus: draft"), "approve again"),
                        (PAGE.replace("owner: BOB", "owner: ALI"), "approve again"),
                        (PAGE.replace("status: review", "status: draft"), "approve again"),
                        (PAGE.replace("approval: human", "approval: ai"), "approve again"),
                        ("---\ntitle: &a [*a]\n---\nbody\n", "/km pr 132")):
    d.gh_run = lambda *a, **k: Ran({"data": {"repository": {"c0": {"text": at_review, "isTruncated": False}}}}) if "c0:object" in " ".join(a) else None
    live = d.collect(Path(os.environ["KM_ROOT"]), "o/brain", d.t(SNAP["now"]))
    live["today"] = SNAP["today"]
    r = next(x for x in d.build(live, "ALI", PEOPLE, [])["turn"] if x["number"] == 132)
    kept = [] if "&a" in at_review else [f"{9132:040x}:plant/page-0.md"]       # a page with an alias at that commit is not read
    check(list(live["review_pages"]) == kept and want in r["todo"] and d.snapshot_problem(live) == "",
          f"a live read compares the page at the approval's commit with the head: {want} ({r['todo']})")
# an alias bomb (nested YAML aliases, 10 references a level) expands without end when a field is turned
# into text, which raises nothing and no alarm interrupts: refused before parsing, checked in a child
# process with a 20 s timeout
import subprocess  # noqa: E402
BOMB = "---\ntype: note\ntitle: T\nx0: &a0 [y]\n" + "".join(f"x{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 10)}]\n" for i in range(1, 12)) + \
    "owner: *a11\nstatus: review\n---\nbody\n"
probe = ("import json, sys; from km import common as c, dashboard as d; b, p = json.load(sys.stdin); has = lambda x: c.frontmatter_problem(x) is not None; "
         "print(json.dumps([d.safe_facts(b), d.page_then(b), has(b), has(p), has(\"---\\na: '*b'\\n---\\n*x* body\\n\")]))")
try:
    out = subprocess.run([sys.executable, "-c", probe], input=json.dumps([BOMB, PAGE]), capture_output=True, text=True, timeout=20)
    got = json.loads(out.stdout or "null") or out.stderr[-300:]
except subprocess.TimeoutExpired:
    got = "hang"
check(got == [None, {}, True, False, False] and len(BOMB) < 1000,
      f"a frontmatter with a YAML alias from a pull request is not read, at once; a '*' in a string or the body is no alias ({got})")
# the guard scans the very block the parsers read: a frontmatter that closes on "---x" (common._FM ends the
# block at the first "\n---"), or one with a BOM and CRLF line ends, cannot slip an alias past it
for what, v in (("closed by ---x", BOMB.replace("\n---\nbody", "\n---x\nbody")), ("a BOM and CRLF", "\ufeff" + BOMB.replace("\n", "\r\n")),
                ("closed by --- and trailing blanks", BOMB.replace("\n---\nbody", "\n---  \nbody"))):
    try:
        out = subprocess.run([sys.executable, "-c", "import json, sys; from km import dashboard as d; print(json.dumps(d.safe_facts(sys.stdin.read())))"],
                             input=v, capture_output=True, text=True, timeout=20, encoding="utf-8")
        got = json.loads(out.stdout or '"none"')
    except subprocess.TimeoutExpired:
        got = "hang"
    check(got is None, f"an alias bomb in a frontmatter {what} is refused too ({got})")
# a deep nesting costs at most MAX_DEPTH levels of the scan: 60 KB of nested brackets (under MAX_BLOCK)
# is refused at once; a block past MAX_BLOCK is refused unread
import time  # noqa: E402
for what, v, limit in (("60 KB of nested brackets", "---\ntitle: " + "[" * 30000 + "]" * 30000 + "\n---\nbody\n", 2.0),
                       ("a block past MAX_BLOCK", "---\ntitle: T\nnote: " + "x" * (common.MAX_BLOCK + 10) + "\n---\nbody\n", 2.0),
                       ("MAX_DEPTH + 1 levels, the mapping counted", "---\ntitle: " + "[" * 20 + "]" * 20 + "\n---\nbody\n", 2.0)):
    t0 = time.monotonic()
    try:
        out = subprocess.run([sys.executable, "-c", "import json, sys; from km import dashboard as d; print(json.dumps(d.safe_facts(sys.stdin.read())))"],
                             input=v, capture_output=True, text=True, timeout=30, encoding="utf-8")
        got = json.loads(out.stdout or '"none"')
    except subprocess.TimeoutExpired:
        got = "hang"
    took = time.monotonic() - t0
    check(got is None and took < limit, f"{what} in a frontmatter from a pull request is not read, at once ({got}, {took:.2f} s)")
check(d.safe_facts("---\ntitle: " + "[" * 19 + "]" * 19 + "\n---\nbody\n") is not None and d.safe_facts(PAGE)["read"],
      "a nesting of MAX_DEPTH levels and a plain page are still read")
wide = "---\ntitle: T\nowner: [" + ", ".join(["[BOB]"] * 25) + "]\n" + "".join(f"x{i}: {{a: [1]}}\n" for i in range(25)) + "---\nbody\n"
check(d.safe_facts("---\ntitle: &t T\nowner: *t\n---\nbody\n") is None and d.safe_facts("---\nx: &t {a: 1}\n<<: *t\n---\nbody\n") is None,
      "a page from a pull request with any YAML alias is not read, a harmless one and a merge key too")
check(d.safe_facts(wide) is not None, "a block with 50 sibling collections at depth 2 and 3 is still read: the depth counts nesting, not collections")
big = PAGE + "x" * common.MAX_TEXT
check(d.safe_facts(big) is None and common.frontmatter_problem(big) == f"a doc over {common.MAX_TEXT} bytes",
      "a page from a pull request over MAX_TEXT, its frontmatter small, is not read")
# the local checkout ("Your pages", D4): nested aliases in owner or title are not read and named in a
# note, at once (a child process with a timeout); a merge key (<<: *a) is still read there
brain = Path(tempfile.mkdtemp())
(brain / "plant").mkdir()
bomb = "  - &a0 [x]\n" + "".join(f"  - &a{i} [{', '.join([f'*a{i - 1}'] * 10)}]\n" for i in range(1, 13))
(brain / "plant" / "own.md").write_text(f"---\ntype: note\ntitle: O\nstatus: review\nowner:\n{bomb}---\nbody\n", encoding="utf-8")
(brain / "plant" / "title.md").write_text(f"---\ntype: note\ntitle:\n{bomb}status: review\nowner: BOB\n---\nbody\n", encoding="utf-8")
(brain / "plant" / "yv.md").write_text("---\ntype: note\ntitle: Y\nstatus: review\nowner: !!bool maybe\n---\nbody\n", encoding="utf-8")
(brain / "plant" / "hex.md").write_text(f"---\ntype: note\ntitle: 0x{'F' * 6000}\nstatus: review\nowner: BOB\n---\nbody\n", encoding="utf-8")
(brain / "plant" / "merged.md").write_text("---\nx-o: &o {owner: BOB}\n<<: *o\ntype: note\ntitle: M\nstatus: review\n---\nbody\n", encoding="utf-8")
subprocess.run(["git", "init", "-q", str(brain)], check=True)
subprocess.run(["git", "-C", str(brain), "add", "-A"], check=True)
try:
    out = subprocess.run([sys.executable, "-c", "import json; from km import dashboard as d; print(json.dumps(d.local_pages()))"],
                         capture_output=True, text=True, timeout=20, env={**os.environ, "KM_ROOT": str(brain)})
    got = json.loads(out.stdout or "null") or out.stderr[-300:]
except subprocess.TimeoutExpired:
    got = "hang"
check(isinstance(got, list) and [(p["path"], p["owners"]) for p in got[0]] == [("plant/merged.md", ["BOB"])] and got[1] == ["plant/hex.md", "plant/own.md", "plant/title.md", "plant/yv.md"],
      f"the local read: nested aliases in owner or title, a value YAML cannot build or a 6000-digit integer are not read, at once, "
      f"and named; a merge key's owner is read ({got})")
# a crafted frontmatter in any pull request marks that page not read; it never stops the run
d.read_files = lambda api, repo, n: [{"filename": f"plant/page-{i}.md", "previous_filename": None, "status": "modified", "sha": f"{i:040x}"}
                                     for i in range(3)]
d.read_blobs = lambda api, o, n, shas: {f"{0:040x}": "---\ntitle: &a [*a]\nevidence: &b {k: *b}\n---\nbody\n",
                                        f"{1:040x}": "---\ntitle: " + "[" * 3000 + "]" * 3000 + "\n---\nbody\n", f"{2:040x}": PAGE}
d.gh_run = lambda *a, **k: None
live = d.collect(Path(os.environ["KM_ROOT"]), "o/brain", d.t(SNAP["now"]))
got = [(x["path"], x["read"]) for x in live["docs"]["132"]]
r = next(x for x in d.build(live, "ALI", PEOPLE, [])["turn"] if x["number"] == 132)
check(got == [("plant/page-0.md", False), ("plant/page-1.md", False), ("plant/page-2.md", True)]
      and any("could not be read, marked not read: #132 plant/page-0.md, #132 plant/page-1.md" in x for x in live["notes"]) and "some pages not read" in r["notes"]
      and d.render(d.build(live, "ALI", PEOPLE, []), "brain"),
      f"a self-referencing alias or a frontmatter nested too deeply: that page not read (a note says so), the page still written ({got})")
many = copy.deepcopy(pr132)
many["latestReviews"]["nodes"] = [{"author": {"__typename": "User", "login": f"m{i}"}, "authorAssociation": "MEMBER", "state": "APPROVED",
                                   "commit": {"oid": f"{i:040x}"}} for i in range(1, 6)]
d.read_prs = lambda api, o, n: ({"defaultBranchRef": {"name": "main", "target": {"oid": "0" * 40}}}, [many], False)
d.read_files = lambda api, repo, n: [{"filename": f"plant/p{i}.md", "previous_filename": None, "status": "modified", "sha": "e" * 40} for i in range(41)]
d.read_blobs = lambda api, o, n, shas: {"e" * 40: PAGE}
live = d.collect(Path(os.environ["KM_ROOT"]), "o/brain", d.t(SNAP["now"]))
check(any("only 200 of 205 were compared (A7)" in x for x in live["notes"]), f"A7: a cut of the pages at older approvals' commits is named ({live['notes']})")
d.local_pages = lambda: ([{"path": f"plant/m{j}.md", "owners": ["BOB"], "open_mentions": list(range(1000 + 20 * j, 1020 + 20 * j))} for j in range(6)], [])
calls.clear()
d.gh_run = lambda *a, **k: (calls.append(a), None)[1]
live = d.collect(Path(os.environ["KM_ROOT"]), "o/brain", d.t(SNAP["now"]))
asked = [x for x in calls if "issueOrPullRequest" in " ".join(x)]
check(len(asked) == 2 and "n1099:" in asked[-1][3] and "n1100:" not in " ".join(asked[-1]) and any("only the first 100 were looked up" in x for x in live["notes"]),
      f"D4: 120 numbers: the first 100 are looked up in two requests, a note names the cut ({len(asked)})")
d.local_pages = lambda: ([], ["plant/own.md", "plant/title.md"])
live = d.collect(Path(os.environ["KM_ROOT"]), "o/brain", d.t(SNAP["now"]))
check("the frontmatter of 2 local pages could not be read, left out of Your pages: plant/own.md, plant/title.md" in live["notes"],
      f"local pages whose frontmatter is not read are named in a note ({live['notes']})")
d.read_prs, d.read_files, d.read_blobs, d.local_pages = real
d.gh_run = real_gh

# --- rule A: a requested reviewer who answered after the last push ----------------------------------
check(rid("BOB", 123) == "W5" and row("BOB", 123)["group"] == "wait" and row("BOB", 123)["line"] == "Waits for ALI to reply to you",
      "a requested reviewer who commented after the last push waits on the author")
check(rid("ALI", 123) == "A4" and row("ALI", 123)["line"] == "BOB replied to your review request"
      and not any(x.startswith("Waits for") for x in row("ALI", 123)["also"]), "... and the author's row says the reviewer answered, no W1")
check(rid("BOB", 124) == "R1" and row("BOB", 124)["line"] == "ALI asks for your review (3 days)",
      "a push after the comment gives the turn back; days count from the push, the later of push and request")
check(rid("BOB", 125) == "R1", "a request after the review gives the turn back")
check(row("ALI", 125)["also"] == ["Waits for a review from BOB for 5 days"], "W1 counts days from the later request")
r = row("ALI", 130)
check(r["id"] == "W1" and r["group"] == "wait" and not any("requested changes" in x for x in [r["line"], *r["also"]]) and rid("BOB", 130) == "R1",
      f"A3 after a push and a new request to the reviewer: the author waits (W1), the reviewer's turn (R1) ({r})")
gone("ALI", 130, "W1", lambda p, s, n: p["timelineItems"]["nodes"].pop(), "a request after the change request (else A3)")
check(rid("ALI", 130, mutate(130, lambda p, s, n: p["commits"]["nodes"][0]["commit"].update(committedDate="2031-03-04T10:00:00Z"))) == "A3",
      "asked again without a push after the change request: still A3")
check(rid("ALI", 130, mutate(130, lambda p, s, n: p["reviewRequests"]["nodes"].clear())) == "A3",
      "pushed but the reviewer not requested any more: still A3")
gone("BOB", 123, "W5", lambda p, s, n: p["comments"]["nodes"][0].update(createdAt="2031-03-01T08:00:00Z"), "a comment after the push")
gone("BOB", 123, "W5", lambda p, s, n: p["commits"]["nodes"][0]["commit"].update(committedDate="2031-03-07T10:00:00Z"), "the last push")
gone("BOB", 123, "W5", lambda p, s, n: p["comments"]["nodes"][0]["author"].update(login="carol"), "the viewer being the one who commented")
gone("BOB", 123, "W5", lambda p, s, n: p["timelineItems"]["nodes"].append(
    {"__typename": "HeadRefForcePushedEvent", "createdAt": "2031-03-07T10:00:00Z", "actor": {"__typename": "User", "login": "alice"}}),
     "a force-push after the comment")
gone("BOB", 123, "W5", lambda p, s, n: p["comments"]["nodes"].append(
    {"author": {"__typename": "User", "login": "alice"}, "createdAt": "2031-03-07T10:00:00Z", "url": "https://github.com/o/brain/pull/123#c"}),
     "the author's reply")
gone("ALI", 123, "A4", lambda p, s, n: p["commits"]["nodes"][0]["commit"].update(committedDate="2031-03-07T10:00:00Z"), "the reviewer's answer after the push")
by_review = mutate(123, lambda p, s, n: (p["comments"]["nodes"].clear(),
                                         p["reviews"]["nodes"].append({"author": {"__typename": "User", "login": "bob"}, "state": "COMMENTED",
                                                                       "submittedAt": "2031-03-06T10:00:00Z", "url": "https://github.com/o/brain/pull/123#r"})))
check(rid("BOB", 123, by_review) == "W5", "a review of any state answers too")
by_thread = mutate(123, lambda p, s, n: (p["comments"]["nodes"].clear(), p["reviewThreads"]["nodes"].append(
    {"isResolved": True, "first": {"nodes": [{"author": {"__typename": "User", "login": "bob"}, "createdAt": "2031-03-06T10:00:00Z", "url": "https://github.com/o/brain/pull/123#t"}]},
     "last": {"nodes": [{"author": {"__typename": "User", "login": "bob"}, "createdAt": "2031-03-06T10:00:00Z", "url": "https://github.com/o/brain/pull/123#t"}]}})))
check(rid("BOB", 123, by_thread) == "W5", "a review comment answers too")
def asked_again(actor):     # a request to bob after his comment on #123, made by ACTOR (None: no actor key, an older snapshot)
    def fn(p, s, n):
        e = {"__typename": "ReviewRequestedEvent", "createdAt": "2031-03-07T08:00:00Z", "requestedReviewer": {"__typename": "User", "login": "bob"}}
        if actor != "absent":
            e["actor"] = actor
        p["timelineItems"]["nodes"].append(e)
    return fn


for actor, want, what in (({"__typename": "Bot", "login": "review-helper"}, "W5", "a bot"),
                          ({"__typename": "Bot", "login": "some-app"}, "W5", "an app's bot account"),
                          ({"__typename": "User", "login": "mallory"}, "W5", "a login the people map lacks"),
                          (None, "W5", "an unknown actor (a deleted account)"),
                          ({"__typename": "User", "login": "Alice"}, "R1", "the author"),
                          ({"__typename": "User", "login": "carol"}, "R1", "a person in the people map"),
                          ("absent", "R1", "nobody saved (an older snapshot: as before)")):
    s = mutate(123, asked_again(actor))
    check(rid("BOB", 123, s) == want and row("ALI", 123, s)["line"].startswith("BOB replied" if want == "W5" else "New comment from BOB"),
          f"rule A: a new request after the answer, made by {what}: {'still waits on the author' if want == 'W5' else 'the reviewer turn again'} "
          f"(BOB {rid('BOB', 123, s)}, ALI {rid('ALI', 123, s)})")
bot_again = mutate(130, lambda p, s, n: p["timelineItems"]["nodes"][-1].update(actor={"__typename": "Bot", "login": "review-helper"}))
check(rid("ALI", 130, bot_again) == "A3", "A3: a request after the push made by a bot is no asking again: still A3")
check("ReviewRequestedEvent{createdAtactor{__typenamelogin}requestedReviewer" in "".join(d.QUERY.split()), "the query reads who made each review request")
by_bot = mutate(123, lambda p, s, n: p["comments"]["nodes"][0]["author"].update(login="helper[bot]", __typename="Bot"))
check(rid("BOB", 123, by_bot) == "R1", "a bot's comment answers nothing")

# --- your pages -----------------------------------------------------------------------------------
check([(x["id"], x["path"]) for x in bob["pages"]] == [
    ("D1", "plant/overdue.md"), ("D3", "plant/in-review-ai.md"), ("D3", "plant/in-review-human.md"),
    ("D2", "plant/soon.md"), ("D5", "plant/draft.md")], f"your pages: overdue, in review, due soon, drafts ({[x['path'] for x in bob['pages']]})")
check(bob["pages"][1]["todo"] == "Ask Claude to review it and sign it off: `/km review plant/in-review-ai.md`."
      and bob["pages"][2]["todo"] == "Ask a colleague to review it and sign it off." and "Claude" not in bob["pages"][2]["line"] + bob["pages"][2]["todo"],
      "D3 says who signs off by level")
check(not any(x["path"] == "plant/alices.md" for x in bob["pages"]), "another owner's page is not yours")
def day(today: str, now: str | None = None) -> dict:
    x = copy.deepcopy(SNAP)
    x["today"] = today
    if now:
        x["now"] = now
    return x
check(next(r for r in page("BOB", day("2031-02-28"))["pages"] if r["path"] == "plant/overdue.md")["id"] == "D2"
      and next(r for r in page("BOB", day("2031-03-02"))["pages"] if r["path"] == "plant/overdue.md")["id"] == "D1",
      "Your pages counts from the run's local date in the snapshot")
late = day("2031-03-02", "2031-03-01T23:30:00+00:00")
check(next(r for r in page("BOB", late)["pages"] if r["path"] == "plant/overdue.md")["id"] == "D1",
      "... a run east of UTC just after its midnight: the local date, not the UTC one")
old = copy.deepcopy(SNAP)
del old["today"]
import subprocess  # noqa: E402
probe = ("import datetime as dt; from km import dashboard as d; "
         "print(d.run_day({}, dt.datetime(2031, 3, 1, 11, 0, tzinfo=dt.timezone.utc)))")
for tz, want in (("AAA-14", "2031-03-02"), ("BBB12", "2031-02-28")):     # POSIX: UTC+14, UTC-12; at 11:00Z both differ from the UTC date
    got = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                         env={**os.environ, "TZ": tz, "PYTHONPATH": str(Path(d.__file__).parents[1])}).stdout.strip()
    check(got == want, f"a snapshot without the date: the local date here (TZ={tz}: {got})")
check(d.build(SNAP, "alice", {}, [], own_pages=False)["pages"] == [], "without initials the pages are not checked")
odd = copy.deepcopy(SNAP)
odd["default_branch"] = "feat/a b#1"
check(next(r for r in page("BOB", odd)["pages"] if r["path"] == "plant/overdue.md")["link"]
      == "https://github.com/o/brain/blob/feat/a%20b%231/plant/overdue.md", "the branch in a page link is URL-encoded, its slash kept")

# D4: a page that calls a pull request open which was merged or closed
for body, want in (("PR #12 open", [12]), ("#12 is still open.", [12]), ("pull request #12 (open)", [12]), ("#12 noch offen", [12]),
                   ("#12 ist offen", [12]), ("Open PR #12 waits", [12]), ("offene PR #12", [12]), ("#3 open, #4 OPEN", [3, 4]),
                   ("#12 opened the topic", []), ("#12 is not open", []), ("#12 offene Punkte", []), ("o/other#12 open", []),
                   ("https://x.example/page#12 open", []), ("see `#12 open`", []), ("```\n#12 open\n```\n", []),
                   ("&#12 open", []), ("##12 open", []), ("#0 open", []),
                   ("[#12 open](https://github.com/o/other/pull/12)", []), ("see #12\n\nOpen items follow", []), ("see #12\n## Open", []), ("see #12\n\nOpen. Next", []), ("the valve is open\nPR #12 fixed it", []),
                   ("- item\n\n  ```\n  #12 open\n  ```\n", []), ("```\n#12 open\n", []), ("text\n\n    #12 open\n", []),
                   ("``#12 open``", []), ("<!-- #12 open -->", []), ("#12 open questions", []), ("## #12 open points", []),
                   ("PR #12 open-sources the parser", []), ("to open PR #12 in the browser", []), ("please open PR #12 again", []),
                   ("the then-open PR #12 was merged", []), ("PR #12 (open until May, then merged)", []), ("Step #3 open the valve", []),
                   ("issue #12 open", []), ("#12 open and waiting", [12]), ("PR #12 is open since Monday", [12]),
                   ("- PR #12 open\n", [12]), ("| #12 | open |", []), ("#12 open: waits for CAR", [12]),
                   ("**PR #12 is still open**", [12]), ("_#12 open_", [12]), ("**#12** is open", [12]), ("*#12 open*.", [12]),
                   ("~~#12 open~~", []), ("~~PR #12 is still open~~", []), ("~~open PR #12~~", []), ("~~#12 open~~.", []), ("~~#12 open.~~", []), ("~~PR #12 open, waits~~", []), ("~~PR #12 open~~ merged", []), ("__PR #12 noch offen__ seit Montag", [12]), ("_open PR #12_", [12]),
                   ("**#12 open questions**", []), ("foo_#12 open", []), ("#12 opener", []), ("#12x open", []), ("open PR #12x", [])):
    check(d.open_mentions(body) == want, f"D4 pattern: {body!r} -> {want} ({d.open_mentions(body)})")
def d4(snap):
    return [(r["id"], r["line"]) for r in page("BOB", snap)["pages"] if r["path"] == "plant/soon.md"]
ment = copy.deepcopy(SNAP)
ment["pages"][1]["open_mentions"] = [131, 140, 141, 142, 143]
ment["mentions"] = {"131": "OPEN", "140": "MERGED", "141": "CLOSED", "142": None}
check(d4(ment) == [("D4", "Says #140, #141 are open, but #140 was merged, #141 was closed"), ("D2", "Review due on 2031-04-02")],
      f"D4: a merged and a closed pull request the page calls open, beside the page's other row; open, issue and unread raise nothing ({d4(ment)})")
check(next(r for r in page("BOB", ment)["pages"] if r["id"] == "D4")["todo"] == "Update the page in a pull request. Say what became of the pull request.",
      "D4 asks for an update in a pull request")
check([x["id"] for x in page("ALI", ment)["pages"]] == [x["id"] for x in page("ALI")["pages"]], "D4 is only on the page owner's list")
old_snap = copy.deepcopy(ment)
del old_snap["mentions"]
check(d4(old_snap) == [("D2", "Review due on 2031-04-02")], "a snapshot without the looked-up states raises no D4")
check([(x["id"], x["path"]) for x in page("BOB", ment)["pages"]][:3] == [("D1", "plant/overdue.md"), ("D3", "plant/in-review-ai.md"),
                                                                       ("D3", "plant/in-review-human.md")], "D4 sorts among the pages in review")
class Partial:
    returncode, stdout = 1, json.dumps({"data": {"repository": {"n7": {"__typename": "PullRequest", "state": "MERGED"}, "n8": None,
                                                                 "n9": {"__typename": "Issue"}, "n11": None}},
                                "errors": [{"type": "NOT_FOUND", "path": ["repository", "n8"], "message": "x"},
                                           {"type": "SERVICE_UNAVAILABLE", "path": ["repository", "n11"], "message": "y"}]}).encode()
calls.clear()
d.gh_run = lambda *a, **k: (calls.append(a), Partial())[1]
check(d.read_states(d.Api(), "o", "brain", [7, 8, 9, 10, 11]) == {7: "MERGED", 8: None, 9: None},
      "D4 states: an unknown number fails only its alias; an issue is no pull request; an alias failed otherwise is not read (a note names it)")
check(len(calls) == 1 and "n7:issueOrPullRequest(number:7)" in calls[0][3], "... in one request")
api = d.Api()
d.gh_run = lambda *a, **k: None
check(d.read_states(api, "o", "brain", list(range(1, d.MAX_MENTIONS + 1))) == {} and api.count == d.MAX_MENTIONS // d.MENTION_BATCH == 2,
      "D4 states: a failed read is no state; 100 numbers take two requests")
d.gh_run = real_gh

stale = copy.deepcopy(SNAP)
stale["default_oid"] = "f" * 40
check(any("reads this copy at" in x for x in page("BOB", stale)["notes"]), "pages from a copy behind GitHub say so")
stale["default_oid"] = stale["local_commit"]
check(not any("reads this copy at" in x for x in page("BOB", stale)["notes"]), "... and not when it is current")

# --- a doc at the head ----------------------------------------------------------------------------
FM = "---\ntype: note\ntitle: T\naudience: internal\napproval: human\nowner: BOB\nstatus: {st}\n{extra}---\nbody\n"
_text = FM.format(st="accepted", extra="approved_by: BOB\napproved_digest: x\n")
_sig = d.content_digest(_text)
person = d.doc_facts(_text.replace("approved_digest: x", f"approved_digest: {_sig}"))
foreign = d.doc_facts(_text.replace("approved_digest: x", "approved_digest: abc"))
ai = d.doc_facts(FM.format(st="accepted", extra=f"approved_by: ai:some-model\napproved_digest: {_sig}\n"))
unsigned = d.doc_facts(FM.format(st="review", extra=""))
broken = d.doc_facts("---\ntitle: [unclosed\n---\nbody\n")
check(person["signed"] and person["level"] == "human" and person["owners"] == ["BOB"], "a person's sign-off counts as signed")
check(not foreign["signed"], "a person's approved_digest that is not this text's digest is no sign-off")
check(not ai["signed"], "an AI's sign-off is no person's")
check(not unsigned["signed"] and unsigned["status"] == "review", "no approved_by: not signed")
check(broken["level"] == "human" and not broken["signed"], "unparsable frontmatter: level human, not signed")
check(not d.doc_facts(None)["read"], "an unread blob is marked unread")

# --- the page -------------------------------------------------------------------------------------
evil = mutate(101, lambda p, s, n: p.update(title='<script>alert(1)</script> & "x"'))
html_a = d.render(page("ALI", evil), "brain")
check("<script>" not in html_a and "&lt;script&gt;" in html_a, "titles are escaped")
check("<script" not in d.render(page("ALI"), "brain") and " src=" not in html_a and "<link" not in html_a,
      "self-contained: no script, no external asset")
check(d.render(page("ALI"), "brain") == d.render(page("ALI"), "brain"), "the same data gives the same page")
empty = copy.deepcopy(SNAP)
empty["prs"], empty["pages"] = [], []
check(d.render(page("ALI", empty), "brain").count("Nothing to do.") == 3, "an empty page says so in every group")
check("12 requests" in html_a, "the footer names the request count")
check("2031-03-14 08:00 UTC" in html_a, "the data time is shown in UTC, whatever the machine's time zone")
CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
check(CSP in html_a and CSP in d.render_index([page("ALI")], "brain", SNAP), "a strict Content-Security-Policy: no script, nothing fetched")
odd = copy.deepcopy(SNAP)
odd["requests"] = "<b>12</b>"
odd["prs"].append({**copy.deepcopy(SNAP["prs"][0]), "number": "<i>7</i>"})
check("<b>12" not in d.render(page("ALI", odd), "brain") and "&lt;b&gt;12" in d.render(page("ALI", odd), "brain")
      and "<b>12" not in d.render_index([page("ALI", odd)], "brain", odd), "a snapshot's request count is escaped")
check("<i>7" not in d.render(page("ALI", odd), "brain") and len(page("ALI", odd)["turn"]) == len(ali["turn"]),
      "a snapshot's pull request whose number is no integer is left out")
check("<span class=\"num\">#&lt;x&gt;</span>" in d.row_html({"number": "<x>", "title": "t", "author": "a", "line": "l", "link": None}, ""),
      "a row's number is escaped")
sp = copy.deepcopy(SNAP)
sp["pages"][0]["path"] = "plant/a b#c?d.md"
check(page("BOB", sp)["pages"][0]["link"] == "https://github.com/o/brain/blob/main/plant/a%20b%23c%3Fd.md", "a page link is URL-encoded")
mailto = mutate(101, lambda p, s, n: p.update(url="javascript:alert(1)"))
check('href="javascript' not in d.render(page("ALI", mailto), "brain"), "only https links")

# --- rows from other tools (km executes nothing for them) -----------------------------------------
from km import dashboard_rows as rs  # noqa: E402

ROWS_FILE = Path(__file__).parent / "fixtures" / "dashboard" / "tracker.json"
GOOD = json.loads(ROWS_FILE.read_text(encoding="utf-8"))
KNOWN = set(PEOPLE.values())


def with_rows(*docs, files=None) -> dict:
    """A snapshot with these rows files: each named after its source (FILES: other names)."""
    def name(i, x):
        return files[i] if files else f"{x['source']}.json" if isinstance(x, dict) and isinstance(x.get("source"), str) else f"r{i}.json"
    s = copy.deepcopy(SNAP)
    s["sources"] = [{"file": name(i, x), "text": x if isinstance(x, str) else json.dumps(x), "error": None}
                    for i, x in enumerate(docs)]
    return s


def src(viewer: str, *docs, known=KNOWN, **kw) -> list[dict]:
    s = with_rows(*docs, **kw)
    return d.build(s, viewer, PEOPLE, s["maintainers"], known=known)["sources"]


def variant(**changes) -> dict:
    g = copy.deepcopy(GOOD)
    for k, v in changes.items():
        if v is None:
            g.pop(k, None)
        else:
            g[k] = v
    return g


def row_variant(i: int, **changes) -> dict:
    g = copy.deepcopy(GOOD)
    g["rows"][i].update(changes)
    return g


b = src("BOB", GOOD)[0]
check(b["state"] == "ok" and not b["stale"] and b["source"] == "tracker", "a good rows file is read")
check([(r["group"], r["id"]) for r in b["rows"]] == [("turn", "ABC-4:old"), ("turn", "ABC-1:done"), ("waiting", "ABC-7:waits"), ("info", "ABC-9:note")],
      f"km orders the rows itself: group, oldest first, id ({[r['id'] for r in b['rows']]})")
check(b["rows"][1]["age_days"] == 4 and b["rows"][2]["age_days"] == 1, "km computes the age from the snapshot's time")
check(b["duplicates"] == 1 and b["rows"][1]["line"].startswith("ABC-1 is done"), "a repeated id keeps the first after sorting, and is counted")
check(b["unknown"] == 1, "a row for a person the people map does not know is counted, not dropped in silence")
check(src("BOB", GOOD, known=None)[0]["unknown"] == 0, "... and not counted without a people map")
check(b["rows"][3]["link"] is None and b["rows"][3]["link_dropped"] and b["links_dropped"] == 1, "a link that is not https is dropped and the row marked")
check(all(r["origin"] == "source:tracker" for r in b["rows"]), "source rows carry their origin")
check(b["rows"][1]["pr_open"] and not b["rows"][0]["pr_open"], "a pr number among the open pull requests is cross-referenced, another is not")
check([r["id"] for r in src("ALI", GOOD)[0]["rows"]] == ["ABC-6:y"], "a login and initials both resolve through the people map")
bob_page = d.build(with_rows(GOOD), "BOB", PEOPLE, ["DAV"], known=KNOWN)
check(all(r["origin"] == "km" for g in ("turn", "wait", "pages") for r in bob_page[g]) and len(bob_page["turn"]) == len(page("BOB")["turn"]),
      "source rows never merge into km's own groups")
h = d.render(bob_page, "brain")
check("From tracker" in h and "ABC-7 waits for a part" in h and "link dropped: not https" in h and 'href="javascript' not in h,
      "the page shows a labelled section per source, with the dropped link marked")
check("<code>km sync</code>" not in h and "&lt;b&gt;now&lt;/b&gt;" in h, "source text is escaped and never turned into code")
h = d.render(d.build(with_rows(GOOD), "ALI", PEOPLE, ["DAV"], known=KNOWN), "brain")
check("<script>alert" not in h and "&lt;script&gt;alert(1)" in h, "a source's markup is escaped")
check("1 row for a person the people map does not know" in h, "the unknown count is on the page")
check(d.render(bob_page, "brain") == d.render(d.build(with_rows(GOOD), "BOB", PEOPLE, ["DAV"], known=KNOWN), "brain"),
      "the same rows give the same page")

fails_on = [
    ("not JSON", "{not json", "not valid JSON"),
    ("an array nested too deeply", "[" * 100000 + "]" * 100000, "not valid JSON"),
    ("an object nested too deeply", '{"a":' * 20000 + "1" + "}" * 20000, "not valid JSON"),
    ("a JSON array", "[]", "not a JSON object"),
    ("version 2", variant(km_rows=2), "a newer format"),
    ("no version", variant(km_rows=None), "km_rows is not 1"),
    ("version as text", variant(km_rows="1"), "km_rows is not 1"),
    ("a bad source name", variant(source="Tracker!"), "source is not a short name"),
    ("no generated_at", variant(generated_at=None), "generated_at is not a UTC time"),
    ("a local time", variant(generated_at="2031-03-14T07:00:00+01:00"), "generated_at is not a UTC time"),
    ("a future time", variant(generated_at="2031-03-15T07:00:00Z"), "generated_at is in the future"),
    ("complete missing", variant(complete=None), "complete is not true or false"),
    ("over 200 rows", variant(rows=[{**GOOD["rows"][0], "id": f"r{i}"} for i in range(201)]), "over 200 rows"),
    ("a row without id", row_variant(0, id=None), "row 1: id"),
    ("a bad group", row_variant(1, group="urgent"), "row 2: group"),
    ("a row without for", row_variant(0, **{"for": ""}), "row 1: for"),
    ("a long line", row_variant(0, line="x" * 201), "row 1: line or todo over 200"),
    ("a bad since", row_variant(0, since="yesterday"), "row 1: since"),
    ("a bad pr", row_variant(0, pr="12"), "row 1: pr"),
    ("for as an unknown object", row_variant(0, **{"for": {"email": "x"}}), "row 1: for"),
    ("for as two keys", row_variant(0, **{"for": {"login": "bob", "initials": "BOB"}}), "row 1: for"),
]
for what, doc, reason in fails_on:
    x = src("BOB", doc)[0]
    check(x["state"] == "not checked" and x["reason"].startswith(reason) and x["rows"] == [], f"{what}: the whole source is not checked ({x['reason']})")
x = src("BOB", variant(rows=[{**GOOD["rows"][0], "id": f"r{i}"} for i in range(200)]))[0]
check(x["state"] == "ok" and len(x["rows"]) == 200, "200 rows are within the limit")
big = json.dumps({**GOOD, "rows": GOOD["rows"] + [{"pad": "x" * (rs.MAX_BYTES)}]})
check(src("BOB", big)[0]["reason"] == "over 256 KiB", "over 256 KiB: not checked, before the JSON is parsed")
tmp = Path(tempfile.mkdtemp())
(tmp / "big.json").write_text(big, encoding="utf-8")
(tmp / "latin.json").write_bytes(b'{"x": "\xe9"}')
check(rs.load(tmp / "big.json")["error"] == "over 256 KiB" and rs.load(tmp / "big.json")["text"] is None, "a file over the limit is not even kept")
check(rs.load(tmp / "latin.json")["error"] == "not UTF-8", "a file that is not UTF-8 is not checked")
check(rs.load(tmp / "missing.json")["error"] == "the file could not be read", "a missing file is not checked")
check(rs.drop_folder(tmp / "none") == [] and [e["file"] for e in rs.drop_folder(tmp)] == ["big.json", "latin.json"],
      "the drop folder: every *.json, sorted; none without the folder")
stale = src("BOB", variant(generated_at="2031-03-13T07:59:00Z"))[0]
check(stale["state"] == "ok" and stale["stale"], "a source older than 24 hours is marked stale")
check(not src("BOB", variant(generated_at="2031-03-13T08:00:00Z"))[0]["stale"], "... and not at 24 hours")
check("stale: data from 2031-03-13 07:59 UTC" in d.render(d.build(with_rows(variant(generated_at="2031-03-13T07:59:00Z")), "BOB", PEOPLE, [], known=KNOWN), "brain"),
      "the stale chip names the data's time")
inc = src("BOB", variant(complete=False))[0]
check(inc["state"] == "incomplete" and len(inc["rows"]) == 4, "complete false: the rows show, the source is marked incomplete")
check("incomplete: the source says" in d.render(d.build(with_rows(variant(complete=False)), "BOB", PEOPLE, [], known=KNOWN), "brain"),
      "... on the page")
h = d.render(d.build(with_rows("{not json"), "BOB", PEOPLE, [], known=KNOWN), "brain")
check("Not checked: not valid JSON (r0.json)" in h and "{not json" not in h, "a broken source says not checked with a fixed reason, never its text")
x = src("BOB", GOOD, files=["other.json"])[0]
check(x["state"] == "not checked" and x["reason"] == "source is not the file name (without .json)" and x["source"] == "other",
      "a source must be named after its file, and one that is not shows under the file's name")
two = src("BOB", GOOD, GOOD, files=["tracker.json", "tracker.json"])
check([x["state"] for x in two] == ["ok", "not checked"] and two[1]["reason"] == "another file has the same source name",
      "a second file with the same source name is not checked")
empty_src = src("CAR", variant(rows=[]))[0]
check(empty_src["state"] == "ok" and "Nothing for you." in d.render(d.build(with_rows(variant(rows=[])), "CAR", PEOPLE, [], known=KNOWN), "brain"),
      "a source with no rows for the viewer says so")
ctl = src("BOB", variant(rows=[{"id": "c", "for": "B\u202eOB\x07", "group": "turn", "line": "a\u202eb\x07c\u200bd", "todo": "\x1bx", "since": "2031-03-10"}]))[0]
check([(r["for"], r["line"], r["todo"]) for r in ctl["rows"]] == [("BOB", "abcd", "x")], "control and format characters are stripped from row text")

# `for`: a bare string is a login first, the object form says which is meant
AMB = {**PEOPLE, "ab": "XY"}
amb_doc = variant(rows=[{"id": "s", "for": "AB", "group": "turn", "line": "string", "since": "2031-03-10"},
                        {"id": "i", "for": {"initials": "AB"}, "group": "turn", "line": "initials", "since": "2031-03-10"},
                        {"id": "l", "for": {"login": "ab"}, "group": "turn", "line": "login", "since": "2031-03-10"}])
amb = with_rows(amb_doc)
check([r["line"] for r in d.build(amb, "XY", AMB, [], known=set(AMB.values()) | {"AB"})["sources"][0]["rows"]] == ["login", "string"],
      "a bare string that is also a login resolves to that login's person")
check([r["line"] for r in d.build(amb, "AB", AMB, [], known=set(AMB.values()) | {"AB"})["sources"][0]["rows"]] == ["initials"],
      "{\"initials\": ...} is taken as initials, whatever login has the same letters")
# a login the people map lacks is nobody's initials, even with the same letters
lg_doc = variant(rows=[{"id": "l", "for": {"login": "AB"}, "group": "turn", "line": "login AB", "since": "2031-03-10"},
                       {"id": "s", "for": "Alice", "group": "turn", "line": "bare Alice", "since": "2031-03-10"}])
lg = d.build(with_rows(lg_doc), "AB", {**PEOPLE, "abby": "AB"}, [], known=KNOWN | {"AB"})["sources"][0]
check(lg["rows"] == [] and lg["unknown"] == 1, "{\"login\": \"AB\"} the people map lacks: not on AB's page, counted as unknown")
def rows_without_map(viewer, own):
    return [r["line"] for r in d.build(with_rows(lg_doc), viewer, {}, [], own_pages=own, known=None)["sources"][0]["rows"]]


check(rows_without_map("ab", False) == ["login AB"] and rows_without_map("alice", False) == ["bare Alice"],
      "no people map: a login in for matches the signed-in login in any case")
check(rows_without_map("AB", True) == [], "no people map: {\"login\": \"AB\"} is not the viewer with initials AB")
ini_doc = variant(rows=[{"id": "i", "for": {"initials": "DAV"}, "group": "turn", "line": "initials DAV", "since": "2031-03-10"},
                        {"id": "a", "for": {"initials": "@dav"}, "group": "turn", "line": "initials @dav", "since": "2031-03-10"},
                        {"id": "s", "for": "DAV", "group": "turn", "line": "bare DAV", "since": "2031-03-10"}])
for people, what in ((PEOPLE, "with a people map"), ({}, "no people map")):
    got = [r["line"] for r in d.build(with_rows(ini_doc), "dav" if people else "Dav", people, [], own_pages=False, known=None)["sources"][0]["rows"]]
    check(got == ["bare DAV"], f"{what}: a viewer known by login only never gets an {{\"initials\": ...}} row, a bare string is their login ({got})")
at_doc = variant(rows=[{"id": "b", "for": "@Dav", "group": "turn", "line": "bare @Dav", "since": "2031-03-10"},
                       {"id": "l", "for": {"login": "@dav"}, "group": "turn", "line": "login @dav", "since": "2031-03-10"},
                       {"id": "m", "for": "@Dave", "group": "turn", "line": "bare @Dave", "since": "2031-03-10"},
                       {"id": "i", "for": {"initials": "@dav"}, "group": "turn", "line": "initials @dav", "since": "2031-03-10"},
                       {"id": "t", "for": "team:ops", "group": "turn", "line": "team", "since": "2031-03-10"}])
got = [r["line"] for r in d.build(with_rows(at_doc), "dav", {}, [], own_pages=False, known=None)["sources"][0]["rows"]]
check(got == ["bare @Dav", "login @dav"], f"a for of @login (bare or as login) is that login, in any case ({got})")
at_src = d.build(with_rows(at_doc), "DAV", PEOPLE, [], known=KNOWN)["sources"][0]
check([r["line"] for r in at_src["rows"]] == ["bare @Dave"] and at_src["unknown"] == 4,
      f"... a mapped @login is its person; @initials and team: name nobody, counted as unknown ({[r['line'] for r in at_src['rows']]}, {at_src['unknown']})")
j = json.dumps(d.build(with_rows(GOOD), "BOB", PEOPLE, [], known=KNOWN), sort_keys=True)
check('"origin": "source:tracker"' in j and '"origin": "km"' in j, "--json tags every row with its origin")
check(not d.build(SNAP, "BOB", PEOPLE, [])["sources"], "a snapshot without sources has none")

# --- ticket links ---------------------------------------------------------------------------------
from km.common import ticket_problem  # noqa: E402
TK = d.Tickets("https://tracker.example/browse/{key}", ["ABC", "X2"])
check(TK("ABC-12 and X2-3, ABC-12 again; not ABCD-1, not XABC-4, not ABC-5x") ==
      [{"key": "ABC-12", "url": "https://tracker.example/browse/ABC-12"}, {"key": "X2-3", "url": "https://tracker.example/browse/X2-3"}],
      "keys of the given prefixes become links, once each, nothing else")
check(d.Tickets(None, None)("ABC-1") == [] and d.Tickets("http://t/{key}", ["ABC"])("ABC-1") == [], "no or a bad template: no links")
tk = copy.deepcopy(SNAP)
next(p for p in tk["prs"] if p["number"] == 101)["title"] = "ABC-77: Pump curve note"
tk["pages"][0]["ticket"] = "ABC-5"
tp = d.build(tk, "ALI", PEOPLE, ["DAV"], tickets=TK)
check(next(r for r in tp["turn"] if r["number"] == 101)["tickets"] == [{"key": "ABC-77", "url": "https://tracker.example/browse/ABC-77"}],
      "a pull request title with a key gets the ticket link")
check(all(r["tickets"] == [] for r in tp["turn"] if r["number"] != 101), "... and only that one")
bp = d.build(tk, "BOB", PEOPLE, ["DAV"], tickets=TK)
check(next(r for r in bp["pages"] if r["path"] == "plant/overdue.md")["tickets"][0]["key"] == "ABC-5", "a page's ticket field gets the link")
h = d.render(tp, "brain")
check('<a class="chip" href="https://tracker.example/browse/ABC-77">ABC-77</a>' in h, "the ticket link is a chip on the row")
check(d.ticket_text(["ABC-1", "ABC-2"]) == "ABC-1 ABC-2" and d.ticket_text({"x": 1}) == "", "a ticket field as a list is read, anything else is not")
check(ticket_problem("https://t.example/{key}", ["ABC"]) is None, "a ticket template and prefixes pass")
for url, pre, what in [("http://t.example/{key}", ["ABC"], "not https"), ("https://t.example/", ["ABC"], "no {key}"),
                       ("https://t.example/{key}", None, "prefixes missing"), (None, ["ABC"], "the template missing"),
                       ("https://t.example/{key}", ["abc"], "a prefix in lower case"), ("https://t.example/{key}", ["A.*"], "a pattern as prefix"),
                       ("https://t.example/{key}", "ABC", "prefixes not a list"), ("https://t.example/{key}{key}", ["ABC"], "{key} twice")]:
    check(ticket_problem(url, pre) is not None, f"ticket settings refused: {what}")

# --- a saved snapshot: what --save never writes is refused by name, a null GitHub may send is not ------
import contextlib  # noqa: E402
import io  # noqa: E402


def cli(snap, args=("--as", "ALI")) -> tuple[int, str, str]:
    """km dashboard --snapshot on SNAP with ARGS: the exit code, stdout and stderr."""
    f = Path(tempfile.mkdtemp()) / "snap.json"
    f.write_text(json.dumps(snap), encoding="utf-8")
    out, err, argv = io.StringIO(), io.StringIO(), sys.argv
    sys.argv = ["km dashboard", *args, "--snapshot", str(f), "--json"]
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = d.main()
    finally:
        sys.argv = argv
    return code, out.getvalue(), err.getvalue()


def at(path):     # set the node at PATH (keys and indexes from the snapshot's top) to a value
    def put(s, v):
        node = s
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = v
    return put


i101 = next(i for i, p in enumerate(SNAP["prs"]) if p["number"] == 101)
SHAPES = [(("files", "101"), [1, "x", [1], [{"filename": 1}], [{"filename": "a", "previous_filename": 2}]], "files of #101 is not a list of files"),
          (("runs", "112"), [1, [1], [{"name": 1}], [{"url": []}]], "runs of #112 is not a list of runs"),
          (("overlap", "101"), [1, "x", [1], [None]], "overlap of #101 is not a list of paths"),
          (("prs", i101, "author"), ["x", 1, [1]], "#101 author is not an object"),
          (("prs", i101, "commits"), ["x", [{}]], "#101 commits is not an object"),
          (("pages", 0, "review_by"), ["nope", "2031-13-01"], "review_by of plant/overdue.md is not a date"),
          (("notes",), [[1], [None]], "notes is not a list of strings"),
          (("maintainers",), [[1], [None], [["DAV"]]], "maintainers is not a list of strings"),
          (("sources",), [[1], ["x"], [None]], "sources is not a list of objects"),
          (("pages",), [[1], ["x"]], "pages is not a list of objects"),
          (("default_oid",), [5, [], {}], "default_oid or local_commit is not a string"),
          (("local_commit",), [5, True], "default_oid or local_commit is not a string"),
          (("maintainers_kind",), ["both", "", "Logins"], "maintainers_kind is neither initials nor logins"),
          (("review_pages",), [[], "x", 1], "review_pages is not dict"),
          (("review_pages", "a:b"), [1, [], {"owners": "BOB"}, {"digest": 1}, {"level": []}], "review_pages of a:b is not a page"),
          (("docs", "107", 0, "digest"), [1, []], "docs of #107 is not a list of docs"),
          (("mentions",), [[], "x"], "mentions is not dict"),
          (("mentions", "12"), [1, []], "mentions is not a map of pull request states"),
          (("pages", 0, "open_mentions"), ["x", ["12"], [True]], "pages holds a page that is not one"),
          (("repo",), ["o/brain/../../evil/x", "brain", "o/b/c", "../x", "o/..", "./x", "o/b r", "o/b\n", "", "o/"], "repo is not owner/name")]
for path, values, why in SHAPES:
    for v in values:
        s = copy.deepcopy(SNAP)
        at(path)(s, v)
        code, _, err = cli(s)
        check(code == 2 and err.count("\n") == 1 and f"({why})" in err, f"{'.'.join(map(str, path))} = {json.dumps(v)}: exit 2, {why} ({code}: {err.strip()})")
s = copy.deepcopy(SNAP)
s["files"] = {"1\nfake: line two \x1b[31mred" + "x" * 500: 7}
code, _, err = cli(s)
check(code == 2 and err.count("\n") == 1 and "\x1b" not in err and "\\n" in err and "\\x1b" in err and len(err) < 400,
      f"the reason escapes control characters in the snapshot's text and is cut: one line ({len(err)} characters)")


def with_nulls(node):     # a null before and after every entry of every nodes list, at any depth
    if isinstance(node, dict):
        for k, v in node.items():
            node[k] = [None] + [with_nulls(x) for x in v] + [None] if k == "nodes" and isinstance(v, list) else with_nulls(v)
    elif isinstance(node, list):
        return [with_nulls(x) for x in node]
    return node


nulls = copy.deepcopy(SNAP)
nulls["prs"] = [with_nulls(p) for p in nulls["prs"]]
check(d.snapshot_problem(nulls) == "", f"null entries in a nodes list pass the snapshot check ({d.snapshot_problem(nulls)})")
for v, own in (("ALI", True), ("BOB", True), ("DAV", True), ("alice", False)):
    check(d.build(nulls, v, PEOPLE if own else {}, ["DAV"], own_pages=own) == d.build(SNAP, v, PEOPLE if own else {}, ["DAV"], own_pages=own),
          f"null entries in nodes lists: the same page as without them ({v})")
check(cli(nulls)[0] == 0, "a snapshot with null entries in nodes lists renders, exit 0")

# the viewer's own map entry may hold initials with the letters of the login: still mapped, the pages are theirs
d_map, d.people_map = d.people_map, lambda: {"alice": "alice"}
try:
    code, out, err = cli(SNAP, ())
finally:
    d.people_map = d_map
check(code == 0 and json.loads(out)["own_pages"] and json.loads(out)["viewer"] == "alice",
      f"a map entry alice: alice counts as mapped: the pages are checked ({code} {err.strip()})")
def m_cli(drop=(), notes=None, **changes):     # the M rows of DAV's page from the command, with the people map of the fixture
    d_map, d.people_map = d.people_map, lambda: PEOPLE
    try:
        code, out, err = cli({k: v for k, v in {**SNAP, **changes}.items() if k not in drop}, ("--as", "DAV"))
    finally:
        d.people_map = d_map
    if notes is not None and code == 0:
        notes.extend(json.loads(out)["notes"])
    return sorted(x["id"] for g in ("turn", "wait") for x in json.loads(out)[g] if x["id"].startswith("M")) if code == 0 else err


check(m_cli(maintainers=["dave"], maintainers_kind="logins") == M_ALL and m_cli(maintainers=["dave"], maintainers_kind="initials") == []
      and m_cli(maintainers=["DAV"], maintainers_kind="initials") == M_ALL,
      "the command reads the snapshot's maintainers as the kind it saved: logins or initials")
said: list = []
check(m_cli(drop=("maintainers_kind",), maintainers=["DAV"], notes=said) == [] == m_cli(drop=("maintainers_kind",), maintainers=["dave"])
      and any("does not say whether its maintainers are initials or logins" in x for x in said),
      f"a snapshot without the kind names no maintainer, either way the letters could be read, and says so ({said})")
said = []
check(m_cli(drop=("maintainers_kind",), maintainers=[], notes=said) == [] and not any("initials or logins" in x for x in said),
      "... no such note without maintainers")

# --- the people map -------------------------------------------------------------------------------
check(people_problem({}, None) is None and people_problem({"alice": "ALI"}, ["ALI"]) is None, "a people map and maintainers list pass")
check(people_problem(["alice"], None) is not None and people_problem({"alice": 7}, None) is not None, "a people map that is no mapping of strings fails")
check(people_problem(None, "ALI") is not None, "maintainers must be a list")
for people, maint, what in (({"zed": "@bob"}, None, "people initials @bob"), ({"a": "team:x"}, None, "people initials team:x"),
                            ({}, ["@dav"], "a maintainer @dav"), ({}, ["team:ops"], "a maintainer team:ops")):
    check((people_problem(people, maint) or "").startswith("initials in people and maintainers never start with @ or team:"),
          f"initials that read as a login or a team are refused: {what}")
check(people_problem({"zed": "Z@"}, ["Z@"]) is None, "... only at the start")
# frontmatter `owner: "@zed"` or `team:x` names nobody: not the viewer known by login zed, not --as @zed
at_owner = mutate(114, lambda p, s, n: s["docs"][n][0].update(owners=["@zed", "team:ops"]))
for v, people in (("zed", NO_MAP), ("zed", PEOPLE), ("ops", NO_MAP)):
    check(not any(x["id"] == "R3" for x in d.build(at_owner, v, people, [], own_pages=False)["turn"]),
          f"an owner @zed or team:ops owns nothing for the login {v} ({'map' if people else 'no map'})")
check(rid("BOB", 114, mutate(114, lambda p, s, n: s["docs"][n][0].update(owners=["@zed", "BOB"]))) == "R3", "... and the initials beside them still do")
at_page = copy.deepcopy(SNAP)
at_page["pages"][0]["owners"] = ["@zed"]
check(not any(r["path"] == "plant/overdue.md" for r in d.build(at_page, "@zed", PEOPLE, [])["pages"]), "a page owned by @zed is no one's page")

# --- machine fields: kind, action, check_failed, and the link guard --------------------------------
import re  # noqa: E402

SOURCE = Path(d.__file__).read_text(encoding="utf-8")
emitted = set(re.findall(r'\bsig\("([A-Z]\d+)"', SOURCE)) | set(re.findall(r'"id": "([A-Z]\d+)"', SOURCE))
check(emitted == set(d.KIND_OF), f"every rule id km can emit has its kinds in KIND_OF, and only those ({sorted(emitted ^ set(d.KIND_OF))})")
for bad, err in ((("Z9", "l", "t", "https://github.com/o/brain/pull/1", "sync"), KeyError),
                 (("A1", "l", "t", "https://github.com/o/brain/pull/1", "merge"), ValueError)):
    try:
        d.sig(*bad)
        raised = None
    except Exception as e:     # noqa: BLE001
        raised = type(e)
    check(raised is err, f"a row with {'an unknown rule id' if err is KeyError else 'a kind its rule does not allow'} raises ({raised})")


def km_rows(p: dict) -> list[dict]:
    return [r for g in ("turn", "wait", "pages") for r in p[g]]


def kinds_seen(*snaps) -> set:
    return {(r["id"], r["kind"]) for s in snaps for v in sorted(set(PEOPLE.values())) for r in km_rows(page(v, s))}


seen = kinds_seen(SNAP, ment)
check({k for _, k in seen} == set(d.KINDS) and {i for i, _ in seen} == set(d.KIND_OF),
      f"the fixture emits every rule id and every kind ({sorted(set(d.KINDS) - {k for _, k in seen})})")
for v in sorted(set(PEOPLE.values())):
    for r in km_rows(page(v, ment)):
        ok = (r["kind"] in d.KIND_OF[r["id"]] and isinstance(r["action"], str) and 1 <= len(r["action"].split()) <= 4
              and r["action"] == d.action_for(r["link"]) and (r["check_failed"] is None if r["id"].startswith("D") else r["check_failed"] in (True, False, None)))
        check(ok, f"{v} {r['id']} {r.get('number') or r['path']}: kind {r['kind']}, action {r['action']!r}, check_failed {r['check_failed']}")
ROWS_DOC = (Path(__file__).parent.parent / "docs" / "dashboard-rows.md").read_text(encoding="utf-8")
check(all(f"`{k}`" in ROWS_DOC for k in d.KINDS), f"docs/dashboard-rows.md names every kind ({[k for k in d.KINDS if f'`{k}`' not in ROWS_DOC]})")
check(all("kind" not in x and "action" not in x and x["check_failed"] is False for x in page("BOB")["drafts"]),
      "a draft carries check_failed only: it has no rule id, so no kind")

# variants of one rule: the variant picks the kind, the link picks the label
for viewer, a, b, sid, ka, kb in (("ALI", 108, 117, "W1", "wait_review", "remind"), ("ALI", 110, 119, "A9", "rerun_ci", "ask_maintainer"),
                                  ("ALI", 107, 129, "A7", "prepare_pr", "ask_review")):
    ra, rb = row(viewer, a), row(viewer, b)
    check((ra["id"], ra["kind"]) == (sid, ka) and (rb["id"], rb["kind"]) == (sid, kb), f"{sid}: #{a} is {ka}, #{b} is {kb} ({ra['kind']}, {rb['kind']})")
for n in (127, 128):
    check((rid("ALI", n), row("ALI", n)["kind"]) == ("A7", "ask_review"), f"A7 #{n}: an approver not in the people map is ask_review ({row('ALI', n)['kind']})")
r = row("ALI", 132, mutate(132, lambda p, s, n: s.pop("review_pages")))
check(r["id"] == "A7" and "could not compare" in r["line"] and r["kind"] == "prepare_pr",
      f"A7: an older approval this page could not compare is prepare_pr (/km pr compares it) ({r['kind']})")
for n in (107, 129):
    r = row("ALI", n, mutate(n, lambda p, s, n: s["docs"][n][0].update(owners=["ALI"])))
    check(r["id"] == "A7" and "No page in review here is theirs" in r["detail"] and r["kind"] == "prepare_pr",
          f"A7 #{n}: an approval on no page in review the approver owns is prepare_pr ({r['kind']})")
r = row("ALI", 110, mutate(110, lambda p, s, n: s["runs"].update({n: [{"name": "ci", "status": "completed", "conclusion": "cancelled",
                                                                      "url": "https://github.com/o/brain/actions/runs/110"}]})))
check(r["id"] == "A9" and r["line"].startswith("The check was cancelled") and r["kind"] == "rerun_ci", f"A9: a cancelled check is rerun_ci ({r['kind']})")
bob_pages = {r["path"]: r for r in page("BOB")["pages"]}
check(bob_pages["plant/in-review-ai.md"]["kind"] == "page_signoff" and bob_pages["plant/in-review-human.md"]["kind"] == "page_ask_review",
      "D3: level ai is page_signoff, level human page_ask_review")
m112, m119 = row("DAV", 112), row("DAV", 119)
check(m112["kind"] == "approve_ci" and m119["kind"] == "start_ci" and m112["action"] == "Open the check run" and m119["action"] == "Open the pull request",
      f"M2: a waiting run is approve_ci, a control file with no run start_ci; the label follows the link ({m112['kind']} {m112['action']}, {m119['kind']} {m119['action']})")
# M2 start_ci: a finished ci run (as seen of a run left unapproved: a failure without jobs, so no ci check
# is on the head) beside another workflow's passed check is no run to open: the row links the pull request
expired = [{"name": "approve-fork-ci", "status": "completed", "conclusion": "success", "event": "pull_request_target",
            "url": "https://github.com/o/brain/actions/runs/1191"},
           {"name": "ci", "status": "completed", "conclusion": "failure", "event": "pull_request", "url": "https://github.com/o/brain/actions/runs/1190"}]
r = row("DAV", 119, mutate(119, lambda p, s, n: s["runs"].update({n: expired})))
check((r["id"], r["kind"], r["link"], r["action"]) == ("M2", "start_ci", "https://github.com/o/brain/pull/119", "Open the pull request"),
      f"M2 start_ci: a finished ci run gives the pull request, not the run ({r['kind']} {r['link']} {r['action']})")
check(r["line"] == "The ci check has no result" and r["line"] == row("DAV", 119)["line"],
      f"M2 start_ci: the line names the check km waits on, the ci workflow's, whatever other check passed ({r['line']})")
# M2 approve_ci: the run that waits for the approval, not the first ci run listed
both = [{"name": "ci", "status": "completed", "conclusion": "failure", "event": "pull_request", "url": "https://github.com/o/brain/actions/runs/1120"},
        {"name": "ci", "status": "completed", "conclusion": "action_required", "event": "pull_request", "url": "https://github.com/o/brain/actions/runs/112"}]
r = row("DAV", 112, mutate(112, lambda p, s, n: s["runs"].update({n: both})))
check((r["id"], r["kind"], r["link"], r["action"]) == ("M2", "approve_ci", "https://github.com/o/brain/actions/runs/112", "Open the check run"),
      f"M2 approve_ci: the link is the run that waits for the approval ({r['kind']} {r['link']})")
check(row("ALI", 102)["action"] == "Open the check run" and row("BOB", 108)["action"] == "Look at the changes"
      and row("ALI", 103)["action"] == "Open the comment" and row("ALI", 110)["action"] == "Open the checks", "the label follows where the link goes")
check(d.action_for("https://github.com/o/brain/blob/main/actions/pull/files.md") == "Open the page"
      and d.action_for("https://github.com/o/brain/pull/7/files?w=1#diff") == "Look at the changes"
      and d.action_for("https://github.com/o/brain/issues/7") == "Open on GitHub" and d.action_for(None) is None
      and d.action_for("https://github.com/o/brain/actions") == "Open on GitHub",
      "the label reads the path's segments after owner/name, not substrings")

# check_failed: from the check's state, whichever rule leads the row
fail101 = mutate(101, ci("FAILURE"))
r = row("ALI", 101, fail101)
check(r["id"] == "A1" and "The check failed" in r["also"] and r["check_failed"] is True,
      f"A1 leads, A2 only a chip: check_failed still true ({r['id']}, {r['check_failed']})")
check(row("ALI", 102)["check_failed"] is True and row("ALI", 101)["check_failed"] is False, "A2 is check_failed, A1 without a failure is not")
both = mutate(102, lambda p, s, n: p.update(mergeable="CONFLICTING"))
both["overlap"]["102"] = ["plant/x.md"]
r = row("ALI", 102, both)
check(r["id"] == "A1" and r["check_failed"] is True and row("ALI", 102)["check_failed"] is True, f"A1 and A2 on one pull request: check_failed ({r['id']})")
fail114 = mutate(114, ci("FAILURE"))
check(row("BOB", 114, fail114)["check_failed"] is True and row("ALI", 114, fail114)["check_failed"] is True,
      "a reviewer's and an owner's row of a failed pull request carry it too")
check(row("ALI", 121)["check_failed"] is None and "check result not read" in row("ALI", 121)["notes"],
      "a check that was not read gives check_failed null, not false")
draft_fail = mutate(113, ci("FAILURE"))
check(page("BOB", draft_fail)["drafts"][0]["check_failed"] is True, "a draft with a failed check carries it")

# the link guard: km's rows link to https://github.com/ only, else the pull request's URL from repo and number
GOOD_LINKS = ("https://github.com/o/brain/pull/1", "https://github.com/o/brain/actions/runs/1/job/2",
              "https://github.com/o/brain/blob/main/plant/a%20b.md", "https://github.com/o/brain/pull/1#discussion_r1")
BAD_LINKS = ("http://github.com/o/brain/pull/1", "javascript:alert(1)", "https://evil.example/o/brain/pull/1",
             "https://github.com.evil.example/o/brain", "https://user:pw@github.com/o/brain", "https://github.com@evil.example/x",
             "https://github.com/o/brain/pull/1 x", " https://github.com/o/brain", "https://github.com/o/brain\n",
             "https://github.com/o/b\x00", "https://github.com/o/b\"onclick=x", "https://github.com/o/b<x>", "https://github.com/o/b\\x",
             "https://github.com/", "HTTPS://github.com/o/brain", "https://github.com/o/b\u202ex", "https://GITHUB.com/o/brain", "", None, 7)
check(all(d.safe_link(x) == x for x in GOOD_LINKS), "the guard keeps github.com links")
for x in BAD_LINKS:
    check(d.safe_link(x) is None, f"the guard refuses {x!r}")


evil = "javascript:alert(1)"
r = row("ALI", 102, mutate(102, lambda p, s, n: p["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"][0].update(detailsUrl=evil)))
check(r["link"] == "https://github.com/o/brain/pull/102" and r["action"] == "Open the pull request", f"A2: a hostile detailsUrl gives the pull request ({r['link']})")
r = row("BOB", 108, mutate(108, lambda p, s, n: p.update(url="https://evil.example/o/brain/pull/108")))
check(r["link"] == "https://github.com/o/brain/pull/108", f"R1: a hostile pull request url gives the one built from repo and number ({r['link']})")
r = row("ALI", 103, mutate(103, lambda p, s, n: p["reviewThreads"]["nodes"][0]["first"]["nodes"][0].update(url="https://github.com.evil.example/x")))
check(r["id"] == "A3" and r["link"] == "https://github.com/o/brain/pull/103", f"A3: a hostile thread url gives the pull request ({r['link']})")
s = copy.deepcopy(SNAP)
s["runs"]["119"] = [{"name": "ci", "status": "completed", "conclusion": "action_required", "event": "pull_request", "url": "http://github.com/o/brain/actions/runs/119"}]
r = row("DAV", 119, s)
check(r["id"] == "M2" and r["link"] == "https://github.com/o/brain/pull/119", f"M2: a run url over http gives the pull request ({r['link']})")
s = copy.deepcopy(SNAP)
s["repo"] = "o/br ain"
for p in s["prs"]:
    p["url"] = "https://evil.example/" + str(p["number"])
p_ali, p_bob = page("ALI", s), page("BOB", s)
check(all(r["link"] is None and r["action"] is None for r in km_rows(p_ali) + km_rows(p_bob) if r["id"] not in ("A2", "A3", "A4", "R2"))     # their links come from the check, thread or comment
      and all(x["link"] is None for x in p_bob["drafts"]), "a hostile repo and url: no link and no label where the link is built from them")
check('href="https://evil' not in d.render(p_ali, "brain") + d.render(p_bob, "brain"), "... and km's page links nowhere else")
check([x["link"] for x in src("BOB", GOOD)[0]["rows"] if x["link"]] == ["https://tracker.example/browse/ABC-1"],
      "rows from other tools keep their own links (any https host)")

# rows from other tools: none of the new keys, even when the file sends them or uses a km rule id
sent = variant(rows=[{**GOOD["rows"][1], "id": "A2", "kind": "fix_ci", "action": "Do it", "check_failed": True, "detail": "<b>x</b>"}])
got = src("BOB", sent)[0]
check(got["state"] == "ok" and len(got["rows"]) == 1 and not {"kind", "action", "check_failed", "detail"} & got["rows"][0].keys()
      and got["rows"][0]["origin"] == "source:tracker" and got["rows"][0]["id"] == "A2",
      f"a rows file's kind, action, check_failed and detail are dropped, and its id A2 is no km rule ({sorted(got['rows'][0])})")
check(all(not {"kind", "action", "check_failed"} & r.keys() for v in sorted(set(PEOPLE.values())) for x in src(v, GOOD) for r in x["rows"]),
      "no row from another tool carries a machine field")

# detail: the reason or the exception beside a row's todo, only where there is one, never an empty string
ALWAYS = {"A2", "A4", "A5", "A7", "M1", "M3"}      # every variant carries one
NEVER = {"A8", "R1", "R2", "R3", "W1", "W3", "W4", "W5", "D2", "D3", "D4", "D5"}
ROWS = [(v, r) for x in (SNAP, ment) for v in sorted(set(PEOPLE.values())) for r in km_rows(page(v, x))] + \
       [("alice", r) for r in km_rows(d.build(SNAP, "alice", {}, ["alice"], own_pages=False, maintainer_logins=True))]


def where(v, r):
    return f"{v} {r['id']} {r.get('number') or r.get('path')}"


check(all("detail" not in r or (isinstance(r["detail"], str) and r["detail"].strip()) for _, r in ROWS),
      "detail: absent or a sentence, never an empty string or null")
check(all("detail" in r for _, r in ROWS if r["id"] in ALWAYS), f"detail on every {sorted(ALWAYS)} row "
      f"({[where(v, r) for v, r in ROWS if r['id'] in ALWAYS and 'detail' not in r]})")
check(not any("detail" in r for _, r in ROWS if r["id"] in NEVER), f"no detail on {sorted(NEVER)} rows "
      f"({[where(v, r) for v, r in ROWS if r['id'] in NEVER and 'detail' in r]})")
for v, r in ROWS:
    if r["id"] in ALWAYS | NEVER:
        continue
    want = {"A1": "changed on both sides" in r["line"],       # which files conflict, where that was read
            "A3": "review comment" in r["line"],                # an open thread /km pr replies to
            "A6": r.get("number") == 106 and v == "alice",      # owners of the changed pages besides the author
            "A9": r.get("number") == 119,                       # the control file
            "M2": r.get("number") == 119,                       # the control file
            "W2": r.get("number") == 126,                       # a label that does not count here
            "D1": True}[r["id"]]                                # the fixture's overdue pages need a person
    check(("detail" in r) == want, f"detail on {where(v, r)}: {'yes' if want else 'no'} ({r.get('detail')})")
w2 = row("ALI", 111, mutate(111, lambda p, s, n: p.update(baseRefName="other")))
OTHER_BASE = ("Change the base to the default branch, or merge the base pull request first. "
              "Then push again so the check runs against the default branch.",
              "No maintainer sees a pull request on another base as ready to merge.")
check((w2["id"], w2["line"], w2["todo"], w2.get("detail")) == ("W2", "Ready, but its base is not the default branch", *OTHER_BASE),
      f"W2: a counted label on another base says so in the line and gives the author a step ({w2['line']})")
own_other = row("DAV", 111, mutate(111, lambda p, s, n: (p.update(baseRefName="other"), p["author"].update(login="dave"))))
check((own_other["id"], own_other["line"], own_other["todo"]) == ("W2", "Ready, but its base is not the default branch", OTHER_BASE[0])
      and "waits for a maintainer" not in own_other["line"], "... the same for the maintainer's own pull request, which no row tells to wait on a maintainer")
w2 = row("ALI", 126, mutate(126, lambda p, s, n: p.update(baseRefName="other")))
check((w2["id"], w2["line"], w2["todo"], w2.get("detail")) == ("W2", "Labelled ready, but its base is not the default branch", *OTHER_BASE),
      "W2: on another base a label that does not count says the same, not that a maintainer runs km ready")
check(all("detail" not in x for v in sorted(set(PEOPLE.values())) for x in page(v, mutate(113, ci("FAILURE")))["drafts"]),
      "a draft carries no detail")
check(all("detail" not in r for v in sorted(set(PEOPLE.values())) for x in src(v, GOOD) for r in x["rows"]), "no row from another tool carries a detail")

# D1: Claude may re-review and sign off only a page at level ai
overdue = lambda level: next(r for r in page("BOB", mutate(101, lambda p, s, n: s["pages"][0].update(signoff=level)))["pages"] if r["id"] == "D1")
ai_row, human_row = overdue("ai"), overdue("human")
check("ask Claude" in ai_row["todo"] and "detail" not in ai_row and "Claude" not in human_row["todo"]
      and "a colleague" in human_row["todo"] and "Claude may not" in human_row["detail"] and ai_row["todo"] != human_row["todo"],
      f"D1: level ai asks Claude, level human a colleague ({ai_row['todo']} / {human_row['todo']})")
check("Claude" not in overdue(None)["todo"], "D1: a level other than ai asks a colleague")

# M2: the approval text asks for a review of every changed file and says what approving does, never for a safety verdict
m2 = [r for _, r in ROWS if r["id"] == "M2"] + [row("DAV", 112, mutate(112, lambda p, s, n: p["author"].update(login="dave")))]
check(len(m2) >= 4 and all(r["todo"].startswith("Review all changed files. If anything is unclear, stop and ask another maintainer. If not, ")
                           and r["todo"].endswith("That may run code from this pull request.") for r in m2),
      f"M2: review all changed files, ask if unsure, and approving runs the pull request's code ({sorted({r['todo'] for r in m2})})")
check(not any(w in (r["line"] + r["todo"] + (r.get("detail") or "")).lower() for r in m2
              for w in ("harmless", "is safe", "are safe", "safe to", "make sure", "check it is", "outside")),
      "M2: no request for a safety verdict, and no word on whose change it is")
check('If not, press "Approve and run".' in row("DAV", 112)["todo"] and "Approve and run" not in row("DAV", 119)["todo"]
      and "If not, start the check: close and reopen the pull request." in row("DAV", 119)["todo"],
      "M2: only a waiting run has an Approve and run button; without a run, it says how to start the check")
two_ctl = mutate(119, lambda p, s, n: s["files"][n].extend({"filename": f"scripts/s{i}.sh", "previous_filename": None, "status": "added",
                                                              "sha": "f" * 40} for i in range(6)))
check(row("DAV", 119, two_ctl)["detail"].startswith("It changes control files: .github/workflows/x.yml, scripts/s0.sh, scripts/s1.sh, scripts/s2.sh, "
                                                    "scripts/s3.sh, and 2 more.")
      and row("ALI", 119, two_ctl)["detail"].startswith("It changes control files: .github/workflows/x.yml, scripts/s0.sh,")
      and "and 2 more." in row("ALI", 119, two_ctl)["detail"], "M2 and A9 name the control files, at most five, and count the rest")

# km's page shows the detail below the todo, escaped
evil_name = '.github/<img src=x onerror=alert(1)>&"q\'.yml'
hostile = mutate(119, lambda p, s, n: s["files"][n].insert(0, {"filename": evil_name, "previous_filename": None, "status": "added", "sha": "f" * 40}))
r = row("DAV", 119, hostile)
h = d.render(page("DAV", hostile), "brain")
check(r["id"] == "M2" and evil_name in r["detail"] and "<img" not in h
      and '<div class="detail">It changes control files: .github/&lt;img src=x onerror=alert(1)&gt;&amp;&quot;q&#x27;.yml, .github/workflows/x.yml.' in h,
      f"km's page shows a hostile detail escaped, below the todo ({r.get('detail')})")
check(h.count('<div class="detail">') == sum("detail" in x for x in km_rows(page("DAV", hostile))), "... one detail block per row that has one")

# the command's JSON: the same shape as before, the new keys on every km row
code, out, _ = cli(SNAP)
one = json.loads(out)
check(code == 0 and isinstance(one, dict) and set(one) == {"viewer", "own_pages", "repo", "now", "requests", "notes", "turn", "wait", "pages", "drafts", "sources"},
      f"--json prints one page with the keys it had ({sorted(one)})")
check(all({"kind", "action", "check_failed"} <= r.keys() for g in ("turn", "wait") for r in one[g]), "--json: every pull request row has kind, action, check_failed")
check(cli(SNAP)[1] == out, "--json: the same snapshot gives the same text")
d_map, d.people_map = d.people_map, lambda: PEOPLE
try:
    code, out_all, _ = cli(SNAP, ("--all",))
finally:
    d.people_map = d_map
every = json.loads(out_all)
check(code == 0 and isinstance(every, list) and [x["viewer"] for x in every] == sorted(set(PEOPLE.values()))
      and all(set(x) == set(one) for x in every), "--json --all prints a list of such pages, one per person")

# --- golden: the rows and the pages as recorded (tests/fixtures/dashboard/golden.json) -------------
# Every key a row had when the golden was written, with its value, and the HTML byte for byte (by its
# sha256): a change to either is a finding, not something to re-record. Keys added later and listed in
# ADDED are left out of the comparison and of a re-recorded golden; any other new key fails it. Re-record only for a change that
# means to alter the rows or the page:  python3 tests/dashboard_check.py --write-golden
import hashlib  # noqa: E402

GOLDEN = Path(__file__).parent / "fixtures" / "dashboard" / "golden.json"
ADDED = {"kind", "action", "check_failed"}     # the machine fields, see "--json" in km.dashboard


def golden_now() -> dict:
    sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
    s = with_rows(GOOD)
    tickets = d.Tickets("https://t.example/{key}", ["ABC"])
    pages = {v: d.build(s, v, PEOPLE, s["maintainers"], known=KNOWN, tickets=tickets) for v in sorted(set(PEOPLE.values()))}
    pages["alice (no map)"] = d.build(SNAP, "alice", {}, ["alice"], own_pages=False, maintainer_logins=True)
    html = {v: sha(d.render(p, "brain")) for v, p in pages.items()}
    html["index.html"] = sha(d.render_index([pages[v] for v in sorted(set(PEOPLE.values()))], "brain", s))
    return {"pages": pages, "html_sha256": html}


def without_added(x):
    if isinstance(x, dict):
        return {k: without_added(v) for k, v in x.items() if k not in ADDED}
    return [without_added(v) for v in x] if isinstance(x, list) else x


now_golden = json.loads(json.dumps(golden_now(), sort_keys=True))
if "--write-golden" in sys.argv:
    GOLDEN.write_text(json.dumps({"pages": without_added(now_golden["pages"]), "html_sha256": now_golden["html_sha256"]},
                                 indent=1, sort_keys=True) + "\n", encoding="utf-8")
want = json.loads(GOLDEN.read_text(encoding="utf-8"))
for v, p in want["pages"].items():
    got = without_added(now_golden["pages"].get(v))
    check(got == p, f"golden: every recorded key and value of {v}'s page is unchanged"
          + ("" if got == p else f" (first difference in {next((g for g in p if got.get(g) != p[g]), '?')})"))
check(now_golden["html_sha256"] == want["html_sha256"], "golden: the HTML of every page and the index is byte-identical")

# --- shape: everything of the golden's pages but the words of km's rows (tests/fixtures/dashboard/shape.json) --
# A change of wording re-records the golden; this one stays: on every row km builds, `line` and `todo`
# are masked (an empty todo stays empty), `detail` is dropped and `also` and `notes` count only, while every other key and value
# (kind, action, check_failed, link included) and all other rows, notes and pages compare in full.
# Re-record only for a change that means to alter what a row asks for:  --write-shape
SHAPE = Path(__file__).parent / "fixtures" / "dashboard" / "shape.json"
WORDS = {"line", "todo", "detail", "also", "notes"}


def shape_of(pages: dict) -> dict:
    def mask(r: dict) -> dict:
        if r.get("origin") != "km" or "id" not in r:     # a draft or another tool's row: as it is
            return r
        out = {k: v for k, v in r.items() if k not in WORDS}
        out.update({k: "<text>" if r.get(k) else "" for k in ("line", "todo")}, also=len(r.get("also", [])), notes=len(r.get("notes", [])))
        return out
    return {v: {**p, **{g: [mask(r) for r in p[g]] for g in ("turn", "wait", "pages")}} for v, p in pages.items()}


now_shape = shape_of(now_golden["pages"])
if "--write-shape" in sys.argv:
    SHAPE.write_text(json.dumps(now_shape, indent=1, sort_keys=True) + "\n", encoding="utf-8")
want_shape = json.loads(SHAPE.read_text(encoding="utf-8"))
for v, p in want_shape.items():
    got = now_shape.get(v)
    check(got == p, f"shape: {v}'s page asks for the same steps as recorded, words aside"
          + ("" if got == p else f" (first difference in {next((g for g in p if got.get(g) != p[g]), '?')})"))
check(set(now_shape) == set(want_shape), "shape: the same pages as recorded")

print(f"dashboard_check: {'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)
