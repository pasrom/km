"""Writes brain.json beside it: a km dashboard snapshot with invented data (GraphQL-shaped open pull
requests and the other reads), one pull request per rule and case. Change a case here, then
    python3 tests/fixtures/dashboard/make_fixture.py tests/fixtures/dashboard/brain.json"""
import json, sys
H = lambda n: f"{n:040x}"
NOW = "2031-03-14T08:00:00+00:00"
def u(login, bot=False): return {"__typename": "Bot" if bot else "User", "login": login}
def pr(n, author, title, *, draft=False, mergeable="MERGEABLE", labels=("km:needs-human",), prepared=True,
       ci="SUCCESS", other_checks=(), requests=(), latest=(), reviews=(), threads=(), comments=(), timeline=(),
       committed="2031-03-01T10:00:00Z", created="2031-03-01T09:00:00Z", body=None):
    head = H(n)
    checks = ([{"__typename": "CheckRun", "name": "validate", "status": "COMPLETED" if ci else "IN_PROGRESS",
                "conclusion": ci, "detailsUrl": f"https://github.com/o/brain/actions/runs/{n}/job/1",
                "checkSuite": {"workflowRun": {"workflow": {"name": "ci"}}}}] if ci != "NONE" else [])
    checks += [{"__typename": "CheckRun", "name": name, "status": "COMPLETED", "conclusion": "SUCCESS", "detailsUrl": "https://github.com/o/brain/actions/runs/9",
                "checkSuite": {"workflowRun": {"workflow": {"name": name}}}} for name in other_checks]
    return {"number": n, "title": title, "url": f"https://github.com/o/brain/pull/{n}", "isDraft": draft,
            "createdAt": created, "body": body if body is not None else (f"Last reviewed: {head}\n" if prepared else "A change."),
            "mergeable": mergeable, "baseRefName": "main", "headRefOid": head, "author": u(author),
            "labels": {"nodes": [{"name": x} for x in labels]},
            "reviewRequests": {"nodes": [{"requestedReviewer": u(r)} for r in requests]},
            "latestReviews": {"nodes": [{"author": u(a), "authorAssociation": (more or ["MEMBER"])[0], "state": st, "submittedAt": at,
                                         "commit": {"oid": more[1] if len(more) > 1 else head}}      # the review's commit: the head unless given
                                        for a, st, at, *more in latest]},
            "reviews": {"nodes": [{"author": u(a, a.endswith("[bot]")), "state": st, "submittedAt": at,
                                   "url": f"https://github.com/o/brain/pull/{n}#review-{i}"} for i, (a, st, at) in enumerate(reviews)]},
            "reviewThreads": {"nodes": [{"isResolved": res, "first": {"nodes": [{"author": u(f), "createdAt": "2031-03-02T10:00:00Z",
                                         "url": f"https://github.com/o/brain/pull/{n}#discussion_r{i}"}]},
                                         "last": {"nodes": [{"author": u(la), "createdAt": "2031-03-03T10:00:00Z",
                                                             "url": f"https://github.com/o/brain/pull/{n}#discussion_r{i}x"}]}}
                                        for i, (f, la, res) in enumerate(threads)]},
            "comments": {"nodes": [{"author": u(a, bot), "createdAt": at, "url": f"https://github.com/o/brain/pull/{n}#issuecomment-{i}"}
                                   for i, (a, at, bot) in enumerate(comments)]},
            "commits": {"nodes": [{"commit": {"oid": head, "committedDate": committed,
                                              "statusCheckRollup": {"contexts": {"nodes": checks}}}}]},
            "timelineItems": {"nodes": list(timeline)}}
def req_event(who, at, by="alice"): return {"__typename": "ReviewRequestedEvent", "createdAt": at, "actor": u(by), "requestedReviewer": u(who)}
def label_event(who, at, bot=False): return {"__typename": "LabeledEvent", "createdAt": at, "label": {"name": "km:ready"}, "actor": u(who, bot)}
DIGEST = "c0ffee00c0ffee00"      # the content digest of every page at the head
THEN = {"digest": DIGEST, "status": "review", "owners": ["BOB"], "level": "human"}   # a page at an older approval's commit
AI = {"level": "ai", "signed": False, "status": "review", "owners": ["ALI"], "read": True, "digest": DIGEST}
HUM = {"level": "human", "signed": False, "status": "review", "owners": ["ALI"], "read": True, "digest": DIGEST}
def docs(*ds): return [{"path": f"plant/page-{i}.md", **d} for i, d in enumerate(ds)]
def files(ds, extra=()): return [{"filename": d["path"], "previous_filename": None, "status": "modified", "sha": H(1000 + i)} for i, d in enumerate(ds)] + \
    [{"filename": "plant/_index.md", "previous_filename": None, "status": "modified", "sha": H(999)}] + \
    [{"filename": x, "previous_filename": None, "status": "modified", "sha": H(998)} for x in extra]
P, D, R, O = [], {}, {}, {}
def add(p, ds=(AI,), runs=None, overlap=None, extra=(), unread=False):
    P.append(p); n = str(p["number"])
    d = docs(*ds)
    D[n] = None if unread else d
    FILES[n] = None if unread else files(d, extra)
    if runs is not None: R[n] = runs
    if overlap is not None: O[n] = overlap
FILES = {}
add(pr(101, "alice", "Pump curve note", mergeable="CONFLICTING"), overlap=["plant/page-0.md"])                       # A1
add(pr(102, "alice", "Valve list", ci="FAILURE"))                                                                   # A2
add(pr(103, "alice", "Tank sensor comparison", threads=[("bob", "bob", False), ("bob", "bob", True)]))  # A3; W4 for bob
add(pr(104, "alice", "Flow meter note", comments=[("bob", "2031-03-05T10:00:00Z", False)]))                         # A4
add(pr(105, "alice", "Heater note", prepared=False, comments=[("github-actions", "2031-03-05T10:00:00Z", True)]))     # A5, the bot's comment is no A4
add(pr(106, "alice", "Commissioning checklist", labels=("km:needs-human",)), ds=(HUM,))                             # A6
add(pr(107, "alice", "Dosing pump fault", latest=[("bob", "APPROVED", "2031-03-04T10:00:00Z")],
       reviews=[("bob", "APPROVED", "2031-03-04T10:00:00Z")], committed="2031-03-03T10:00:00Z",
       comments=[("alice", "2031-03-05T10:00:00Z", False)]), ds=({**HUM, "owners": ["BOB"]},))                     # A7: bob approved the head, owns the page
add(pr(108, "alice", "Calibration procedure", requests=["bob"], timeline=[req_event("bob", "2031-03-12T08:00:00Z")]), ds=(HUM,))  # W1; R1 for bob
add(pr(109, "alice", "Start-up note", mergeable="CONFLICTING"), overlap=[])                                          # A8
add(pr(110, "alice", "Glossary", ci="NONE"), runs=[])                                                               # A9 no-record
add(pr(111, "alice", "Glossary additions", labels=("km:ready",), timeline=[label_event("bob", "2031-03-02T10:00:00Z")]))  # W2; M1 for dave
add(pr(112, "alice", "Fork note", ci="NONE"), runs=[{"name": "ci", "status": "completed", "conclusion": "action_required", "event": "pull_request", "url": "https://github.com/o/brain/actions/runs/112"}])  # W3; M2 for dave
add(pr(113, "bob", "Heat exchanger study", draft=True, mergeable="CONFLICTING"), overlap=[])                         # bob's draft
add(pr(114, "carol", "Valve test record", requests=["alice"], timeline=[req_event("alice", "2031-03-08T08:00:00Z", "carol")]),
    ds=({**AI, "owners": ["BOB"]},))                                                                                 # R1 for alice; R3 for bob
add(pr(115, "carol", "Level switch note", threads=[("bob", "carol", False)]))                                       # R2 for bob
add(pr(116, "alice", "Mixed case", mergeable="CONFLICTING", threads=[("bob", "bob", False)]), ds=(HUM,), overlap=[])  # A3 + A6 + A8 chips
add(pr(117, "alice", "Wait and index", mergeable="CONFLICTING", requests=["bob"],
       timeline=[req_event("bob", "2031-03-01T08:00:00Z")]), overlap=[])                                               # W1 (overdue), A8 chip
add(pr(118, "alice", "Green from another workflow", ci="NONE", other_checks=("approve-fork-ci",)), runs=[])           # ci none, not pass
add(pr(119, "alice", "Workflow change", ci="NONE"), runs=[{"name": "approve-fork-ci", "status": "completed", "conclusion": "skipped",
                                                          "event": "pull_request_target", "url": "https://github.com/o/brain/actions/runs/119"}],
    extra=(".github/workflows/x.yml",))                                                                              # A9 control-file; M2 for dave
add(pr(120, "alice", "Reviewed once", reviews=[("bob", "COMMENTED", "2031-03-02T08:00:00Z")]), ds=(HUM,))          # bob asked already: no A6
add(pr(121, "alice", "Unread files", ci="NONE"), unread=True)                                                       # files and runs not checked
add(pr(122, "alice", "Unread pages", mergeable="CONFLICTING"), ds=({**HUM, "read": False},))                          # blobs and overlap not read
# rule A: bob, asked to review, commented after alice's last push: it waits for alice
add(pr(123, "alice", "Answered by a comment", requests=["bob"], timeline=[req_event("bob", "2031-03-02T08:00:00Z")],
       comments=[("bob", "2031-03-06T10:00:00Z", False)]))                                                          # A4 for alice; W5 for bob
add(pr(124, "alice", "Pushed after the comment", requests=["bob"], timeline=[req_event("bob", "2031-03-02T08:00:00Z")],
       comments=[("bob", "2031-03-04T10:00:00Z", False)], committed="2031-03-10T10:00:00Z"))                         # R1 for bob, 3 days (from the push)
add(pr(125, "alice", "Asked again", requests=["bob"], timeline=[req_event("bob", "2031-03-02T08:00:00Z"), req_event("bob", "2031-03-09T08:00:00Z")],
       reviews=[("bob", "CHANGES_REQUESTED", "2031-03-05T10:00:00Z")]))                                              # re-requested after the review: R1 for bob
# the author's own km:ready label: km ready decides (it reads the levels at the base, this page does not)
add(pr(126, "alice", "Labelled by its author", labels=("km:ready",), timeline=[label_event("alice", "2031-03-02T10:00:00Z")]))  # W2 noted; M3 for dave
# approvals km approve --by must not take: an outsider (public repository), and a login that only looks
# like initials (carol is CAR in the people map; the login car is someone else)
add(pr(127, "alice", "Outsider approval", latest=[("mallory", "APPROVED", "2031-03-04T10:00:00Z", "NONE")],
       reviews=[("mallory", "APPROVED", "2031-03-04T10:00:00Z")], committed="2031-03-05T10:00:00Z"), ds=(HUM,))       # A7 for alice, @mallory, no --by
add(pr(128, "alice", "Initials-like login", latest=[("car", "APPROVED", "2031-03-04T10:00:00Z", "CONTRIBUTOR")],
       reviews=[("car", "APPROVED", "2031-03-04T10:00:00Z")], committed="2031-03-05T10:00:00Z"), ds=(HUM,))         # A7 for alice, @car, no --by
# A7: bob's approval is of an older commit; the author pushed after it
add(pr(129, "alice", "Approved before the push", latest=[("bob", "APPROVED", "2031-03-04T10:00:00Z", "MEMBER", H(9129))],
       reviews=[("bob", "APPROVED", "2031-03-04T10:00:00Z")], committed="2031-03-05T10:00:00Z"), ds=({**HUM, "owners": ["BOB"]},))  # A7 stale
# A7: bob's approval is of an older commit, but the page's content there is the same as at the head
add(pr(132, "alice", "Approved before a bookkeeping push", latest=[("bob", "APPROVED", "2031-03-04T10:00:00Z", "MEMBER", H(9132))],
       reviews=[("bob", "APPROVED", "2031-03-04T10:00:00Z")], committed="2031-03-05T10:00:00Z"), ds=({**HUM, "owners": ["BOB"]},))  # A7, --by
# A7 over A4: bob approved the head after alice's last push and comment (the usual case), so A4 fires too
add(pr(131, "alice", "Approved after the last push", latest=[("bob", "APPROVED", "2031-03-04T10:00:00Z")],
       reviews=[("bob", "APPROVED", "2031-03-04T10:00:00Z")], committed="2031-03-03T10:00:00Z"), ds=({**HUM, "owners": ["BOB"]},))  # A7 leads, A4 chip
# A3 no more: bob requested changes, alice pushed and asked bob again; it waits on bob
add(pr(130, "alice", "Fixed and asked again", requests=["bob"], latest=[("bob", "CHANGES_REQUESTED", "2031-03-05T10:00:00Z")],
       reviews=[("bob", "CHANGES_REQUESTED", "2031-03-05T10:00:00Z")], committed="2031-03-08T10:00:00Z",
       timeline=[req_event("bob", "2031-03-02T08:00:00Z"), req_event("bob", "2031-03-09T08:00:00Z")]))           # W1 for alice; R1 for bob
pages = [
    {"path": "plant/overdue.md", "status": "accepted", "owners": ["BOB"], "signoff": "human", "review_by": "2031-03-01", "title": "Overdue"},
    {"path": "plant/soon.md", "status": "accepted", "owners": ["BOB"], "signoff": "human", "review_by": "2031-04-02", "title": "Soon"},
    {"path": "plant/later.md", "status": "accepted", "owners": ["BOB"], "signoff": "human", "review_by": "2031-09-01", "title": "Later"},
    {"path": "plant/in-review-ai.md", "status": "review", "owners": ["BOB"], "signoff": "ai", "review_by": None, "title": "AI"},
    {"path": "plant/in-review-human.md", "status": "review", "owners": ["BOB"], "signoff": "human", "review_by": None, "title": "Human"},
    {"path": "plant/draft.md", "status": "draft", "owners": ["BOB"], "signoff": "ai", "review_by": None, "title": "Draft"},
    {"path": "plant/alices.md", "status": "accepted", "owners": ["ALI"], "signoff": "human", "review_by": "2031-03-01", "title": "Not bob's"},
]
snap = {"repo": "o/brain", "now": NOW, "today": "2031-03-14", "default_branch": "main", "prs": P, "files": FILES, "docs": D, "runs": R, "overlap": O,
        "review_pages": {f"{H(9129)}:plant/page-0.md": {**THEN, "digest": "0badc0de0badc0de"},  # #129 changed, #132 the same
                         f"{H(9132)}:plant/page-0.md": THEN},
        "maintainers": ["DAV"], "maintainers_kind": "initials", "pages": pages, "mentions": {}, "local_commit": H(7), "requests": 12, "notes": [], "viewer_login": "alice",
        "people": {"alice": "ALI", "bob": "BOB", "carol": "CAR", "dave": "DAV"}}
json.dump(snap, open(sys.argv[1], "w"), indent=1, sort_keys=True)
