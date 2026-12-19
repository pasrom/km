"""Rows another tool wrote for `km dashboard`: files in the version-1 rows format, read, checked and
shown in their own section per source. km executes nothing for them: a producer (a script of a tool
the user installed, run by the user) writes the file, km only reads it.

    {"km_rows": 1, "source": "tracker", "generated_at": "2031-03-14T07:00:00Z", "complete": true,
     "rows": [{"id": "ABC-1:done", "for": "some-login", "group": "turn", "line": "ABC-1 is done, its PR is open",
               "todo": "Merge or close the PR.", "link": "https://tracker.example/ABC-1", "since": "2031-03-10", "pr": 12}]}

A file that is too large, not JSON (nested too deeply too), of another version, whose `source` is not
its file name (tracker.json holds source "tracker") or with an invalid row makes the whole source
"not checked" with a fixed reason (never the file's text); `complete: false` shows the rows marked
incomplete; data older than STALE_HOURS is marked stale. km computes the age and the order itself.

`for` names the person: {"login": "..."} or {"initials": "..."}, or a bare string, which is looked up
as a login first (case-insensitively, through the people map) and else taken as initials; where a
login and initials could be the same letters, the object form says which is meant. A {"login": ...}
the people map lacks names nobody's initials: it is counted as unknown, and shows only on the page of
that login when no initials are known for it. A viewer known by login only has no initials, so an
{"initials": ...} row is never on their page, whatever the letters of their login. Initials never start
with `@` or `team:` (km dashboard's names for a login and a team): "@login", bare or as a login, is that
login in any case, and {"initials": "@..."} or "team:..." names nobody (counted as unknown).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

VERSION = 1
MAX_BYTES = 256 * 1024
MAX_ROWS = 200
MAX_TEXT = 200
STALE_HOURS = 24
FUTURE_SLACK = dt.timedelta(minutes=5)
GROUPS = ("turn", "waiting", "info")
SOURCE_RE = re.compile(r"[a-z0-9-]{1,32}")
ID_RE = re.compile(r"[\w.:#/-]{1,120}", re.ASCII)
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]")
NOT_CHECKED = "not checked"


def load(path: Path) -> dict:
    """A rows file as the snapshot keeps it: its name and text, or why it could not be read."""
    entry = {"file": path.name, "text": None, "error": None}
    try:
        data = path.read_bytes()
    except OSError:
        entry["error"] = "the file could not be read"
        return entry
    if len(data) > MAX_BYTES:
        entry["error"] = f"over {MAX_BYTES // 1024} KiB"
        return entry
    try:
        entry["text"] = data.decode("utf-8")
    except UnicodeDecodeError:
        entry["error"] = "not UTF-8"
    return entry


def drop_folder(folder: Path) -> list[dict]:
    return [load(f) for f in sorted(folder.glob("*.json")) if f.is_file()] if folder.is_dir() else []


def utc(s) -> dt.datetime | None:
    """An RFC 3339 time in UTC (Z or +00:00), else None."""
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|\+00:00)", s):
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def since_of(s) -> tuple[str, dt.datetime] | None:
    """(the normalised value, the instant to count days from) of a date or a UTC time."""
    if isinstance(s, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", s):
        try:
            d = dt.date.fromisoformat(s)
        except ValueError:
            return None
        return s, dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)
    w = utc(s)
    return (w.isoformat().replace("+00:00", "Z"), w) if w else None


def clean(s) -> str:
    return CONTROL.sub("", s).strip() if isinstance(s, str) else ""


def parse(entry: dict, now: dt.datetime, taken: set[str]) -> dict:
    """One source from its snapshot entry: state ok, incomplete or not checked (with a fixed reason),
    whether it is stale, and its checked rows in km's order. TAKEN: source names already shown."""
    stem = re.sub(r"[^a-z0-9-]", "-", Path(str(entry.get("file") or "rows")).stem.lower())[:32] or "rows"
    out = {"source": stem, "file": str(entry.get("file") or ""), "state": NOT_CHECKED, "reason": "", "generated_at": None,
           "stale": False, "rows": [], "duplicates": 0, "links_dropped": 0}

    def bad(reason: str) -> dict:
        out["reason"] = reason
        return out

    if entry.get("error") or not isinstance(entry.get("text"), str):
        return bad(entry.get("error") or "the file could not be read")
    if len(entry["text"].encode("utf-8")) > MAX_BYTES:
        return bad(f"over {MAX_BYTES // 1024} KiB")
    try:
        doc = json.loads(entry["text"])
    except (ValueError, RecursionError):     # RecursionError: nested too deeply to decode
        return bad("not valid JSON")
    if not isinstance(doc, dict):
        return bad("not a JSON object")
    v = doc.get("km_rows")
    if type(v) is not int or v != VERSION:
        return bad(f"a newer format (km_rows {v}) than this km reads" if type(v) is int and v > VERSION else
                   "km_rows is not 1")
    if not isinstance(doc.get("source"), str) or not SOURCE_RE.fullmatch(doc["source"]):
        return bad("source is not a short name (a-z, 0-9, -)")
    if Path(str(entry.get("file") or "")).stem != doc["source"]:   # shown under the file's name, not the one it claims
        return bad("source is not the file name (without .json)")
    out["source"] = doc["source"]
    if doc["source"] in taken:
        return bad("another file has the same source name")
    gen = utc(doc.get("generated_at"))
    if gen is None:
        return bad("generated_at is not a UTC time")
    if gen > now + FUTURE_SLACK:
        return bad("generated_at is in the future")
    out["generated_at"] = gen.isoformat().replace("+00:00", "Z")
    if not isinstance(doc.get("complete"), bool):
        return bad("complete is not true or false")
    rows = doc.get("rows")
    if not isinstance(rows, list):
        return bad("rows is not a list")
    if len(rows) > MAX_ROWS:
        return bad(f"over {MAX_ROWS} rows")
    got = []
    for i, r in enumerate(rows, 1):
        row, why = check_row(r)
        if why:
            return bad(f"row {i}: {why}")
        got.append(row)
    got.sort(key=lambda r: (GROUPS.index(r["group"]), r["since_at"], r["id"].encode("utf-8")))
    seen, kept = set(), []
    for r in got:
        if r["id"] in seen:
            out["duplicates"] += 1
            continue
        seen.add(r["id"])
        kept.append(r)
    out["links_dropped"] = sum(1 for r in kept if r["link_dropped"])
    out["rows"] = kept
    out["state"] = "ok" if doc["complete"] else "incomplete"
    out["reason"] = "" if doc["complete"] else "the source says its data is incomplete"
    out["stale"] = now - gen > dt.timedelta(hours=STALE_HOURS)
    return out


def check_row(r) -> tuple[dict | None, str]:
    """(the row, '') or (None, why it is invalid). A link that is not https is dropped, not fatal."""
    if not isinstance(r, dict):
        return None, "not an object"
    if not isinstance(r.get("id"), str) or not ID_RE.fullmatch(r["id"]):
        return None, "id is missing or not a short name"
    kind, who = for_of(r.get("for"))
    if not who or len(who) > 64:
        return None, "for is missing (a string, or an object with login or initials)"
    if r.get("group") not in GROUPS:
        return None, "group is not turn, waiting or info"
    line, todo = clean(r.get("line")), clean(r.get("todo"))
    if not line:
        return None, "line is missing"
    if len(line) > MAX_TEXT or len(todo) > MAX_TEXT:
        return None, f"line or todo over {MAX_TEXT} characters"
    if r.get("todo") is not None and not isinstance(r.get("todo"), str):
        return None, "todo is not text"
    since = since_of(r.get("since"))
    if since is None:
        return None, "since is not a date or a UTC time"
    pr = r.get("pr")
    if pr is not None and not (type(pr) is int and pr > 0):
        return None, "pr is not a pull request number"
    link = r.get("link")
    dropped = link is not None and not (isinstance(link, str) and re.fullmatch(r"https://[^\s\"'<>`]{1,2000}", link))
    return {"id": r["id"], "for": who, "for_kind": kind, "group": r["group"], "line": line, "todo": todo,
            "link": None if dropped or link is None else link, "link_dropped": dropped,
            "since": since[0], "since_at": since[1].isoformat(), "pr": pr}, ""


def for_of(v) -> tuple[str, str]:
    """(login | initials | any, the name) of a row's `for`; any: a bare string, a login first."""
    if isinstance(v, dict) and len(v) == 1:
        (kind, name), = v.items()
        return (kind, clean(name)) if kind in ("login", "initials") else ("", "")
    return "any", clean(v)


def for_viewer(sources: list[dict], viewer: str, who, known: set[str] | None, now: dt.datetime, open_prs: set[int],
               viewer_login: str | None = None) -> list[dict]:
    """Each source's section for VIEWER (initials, or VIEWER_LOGIN when no initials are known): the rows
    whose `for` names the viewer, with their age; how many rows name a person the people map does not
    know (KNOWN: its initials, None without a map). A viewer known by login only has no initials: a row
    for {"initials": ...} is never theirs."""
    me = "@" + viewer_login if viewer_login else viewer
    out = []
    for s in sources:
        rows, unknown = [], 0
        for r in s["rows"]:
            person = person_of(r, who, viewer_login)
            if known is not None and person not in known:
                unknown += 1
            if person != me or (viewer_login and r.get("for_kind") == "initials"):     # initials are never a login's
                continue
            at = dt.datetime.fromisoformat(r["since_at"])
            rows.append({**{k: v for k, v in r.items() if k != "since_at"}, "origin": f"source:{s['source']}",
                         "age_days": max(0, (now - at).days), "pr_open": r["pr"] in open_prs})
        out.append({**{k: v for k, v in s.items() if k != "rows"}, "unknown": unknown, "rows": rows})
    return out


def person_of(r: dict, who, viewer_login: str | None) -> str | None:
    """Whom a row's `for` names: initials, "@" + VIEWER_LOGIN for that login (GitHub logins compare
    case-insensitively), or None for a login the people map lacks (never the login taken as initials).
    Initials never start with `@` or `team:`: a `for` of "@login" (bare or as login) is that login, and
    {"initials": "@..."} or any "team:..." names nobody."""
    kind, name = r.get("for_kind"), r["for"]
    if name.startswith("team:") or (kind == "initials" and name.startswith("@")):
        return None
    if name.startswith("@"):
        kind, name = "login", name[1:]
    if kind == "initials":
        return name
    if mapped := who.initials(name):
        return mapped
    if viewer_login and name.lower() == viewer_login.lower():
        return "@" + viewer_login
    return None if kind == "login" else name     # a bare string no login matches: initials
