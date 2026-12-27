"""Validate knowledge-base frontmatter against the km schema — a strict OKF v0.1 profile.

Part of the km package. Loads km's own `schema.base.yaml` (canonical) merged with the brain's
optional `schema.local.yaml` overlay (skip_prefixes / exempt_files / repo-only fields). A
`schema.base.yaml` left in the brain from the copy-in days is ignored with a warning; a legacy
`schema.yaml` serves as the overlay while there is no schema.local.yaml.

Two modes: whole repo (git ls-files, TRACKED .md only) or per-file args (pre-commit).
Exit code 0 if no errors, 1 otherwise. Warnings never fail the build.
Run:  km validate [--root DIR] [--signoff-since BASE] [FILE ...]

--signoff-since BASE (a pull request's check): every doc the branch adds or changes since its merge
base with BASE must be signed off before the merge (with FILEs, those of them). Retired passes, and
served with an `approved_digest` that matches its content, as `km approve` writes it (a moved doc
counts as itself); an approval written by hand, without one, binds nothing to the text and fails, and
so does one from before km recorded digests that `km approve` kept for text the branch changed. A
doc a person must sign off may stay in review once an AI pre-review is recorded (`reviewed_by`);
anything else is a `signoff` error. A doc whose status and approved content (the digest fields and
body) match the merge base is skipped, so a ripple edit to `related:` or `tags:` never asks for a new
sign-off, and a doc approved before km recorded a digest passes until a PR changes its content.
A doc at a path the merge base lacks, served with an approval it did not get in the branch (not served at
some commit of it, added in review or sent back with `km demote`, and approved otherwise since), fails at
any level: the digest binds the text, not the path, so a copy keeps
the original's approval, and so does a doc (new, or at an existing path whose approval the branch changed: a
copy written over it) whose approval another doc in the brain still holds at HEAD. A copy from outside the
brain written over an existing path reads like an approval renewed in place and passes. A doc added and
approved in one commit is no sign-off in the branch either: add it in review, approve in a separate commit.
A move and a stub at the old path in one commit is no move git pairs: the doc counts as new (move first,
stub in a commit of its own).
A move git pairs as a rename keeps its approval only with the approved_digest the old path had at the merge
base; with another one, or none there, it counts as new, and so does a move whose renames, followed commit
by commit, do not lead back to a path with its approved_digest. Like every
sign-off check this reads metadata, not authentication: it catches a copy made by accident or by an agent,
not an approval forged by hand.
A doc whose approval level (km.common.approval_level) the branch lowers from human to ai, by its own
fields or by a change of approval_default (then every doc it lowers, changed or not), needs a person's
sign-off in the branch (lowered_problem); raising the level asks for nothing. The level is compared with
the doc's path at the merge base as git pairs it over the range, else as its renames, followed commit by
commit, lead back (origin_of). A new doc at level ai (or one from a path that was no doc there) in a branch that removes a doc at
level human (or one whose frontmatter km did not read) that no changed doc descends from counts as that doc lowered: a
rename with a rewrite is no rename git pairs, so the two cannot be told apart (remove the doc in a pull
request of its own). So does one beside a doc at level human the branch retires (superseded or obsolete,
whatever its superseded_by names, also after a move) or moves where it is no doc (skip_prefixes, an exempt
name): a moved doc carries its origin on only while it stays a doc in use. And one the branch ties to a doc at level human it keeps but rewrites,
git pairing the old text with the new path once the rewrite is broken up (`-B -M`). Text copied into a doc
that already exists at level ai, or a change split across pull requests, is not seen here. A doc the branch changes
that the merge base checked and HEAD's skip_prefixes, exempt_files or reserved_no_frontmatter leave out
fails (hidden_docs), and so does a change that lets a doc pass with less (settings_weakened) in a
branch that also changes docs or turns approval_default to ai.

A tracked doc whose path has a part a clone on Windows cannot check out (km.common.unportable) is
`portable-name`: a WARNING.

A link in the body of any tracked .md outside skip_prefixes (an `_index.md`, a README and other exempt
or reserved files included) whose target the git index does not list is `dead-link`: a WARNING, once per
target and doc, with a hint where one applies (a case mismatch, a missing .md, a path that leaves the
repository, a backslash, a path on one machine). Checked: inline and reference links, HTML src/href (a
reference definition only where its target looks like a link: <...>, a URL scheme, a / or \\, an
#anchor, . or .., or a file extension; `[Status]: open` is a label line, not a link); a target resolves
document-relative, then from the root (a leading / means the root), may be a file of any type or a folder
(a trailing / a folder only), and counts below a mounted brain that is not checked out or below a mount
inside a mount. Not checked: URLs, an anchor alone (and the anchor part of a link),
links in code (indented and fenced blocks, code spans) or HTML comments, [[wiki]] links, and anything
outside a git work tree. With FILEs, those files are checked against the whole index.

The `## Ownership` section of CONVENTIONS.md (km.ownership), in whole-repo runs only: `ownership-stale`
(the generated mounted-repositories table differs from .gitmodules), `ownership-markers` (its begin or
end line missing, doubled or out of order), `ownership-topic` (a mount without km-owns),
`ownership-home` (a row of the hand-written Topic table with no link and no URL) and
`ownership-duplicate` (a topic, case-folded, in two rows): all WARNINGS. A dead link in a row is
`dead-link`.

A served doc whose content changed since its approval (`approved_digest`, see km.common.DIGEST_FIELDS)
is `approval-stale`: an ERROR with the gate on (a team brain), a WARNING without it.

--- km GATE (opt-in, ADVISORY — a metadata lint, not an enforcement boundary) ---
When `schema.local.yaml` sets `gate.enabled: true`, extra checks run, keyed per concern:
  * secret   (ERROR)   AWS/GitHub keys, private-key headers in ANY tracked doc (incl. exempt/reserved,
                       excl. skip_prefixes) — a key needs no frontmatter
  * leak     (ERROR)   forbidden terms + external emails in a CUSTOMER-facing doc (audience==customer);
                       forbidden terms also in any doc under `term_scan_prefixes`; and, with
                       `project_prefix`, a project folder's name in any doc outside that folder
  * bergab   (ERROR)   a served doc (status==served_status) links to an unfinished (draft/review) doc;
                       a link to obsolete is a WARNING, and so is one to superseded unless its
                       superseded_by chain reaches the doc itself or a doc it also links; one finding
                       per linked target
  * freshness(WARNING) a served doc whose `review_by` is in the past is stale
Scans normalise NFKC + strip Unicode format chars (Cf) + emphasis. The LINK scan strips code fences;
the secret/leak scans see the whole document (stricter: a forbidden term inside a code sample still
fails). `forbidden_terms` may live inline or in a gitignored `forbidden_terms_file`; a configured-but-
missing file is a WARNING, not silent. Malformed OR unknown gate config fails fast with a clear message.
Gate off/absent = plain behaviour, unchanged. Config keys (optional): enabled, served_status
(default 'accepted'), customer_audience (default 'customer'), forbidden_terms (list),
forbidden_terms_file (path), email_allowlist (list), term_scan_prefixes (list), project_prefix (str),
project_code_pattern (regex). The path-scoped term scan and the project codes run in the text pre-pass
with the secrets, so they also see exempt and _index files; project codes are the tracked subfolders
of project_prefix (fully matching project_code_pattern, if set). Editable-metadata advisory check: catches honest
mistakes before commit, does NOT stop a determined author (that is the publish/release step's job).
"""
from __future__ import annotations

import argparse
import datetime
import functools
import re
import sys
import unicodedata
import urllib.parse
from collections import defaultdict, deque
from pathlib import Path

import yaml

from km.common import arg_path, as_date, APPROVAL_DEFAULT, APPROVAL_FIELDS, APPROVAL_LEVELS, EXEMPT, approval_default_of, approval_level, body_of, is_ai_approver, doc_at, OVERLAY, PIN, RETIRED_STATUS, ROOT, SCHEMA, approval_problem, approved_digest, colliding_keys, REFUSED, unquoted_scalars, as_list, brain_path, folder_of, fresh_run, known_file, pin_state, resolve_slug, submodule_prefixes, tracked_md, under, unportable_part, mount_paths, paths_by_lower, tracked_paths
from km import ownership
from km.cites import opaque as cite_opaque, problems as cite_problems, uncited
from km.paths import git
from km.pins import movable_refs
from km.common import BASE, OVERLAY_NAMES, PROBLEMS, field_aliases, merged_schema, was_doc, with_aliases, off_roster, owners_of, owners_problem, people_problem, review_by_days, ticket_problem, review_by_default_problem, review_due, yaml_problem, yaml_reason, duplicate_problem
from km.common import RESERVED as RESERVED_NF
from km.common import INDEX_SKIP as INDEX_SKIP_PREFIXES   # folders left out of the index lint but still valid link targets
from km.common import SKIP as SKIP_PREFIXES

_repo_notices = [(n, f"{n} is ignored: km uses its own base schema (run `km upgrade`)")
                 for n in ("schema.base.yaml", "schema.yaml") if (ROOT / n).is_file() and ROOT / n != OVERLAY]
if OVERLAY.name == "schema.yaml":
    _repo_notices.append(("schema.yaml", "schema.yaml is read as the local overlay; `km upgrade` renames it to schema.local.yaml"))

# A schema problem that must stop a run is collected here at import and raised by main() after the
# arguments are parsed, so `km validate --help` answers whatever the schema holds: (what to print on
# stdout, the sys.exit argument); the first one wins, as when each exited at import.
_fatal: list[tuple[str, str | int]] = []

FIELDS = SCHEMA["fields"]
TYPE_RULES = SCHEMA.get("type_rules", {})
SOFT_RULES = SCHEMA.get("type_rules_soft", {})
def _status_rules(raw) -> dict[tuple[str, str], list]:
    """status_rules keys are `<status>_<requires|recommends|forbids>`; a key the brain adds must also
    name a status the schema knows. Anything else fails fast, so a typo never switches a rule off.
    km's own keys are exempt from the status check: a brain may rename its statuses."""
    known = set((FIELDS.get("status") or {}).get("enum") or [])
    own = set(BASE.get("status_rules") or {})
    out, bad = {}, []
    if not isinstance(raw, dict | None):
        _fatal.append(("", f"schema: status_rules must map <status>_<requires|recommends|forbids> to [fields], got {raw!r}"))
        return out
    for key, fields in (raw or {}).items():
        st, _, kind = str(key).rpartition("_")
        if (not st or (known and key not in own and st not in known)
                or kind not in ("requires", "recommends", "forbids") or not isinstance(fields, list | None)):
            bad.append(str(key))
        elif fields is not None:      # left empty (every entry commented out): no rule, as km's own keep theirs
            out[(st, kind)] = fields
    if bad:
        _fatal.append(("", f"schema: status_rules key(s) {', '.join(bad)} must be <status>_<requires|recommends|forbids>: "
                           f"[fields], with a status from the schema"))
    return out


STATUS_RULES = _status_rules(SCHEMA.get("status_rules"))

# --- km gate config (opt-in) with fail-fast validation ---
_GATE_KEYS = {
    "enabled", "served_status", "customer_audience",
    "forbidden_terms", "forbidden_terms_file", "email_allowlist",
    "term_scan_prefixes", "project_prefix", "project_code_pattern",
}
_gate_raw = SCHEMA.get("gate")
_gate_cfg_errors: list[str] = []
_gate_notices: list[str] = []
GATE: dict = {}
GATE_ON = False
if _gate_raw is not None:
    if not isinstance(_gate_raw, dict):
        _gate_cfg_errors.append(f"gate: must be a mapping, got {type(_gate_raw).__name__}")
    else:
        GATE = _gate_raw
        for _k in GATE:
            if _k not in _GATE_KEYS:
                _gate_cfg_errors.append(f"unknown gate key {_k!r} (allowed: {', '.join(sorted(_GATE_KEYS))})")
        if "enabled" in GATE and not isinstance(GATE["enabled"], bool):
            _gate_cfg_errors.append("gate.enabled must be true/false")
        for _k in ("served_status", "customer_audience", "forbidden_terms_file", "project_prefix",
                   "project_code_pattern"):
            if _k in GATE and not isinstance(GATE[_k], str):
                _gate_cfg_errors.append(f"gate.{_k} must be a string")
        if isinstance(GATE.get("project_code_pattern"), str):
            try:
                re.compile(GATE["project_code_pattern"])
            except re.error as exc:
                _gate_cfg_errors.append(f"gate.project_code_pattern is not a valid regex: {exc}")
        for _k in ("forbidden_terms", "email_allowlist", "term_scan_prefixes"):
            if _k in GATE and not (isinstance(GATE[_k], list) and all(isinstance(x, str) for x in GATE[_k])):
                _gate_cfg_errors.append(f"gate.{_k} must be a list of strings (a missing '-' makes it a string)")
        GATE_ON = bool(GATE.get("enabled"))
if _gate_cfg_errors:
    _fatal.append(("gate config error(s) in schema.local.yaml:\n" + "".join(f"  - {_e}\n" for _e in _gate_cfg_errors), 1))
    GATE, GATE_ON = {}, False                           # what follows reads the gate at import

SERVED_STATUS = GATE.get("served_status", "accepted")
CUSTOMER_AUDIENCE = GATE.get("customer_audience", "customer")
EMAIL_ALLOWLIST = [d.lower() for d in (GATE.get("email_allowlist") or [])]
_ci_raw = SCHEMA.get("check_index", False)
if not isinstance(_ci_raw, bool):                       # fail-fast on a non-bool, matching gate.enabled
    _fatal.append(("", f"schema.local.yaml: check_index must be true or false, got {_ci_raw!r}"))
CHECK_INDEX = _ci_raw
if SCHEMA.get("approval_default", "human") not in APPROVAL_LEVELS:
    _fatal.append(("", f"schema.local.yaml: approval_default must be ai or human, got {SCHEMA.get('approval_default')!r}"))
if _rbd_why := review_by_default_problem():
    _fatal.append(("", f"schema.local.yaml: {_rbd_why}"))
if _own_why := owners_problem():
    _fatal.append(("", f"schema.local.yaml: {_own_why}"))
if _people_why := people_problem():
    _fatal.append(("", f"schema.local.yaml: {_people_why}"))
if _ticket_why := ticket_problem():
    _fatal.append(("", f"schema.local.yaml: {_ticket_why}"))
_fatal.extend(("", _p) for _p in PROBLEMS)          # km.common's, raised here after the arguments, not by km.cli
PROBLEMS.clear()


def _load_terms() -> list[str]:
    terms = list(GATE.get("forbidden_terms") or [])
    tf = GATE.get("forbidden_terms_file")
    if tf:
        p = ROOT / tf
        try:
            if p.is_file():
                terms += [
                    ln.strip()
                    for ln in p.read_text(encoding="utf-8").splitlines()
                    if ln.strip() and not ln.startswith("#")
                ]
            else:
                _gate_notices.append(f"forbidden_terms_file '{tf}' configured but not found; leak-term check disabled")
        except OSError as exc:
            _gate_notices.append(f"forbidden_terms_file '{tf}' not readable ({exc.__class__.__name__}); leak-term check disabled")
    return terms


FORBIDDEN_TERMS = _load_terms()


def _folder(s: str) -> str:
    """'bms' and 'bms/' both become 'bms/', so they match 'bms/...' and never 'bmsx/...'."""
    s = s.strip("/")
    return s + "/" if s else ""


TERM_SCAN_PREFIXES = tuple(f for f in map(_folder, GATE.get("term_scan_prefixes") or []) if f)
PROJECT_PREFIX = _folder(GATE.get("project_prefix") or "")


def _load_project_codes() -> list[str]:
    """Tracked subfolders of project_prefix, so a local-only folder never changes the result."""
    if not (GATE_ON and PROJECT_PREFIX):
        return []
    pat = re.compile(GATE.get("project_code_pattern") or ".*")
    subs = {p[len(PROJECT_PREFIX):].split("/", 1)[0] for p in tracked_md()
            if p.startswith(PROJECT_PREFIX) and "/" in p[len(PROJECT_PREFIX):]}
    return sorted(c for c in subs if pat.fullmatch(c))


PROJECT_CODES = _load_project_codes()
SECRET_PATTERNS = {
    "aws-key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "aws-secret": re.compile(r"(?i)aws[_-]?secret[_-]?access[_-]?key\s*[:=]\s*['\"]?[A-Za-z0-9/+]{40}"),
    "gh-token": re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    "gh-pat": re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    "private-key": re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HYPHENS = {0x2010: "-", 0x2011: "-", 0x2012: "-", 0x2013: "-", 0x2014: "-"}
_NEXT_LINE = r"""(?:\n[ \t]*(?:"[^"\n]*"|'[^'\n]*'|\([^()\n]*\))?[ \t]*)?"""   # a title, or the `)`, on the next line
INLINE = re.compile(r"\]\([ \t]*\n?[ \t]*(?:<([^>\n]*)>[^)\n]*" + _NEXT_LINE
                    + r"|((?:[^()\n]|\([^()\n]*\))+" + _NEXT_LINE + r"))\)")   # p(1).md: one level of parentheses
REFDEF = re.compile(r"""(?m)^\s*\[(?!\^)[^\]]+\]:\s*(<[^>]*>|\S+)(?=[ \t]*$|[ \t]+["'(])""")   # (?!\^) skips footnotes; <...> keeps a spaced target; prose after it is no definition
WIKI = re.compile(r"\[\[([^\]|]+)")
HREF = re.compile(r"""<[a-z][^<>]*?\s(?:href|src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'<>`]+))""", re.I)   # not data-src
TODAY = datetime.date.today()

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:?\d{2})?)?$")

errors: list[tuple[str, str, str]] = []    # (category, path, detail); filled by main()
warnings: list[tuple[str, str, str]] = []


def is_validatable(p: str) -> bool:
    if not p or p.startswith(SKIP_PREFIXES):
        return False
    name = p.rsplit("/", 1)[-1]
    return name != "_index.md" and name not in EXEMPT


def is_doc(p: str) -> bool:
    """A doc with frontmatter: validatable and not a reserved file (index.md, log.md)."""
    return is_validatable(p) and p.rsplit("/", 1)[-1] not in RESERVED_NF


def targets(given: list[str]) -> list[str]:
    """The FILEs given (e.g. pre-commit staged files) else the whole repo."""
    if given:
        out = []
        for a in given:
            try:
                rel = arg_path(a).relative_to(ROOT).as_posix()
            except ValueError:
                print(f"skip (outside repo): {a}", file=sys.stderr)
                continue
            if rel.endswith(".md") and is_validatable(rel) and (ROOT / rel).is_file():
                out.append(rel)
        return out
    return [p for p in tracked_md() if is_validatable(p)]


def secret_targets(given: list[str]) -> list[str]:
    """Files to secret-scan: like targets() but WITHOUT the exempt/reserved/_index exclusion
    (a key needs no frontmatter), still honouring skip_prefixes."""
    if given:
        out = []
        for a in given:
            try:
                rel = arg_path(a).relative_to(ROOT).as_posix()
            except ValueError:
                continue
            if rel.endswith(".md") and not rel.startswith(SKIP_PREFIXES) and (ROOT / rel).is_file():
                out.append(rel)
        return out
    return [p for p in tracked_md() if not p.startswith(SKIP_PREFIXES)]


def frontmatter(text: str):
    if not text.startswith("---"):
        return None
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return None
    if why := yaml_problem(m.group(1), aliases=True):   # not parsed: nested aliases would expand without end
        return {"__error__": f"not read: {why}"}
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except (yaml.YAMLError, ValueError) as exc:   # ValueError: a date YAML cannot build (2026-02-30)
        return {"__error__": str(exc)}
    except Exception as exc:   # noqa: BLE001 - another value YAML cannot build: `!!bool maybe` raises KeyError
        return {"__error__": yaml_reason(exc)}
    return fm


def _known(cand: Path) -> bool:
    """A link target on disk: inside the brain it must be a file a clone has (km.common.known_file:
    not gitignored); outside the brain, which git does not list here, on disk is enough."""
    rel = brain_path(cand)
    return known_file(rel) if rel is not None else cand.exists()


def resolve_ref(rel: str, target: str) -> bool:
    target = target.split("@", 1)[0].strip()
    if not target.endswith(".md"):
        return True
    return _known(ROOT / target.lstrip("/")) or _known((ROOT / rel).parent / target)


PIN_PROBLEMS = {
    "unknown": "not in this clone's git history (a shallow clone, a rewritten commit, a renamed "
               "source); check the doc against {path}, then `km repin`",
    "untracked": "{path} is not tracked",
    "stale": "{path} changed since the pin; re-review, then `km repin`",
}


def pin_problem(field: str, pin: str) -> tuple[str, str] | None:
    """What is wrong with a path.md@hash source pin, as a warning (category, detail), or None.

    The hash names the source's own blob, or a commit that holds the source; a blob depends only on
    the file's content, so it survives a rebase or squash merge that rewrites the commit. The pinned
    content is compared with the source as staged (see km.common.pin_state)."""
    path = PIN.match(pin).group(1)
    if (old := doc_status(path.lstrip("/"))) in RETIRED_STATUS:   # before stale: repin would pin the retired text
        return "pin:old", f"{pin!r}: the source is {old}; point the doc at what replaced it"
    state = pin_state(pin)
    if state == "current":
        return None
    detail = f"{pin!r}: " + PIN_PROBLEMS[state].format(path=path)
    return ("pin:stale" if state == "stale" else f"pin:{field}"), detail


# --- gate helpers ---
_meta_cache: dict[str, tuple[str | None, list[tuple[str, str | None]]]] = {}


def _doc_meta(target_rel: str) -> tuple[str | None, list[tuple[str, str | None]]]:
    """A link target's status and its `superseded_by` values, each with the doc it resolves to, or None:
    missing, external, in a mounted brain not checked out. Repo-root-relative first, as CONVENTIONS.md writes
    the field and resolve_ref checks it, then as a link from the target would (resolve_link). The
    frontmatter is read once per run."""
    if target_rel in _meta_cache:
        return _meta_cache[target_rel]
    p = ROOT / target_rel
    st, succ = None, []
    if p.is_file():
        fm2 = frontmatter(p.read_text(encoding="utf-8-sig", errors="replace"))
        if isinstance(fm2, dict) and "__error__" not in fm2:
            st = fm2.get("status")
            succ = [(v, link_doc("", v, plain=True) or resolve_link(target_rel, v, plain=True)) for v in
                    (str(x).strip() for x in as_list(fm2.get("superseded_by")) if isinstance(x, str)) if v]
    _meta_cache[target_rel] = st, succ
    return st, succ


def doc_status(target_rel: str) -> str | None:
    return _doc_meta(target_rel)[0]


def successor_in_sight(rel: str, target: str, linked: dict[str, None]) -> tuple[bool, str | None]:
    """Whether the `superseded_by` chain of `target`, walked transitively, reaches the linking doc `rel` or a
    doc `rel` also links; if not, the successor a warning can tell it to link: the first served doc on the
    chain, or None. An unresolved value ends its branch, and so does a mounted brain's doc (its own
    `superseded_by` is relative to that brain)."""
    seen, todo, live = {target}, deque([target]), None
    while todo:
        for _raw, nxt in _doc_meta(todo.popleft())[1]:
            if not nxt or nxt in seen:
                continue
            if nxt == rel or nxt in linked:
                return True, None
            if live is None and doc_status(nxt) == SERVED_STATUS:
                live = nxt
            seen.add(nxt)
            if not under(nxt, submodule_prefixes()):
                todo.append(nxt)
    return False, live


def gate_known(cand: str, folder: bool) -> bool:
    """A link target as the gate and promote count it: a file a clone will have, staged or not yet (known_file:
    the gate runs before `git add`; a gitignored file is none), or a file or folder the brain's own git index
    lists. A path in a mounted brain counts only where that brain is checked out and has it on disk (unlike
    the dead-link pass, which trusts a mount it cannot see); outside a git work tree only what is on disk."""
    return known_file(cand) or ((index := tracked_paths()) is not None and _listed(index, cand, folder)[0])


def link_doc(base: str, raw: str, wiki: bool = False, plain: bool = False) -> str | None:
    """The doc (.md) a link target `raw` written in folder `base` ('' for the root) leads to, as the gate
    and promote read it: link_path with gate_known, cut at the first @ as resolve_ref cuts a ref (a source
    pin's @hash, an @branch), a [[wiki]] target without .md tried as `<target>.md`, else by name
    (resolve_slug); None when there is none. `plain`: a frontmatter value, a name as written (link_path)."""
    raw = raw.split("@", 1)[0]
    tp, clean, kind = link_path(base, raw, wiki, known=gate_known, plain=plain)
    if kind == "missing" and wiki and not clean.endswith(".md"):
        tp = link_path(base, clean + ".md", wiki, known=gate_known)[0]
    if tp and tp.endswith(".md"):
        return tp
    return resolve_slug(clean) if kind in ("found", "missing") else None   # found: a folder or another file


def resolve_link(rel: str, target: str, wiki: bool = False, plain: bool = False) -> str | None:
    """The doc a link or ref `target` in the doc `rel` points at, as the gate reads it (link_doc)."""
    return link_doc("" if folder_of(rel) == "." else folder_of(rel), target, wiki, plain)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")   # strip all Unicode format chars
    return s.translate(HYPHENS)


def _squash(s: str) -> str:
    """Already-normalised text as the term scans compare it: emphasis stripped, lower case."""
    return s.replace("*", "").replace("_", "").lower()


def _fold(s: str) -> str:
    return _squash(_norm(s))


_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
_OPENS_BLOCK = re.compile(r"\s*(?:[-*+]|\d+[.)])\s|\[\^[^\]]+\]:|(?: {4}|\t)")   # list item, footnote, nested


def _strip_blocks(s: str) -> str:
    """Fenced (``` or ~~~, closed by the same character, at least as long) and indented code blocks
    blanked, line by line. An indented block must follow a blank line whose text before is neither a
    list item, a footnote nor indented: there it is that item's next paragraph, whose links count.
    Used for the cite:missing scan; the link checks use `_strip_code`, which leaves indented blocks."""
    out, blank, last, fence, code = [], True, "", "", False
    for ln in s.split("\n"):
        if fence:
            m = _FENCE.match(ln)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not ln[m.end():].strip():
                fence = ""
            out.append("")
            continue
        if (m := _FENCE.match(ln)) and not code:
            fence = m.group(1)
            out.append("")
            continue
        empty, indented = not ln.strip(), ln.startswith(("    ", "\t"))
        code = (code and (indented or empty)) or (indented and blank and not _OPENS_BLOCK.match(last))
        out.append("" if code else ln)
        if not code and not empty:
            last = ln
        blank = empty
    return "\n".join(out)


def _strip_code(s: str) -> str:
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)   # HTML comments are not links
    s = re.sub(r"(?ms)```.*?```|^ {0,3}(~{3,}).*?^ {0,3}\1~*[ \t]*$", " ", s)   # ``` as before; a ~~~ fence by its lines
    return re.sub(r"`[^`]*`", " ", s)


def _redact(s: str) -> str:
    s = s.strip()
    return s[:2] + "…" + s[-2:] if len(s) > 6 else "…"


_REF_LINKISH = re.compile(r"^<|^\.\.?$|[/\\#]|\.[A-Za-z][A-Za-z0-9]*$")   # <...>, . or .., a separator, an #anchor, an extension


def _targets(text: str, pats, strip=None):
    body = (strip or _strip_code)(text)
    for pat in pats:
        for m in pat.finditer(body):
            t = next(g for g in m.groups() if g is not None)
            # a label line such as `[Status]: open` has the shape of a reference definition: only a target
            # that looks like a link (above, or a URL scheme) is read as one; `27.11.2026` or `1.2` is none
            if pat is REFDEF and not (_REF_LINKISH.search(t) or _SCHEME.match(t)):
                continue
            yield t


def path_targets(text: str, strip=None):
    """The link targets written as a path or URL (inline and reference links, HTML href/src), not [[wiki]] links."""
    return _targets(text, (INLINE, REFDEF, HREF), strip)


def link_targets(text: str) -> list[tuple[str, bool]]:
    """Every link target in `text` as (target, whether it is a [[wiki]] link): path_targets, then the [[wiki]] links."""
    return [(t, False) for t in path_targets(text)] + [(t, True) for t in _targets(text, (WIKI,))]


_CODE_SPAN = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)", re.S)   # a code span of any number of backticks


def _strip_all(s: str) -> str:
    """Code as the dead-link pass leaves it out, more than the gate's _strip_code: indented blocks, an
    unclosed fence (_strip_blocks) and a code span of two or more backticks too."""
    return _strip_code(_CODE_SPAN.sub(" ", re.sub(r"<!--.*?-->", " ", _strip_blocks(s), flags=re.S)))


_TITLE = re.compile(r'^(\S.*?)\s+("[^"]*"|\'[^\']*\')\s*$')   # a quoted link title: either quote may nest in the other
_PAREN_TITLE = re.compile(r"^(\S+)\s+\([^)]*\)\s*$")          # (title): only after a target without spaces
_MACHINE = re.compile(r"(?i)file:|[a-z]:[\\/]|~/")                # a file URL, C:\ or C:/, a home folder
_MACHINE_ROOTS = ("/Users/", "/home/", "/tmp/", "/private/", "/var/", "/mnt/", "/opt/")
_SCHEME = re.compile(r"^[a-z][a-z0-9+.\-]*:", re.I)        # any URL scheme (http:, mailto:, ftp:, ...)


def _join_repo(base: str, target: str) -> str | None:
    """Join a repo-relative link target onto `base` dir, collapse '.'/'..', reject escapes above
    ROOT. Returns a normalized repo-relative path (no leading slash; '' for ROOT itself) or None."""
    segs: list[str] = []
    for seg in (f"{base}/{target}" if base else target).split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if not segs:
                return None
            segs.pop()
        else:
            segs.append(seg)
    return "/".join(segs)


_MD_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")   # a Markdown backslash escape of ASCII punctuation


def _listed(index, path: str, folder: bool) -> tuple[bool, str | None]:
    """(whether `index` lists `path` as a file, a folder or a mount, the mount `path` lies below or None)."""
    files, dirs, mounts = index
    if path in dirs or path in mounts or (not folder and path in files):
        return True, None
    return False, next((m for m in mounts if path.startswith(m + "/")), None)


def _in_index(path: str, folder: bool = False) -> bool:
    """Whether a repo path is a tracked file (not with `folder`) or folder, or lies in a mounted brain that
    lists it. A path that cannot be checked counts: outside a git work tree, in a mount that is not checked
    out (CI does not check out submodules), below a mount inside a mount."""
    if (index := tracked_paths()) is None:
        return True
    hit, mount = _listed(index, path, folder)
    if hit or mount is None or (own := mount_paths(mount)) is None:
        return hit or mount is not None
    hit, inner = _listed(own, path[len(mount) + 1:], folder)
    return hit or inner is not None


def _cands(base: str, t: str) -> list[str | None]:
    """The repo paths a cleaned target may mean: from the root only for a leading /, else document-relative
    first, then from the root (None: it leaves the repository)."""
    return [_join_repo("", t[1:])] if t.startswith("/") else [_join_repo(base, t), _join_repo("", t)]


def link_path(base: str, raw: str, wiki: bool = False, known=None, plain: bool = False) -> tuple[str | None, str, str]:
    """Where a link target `raw` written in a doc of folder `base` ('' for the root) leads, as
    (repo path or None, cleaned target, kind). kind is 'external' (a URL scheme, //host, an anchor
    alone: no repo target), 'found', 'missing', 'outside' (it leaves the repository), 'machine' (a
    path on one computer: file:, C:\\, ~/, /Users/ and the like) or 'backslash'. Angle brackets, a link
    title (not for a [[wiki]] target), #anchor and ?query are stripped, then Markdown escapes and
    %-escapes decoded. A target is found when the git index lists it as a file or folder (with a
    trailing / a folder only), case-exact and NFC-normalised (a mounted brain's files by its own
    index): document-relative first, then from the repo root (a leading / means the root only).
    Outside a git work tree (tracked_paths is None) every target counts as found. `known(path, folder)`
    replaces that index lookup where given (the gate's: gate_known). A [[wiki]] name keeps a ? (it is no
    query), and a `plain` target (a frontmatter value: a name as written, not Markdown link text) also
    keeps angle brackets, a title-like ending and its escapes; both are still cut at #."""
    t = str(raw).strip()
    md = not (wiki or plain)
    if md and t.startswith("<") and ">" in t:
        t = t[1:t.index(">")].strip()
    elif md and (mt := _TITLE.match(t) or _PAREN_TITLE.match(t)):
        t = mt.group(1).strip()
    t = re.split(r"[#?]" if md else "#", t, maxsplit=1)[0].strip()
    if _MACHINE.match(t):
        return None, t, "machine"
    if not t or t.startswith("//") or _SCHEME.match(t):
        return None, "", "external"
    t = unicodedata.normalize("NFC", t if plain else urllib.parse.unquote(_MD_ESCAPE.sub(r"\1", t)))
    if "\\" in t:                              # left after the Markdown escapes: a Windows path
        return None, t, "backslash"
    cands = _cands(base, t)
    for cand in cands:
        if cand is not None and (known or _in_index)(cand, t.endswith("/")):
            return cand, t, "found"
    return None, t, ("machine" if t.startswith(_MACHINE_ROOTS) else "outside" if cands[0] is None else "missing")


def _dead_hint(base: str, target: str, kind: str) -> str:
    """Why a target that link_path does not find is dead, where it can tell."""
    if kind == "outside":
        return "leaves the repository"
    if kind == "backslash":
        return "a backslash: separate folders with /"
    if kind == "machine":
        return "a path on one machine: link a file in the brain or write the path as text"
    files = tracked_paths()[0]
    for cand in filter(None, _cands(base, target)):
        if (hit := paths_by_lower().get(cand.lower())) and hit != cand:
            return f"differs only in case from {hit}"
        if f"{cand}.md" in files:
            return "add .md"
    return ""


def dead_links(rel: str, text: str) -> list[str]:
    """The `dead-link` details for the doc `rel`: each link in its body (not the frontmatter, not
    code, not a [[wiki]] link) whose target the git index does not list, once per target."""
    base = "" if folder_of(rel) == "." else folder_of(rel)
    out: dict[str, str] = {}
    for raw in path_targets(body_of(text), _strip_all):
        _p, clean, kind = link_path(base, raw)
        if kind not in ("external", "found") and clean not in out:
            out[clean] = _dead_hint(base, clean, kind)
    return [f"links missing {t}" + (f": {h}" if h else "") for t, h in out.items()]


def check_index_tree() -> None:
    """Opt-in (check_index: true): navigation lint on `_index.md` files, reported as WARNINGS
    (`_index.md` is otherwise excluded from article validation):
      * index-missing    a folder holds CONTENT docs, or a subfolder with an `_index.md`, but has
                         no `_index.md` of its own
      * index-incomplete an `_index.md` fails to link a content doc in its own folder, or the
                         `_index.md` of a direct subfolder
    'Content docs' = real articles only (excludes `_index.md`, exempt files, and index.md/log.md:
    the same notion is_validatable() uses). A dead link in an `_index.md` is the general
    `dead-link` warning (dead_links), reported with or without this lint. Link targets resolve as
    link_path reads them, against the git index (not disk), so results are clone-stable and
    case-exact and a link into a skip_prefixes folder counts; a target without .md that is no
    tracked path ([[./p]], [[slug]]) credits `<target>.md`, then the gate's lookup by name
    (resolve_slug); a doc of the index's own folder is always found as a path first, so that never
    changes what an index is credited with. Each `_index.md` covers its own folder: its
    docs plus the `_index.md` of each direct subfolder, so every folder is reachable from the one
    above it. The root `_index.md` is optional; where it exists it must link the top-level folders
    that have an index. `skip_prefixes`
    folders and `index_skip_prefixes` folders are not linted (the latter is the index-only opt-out,
    leaving article validation on). Whole-repo only: skipped on per-file (pre-commit) runs."""
    walk = {p for p in tracked_md(existing=False)                   # only these folders are linted
            if not p.startswith(SKIP_PREFIXES) and not p.startswith(INDEX_SKIP_PREFIXES)}

    by_folder: dict[str, list[str]] = defaultdict(list)
    for p in walk:
        by_folder[folder_of(p)].append(p)
        if p.endswith("/_index.md"):                                # a subfolder is reached through its index
            parent = folder_of(folder_of(p))
            if parent != "." or "_index.md" in walk:                 # the root map is optional
                by_folder[parent].append(p)
    for folder, members in sorted(by_folder.items()):
        base = "" if folder == "." else folder
        idx = "_index.md" if folder == "." else f"{folder}/_index.md"
        docs = [m for m in members if is_doc(m) or m.endswith("/_index.md") and m != idx]
        if idx not in walk:
            if docs:
                warnings.append(("index-missing", f"{folder}/", f"folder has {len(docs)} doc(s) or subfolder index(es) but no _index.md"))
            continue
        idx_path = ROOT / idx
        if not idx_path.is_file():                 # tracked but absent from the worktree (staged deletion)
            warnings.append(("index-missing", f"{folder}/", "_index.md is tracked but absent from the worktree"))
            continue
        linked: set[str] = set()
        _text = idx_path.read_text(encoding="utf-8-sig", errors="replace")
        for _tgt, _wiki in link_targets(_text):
            _tp, _clean, _kind = link_path(base, _tgt, wiki=_wiki)
            if _kind in ("found", "missing") and not _clean.endswith(".md"):   # [[./p]], [[slug]]: a doc by its name first
                _tp = link_path(base, _clean + ".md")[0] or resolve_slug(_clean) or _tp
            if _tp:
                linked.add(_tp)
        for _d in sorted(set(docs) - linked):
            warnings.append(("index-incomplete", idx, f"does not link {_d}"))


TERM_NEEDLES = [(t, n) for t in FORBIDDEN_TERMS if (n := _fold(t))]
def _code_text(normed: str) -> str:
    """Like _squash, but '_' separates words: a code in `acme01_log.md` must still stand alone."""
    return normed.replace("*", "").replace("_", " ").lower()


CODE_NEEDLES = [(c, n, re.compile(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])"))
                for c in PROJECT_CODES if (n := _code_text(_norm(c)).strip())]


def _own_mount_cells_blanked(text: str) -> str:
    """CONVENTIONS.md with the Mount cell of each mount under project_prefix blanked inside the generated
    ownership table: only the cell km writes for a path that is a gitlink in the index, which names its own
    project folder as .gitmodules does. Every other cell, the text around it and a row for a path that is no
    mount are scanned as usual."""
    found = ownership.rows(ROOT)
    if not found or not (span := ownership.generated_span(text)):
        return text
    block = text[span[0]:span[1]]
    for path, *_ in found:
        if path.startswith(PROJECT_PREFIX) and "/" in path[len(PROJECT_PREFIX):]:
            block = block.replace(f"| {ownership._cell(path, code=True)} |", "|  |", 1)
    return text[:span[0]] + block + text[span[1]:]


def _term_errors(rel: str, scan: str) -> list[tuple[str, str, str]]:
    return [("gate-leak:term", rel, f"forbidden term {_redact(t)}") for t, n in TERM_NEEDLES if n in scan]


def changed_since(base: str) -> tuple[str, dict[str, str | None]] | None:
    """(merge base, {doc the branch adds or changes: its path at the merge base, None for a new one})
    for the merge base with `base`; a moved doc keeps its old path. None when git cannot name it."""
    found = git("merge-base", base, "HEAD", cwd=ROOT)
    if found.returncode:
        return None
    mb = found.stdout.strip()
    diff = git("diff", "-z", "--name-status", "-M", "--diff-filter=d", "--relative", mb, "HEAD", "--", "*.md", cwd=ROOT)
    if diff.returncode:
        return None
    out, parts = {}, diff.stdout.split("\0")
    while len(parts) > 1:
        status, parts = parts[0], parts[1:]
        if status[:1] in "RC":                      # rename or copy: old path, then new path
            out[parts[1]], parts = parts[0], parts[2:]
        else:
            out[parts[0]], parts = (None if status == "A" else parts[0]), parts[1:]
    return mb, out


def removed_since(mb: str) -> list[str]:
    """The .md paths the merge base `mb` has and HEAD lacks, a rename git pairs over the whole range left out."""
    diff = git("diff", "-z", "--name-only", "-M", "--diff-filter=D", "--relative", mb, "HEAD", "--", "*.md", cwd=ROOT)
    return [p for p in diff.stdout.split("\0") if p] if not diff.returncode else []


def rewrite_pairs(mb: str) -> dict[str, str]:
    """{new path: old path} for the renames git finds over the range once a rewritten doc is broken up
    (`-B -M`, which names such a pair a copy where the old path stays): a doc rewritten in place whose old
    text went to a new path, which plain `-M` does not pair since the old path still exists."""
    diff = git("diff", "-z", "--name-status", "-B", "-M", "--diff-filter=RC", "--relative", mb, "HEAD", "--", "*.md", cwd=ROOT)
    parts, out = (diff.stdout.split("\0") if not diff.returncode else []), {}
    while len(parts) > 2:
        if parts[0][:1] in "RC":                     # a rewritten doc's old text: git names it a copy
            out[parts[2]] = parts[1]
        parts = parts[3:]
    return out


def origin_of(mb: str, rel: str, paired: str | None) -> str | None:
    """The path at the merge base `mb` the changed doc `rel` descends from: the one git pairs it with over
    the whole range (`paired`), else the one its renames reach, followed commit by commit (_history), else
    None (a doc the branch adds). Every check that compares the doc with the merge base reads it there."""
    return paired if paired is not None else _history(mb, rel)[1]


def human_then(mb: str, path: str, schema_then: dict, default_then: str) -> bool:
    """Whether `path` was a doc at level human at the merge base `mb` (or one whose frontmatter km did not read)."""
    if not was_doc(path, schema_then):
        return False
    then = fm_at(mb, path)
    return then is REFUSED or (isinstance(then, dict) and approval_level(with_aliases(then), default_then) == "human")


def replaced_human(mb: str, origins: dict, schema_then: dict, default_then: str) -> tuple[list[str], dict[str, str]]:
    """The docs at level human at the merge base `mb` that the branch takes out of use and that no other
    changed doc descends from (`origins`): removed, or retired (superseded, obsolete) in the branch, which
    covers a successor named in superseded_by; and {new path: such a doc} for a doc rewritten in place whose
    old text git finds at the new path (rewrite_pairs). A rename with a rewrite, or a doc replaced by a
    successor, looks like a doc that goes and a doc that comes: a new doc at level ai beside one counts as
    it with its level lowered."""
    def out_of_use(rel: str, o: str) -> bool:
        """The doc at `o` goes out of use as `rel`: retired in the branch, or moved where it is no doc."""
        if not (ROOT / rel).is_file():
            return False
        if o != rel and not is_doc(rel):            # moved under skip_prefixes, to an exempt or reserved name
            return True
        now, then = frontmatter((ROOT / rel).read_text(encoding="utf-8-sig", errors="replace")), fm_at(mb, o)
        return (isinstance(now, dict) and now.get("status") in RETIRED_STATUS
                and not (isinstance(then, dict) and then.get("status") in RETIRED_STATUS))
    # a changed doc claims its origin only where it carries it on in use: a moved doc that is retired or
    # leaves the doc set leaves its origin as gone as a removed one
    leaving = {(r, o) for r, o in origins.items() if o and out_of_use(r, o)}
    claimed = {o for r, o in origins.items() if o and o != r and (r, o) not in leaving}
    gone = [p for p in removed_since(mb) if p not in claimed]
    gone += [o for r, o in leaving if o not in claimed and o not in gone]
    tied: dict[str, str] = {}
    for new, old in rewrite_pairs(mb).items():
        if (ROOT / old).is_file():
            tied.setdefault(new, old)
    keep = lambda p: human_then(mb, p, schema_then, default_then)
    return [p for p in gone if keep(p)], {n: o for n, o in tied.items() if keep(o)}


def reviews_of(fm: dict) -> list[str]:
    """The AI pre-reviews on record: the `reviewed_by` entries that are non-blank text (null, a number or
    blank text records nobody's review)."""
    return [e for e in as_list(fm.get("reviewed_by")) if isinstance(e, str) and e.strip()]


def _blank(value) -> bool:
    """Whether a field holds nothing: absent or null, or an empty or blank string, list or mapping."""
    return value is None or (isinstance(value, str) and not value.strip()) or value in ([], {})


@functools.cache
def _digests(rev: str) -> dict[str, tuple[str, ...]]:
    """approved_digest value -> the paths that carry it in `rev`, from one git grep."""
    found = git("grep", "-z", "-e", "^approved_digest:", rev, "--", "*.md", cwd=ROOT)
    out: dict[str, tuple[str, ...]] = {}
    for line in (found.stdout.splitlines() if not found.returncode else []):
        head, _, text = line.partition("\0")       # "<rev>:<path>", then the line
        value = text.partition(":")[2].strip().strip("'\"")
        if value:
            out[value] = (*out.get(value, ()), head[len(rev) + 1:])
    return out


def _holds(rev: str, path: str, fm: dict) -> bool:
    """Whether `path` is served in `rev` with the approval `fm` carries; a frontmatter km refused to read
    there may carry it (fails closed: the doc counts as a copy)."""
    then = fm_at(rev, path)
    if then is REFUSED:
        return True
    return bool(then) and then.get("status") == SERVED_STATUS and all(str(then.get(k)) == str(fm.get(k)) for k in APPROVAL_FIELDS)


def same_approval(rev: str, fm: dict, rel: str) -> str | None:
    """A doc other than `rel` served in `rev` whose approval (approved_by, approved_at, approved_digest) is
    the one `fm` carries, and in HEAD too (one the branch moved away or changed passed its approval on), or
    None: a doc carrying it is a copy, even when sent back and approved again on the original's day by its
    approver."""
    for path in _digests(rev).get(str(fm.get("approved_digest") or ""), ()):
        if path != rel and _holds(rev, path, fm) and (rev == "HEAD" or _holds("HEAD", path, fm)):
            return path
    return None


@functools.cache
def fm_at(rev: str, rel: str):
    """The frontmatter of `rel` as committed in `rev`, REFUSED where km refused to read it (common.doc_at),
    or None (no such file, none, or not a mapping)."""
    d = doc_at(rev, rel)
    return d[0] if d and (isinstance(d[0], dict) or d[0] is REFUSED) else None


@functools.cache
def _range_log(mb: str) -> tuple[tuple[str, tuple[tuple[str, ...], ...]], ...]:
    """The commits since the merge base `mb`, newest first, each with its name-status entries (a status and
    its path, or for a rename or copy the old and new path), from one git log with rename detection."""
    log = git("log", "-z", "--no-merges", "-M", "--relative", "--name-status", "--format=%x01%H", f"{mb}..HEAD", cwd=ROOT)
    out = []
    for chunk in (log.stdout.split("\x01")[1:] if not log.returncode else []):
        sha, _, rest = chunk.partition("\0")
        toks, entries = rest.lstrip("\n").split("\0"), []
        while len(toks) > 1:
            n = 3 if toks[0].lstrip("\n")[:1] in "RC" else 2
            entries.append((toks[0].lstrip("\n"), *toks[1:n]))
            toks = toks[n:]
        out.append((sha, tuple(entries)))
    return tuple(out)


@functools.cache
def _history(mb: str, rel: str) -> tuple[tuple[tuple[str, str], ...], str | None]:
    """((commit, path there) for each commit since the merge base `mb` that changes the doc `rel`, newest
    first, back to the commit that adds it; the doc's path at `mb` when the chain of renames reaches it, else
    None). It follows a rename commit by commit (the old path deleted in that commit), not a copy: `git log
    --follow` takes a copy of another doc for the doc's own history, so a copy made after the original was
    signed off again would inherit that sign-off."""
    out, path = [], rel
    for sha, entries in _range_log(mb):
        here, added = None, False
        for st, *paths in entries:
            if paths[-1] == path and st != "D":
                here, added = (paths[0], False) if st[:1] == "R" else (path, st[:1] in "AC")
        if here is None:
            continue
        out.append((sha, path))
        if added:
            return tuple(out), None
        path = here
    return tuple(out), path


@functools.cache
def _status_commits(mb: str) -> frozenset[str]:
    """The commits since the merge base `mb` that change a status line, in one git log: only there can a doc
    change between served and not served."""
    log = git("log", "--no-merges", "--relative", "-G^status:", "--format=%H", f"{mb}..HEAD", cwd=ROOT)
    return frozenset(log.stdout.split()) if not log.returncode else frozenset()


def _statuses(mb: str, rel: str):
    """The doc's frontmatter at each commit of its history that changes a status line, newest first, read
    lazily (unreadable ones left out, REFUSED where km refused to read it: its status is unknown)."""
    touched = _status_commits(mb)
    for sha, path in _history(mb, rel)[0]:
        if sha in touched and (then := fm_at(sha, path)) is not None:
            yield then


def sent_back(mb: str, rel: str, now: dict) -> bool:
    """Whether the branch (merge base `mb` to HEAD, following renames) sent the doc `rel` back to review
    and approved it again: at the last commit that has it not served (`km demote` in a commit of its own,
    as the sign-off message asks), and the next commit that changes its status has it served with the
    approval its frontmatter `now` carries, approved_digest included, which `km approve` writes. A doc
    served at every commit, or served again without a digest (a reverted demote), kept the merge base's
    approval: a kept approved_by and approved_at read the same as ones written again on the same day, so
    only this tells them apart."""
    newer = None                                    # the frontmatter where it was served again
    for then in _statuses(mb, rel):
        if then is REFUSED:                         # its status is unknown: no sign-off shown
            return False
        if then.get("status") != SERVED_STATUS:
            return newer is not None and "approved_digest" in newer and all(
                newer.get(k) == now.get(k) for k in APPROVAL_FIELDS)
        newer = then
    return False


def approved_in_branch(mb: str, rel: str, now: dict) -> bool:
    """Whether the new doc `rel` got the approval its frontmatter `now` carries in the branch: it was not
    served at some commit (added in review, or sent back with `km demote`), and its approval differs from
    the one it had there, so a status flipped by hand around a copied approval is none; an approval made
    then and approved again in place after an edit counts. Hand-written approval fields are out of reach
    here, as for every sign-off check (metadata, not authentication)."""
    then = next((v for v in _statuses(mb, rel) if v is REFUSED or v.get("status") != SERVED_STATUS), None)
    return then is not None and then is not REFUSED and any(then.get(k) != now.get(k) for k in APPROVAL_FIELDS)


def schema_at(rev: str):
    """The merged schema as committed in `rev`, from the overlay km reads there (schema.local.yaml, else a
    legacy schema.yaml): km's base alone where there is none, REFUSED where it does not parse or is no
    mapping. Never HEAD's: a pull request would then be compared with the settings it brings itself."""
    for name in OVERLAY_NAMES:
        shown = git("show", f"{rev}:./{name}", cwd=ROOT)
        if not shown.returncode:
            try:
                local = yaml.safe_load(shown.stdout)
            except Exception:   # noqa: BLE001 - also a value YAML cannot build (a date such as 2026-02-30)
                return REFUSED
            return merged_schema(local) if isinstance(local, dict) or local is None else REFUSED
    return merged_schema(None)


def settings_weakened(then: dict) -> list[str]:
    """The settings the merged schema `then` (the merge base's) holds otherwise than HEAD's in a way that can
    let a doc pass with less: gate.served_status
    (what counts as signed off), a `*_requires` or `*_forbids` rule dropped or one that lost a field. Adding
    a rule or a field asks for more, and a `*_recommends` rule only warns. Not gate.enabled: on, approval-stale fails what signoff_problem leaves to
    it; not owners: the roster checks a doc's owner. skip_prefixes, exempt_files and reserved_no_frontmatter
    count per doc (hidden_docs); a field alias fails on its own (main)."""
    def table(schema):                              # the binding rules, each as its set of fields
        rules = schema.get("status_rules")
        return {k: set(map(str, v)) if isinstance(v, list) else set()
                for k, v in (rules if isinstance(rules, dict) else {}).items() if k.endswith(("_requires", "_forbids"))}
    gate = then.get("gate") if isinstance(then.get("gate"), dict) else {}
    old, new = table(then), table(SCHEMA)
    out = []
    if gate.get("served_status", "accepted") != SERVED_STATUS:
        out.append("gate.served_status")
    if any(not v <= new.get(k, set()) for k, v in old.items()):
        out.append("status_rules (a rule dropped or a field removed from one)")
    return out


def lowered_by_default(rel: str) -> bool:
    """Whether turning approval_default from human to ai lowers the doc `rel` as it is on disk."""
    try:
        fm = frontmatter((ROOT / rel).read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        return False
    return isinstance(fm, dict) and "__error__" not in fm and approval_level(with_aliases(fm), "human") == "human" \
        and approval_level(with_aliases(fm), "ai") == "ai"


def hidden_docs(paths, then: dict) -> list[str]:
    """The paths the merged schema `then` (the merge base's) checks as docs and HEAD's skip_prefixes,
    exempt_files or reserved_no_frontmatter leave out."""
    return [p for p in paths if was_doc(p, then) and not is_doc(p)]


def _lowered(unknown: bool, removed: str | None = None) -> str:
    if removed:
        return (f"this pull request removes, retires or rewrites {removed} (level human) and adds this doc at level ai, "
                f"which is no move of it git pairs, so its level counts as lowered (change {removed} in a pull request of its own to keep them apart)")
    return ("its frontmatter at the merge base was not read, so its approval level there counts as human, and "
            "it is at ai now" if unknown else "the approval level was lowered from human to ai in this pull request")


def lowered_problem(rel: str, fm: dict, body: str, old: dict | None, mb: str, default_then: str,
                    removed: str | None = None) -> str | None:
    """Why the doc `rel`, whose approval level the branch lowered from human to ai (`old`: its frontmatter
    at the merge base `mb`, where the brain's default was `default_then`), may not be merged yet, or None.
    The level drops when `approval: human` goes, `audience` becomes internal, `type` leaves verbatim-block
    or approval_default turns ai, and `approval` is no digest field: the person's approval the doc keeps
    would let an AI sign off its next change. A retired doc takes no sign-off, so its level must stay.
    Any other doc a person signs off in this branch: served, with a person's approved_by bound to this
    text, for a text the merge base's approval did not bind (a digest other than the merge base's), or
    again after `km demote` (sent_back). An approver or date edited by hand under the old digest is no
    sign-off, and an approval from before km recorded digests counts only after `km demote`. Levels see
    the field aliases applied. Raising the level asks for nothing. A frontmatter km did not read at the
    merge base (REFUSED) counts as level human there with an unknown status: only a sign-off the branch
    shows after a readable commit in review (sent_back, approved_in_branch) passes. So does a new doc
    (`removed`: a doc at level human the branch removes, which no changed doc descends from): its level
    counts as lowered from that doc's, since a rename with a rewrite is no rename git pairs."""
    now_ai = approval_level(with_aliases(fm)) == "ai"
    unknown = old is REFUSED or removed is not None   # its level counts as human, its status unknown
    if unknown:
        old = {}
    elif not isinstance(old, dict) or approval_level(with_aliases(old), default_then) != "human":
        return None
    if not now_ai:
        return None
    lowered = _lowered(unknown, removed)
    if fm.get("status") in RETIRED_STATUS:          # else a PR that brings it back starts at level ai
        return f"{lowered}, and a retired doc takes no sign-off: keep it at human with `approval: human`"
    if (fm.get("status") == SERVED_STATUS and fm.get("approved_by") and not is_ai_approver(fm["approved_by"])
            and str(fm.get("approved_digest")) == approved_digest(fm, body)
            and ((sent_back(mb, rel, fm) or approved_in_branch(mb, rel, fm)) if unknown else
                 (old.get("status") != SERVED_STATUS
                  or ("approved_digest" in old and str(old["approved_digest"]) != str(fm["approved_digest"]))
                  or ((old is not fm or rel in status_touched(mb)) and sent_back(mb, rel, fm))))):
        return None
    how = {SERVED_STATUS: f"`km demote {rel}` in a commit of its own, then `km approve {rel} --by <initials>`",
           "review": f"`km approve {rel} --by <initials>`"}.get(
        fm.get("status"), f"set `status: review`, then `km approve {rel} --by <initials>`")
    return (f"{lowered}; a person must sign it off: {how}; "
            f"or keep it at human with `approval: human`")


@functools.cache
def status_touched(mb: str) -> frozenset[str]:
    """The paths whose status line a commit since the merge base `mb` changes, in one git log: an unchanged
    doc (on an approval_default change) needs sent_back only when it is among them (a same-day re-approval)."""
    log = git("log", "-z", "--no-merges", "--relative", "-G^status:", "--format=", "--name-only", f"{mb}..HEAD", cwd=ROOT)
    return frozenset(p.strip("\n") for p in log.stdout.split("\0") if p.strip("\n")) if not log.returncode else frozenset()


def kept_approval(mb: str, fm: dict, old_path: str) -> bool:
    """Whether `fm` carries the approved_digest the doc at `old_path` had at the merge base `mb`."""
    old = fm_at(mb, old_path)
    return isinstance(old, dict) and "approved_digest" in old and str(old["approved_digest"]) == str(fm.get("approved_digest"))


def copy_kind(rel: str, fm: dict, mb: str, old_path: str | None, origin: str | None) -> str | None:
    """How the changed doc `rel` (`old_path`: its path at the merge base `mb`, None where git pairs none;
    `origin`: origin_of) is new, as the start of a message, or None: a path the merge base lacks, unless its
    renames, followed commit by commit, reach a path whose approved_digest it keeps (a move git pairs over
    the whole range only when the text stays half the same); or a move without the approved_digest the old
    path had."""
    if old_path is None:                            # a move only where the old path no longer holds it: else a copy
        moved = origin and kept_approval(mb, fm, origin) and not same_approval("HEAD", fm, rel) == origin
        return None if moved else "is new and"
    if old_path != rel and not kept_approval(mb, fm, old_path):
        return f"was moved here from {old_path} with another approved_digest than it had there, and is"
    return None


def signoff_problem(rel: str, fm: dict, body: str, then: tuple[dict | None, str] | None, mb: str,
                    old_path: str | None, origin: str | None = None) -> str | None:
    """Why the changed doc `rel` may not be merged yet (`then`: its frontmatter and body at the merge base
    `mb`, at `old_path`, None where the merge base has none), or None. A new doc (copy_kind) served with a
    digest must have been approved in the branch (approved_in_branch), at any level, with an approval no doc
    served at the merge base carries: the digest binds the text, not the path, so a copy of an approved doc
    carries an approval given for the original."""
    st = fm.get("status")
    if st in RETIRED_STATUS:
        return None
    old, now = (then[0] if then and isinstance(then[0], dict) else None), approved_digest(fm, body)
    if old is not None and old.get("status") == st and approved_digest(old, then[1]) == now:
        return None                                  # only bookkeeping fields changed: no new sign-off due
    if st == SERVED_STATUS:
        fix = (f"send it back to review in this commit (`km demote {rel}`), then `km approve {rel} --by <approver>` "
               f"after review in a commit of its own")
        if not fm.get("approved_by"):
            return f"is {st} without approved_by, which setting the status by hand never signs off: {fix}"
        if "approved_digest" not in fm:              # an approval written by hand: nothing ties it to this text
            return f"is {st} without approved_digest, so no approval is bound to this text: {fix}"
        new = copy_kind(rel, fm, mb, old_path, origin)
        # another doc's approval: on a new doc, and on one whose approval the branch changed (a copy written
        # over an existing path)
        twin = (same_approval(mb, fm, rel) or same_approval("HEAD", fm, rel)) \
            if new or (old_path == rel and not kept_approval(mb, fm, rel)) else None
        if twin or (new and not approved_in_branch(mb, rel, fm)):
            cause = (f"it carries exactly the approval {twin} has, so it was copied; a sign-off of its own differs "
                     f"in approver or day" if twin else "added already approved in one commit, or copied with the doc?")
            return (f"{new or 'carries the approval of another doc, and is'} {st} at level "
                    f"{approval_level(with_aliases(fm))} with an approval no commit of this pull request gave it "
                    f"({cause}), and needs a sign-off of its own: `km demote {rel}` in a commit of its own, then "
                    f"`km approve {rel} --by <approver>` (a person's initials at level human) in a separate commit")
        if (old is not None and old.get("status") == st and "approved_digest" not in old
                and all(old.get(k) == fm.get(k) for k in ("approved_by", "approved_at"))
                and not sent_back(mb, rel, fm)):
            # km approve 1.12.0 and earlier kept the approval of a doc with no digest and recorded the text it found
            return (f"changed since approved_by {fm.get('approved_by')} signed it off on {fm.get('approved_at')}, "
                    f"before km recorded digests, and that approval was kept for the new text: {fix}")
        # the content the approval saw; with the gate on approval-stale reports it
        return None if GATE_ON or str(fm["approved_digest"]) == now else f"changed since its sign-off: {fix}"
    level = approval_level(fm)
    if st == "review" and level == "human" and reviews_of(fm):
        return None                                  # waits for the person, with the AI review on record
    how = ("`/km review`, then `km approve --by ai:<model>` in a commit of its own" if level == "ai"
           else "`/km review` recorded in `reviewed_by`, then a person's `km approve`")
    if st != "review":
        how = f"finish it and set `status: review`, then {how}"
    return f"is {st or 'without a status'}, not signed off: {how}"

def report(title: str, items: list[tuple[str, str, str]]) -> None:
    print(f"\n{title}: {len(items)}")
    by_cat: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for cat, rel, detail in items:
        by_cat[cat].append((rel, detail))
    for cat, rows in sorted(by_cat.items(), key=lambda kv: -len(kv[1])):
        print(f"  {len(rows):>4} x {cat}")
        for rel, detail in rows[:4]:
            detail = detail if len(detail) <= 300 else detail[:300] + "..."   # a field value may be long
            print(f"          {rel} - {detail}")
        if len(rows) > 4:
            print(f"          ... +{len(rows) - 4} more")


def main() -> int:
    ap = argparse.ArgumentParser(prog="km validate", allow_abbrev=False,
                                 description="Validate the brain's docs; with FILEs only those (pre-commit).")
    ap.add_argument("files", nargs="*", metavar="FILE", help="files to check (others are skipped); none: the whole repo")
    ap.add_argument("--signoff-since", metavar="BASE",
                    help="also require a sign-off on every doc changed since the merge base with BASE (a pull request's check); "
                         "a doc a person signs off may wait in review with its AI review in reviewed_by")
    args = ap.parse_args()
    given = args.files
    if _fatal:
        print(_fatal[0][0], end="")
        sys.exit(_fatal[0][1])
    if missing := [f for f in given if not arg_path(f).exists()]:   # a name that matches nothing checks nothing
        print(f"km validate: no such file: {', '.join(missing)}", file=sys.stderr)
        return 2
    mb, changed = None, {}
    if args.signoff_since:
        mb, changed = changed_since(args.signoff_since) or (None, None)
    if changed is None:
        print(f"km validate: no merge base with {args.signoff_since} (fetch it, or check out the full history)", file=sys.stderr)
        return 2
    schema_then, default_then, default_dropped, docs_changed, base_unread = {}, None, False, False, False
    origins, replaced, tied = {}, [], {}
    if mb:
        schema_then = schema_at(mb)
        if base_unread := schema_then is REFUSED:   # compared with the strictest base: km's own, default human
            schema_then = merged_schema(None)
        default_then = approval_default_of(schema_then)
        default_dropped = default_then == "human" and APPROVAL_DEFAULT == "ai"   # every doc it lowers, changed or not
        # each changed doc's path at the merge base, resolved once (git's pair, else its renames commit by commit)
        origins = {r: origin_of(mb, r, o) for r, o in changed.items()}
        # the docs at level human the branch removes or retires, which no changed doc descends from: a new doc
        # at level ai beside one may be that doc renamed and rewritten, or its successor (replaced_human)
        replaced, tied = replaced_human(mb, origins, schema_then, default_then)
        # a doc then or now: a README, an index or a file under skip_prefixes is none
        docs_changed = any(is_doc(r) or (o and was_doc(o, schema_then)) for r, o in origins.items())
    fresh_run()
    errors.clear()
    warnings.clear()
    _meta_cache.clear()
    warnings.extend(("gate-config", "schema.local.yaml", _n) for _n in _gate_notices)
    warnings.extend(("km", _f, _n) for _f, _n in _repo_notices)
    if mb:   # a doc the branch changes (all docs, when it turns approval_default to ai) HEAD's settings hide
        _paths = [r for r, o in origins.items() if o]
        if default_dropped:                          # and every doc the flip lowers
            _paths += [p for p in tracked_md() if p not in changed and lowered_by_default(p)]
        for _h in hidden_docs(_paths, schema_then):
            errors.append(("signoff", _h, (
                "was checked at the merge base, and this pull request's skip_prefixes, exempt_files or "
                "reserved_no_frontmatter leave it out: change those in a pull request of their own, which changes "
                "no doc it leaves out and no approval_default")))
    if base_unread and (docs_changed or default_dropped or field_aliases(SCHEMA) != field_aliases(schema_then)):
        errors.append(("signoff", OVERLAY.name, (
            "cannot be read at the merge base, so no doc's approval level and no setting can be compared with it "
            "(this pull request is checked against km's own settings: approval_default human, km's field aliases only): "
            "repair it in a pull request of its own, which changes no doc; where the repair keeps approval_default "
            "ai or a field alias, a person reviews it and a maintainer merges it past this check")))
    if mb and field_aliases(schema_then) != field_aliases(SCHEMA):   # levels are read through them: no doc can be compared
        errors.append(("signoff", OVERLAY.name, (
            "a field alias changed in this pull request; an alias can stand in for audience, approval or type, so "
            "no doc's approval level can be compared with the merge base: a person reviews the change and a "
            "maintainer merges it past this check, in a pull request of its own")))
    if (docs_changed or default_dropped) and (_moved := settings_weakened(schema_then)):   # read at HEAD below
        errors.append(("signoff", OVERLAY.name, (
            f"{', '.join(_moved)} changed in this pull request, which decide what counts as signed off, and it also "
            f"{'changes docs' if docs_changed else 'turns approval_default to ai'}: change them in a pull request "
            f"of their own, with no doc and no approval_default change, which a person reviews and a maintainer merges")))
    # --- text pre-pass over ANY tracked doc (frontmatter or not): secrets, and the path-keyed leak
    # scans (terms under term_scan_prefixes, project codes outside their own folder) ---
    if GATE_ON:
        for _sf in secret_targets(given):
            _stext = _norm((ROOT / _sf).read_text(encoding="utf-8-sig", errors="replace"))
            for _snm, _spat in SECRET_PATTERNS.items():
                for _smm in _spat.finditer(_stext):
                    errors.append((f"gate-secret:{_snm}", _sf, f"match {_redact(_smm.group(0))}"))
            _scoped = _sf.startswith(TERM_SCAN_PREFIXES)
            if not (_scoped or CODE_NEEDLES):
                continue
            if _scoped:
                errors.extend(_term_errors(_sf, _squash(_stext)))
            _rest = _sf[len(PROJECT_PREFIX):] if PROJECT_PREFIX and _sf.startswith(PROJECT_PREFIX) else None
            if _rest is not None and "/" not in _rest:
                continue                              # a hub file such as projects/_index.md lists every code
            _own = _rest.split("/", 1)[0] if _rest else None
            if _sf == ownership.FILE and (_conv := ownership.read(ROOT)) is not None:   # as gen-index reads it
                _stext = _norm(_own_mount_cells_blanked(_conv))
            _scan = _code_text(_stext)
            for _c, _n, _rx in CODE_NEEDLES:
                if _c != _own and _n in _scan and _rx.search(_scan):   # substring first: the regex is slow
                    errors.append(("gate-leak:code", _sf, f"project code {_redact(_c)} outside its own folder"))

    _indexed = tracked_paths() is not None   # no dead links outside a git work tree: nothing to check against
    for _pf in secret_targets(given):   # any tracked doc, as the secret scan: exempt and _index files included
        if _bad := unportable_part(_pf):   # a doc a clone on Windows cannot check out
            warnings.append(("portable-name", _pf, f"{_bad[0]!r} {_bad[1]}, so a clone on Windows cannot check it out: rename it"))
        if _indexed:
            warnings.extend(("dead-link", _pf, _d) for _d in dead_links(_pf, (ROOT / _pf).read_text(encoding="utf-8-sig", errors="replace")))

    _target_list = targets(given)
    if not given:   # a changed doc HEAD's settings or a move leave unchecked, which the merge base checked
        _checked = set(_target_list)
        for _r, _o in origins.items():
            if _r not in _checked and _o and _o != _r and was_doc(_o, schema_then) and (ROOT / _r).is_file():
                _text = (ROOT / _r).read_text(encoding="utf-8-sig", errors="replace")
                _fm, _then = frontmatter(_text), doc_at(mb, _o)
                _old = _then and _then[0]
                if not isinstance(_fm, dict) or "__error__" in _fm:   # fails closed where it was at level human
                    if _old is REFUSED or (isinstance(_old, dict) and approval_level(with_aliases(_old), default_then) == "human"):
                        _how = ("has no frontmatter" if _fm is None else "has a frontmatter that is no mapping"
                                if not isinstance(_fm, dict) else f"has a frontmatter that does not parse ({_fm['__error__']})")
                        errors.append(("signoff", _r, f"it moved here from {_o}, where km does not check it, and {_how}, so its "
                                                      f"approval level cannot be compared with the one it had there: fix the frontmatter"))
                elif _why := lowered_problem(_r, _fm, body_of(_text), _old, mb, default_then):
                    errors.append(("signoff", _r, _why if _fm.get("status") in RETIRED_STATUS else (
                        # km demote and km approve refuse a path km does not check
                        f"{_lowered(_old is REFUSED)}, and it moved here "
                        f"from {_o}, where km does not check it: move it back and have a person sign it off there, "
                        f"or keep it at human with `approval: human`")))
    for rel in _target_list:
        name = rel.rsplit("/", 1)[-1]
        text = (ROOT / rel).read_text(encoding="utf-8-sig", errors="replace")
        fm = frontmatter(text)

        if name in RESERVED_NF:
            if fm is not None:
                errors.append(("reserved-file", rel, f"'{name}' must have no frontmatter"))
            continue
        if fm is None:
            errors.append(("no-frontmatter", rel, "missing YAML frontmatter"))
            continue
        if isinstance(fm, dict) and "__error__" in fm:
            errors.append(("unparseable", rel, fm["__error__"]))
            continue
        if not isinstance(fm, dict):
            errors.append(("non-mapping", rel, "frontmatter is not a key:value mapping"))
            continue

        body = body_of(text)
        if _why := duplicate_problem(re.match(r"^---\n(.*?)\n---", text, re.S).group(1)):   # the checks read YAML's last value
            errors.append(("duplicate-key", rel, _why))
        for _where in colliding_keys(fm):
            warnings.append(("key-collision", rel, f"{_where} read as the same text: quote both or rename one, "
                                                  f"so nobody takes them for one key"))
        # the digest as km approve computes it: before the aliases below change the frontmatter
        digest = approved_digest(fm, body) if "approved_digest" in fm and fm.get("status") == SERVED_STATUS else None
        if rel in changed:
            _origin = origins[rel]
            _then = _origin and doc_at(mb, _origin)
            if _then and _then[0] is REFUSED and not was_doc(_origin, schema_then):
                _then = None, _then[1]               # never a doc there: no level to lower, as a file without frontmatter
            # the level is compared with the doc it descends from, also across renames git pairs only commit by
            # commit; where it descends from none with a level (new, or from a file that was no doc or had no
            # frontmatter), with a doc at level human the branch takes out of use. The unchanged-content shortcut
            # and the copy checks keep git's pair (a copy made through a rename while the original stays is no move)
            _level_then = bool(_then) and was_doc(_origin, schema_then) and (_then[0] is REFUSED or isinstance(_then[0], dict))
            if _why := (lowered_problem(rel, fm, body, _then and _then[0], mb, default_then,
                                        None if _level_then else tied.get(rel) or next(iter(replaced), None))
                        or signoff_problem(rel, fm, body, _then if changed[rel] else None, mb, changed[rel], _origin)):
                errors.append(("signoff", rel, _why))
        elif default_dropped and (_why := lowered_problem(rel, fm, body, fm, mb, default_then)):   # as at the merge base
            errors.append(("signoff", rel, _why))
        fm = with_aliases(fm)

        for field, spec in FIELDS.items():
            if spec.get("required") and field not in fm:
                errors.append((f"missing:{field}", rel, f"required field '{field}' absent"))
            if field in fm and "enum" in spec and fm[field] not in spec["enum"]:
                errors.append((f"enum:{field}", rel, f"{field}={fm[field]!r}"))
            if field in fm and spec.get("type") == "list" and not isinstance(fm[field], list):
                errors.append((f"type:{field}", rel, f"{field} must be a list"))
            if field in fm and spec.get("format") == "iso8601" and not ISO.match(str(fm[field])):
                warnings.append((f"iso8601:{field}", rel, f"{field}={fm[field]!r}"))
            if field in fm and spec.get("format") == "path_at_hash":
                for v in as_list(fm[field]):
                    if not v:
                        continue
                    if not PIN.match(str(v)):
                        warnings.append((f"pin:{field}", rel, f"{v!r} not path.md@hash"))
                    elif fm.get("status") not in RETIRED_STATUS and (_why := pin_problem(field, str(v))):
                        warnings.append((_why[0], rel, _why[1]))
            if field in fm and spec.get("format") == "url_digest" and isinstance(fm[field], list):
                errors.extend(("cite:format", rel, p) for p in cite_problems(fm[field]))
            if field in fm and spec.get("ref"):
                for v in as_list(fm[field]):
                    if v and not resolve_ref(rel, str(v)):
                        warnings.append((f"ref:{field}", rel, f"missing target {v}"))

        if fm.get("status") not in RETIRED_STATUS:   # a SharePoint/OneDrive link should be pinned too
            for _url in uncited(body, fm, lambda b: _strip_code(_strip_blocks(b))):
                warnings.append(("cite:missing", rel, f"links {_url}, a sharing or viewer link that names the file by "
                                 f"a token: link the file's path URL instead and cite that (`km cite add`)" if cite_opaque(_url)
                                 else f"links {_url} with no cites: entry (`km cite add`)"))

        t = fm.get("type")
        rule = TYPE_RULES.get(t, {}) if isinstance(t, str) else {}
        for req in rule.get("require", []):
            if req not in fm:
                errors.append((f"type-rule:{t}", rel, f"type '{t}' requires '{req}'"))
        soft = SOFT_RULES.get(t, {}) if isinstance(t, str) else {}
        for rec in soft.get("recommend", []):
            if rec not in fm:
                warnings.append((f"soft:{t}", rel, f"type '{t}' should have '{rec}'"))

        st = fm.get("status")
        if "reviewed_by" in fm and len(reviews_of(fm)) != len(as_list(fm["reviewed_by"])):
            errors.append(("reviewed_by", rel, f"reviewed_by {fm['reviewed_by']!r} holds an entry that is no text or blank; "
                                               f"each entry names a review (`ai:<model> YYYY-MM-DD`)"))
        if not _blank(fm.get("review_by")) and as_date(fm.get("review_by")) is None:   # else no deadline, silently
            errors.append(("date:review_by", rel, f"review_by {fm.get('review_by')!r} is no date (YYYY-MM-DD, a real day): "
                                                   f"the doc would never expire; fix it, or drop it on a type that does not expire"))
        for (_st, _kind), _fields in STATUS_RULES.items():
            if _st != st:
                continue
            for r in _fields:
                # review_by is the one field whose need depends on the type: one that does not expire has none
                if _kind == "requires" and (_blank(fm.get(r)) or r == "owner" and not owners_of(fm)) and (r != "review_by" or review_by_days(t)):
                    errors.append(("status-rule", rel, f"{st} requires '{r}'" + (" with a value; it is empty" if r in fm else "")))
                elif _kind == "forbids" and r in fm:
                    warnings.append(("status-rule", rel, f"{st} should not set '{r}'"))
                elif _kind == "recommends" and r not in fm:
                    warnings.append(("status-soft", rel, f"{st} should record '{r}'"))
        if st not in RETIRED_STATUS and (_off := off_roster(fm)):
            _typed = any(not isinstance(o, str | None) and str(o).strip() in _off for o in as_list(fm.get("owner")))   # YAML read it as no text
            errors.append(("owner-roster", rel, f"owner {', '.join(_off)} is not in the owners roster of schema.local.yaml: "
                           f"reassign the doc to someone on it in this pull request (`owner:`), or add them to the roster"
                           + ('; quote an owner YAML reads as yes/no, a number or a date (owner: "NO")' if _typed else "")))
        # an ai: approver counts only on a signed-off doc; a contradicting `approval` always does
        _why = approval_problem(fm, None if st == SERVED_STATUS else "")
        if _why:
            errors.append(("approval", rel, _why))
        # an approval vouches for the content it saw; a doc approved before the digest existed has none.
        # One that is there is compared whatever it holds: empty, null, a number or a boolean is no
        # digest km wrote, so it never matches.
        if st == SERVED_STATUS and digest is not None and str(fm["approved_digest"]) != digest:
            (errors if GATE_ON else warnings).append((
                "approval-stale", rel, f"content changed since approved_by {fm.get('approved_by')} signed it off on "
                f"{fm.get('approved_at')}: send it back to review in the same commit (`km demote {rel}`), then approve "
                f"it after review in a commit of its own (`km approve {rel} --by <approver>`); or revert the change"))
        if st == SERVED_STATUS and (_typed := unquoted_scalars(fm)):
            warnings.append(("approval-quote", rel, f"{', '.join(_typed)} holds an unquoted number or yes/no, which YAML "
                             f"changes (1.10 reads as 1.1): quote it, so the approval covers the text as written"))

        # --- km GATE (opt-in, advisory) — leak / bergab / freshness (secrets are a separate pass) ---
        if GATE_ON:
            served = fm.get("status") == SERVED_STATUS
            customer = fm.get("audience") == CUSTOMER_AUDIENCE
            if customer:
                normed = _norm(text)
                if not rel.startswith(TERM_SCAN_PREFIXES):   # else the pre-pass already scanned it
                    errors.extend(_term_errors(rel, _squash(normed)))
                for _mm in EMAIL.finditer(normed):
                    if _mm.group(0).rsplit("@", 1)[-1].lower() not in EMAIL_ALLOWLIST:
                        errors.append(("gate-leak:email", rel, f"external email {_redact(_mm.group(0))}"))
            if served:
                # every link once (one finding per target), resolved before any is judged: a successor the doc
                # also links, a mounted brain's included, keeps the link to its predecessor quiet
                _raw = dict.fromkeys([*((t, w, False) for t, w in link_targets(text)),
                                      *((str(v), False, True) for v in as_list(fm.get("related")))])
                _linked = dict.fromkeys(_tp for _t, _w, _p in _raw if (_tp := resolve_link(rel, _t, _w, _p)))
                for _tp in _linked:
                    if _tp == rel or _tp.startswith(SKIP_PREFIXES):
                        continue
                    _st2 = doc_status(_tp)
                    if _st2 in ("draft", "review"):
                        errors.append(("gate-bergab", rel, f"served doc links to unfinished ({_st2}) {_tp}"))
                    elif _st2 == "superseded":
                        _quiet, _by = successor_in_sight(rel, _tp, _linked)
                        _first = _doc_meta(_tp)[1]
                        if not _quiet:
                            warnings.append(("gate-bergab-old", rel, f"served doc links to superseded {_tp}" + (
                                f", replaced by {_by}: link {_by} instead or as well" if _by else
                                f", superseded_by {_first[0][0]} leads to no {SERVED_STATUS} doc" if _first else "")))
                    elif _st2 in RETIRED_STATUS:
                        warnings.append(("gate-bergab-old", rel, f"served doc links to {_st2} {_tp}"))
                if (_due := review_due(fm)) and _due < TODAY:   # none for a type that does not expire
                    warnings.append(("gate-stale", rel, f"review_by {fm.get('review_by')} is in the past"))


    if CHECK_INDEX and not given:   # whole-repo lint only; skip on per-file (pre-commit) runs
        check_index_tree()
    if not given and (_conv := ownership.read(ROOT)) is not None:   # the ownership table, whole-repo only
        warnings.extend((_c, ownership.FILE, _d) for _c, _d in ownership.problems(_conv, ROOT))
    if not given:                    # code the brain runs from a movable ref instead of a commit (see km.pins)
        for _f, _what in movable_refs(ROOT):
            warnings.append(("movable-ref", _f, f"runs {_what}, a ref that can be moved; pin it by commit "
                                                f"(`km upgrade` does it for km)"))

    report("ERRORS", errors)
    report("WARNINGS", warnings)
    print()
    if GATE_ON and given and not (_target_list or secret_targets(given)):
        print("no validatable .md matched the given paths", file=sys.stderr)
        return 2
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
