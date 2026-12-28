"""What every km command shares: the brain's root, the merged schema (km's own base overlaid by the
brain's schema.local.yaml, see _merge), frontmatter parsing, the tracked-file
list and what counts as an article. One loader for all commands, so none of them acts on a different
configuration than the validator checks; a broken schema file stops the run.
"""
from __future__ import annotations

import atexit
import collections
import datetime
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

from km import paths, runner
from km.paths import BASE_SCHEMA, OVERLAY_NAMES, git, repo_root

ROOT = repo_root()


# What stops a run: a schema file that does not parse or is no mapping (read as absent), and a key
# whose value km cannot use (replaced by a safe one). The run stops with the first, at import, unless
# km.cli is importing the command (km.paths.defer_schema_problems): km.cli then stops the run after
# the import, unless the arguments ask for help. A command that raises them itself after parsing its
# arguments takes them out of this list at its import (`km validate`, into its own deferred list).
PROBLEMS: list[str] = []


def _load(p: Path) -> dict | None:
    if not p.is_file():
        return None
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        PROBLEMS.append(f"{p.name}: invalid YAML: {exc}")
        return None
    except Exception as exc:   # noqa: BLE001 - a value YAML cannot build: a date (ValueError), `!!bool maybe` (KeyError)
        PROBLEMS.append(f"{p.name}: invalid YAML: {str(exc).strip() or type(exc).__name__} (quote a date such as \"2026-02-30\" that is no real day)")
        return None
    if not isinstance(data, dict):
        PROBLEMS.append(f"{p.name}: must be a mapping")
        return None
    return data


def _merge(base: dict, local: dict | None) -> dict:
    """The overlay on km's base. A base key the overlay leaves empty (YAML null: what remains when
    every entry under it is commented out) keeps the base value, at the top and one level down (a field).
    In `review_by_default` an entry's null is a value (the type does not expire), so it overrides.
    An entry of `fields` for a field km knows merges rule by rule: a rule it gives replaces km's (an
    `enum` too, it does not extend), one it gives as null is removed (by _specs), the others stay."""
    out = dict(base)
    for k, v in (local or {}).items():
        cur = out.get(k)
        if v is None and k in out:
            continue
        if isinstance(v, list) and isinstance(cur, list):
            out[k] = cur + v
        elif isinstance(v, dict) and isinstance(cur, dict):
            keep_null = k == "review_by_default"
            if k == "fields":
                v = {f: {**cur[f], **spec} if isinstance(spec, dict) and isinstance(cur.get(f), dict) else spec
                     for f, spec in v.items()}
            out[k] = {**cur, **{kk: vv for kk, vv in v.items() if vv is not None or keep_null or kk not in cur}}
        else:
            out[k] = v
    return out


OVERLAY = paths.overlay(ROOT)
def _specs(schema: dict) -> dict:
    """The merged schema with every field and type spec a mapping without empty keys: a field or type
    the overlay declares with no spec (`ticket:`) has an empty one, and a key left empty inside a spec
    (`enum:` with every value commented out) is absent. A section or spec of another type is a problem
    (PROBLEMS), read as km's base section or an empty spec."""
    for section in ("fields", "type_rules", "type_rules_soft"):
        specs = schema.get(section)
        if specs is not None and not isinstance(specs, dict):
            PROBLEMS.append(f"schema.local.yaml: {section} must be a mapping")
            specs = schema[section] = BASE.get(section)
        if isinstance(specs, dict):
            clean = schema[section] = {}
            for name, spec in specs.items():
                if not isinstance(spec, dict | None):
                    PROBLEMS.append(f"schema.local.yaml: {section}.{name} must be a mapping")
                clean[name] = {k: v for k, v in spec.items() if v is not None} if isinstance(spec, dict) else {}
    return schema


def merged_schema(local) -> dict:
    """km's base schema with an overlay as YAML read it (also another commit's); not a mapping: none."""
    return _merge(BASE, local if isinstance(local, dict) else None)


def was_doc(rel: str, schema: dict) -> bool:
    """Whether `rel` is a doc `km validate` checks under the merged `schema` (another commit's): not under
    its skip_prefixes, not exempt, reserved or an _index.md (validate.is_doc, there by HEAD's)."""
    def names(key):                                 # as set() reads it at HEAD (common.EXEMPT)
        v = schema.get(key)
        return set(v) if isinstance(v, list | dict) else {v} if isinstance(v, str) else set()
    skip = tuple(x for x in (schema.get("skip_prefixes") or []) if isinstance(x, str))
    name = rel.rsplit("/", 1)[-1]
    return (not rel.startswith(skip) and name != "_index.md"
            and name not in names("exempt_files") | names("reserved_no_frontmatter"))


def field_aliases(schema: dict) -> dict:
    """The field aliases a merged schema declares: {field: alias}."""
    fields = schema.get("fields")
    return {k: v.get("alias") for k, v in (fields if isinstance(fields, dict) else {}).items()
            if isinstance(v, dict) and v.get("alias")}


BASE = _load(BASE_SCHEMA) or {}   # km's own schema, before the overlay
SCHEMA = _specs(merged_schema(_load(OVERLAY)))


def with_aliases(fm: dict, schema: dict | None = None) -> dict:
    """A copy of the frontmatter with the field aliases the schema (default: this brain's) declares
    applied (e.g. date -> timestamp). A field given but empty (null, empty or blank text) counts as
    absent, so `approval:` left empty beside its alias reads as the alias says."""
    empty = lambda v: v is None or isinstance(v, str) and not v.strip()
    return {**fm, **{f: fm[a] for f, a in field_aliases(SCHEMA if schema is None else schema).items()
                     if empty(fm.get(f)) and not empty(fm.get(a))}}


def _setting(key: str, usable):
    """A top-level list setting km reads at import: its value, or where km could not use it (it would
    stop with a traceback) a problem (PROBLEMS) and None. A value km reads oddly but without failing
    (a single string as skip_prefixes) is kept as it was read before."""
    value = SCHEMA.get(key)
    if value is None or usable(value):
        return value
    PROBLEMS.append(f"schema.local.yaml: {key} must be a list of strings")
    return None


def _names(v) -> bool:
    """What set() takes without failing: a string, or a list or mapping of plain values."""
    return isinstance(v, str | dict) or isinstance(v, list) and not any(isinstance(x, list | dict) for x in v)


def _prefixes(v) -> bool:
    """What str.startswith takes as a tuple without failing: strings only (a lone string reads as its letters)."""
    return isinstance(v, str) or isinstance(v, list | dict) and all(isinstance(x, str) for x in v)


EXEMPT = set(_setting("exempt_files", _names) or [])
RESERVED = set(_setting("reserved_no_frontmatter", _names) or [])
SKIP = tuple(_setting("skip_prefixes", _prefixes) or [])
INDEX_SKIP = tuple(_setting("index_skip_prefixes", lambda v: isinstance(v, list) and _prefixes(v)) or [])   # validate always refused a lone string
_gate = SCHEMA.get("gate")
_gate = _gate if isinstance(_gate, dict) else {}   # a malformed gate is reported by `km validate`
for _k in ("served_status", "customer_audience"):  # compared, hashed and put in patterns: a string
    if not isinstance(_gate.get(_k, ""), str):
        PROBLEMS.append(f"schema.local.yaml: gate.{_k} must be a string")
        _gate = dict(_gate)
        del _gate[_k]
try:                                               # written into the team workflows by km init and km upgrade
    runner.setting(ROOT, yaml.safe_load)
except ValueError as e:
    PROBLEMS.append(str(e))
SERVED_STATUS = _gate.get("served_status", "accepted")
RETIRED_STATUS = ("superseded", "obsolete")
CUSTOMER_AUDIENCE = _gate.get("customer_audience", "customer")

# Approval: an AI review alone may sign a doc off only at level `ai`: the doc's own `approval`, or
# where that is unset the brain's `approval_default`, and only on a doc marked `audience: internal`
# that is not a verbatim-block. A customer-facing doc, any other audience and a doc without one need
# a person (for everything else no audience counts as internal, as in `km serve`). An AI approver is
# written `approved_by: "ai:<model>"`. Metadata, not authentication: it catches slips, not a
# determined author.
APPROVAL_FIELDS = ("approved_by", "approved_at", "approved_digest")
APPROVAL_LEVELS = ("ai", "human")
INTERNAL_AUDIENCE = "internal"


def approval_default_of(schema: dict) -> str:
    """The approval_default of a merged schema: ai or human; a bad value counts as human (`km validate`
    reports it)."""
    return "ai" if schema.get("approval_default") == "ai" else "human"


APPROVAL_DEFAULT = approval_default_of(SCHEMA)

if PROBLEMS and not paths.defer_schema_problems:
    sys.exit(PROBLEMS[0])


# The review_by a sign-off sets on a doc that has none: days after it, per type (`review_by_default`,
# "*" for a type the table does not name); null means the type does not expire, so a doc of it needs
# no review_by. `km validate`, `km approve` and `km promote` refuse a bad table (review_by_default_problem).
def _days(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def review_by_default_problem() -> str | None:
    """Why the merged `review_by_default` table is unusable, or None."""
    table = SCHEMA.get("review_by_default")
    types = (SCHEMA.get("fields", {}).get("type") or {}).get("enum")   # none: any type is allowed, so any key
    known = set(types or []) | set(BASE.get("review_by_default") or {})
    if not isinstance(table, dict) or any((types and k not in known) or not (v is None or _days(v))
                                          for k, v in table.items()):
        return f'review_by_default maps a type (or "*" for any other) to days > 0 or null, got {table!r}'
    return None


def review_by_days(doctype) -> int | None:
    """Days from sign-off to review_by for a doc of this type; None when the type does not expire."""
    table = SCHEMA.get("review_by_default")
    if not isinstance(table, dict):
        return None
    days = table.get(doctype, table.get("*")) if isinstance(doctype, str) else table.get("*")
    return days if _days(days) else None


def review_due(fm: dict) -> datetime.date | None:
    """The `review_by` that counts: none for a type that does not expire, so a date left on such a doc
    (older km gave every promoted type one) is ignored. Callers refuse a bad table first
    (review_by_default_problem), else every type would read as not expiring."""
    return as_date(fm.get("review_by")) if review_by_days(fm.get("type")) else None


def default_review_by(doctype, start: datetime.date) -> datetime.date | None:
    """The review_by a doc of this type gets when signed off (or promoted) on `start`; None: no expiry."""
    days = review_by_days(doctype)
    return start + datetime.timedelta(days=days) if days else None


# The roster: an optional `owners: [INITIALS, ...]` in schema.local.yaml. Set, `km validate` fails a
# doc in use (not superseded or obsolete) whose owner is not on it; a doc without an owner is left to
# status_rules (`review_requires: [owner]`). `km validate` and `km promote` refuse a bad roster.
def owners_problem() -> str | None:
    """Why the `owners` roster is unusable, or None (also when it is unset)."""
    roster = SCHEMA.get("owners")
    if roster is None or (isinstance(roster, list) and roster
                          and all(isinstance(o, str) and o and o == o.strip() for o in roster)):
        return None
    return (f"owners must be a list of initials (strings without surrounding spaces; quote one YAML reads as yes/no or a number, "
            f'such as "NO"), or left out for no roster, got {roster!r}')


def not_initials(v: str) -> bool:
    """Whether V can never be initials: km dashboard names a login a people map lacks `@login` and a team
    `team:slug`, so initials never start with either."""
    return v.startswith(("@", "team:"))


def people_problem(people=None, maintainers=None) -> str | None:
    """Why the `people` map (GitHub login -> initials, for km dashboard) or the `maintainers` list
    (initials) is unusable, or None (also when unset). Initials never start with `@` or `team:`
    (not_initials). Defaults: the brain's schema."""
    people = SCHEMA.get("people") if people is None else people
    maintainers = SCHEMA.get("maintainers") if maintainers is None else maintainers
    ok = lambda v: isinstance(v, str) and v and v == v.strip()
    if people is not None and not (isinstance(people, dict) and all(ok(k) and ok(v) for k, v in people.items())):
        return f"people must map GitHub logins to initials (strings, quote one YAML reads otherwise), got {people!r}"
    if maintainers is not None and not (isinstance(maintainers, list) and all(ok(m) for m in maintainers)):
        return f"maintainers must be a list of initials, got {maintainers!r}"
    if bad := [v for v in [*(people or {}).values(), *(maintainers or [])] if not_initials(v)]:
        return f"initials in people and maintainers never start with @ or team: (that is how km dashboard names a login or a team), got {bad[0]!r}"
    return None


TICKET_PREFIX = re.compile(r"[A-Z][A-Z0-9]{0,9}")


def ticket_problem(url=None, prefixes=None) -> str | None:
    """Why `ticket_url` (an https template with `{key}`) or `ticket_prefixes` (a list of keys' prefixes
    such as ABC, for km dashboard's ticket links) is unusable, or None (also when both are unset).
    Defaults: the brain's schema."""
    url = SCHEMA.get("ticket_url") if url is None else url
    prefixes = SCHEMA.get("ticket_prefixes") if prefixes is None else prefixes
    if url is None and prefixes is None:
        return None
    if not (isinstance(url, str) and re.fullmatch(r"https://[^\s\"'<>`]+", url) and url.count("{key}") == 1):
        return f"ticket_url must be an https address with {{key}} in it once, got {url!r}"
    if not (isinstance(prefixes, list) and prefixes and all(isinstance(x, str) and TICKET_PREFIX.fullmatch(x) for x in prefixes)):
        return f"ticket_prefixes must be a list of key prefixes (capital letters and digits, such as ABC), got {prefixes!r}"
    return None


def off_roster(fm: dict) -> list[str]:
    """The owners of a doc that are not on the roster: none when no roster is set or the doc has no owner."""
    roster = SCHEMA.get("owners")
    if not isinstance(roster, list):
        return []
    return [o for o in owners_of(fm) if o not in roster]


def owners_of(fm: dict) -> list[str]:
    """A doc's owners: its `owner`, one or a list, without empty entries."""
    return [s for o in as_list(fm.get("owner")) if o is not None and (s := str(o).strip())]


def is_ai_approver(who) -> bool:
    """Signed off by AI alone: every approver (one, or a list) is `ai:<model>`; a person among them
    counts as a human sign-off."""
    ws = [str(w).strip().lower() for w in as_list(who) if w]
    return bool(ws) and all(w.startswith("ai:") for w in ws)


def _ai_parts(fm: dict, default: str | None = None, schema: dict | None = None) -> tuple[bool, bool, bool]:
    """(may: internal by default and not a verbatim-block, level ai: its own `approval` or the brain's
    default, explicit: `audience: internal` written out). An AI may sign off only when all three hold.
    Read through the field aliases of `schema` (default: this brain's), as every check reads them."""
    fm = with_aliases(fm, schema)
    return (fm.get("audience", INTERNAL_AUDIENCE) == INTERNAL_AUDIENCE and fm.get("type") != "verbatim-block",
            (fm.get("approval") or default or APPROVAL_DEFAULT) == "ai", fm.get("audience") == INTERNAL_AUDIENCE)


def approval_level(fm: dict, default: str | None = None, schema: dict | None = None) -> str:
    """Who may sign the doc off: "ai" only for a doc marked `audience: internal` that is not a
    verbatim-block and is at level ai (its own `approval`, else the brain's default, or `default`
    for another commit's); else "human". The rule approval_problem enforces on an AI approver. The
    fields are read through the aliases of `schema` (default: this brain's)."""
    return "ai" if all(_ai_parts(fm, default, schema)) else "human"


def as_date(v) -> datetime.date | None:
    """A date field (review_by, timestamp) as a date, whether YAML read it as a date, a datetime or a
    string; None when it is none of these."""
    try:
        return datetime.date.fromisoformat(str(v)[:10])
    except (ValueError, TypeError):
        return None


def approval_problem(fm: dict, approver=None) -> str | None:
    """Why `approver` (default: the doc's approved_by) may not sign this doc off, or None."""
    may, level_ai, explicit = _ai_parts(fm)
    fm = with_aliases(fm)
    if fm.get("approval") == "ai" and not may:
        return "'approval: ai' is only allowed on an internal doc that is not a verbatim-block"
    if not is_ai_approver(fm.get("approved_by") if approver is None else approver) or (may and level_ai and explicit):
        return None
    if not may:
        return "only an internal doc may take an AI approver, this one needs a human approver"
    if not level_ai:
        return "an AI approver needs 'approval: ai' or approval_default: ai"
    return "an AI approver needs 'audience: internal' set explicitly"


# An approval vouches for the content it saw: `km approve` records `approved_digest`, a digest of the
# body and of the frontmatter fields below, and `km validate` reports an accepted doc whose content
# no longer matches it. A field counts when changing it changes what the approver vouched for: what
# the doc says (title, description, type, valid_for, evidence, participants, resource, language,
# license) and whom it is served to (audience, claim_category). The rest is bookkeeping and never
# makes an approval stale: the lifecycle and sign-off fields (status, approved_*, approval,
# reviewed_by, review_by, timestamp, owner, author, origin), the links and pins that have their own
# checks (sources, translates and cites, which `km repin` sends back to review when their content
# moves; related, supersedes, superseded_by, contribution), classification (tags, project) and any
# field a brain adds in schema.local.yaml. A doc approved before km recorded the digest has none and
# is not checked; `km upgrade` records one for its current content. `approval` stays out on purpose:
# adding it would change every recorded digest. Lowering the level is caught instead by `km validate
# --signoff-since` (validate.lowered_problem), which wants a person's sign-off in that pull request.
DIGEST_FIELDS = ("type", "title", "description", "resource", "audience", "claim_category", "valid_for",
                 "evidence", "participants", "language", "license")


def _collides(v) -> bool:
    """Whether a YAML value holds, at any depth, a mapping with two keys that read as the same text."""
    if isinstance(v, dict):
        return len({str(k) for k in v}) < len(v) or any(map(_collides, v.values()))
    return any(map(_collides, v)) if isinstance(v, list) else False


def plain(v):
    """A YAML value with every mapping key as a string, so keys of mixed types (a year next to a
    word, a date) sort; json.dumps(sort_keys=True) refuses them otherwise. In a mapping with two keys
    that read as the same text (`1` and `"1"`, a date and its ISO string) every key gets its type in
    front (`!int 1`, `!str 1`), so both values stay; a mapping without such a pair comes out exactly
    as before. For display (km serve, km list --json): approved_digest does not rely on it for such
    a mapping (_typed)."""
    if isinstance(v, dict):
        if len({str(k) for k in v}) < len(v):
            return {f"!{type(k).__name__} {k}": plain(x) for k, x in v.items()}
        return {str(k): plain(x) for k, x in v.items()}
    return [plain(x) for x in v] if isinstance(v, list) else v


def _typed(v):
    """A YAML value with the type of every key and scalar spelled out: what approved_digest hashes for
    content that holds two keys reading as the same text. Two values that differ never come out alike
    (a type and its text name a key or scalar; the same type and text are the same value)."""
    if isinstance(v, dict):
        return {"map": sorted(([type(k).__name__, str(k), _typed(x)] for k, x in v.items()), key=lambda e: e[:2])}
    if isinstance(v, list):
        return {"list": [_typed(x) for x in v]}
    return [type(v).__name__, str(v)]


def _key(k) -> str:
    """A mapping key as km names it in a message: a string quoted, anything else with its type."""
    return json.dumps(k, ensure_ascii=False) if isinstance(k, str) else f"{k} ({type(k).__name__})"


def colliding_keys(v, where: str = "") -> list[str]:
    """Where a YAML value holds a mapping with two keys that read as the same text, recursively: what
    plain() has to tell apart, and a reader (or a tool) easily takes for one key."""
    found = []
    if isinstance(v, dict):
        by_text = collections.defaultdict(list)
        for k in v:
            by_text[str(k)].append(k)
        found += [f"{where or 'the frontmatter'}: {' and '.join(map(_key, ks))}" for ks in by_text.values() if len(ks) > 1]
        for k, x in v.items():
            found += colliding_keys(x, f"{where}.{k}" if where else str(k))
    elif isinstance(v, list):
        for i, x in enumerate(v):
            found += colliding_keys(x, f"{where}[{i}]")
    return found


def unquoted_scalars(fm: dict) -> list[str]:
    """The content fields holding an unquoted number or boolean: YAML reads `1.10` as 1.1 and `yes`
    as true, so the digest sees the value, not what was written (`1.10` to `1.1` is no change to
    it, quoting `yes` is). Quoted, the text is the value."""
    def typed(v) -> bool:
        if isinstance(v, dict):
            return any(map(typed, v.values()))
        return any(map(typed, v)) if isinstance(v, list) else isinstance(v, (bool, int, float))
    return [k for k in DIGEST_FIELDS if k in fm and typed(fm[k])]


def approved_digest(fm: dict, body: str, schema: dict | None = None) -> str:
    """The digest of a doc's approved content (see DIGEST_FIELDS): sha256 prefix of its content
    fields, as YAML read them, and its body, line endings (CRLF or a lone CR, which Python's universal
    newlines turn into LF on a read) and surrounding blank space aside. Content with two keys that read
    as the same text is hashed with every type spelled out (_typed), so no value or key type is lost.
    A content field given by a field alias the schema declares counts as the field (with_aliases): a
    doc that uses no such alias hashes exactly as before."""
    fm = with_aliases(fm, schema)
    fields = {k: fm[k] for k in DIGEST_FIELDS if k in fm}
    if _collides(fields):        # typed: a text that starts with "k", never with the "{" of the plain one
        head = "km-digest-typed\n" + json.dumps(_typed(fields), ensure_ascii=False)
    else:                        # as km always computed it: every recorded approval depends on it
        head = json.dumps({k: plain(v) for k, v in fields.items()}, sort_keys=True, ensure_ascii=False, default=str)
    text = head + "\n" + body.replace("\r\n", "\n").replace("\r", "\n").strip()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def set_digest(raw: str, fm: dict, body: str) -> str:
    """`raw` with `approved_digest` set to the digest of this content (quoted: all digits reads as a number)."""
    return set_fm_line(raw, "approved_digest", f'"{approved_digest(fm, body)}"')


PIN = re.compile(r"^(.+\.md)@([0-9a-fA-F]{7,40})$")   # a source pin: path.md@<commit or blob>


def as_list(value) -> list:
    """A frontmatter field that may hold one value or a list of them, as a list."""
    return value if isinstance(value, list) else [] if value is None else [value]


@functools.cache
def _objects() -> subprocess.Popen | None:
    """One `git cat-file --batch-check` that answers every object lookup of a run; None without git."""
    try:
        proc = subprocess.Popen(["git", "cat-file", "--batch-check"], cwd=ROOT, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                encoding=sys.getfilesystemencoding(), errors="surrogateescape")
    except OSError:   # no git, or no file descriptor left
        return None
    atexit.register(_close, proc)
    return proc


def _close(proc: subprocess.Popen) -> None:
    """End a cat-file (it stops at the end of its input) and free its pipes, also when it already exited."""
    for pipe in (proc.stdin, proc.stdout):
        try:
            pipe.close()
        except OSError:
            pass
    proc.wait()


def _drop_objects() -> None:
    if _objects.cache_info().currsize and (proc := _objects()):
        atexit.unregister(_close)
        _close(proc)
    _objects.cache_clear()


def fresh_run() -> None:
    """Forget what an earlier run in this process looked up: the file list, the index, the pins."""
    _drop_objects()
    for cached in (_ls_md, _md_index, md_named, submodule_prefixes, unstaged, staged_blob, pinned_blob, _body,
                   tracked_paths, mount_paths, paths_by_lower):
        cached.cache_clear()


def _rev(spec: str) -> str:
    """The object `spec` names (`rev-parse --verify` semantics), or ''."""
    if "\n" in spec or (batch := _objects()) is None:
        return ""
    try:
        batch.stdin.write(spec + "\n")
        batch.stdin.flush()
        line = batch.stdout.readline()
    except OSError:   # BrokenPipeError: git exited on an earlier spec
        line = ""
    if not line:      # git exits on some specs (a path outside the repository): the next lookup starts a new one
        _drop_objects()
        return ""
    oid, _, rest = line.rstrip("\n").partition(" ")
    return oid if re.fullmatch(r"[0-9a-f]{40,64}", oid) and not rest.endswith("missing") else ""


@functools.cache
def unstaged() -> frozenset[str]:
    """Brain-relative paths whose work-tree edits are not staged: a pin sees the staged content."""
    return frozenset(filter(None, git("diff", "--name-only", "--relative", "-z", cwd=ROOT).stdout.split("\0")))


@functools.cache
def staged_blob(path: str) -> str:
    """The blob of a file as staged now (the index: what gets committed, after the repository's
    filters), or '' if it is not tracked. `path` is relative to the brain, which may sit below the
    repository's top level, or (as pins were written before) to the top level."""
    path = path.lstrip("/")
    return _rev(f":./{path}") or _rev(f":{path}")


@functools.cache
def pinned_blob(h: str, path: str) -> str:
    """The content a pin names: the hash as a blob, or the source's blob in the commit it names."""
    path = path.lstrip("/")
    return _rev(f"{h}^{{blob}}") or _rev(f"{h}:./{path}") or _rev(f"{h}:{path}")


@functools.cache
def _body(blob: str) -> str:
    text = git("cat-file", "blob", blob, cwd=ROOT).stdout.lstrip("\ufeff").replace("\r\n", "\n")
    return split_frontmatter(text)[2] if text.startswith("---") else text


def pin_state(pin: str) -> str:
    """'current', 'stale', 'unknown' (the pinned content is not in this clone's history) or
    'untracked' (the source is not). Only the body counts: a source whose frontmatter alone changed
    (approved, demoted, re-pinned) still matches its pins."""
    path, h = PIN.match(pin).groups()
    pinned = pinned_blob(h, path)
    if not pinned:
        return "unknown"
    current = staged_blob(path)
    if not current:
        return "untracked"
    return "current" if current == pinned or _body(current) == _body(pinned) else "stale"


def set_fm_line(raw: str, key: str, value: str) -> str:
    """Set `key: value` in a raw '---' frontmatter block in place: replace the line, or add it last."""
    line = f"{key}: {value}"
    new, n = re.subn(rf"(?m)^{re.escape(key)}:.*$", lambda _m: line, raw, count=1)
    return new if n else append_fm(raw, line)


def append_fm(raw: str, text: str) -> str:
    """`text` (one or more lines) added last to a raw '---' frontmatter block."""
    end = raw.rstrip("\n").rfind("\n---")
    return raw[:end] + "\n" + text + raw[end:]


def demote_raw(raw: str) -> str | None:
    """A served doc's raw '---' block back at `status: review`, its approval lines dropped; the status
    line edited in place (every one, where the key is given twice), no YAML round-trip. None if no status
    line can be rewritten, or the block no longer parses afterwards or still reads as served. An approval
    key it cannot find (quoted, `approved_by : x`) stays: the doc leaves the served set all the same,
    which a stale doc must."""
    new, n = re.subn(rf"(?m)^status:[ \t]*['\"]?{re.escape(SERVED_STATUS)}['\"]?[ \t]*(#.*)?$", "status: review", raw)
    if not n:
        return None
    for key in APPROVAL_FIELDS:   # the whole entry: a block-list approved_by has its `- ` items on the lines below
        while (dropped := set_fm_block(new, key, "")) is not None:
            new = dropped
    fm = split_frontmatter(new)[0]           # never write a block that no longer parses, or one still served
    return new if fm is not None and fm.get("status") != SERVED_STATUS else None


def approval_left(raw: str) -> list[str]:
    """The approval keys a demoted '---' block still holds: those demote_raw cannot find (quoted)."""
    return [k for k in APPROVAL_FIELDS if k in frontmatter(raw)]


def sent_back_left(raw: str) -> list[str]:
    """The keys a sent-back '---' block still holds that send_back drops: approval keys and
    `reviewed_by` it cannot find (quoted)."""
    fm = frontmatter(raw)
    return [k for k in (*APPROVAL_FIELDS, "reviewed_by") if k in fm]


def send_back(fm: dict, raw: str, message: str):
    """A doc whose sources changed under its approval: a signed-off one goes back to `status: review`
    without its approval and pre-reviews (`reviewed_by`, which saw the old sources), to be approved
    again. A key it cannot find (quoted) stays and is named; the doc goes back to review all the
    same, as `km demote --apply` does. The refusal, or `(new_raw, message)` for `edit_docs`."""
    if fm.get("status") != SERVED_STATUS:
        return raw, message
    if (raw := demote_raw(raw)) is None:
        return "signed off, but its status line cannot be rewritten to review (or the block would no longer parse)"
    while (dropped := set_fm_block(raw, "reviewed_by", "")) is not None:   # every entry, as demote_raw does
        raw = dropped
    if left := sent_back_left(raw):   # unparsable: the gate refuses it
        return raw, message + f"; back to review, but drop its {', '.join(left)} by hand, then `km approve` after review"
    return raw, message + "; back to review without its approval, run `km approve` after review"


def scalar(value: str) -> str:
    """`value` as a YAML scalar: plain where YAML reads it back unchanged, else double-quoted."""
    try:
        if yaml.safe_load(f"k: {value}") == {"k": value}:
            return value
    except (yaml.YAMLError, ValueError):   # ValueError: a date YAML cannot build (2026-02-30)
        pass
    return json.dumps(value)


def set_fm_block(raw: str, key: str, text: str) -> str:
    """Replace the whole `key:` entry of a raw '---' frontmatter block, its value lines included (a
    block list, a folded scalar, blank or comment lines between them), with `text`, or drop it if
    `text` is empty; unlike set_fm_line this covers multi-line values. None if no line starts with
    `key:` (a quoted or spaced key this edit cannot find)."""
    lines = raw.split("\n")
    start = next((i for i, ln in enumerate(lines) if re.match(rf"{re.escape(key)}:(\s|$)", ln)), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and lines[end] != "---" and lines[end][:1] in ("", " ", "\t", "-", "#"):
        end += 1
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].startswith("#")):
        end -= 1   # a trailing blank or comment line belongs to what follows
    return "\n".join(lines[:start] + (text.split("\n") if text else []) + lines[end:])


_FM = re.compile(r"^(---\n(.*?)\n---\n?)(.*)$", re.S)

# What km parses of a frontmatter it may not trust: a YAML alias (`*a`) is shared, not copied, when
# parsed, so nested aliases parse at once but expand without end when a field is turned into text (a
# loop that raises nothing), and a deep nesting makes the parser raise RecursionError. The guard
# reads parser events only, nothing is expanded, and stops at the first refusal.
MAX_TEXT = 1_000_000     # bytes of a doc read from a pull request; a longer one is not parsed
MAX_BLOCK = 65_536       # bytes of a frontmatter block; a larger one is not parsed
MAX_DEPTH = 20           # nesting of a frontmatter block; deeper is not parsed (no km field nests past 3)
MAX_NODES = 100_000      # nodes a local block may stand for with its aliases expanded (64 KB without any hold fewer)
MAX_SIZE = MAX_TEXT      # about the bytes of text a local block may stand for with its aliases expanded
MAX_INT = 3000           # characters of an integer scalar; a longer one (0x and 3570 digits passes 4300 decimal ones,
                         # past which Python will not turn an int into text) is not parsed
_INT_TAG = "tag:yaml.org,2002:int"
_RESOLVER = yaml.resolver.Resolver()


def yaml_problem(block: str, aliases: bool = False) -> str | None:
    """Why the YAML text BLOCK (a frontmatter block, without its '---' lines) is not to be parsed, or
    None: larger than MAX_BLOCK, nested deeper than MAX_DEPTH (every sequence and mapping counts, the
    top-level mapping too), or events that cannot be read. Without ALIASES (a page from a pull
    request) any YAML alias is refused. With them (a doc of the local checkout, where a merge key
    `<<: *a` is accepted) an alias counts as the node it stands for: refused where the block, its
    aliases expanded, would nest deeper than MAX_DEPTH, hold more than MAX_NODES nodes or about MAX_SIZE
    bytes of text (a long scalar named through nested lists), or where an alias stands for a node that
    holds it; events that cannot be read, and an alias to an anchor not defined, are then left to the
    parser, which says why. In either mode an integer longer than MAX_INT characters is refused. Pass
    the very block the parser gets, so no other split can hide one."""
    if len(block.encode("utf-8")) > MAX_BLOCK:
        return f"a frontmatter block over {MAX_BLOCK} bytes"
    # open collections [anchor, nodes, levels below, size]; closed anchors: (nodes, levels, size); size: the
    # bytes of its scalars plus 2 a node, about the text it stands for
    open_, done, total, size_all = [], {}, 0, 0
    try:
        for e in yaml.parse(block, Loader=yaml.SafeLoader):
            if isinstance(e, yaml.CollectionStartEvent):
                open_.append([e.anchor, 1, 0, 2])
                total, size_all = total + 1, size_all + 2
                if len(open_) > MAX_DEPTH:
                    return f"nested deeper than {MAX_DEPTH} levels"
                continue
            if isinstance(e, yaml.CollectionEndEvent):
                anchor, nodes, below, size = open_.pop()
                levels = below + 1
            elif isinstance(e, yaml.ScalarEvent):
                if len(e.value) > MAX_INT and _INT_TAG == (e.tag if e.tag not in (None, "!") else
                                                           _RESOLVER.resolve(yaml.ScalarNode, e.value, e.implicit)):
                    return f"an integer of more than {MAX_INT} characters"
                anchor, nodes, levels, size = e.anchor, 1, 0, len(e.value) + 2
                total, size_all = total + 1, size_all + size
            elif isinstance(e, yaml.AliasEvent):
                if not aliases:
                    return "a YAML alias"
                if e.anchor not in done:           # inside the node it names: a loop (PyYAML refuses a second anchor of a name)
                    if any(f[0] == e.anchor for f in open_):
                        return "a YAML alias to a node that holds it"
                    return None                    # an anchor not defined: the parser names it
                anchor, (nodes, levels, size) = None, done[e.anchor]
                total, size_all = total + nodes, size_all + size
                if len(open_) + levels > MAX_DEPTH:
                    return f"nested deeper than {MAX_DEPTH} levels, its aliases expanded"
                if total > MAX_NODES:
                    return f"YAML aliases that stand for more than {MAX_NODES} nodes"
                if size_all > MAX_SIZE:
                    return f"YAML aliases that stand for more than {MAX_SIZE} bytes"
            else:
                continue
            if anchor:
                done[anchor] = nodes, levels, size
            if open_:                           # the node counts in the collection that holds it
                open_[-1][1] += nodes
                open_[-1][2] = max(open_[-1][2], levels)
                open_[-1][3] += size
    except Exception:     # noqa: BLE001 - unreadable YAML: split_frontmatter reads no frontmatter from it either
        return None if aliases else "YAML that does not parse"
    return None


def frontmatter_problem(text: str, aliases: bool = False) -> str | None:
    """Why the frontmatter of TEXT is not to be parsed, or None: its block refused by yaml_problem (with
    ALIASES, for a doc of the local checkout), and without them (a doc read from a pull request) also
    the text over MAX_TEXT. TEXT is read as km's readers pass it on (a BOM and CRLF line ends taken
    away), and the block is the one split_frontmatter parses (_FM)."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    if not aliases and len(text.encode("utf-8")) > MAX_TEXT:
        return f"a doc over {MAX_TEXT} bytes"
    m = _FM.match(text)
    return yaml_problem(m.group(2), aliases) if m else None


def yaml_reason(exc: Exception, first_line: int = 1) -> str:
    """Why YAML refused a block, in one line: the problem, and where, with line numbers of the file
    when the block starts on line `first_line`; for a date YAML cannot build (ValueError) its text, for
    another value YAML cannot build (`!!bool maybe` raises KeyError) the kind of error."""
    if isinstance(exc, yaml.MarkedYAMLError):
        at = lambda m: f" (line {m.line + first_line}, column {m.column + 1})" if m else ""
        parts = [f"{exc.context}{at(exc.context_mark)}" if exc.context else "",
                 f"{exc.problem}{at(exc.problem_mark)}" if exc.problem else ""]
        return "; ".join(p for p in parts if p) or "YAML error"
    if isinstance(exc, (yaml.YAMLError, ValueError)):
        return str(exc).strip() or type(exc).__name__
    return f"a value YAML cannot build ({type(exc).__name__})"


_MERGE_TAG = "tag:yaml.org,2002:merge"


def duplicate_keys(block: str) -> list[str]:
    """The keys a YAML block gives twice in one mapping, as `key` or `outer.key` (YAML keeps the last
    value, an in-place edit such as set_fm_line changes the first, so the file then says two things);
    keys of different types that read as the same text are colliding_keys'. A merge key (`<<`) is
    left out: a key it brings in is meant to be overridden. Pass a block yaml_problem passed; one that
    does not compose gives none (the parser says why elsewhere)."""
    try:
        node = yaml.compose(block, Loader=yaml.SafeLoader)
    except Exception:     # noqa: BLE001 - not composed: the parse that follows names the reason
        return []
    found, seen, todo = [], set(), [(node, "")]
    while todo:
        n, where = todo.pop()
        if n is None or id(n) in seen:
            continue
        seen.add(id(n))
        if isinstance(n, yaml.MappingNode):
            keys = set()
            for k, v in n.value:
                if isinstance(k, yaml.ScalarNode) and k.tag != _MERGE_TAG:
                    name = f"{where}.{k.value}" if where else k.value
                    if (k.tag, k.value) in keys and name not in found:
                        found.append(name)
                    keys.add((k.tag, k.value))
                    todo.append((v, name))
        elif isinstance(n, yaml.SequenceNode):
            todo.extend((v, f"{where}[{i}]") for i, v in enumerate(n.value))
    return found


def duplicate_problem(block: str) -> str | None:
    """Why a frontmatter block with a key given twice is not to be edited or trusted, or None."""
    dups = duplicate_keys(block)
    return (f"{'a key' if len(dups) == 1 else 'keys'} given twice ({', '.join(dups)}): YAML keeps the last, an edit "
            f"changes the first, so the file says two things; keep one") if dups else None


def split_frontmatter(text: str) -> tuple[dict | None, str, str]:
    """(frontmatter or None, the raw '---' block, body). No or unparsable block, or one yaml_problem
    refuses (frontmatter_problem with aliases says why): (None, '', text)."""
    m = _FM.match(text)
    if not m or yaml_problem(m.group(2), aliases=True):   # not parsed: nested aliases would expand without end
        return None, "", text
    try:
        fm = yaml.safe_load(m.group(2)) or {}
    except Exception:   # noqa: BLE001 - also a value YAML cannot build: a date (ValueError), `!!bool maybe` (KeyError)
        return None, "", text
    return (fm if isinstance(fm, dict) else None), m.group(1), m.group(3)


def unread_reason(text: str) -> str | None:
    """Why split_frontmatter reads no frontmatter from TEXT (a doc of the local checkout) though it has a
    '---' block, in one line, or None where it reads one or there is no block."""
    m = _FM.match(text.lstrip("\ufeff").replace("\r\n", "\n"))
    if not m:
        return None
    if why := yaml_problem(m.group(2), aliases=True):
        return why
    try:
        fm = yaml.safe_load(m.group(2))
    except Exception as exc:   # noqa: BLE001 - as split_frontmatter
        return f"YAML that does not parse: {yaml_reason(exc, 2)}"
    return None if fm is None or isinstance(fm, dict) else "no mapping of fields"


def body_of(text: str) -> str:
    """The text after a '---' frontmatter block, the block not parsed; all of it if there is none."""
    m = _FM.match(text)
    return m.group(3) if m else text


def fm_text(fm: dict, raw: str, key: str) -> str | None:
    """A frontmatter field shown as text: None when unset or null; a scalar as written in the file
    (YAML reads `title: 1.10` as 1.1, `2026-11-10` as a date); anything else as str(). For display
    only: the digest and the checks keep the value YAML read."""
    v = fm.get(key)
    if v is None or isinstance(v, str):
        return v
    try:   # the parsed block parsed, so composing it does too; a guard all the same
        loader = yaml.SafeLoader(_FM.match(raw).group(2))
        try:
            node = loader.get_single_node()
            if isinstance(node, yaml.MappingNode):
                loader.flatten_mapping(node)   # merge keys (`<<: *anchor`) resolved as YAML reads them
        finally:
            loader.dispose()
    except (yaml.YAMLError, AttributeError):
        return str(v)
    # flattened, the merged pairs come first and the block's own after them, each in the order YAML
    # lets the later win: the last pair of the key is the one YAML read (a key given twice, too)
    found = [vn for kn, vn in getattr(node, "value", []) if isinstance(kn, yaml.ScalarNode) and kn.value == key]
    return found[-1].value if found and isinstance(found[-1], yaml.ScalarNode) else str(v)


def frontmatter(text: str) -> dict:
    return split_frontmatter(text)[0] or {}


class _Refused:
    """The frontmatter of an earlier version that frontmatter_problem refused: unknown, never "none"."""
    def __repr__(self) -> str:
        return "REFUSED"


REFUSED = _Refused()


def doc_at(rev: str, rel: str) -> tuple[dict | None, str] | None:
    """(frontmatter or None, body) of `rel` as committed in `rev`, or None where `rev` has no such file;
    REFUSED in place of the frontmatter where a block is there but not read (frontmatter_problem
    refuses it, it does not parse, holds a date YAML cannot build, or is no mapping), so a check
    comparing with that version fails closed instead of reading it as a doc without frontmatter. A
    doc without any block gives None."""
    then = git("show", f"{rev}:./{rel}", cwd=ROOT)
    if then.returncode:
        return None
    text = then.stdout.lstrip("\ufeff").replace("\r\n", "\n")
    fm, _, body = split_frontmatter(text)
    if fm is None and _FM.match(text):
        return REFUSED, body_of(text)
    return fm, body


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8-sig", errors="replace")


@functools.cache
def _ls_md(others: bool = False) -> tuple[tuple[str, ...] | None, str]:
    """git's list of .md files, once per run (a path once, though a conflict lists it per stage), and
    git's error text; None for the list where git cannot list them."""
    res = git("ls-files", "-z", *(("--cached", "--others", "--exclude-standard") if others else ()), "--", "*.md", cwd=ROOT)
    if res.returncode != 0:
        return None, res.stderr.strip()
    return tuple(dict.fromkeys(p for p in res.stdout.split("\x00") if p)), ""


def git_md(others: bool = False) -> list[str] | None:
    """The .md files git lists in the brain, relative to it, once per run: the tracked ones (also
    those deleted but not yet staged), with others=True also the untracked ones .gitignore does not
    exclude. None where git cannot list them (not a git work tree, no git); unlike tracked_md this
    never exits."""
    files = _ls_md(others)[0]
    return None if files is None else list(files)


def tracked_md(existing: bool = True) -> list[str]:
    """The tracked .md files, listed by git once per run; with existing=False also those deleted but
    not yet staged. Outside a git work tree the run stops with git's error."""
    files, error = _ls_md(False)
    if files is None:
        sys.exit(f"git ls-files failed (not a git repo?): {error}")
    return [p for p in files if not existing or (ROOT / p).is_file()]


def _with_dirs(files) -> tuple[frozenset[str], frozenset[str]]:
    """The paths, NFC-normalised, and every folder above them ('' for the root)."""
    files = frozenset(unicodedata.normalize("NFC", f) for f in files)
    dirs = {""}
    for f in files:
        while "/" in f:
            f = f.rsplit("/", 1)[0]
            dirs.add(f)
    return files, frozenset(dirs)


def _index_of(repo: Path) -> tuple[frozenset[str], frozenset[str], frozenset[str]] | None:
    """(files, folders, mounts) the git index of `repo` lists, every file type and not only .md; a
    mount is a gitlink (a mounted brain), listed as a file too. NFC-normalised, so a name a Mac wrote
    decomposed compares equal to the one a Linux clone has. None where git cannot list them."""
    res = git("ls-files", "-z", "-s", cwd=repo)
    if res.returncode != 0:
        return None
    files, mounts = [], set()
    for rec in res.stdout.split("\0"):
        meta, _, path = rec.partition("\t")
        if path:
            files.append(path)
            if meta.startswith("160000"):
                mounts.add(unicodedata.normalize("NFC", path))
    return *_with_dirs(files), frozenset(mounts)


@functools.cache
def tracked_paths() -> tuple[frozenset[str], frozenset[str], frozenset[str]] | None:
    """The brain's own git index as _index_of lists it, once per run."""
    return _index_of(ROOT)


@functools.cache
def mount_paths(mount: str) -> tuple[frozenset[str], frozenset[str], frozenset[str]] | None:
    """A mounted brain's own index as _index_of lists it; None when the mount is not checked out (no
    .git of its own: git there would answer for the brain around it)."""
    return _index_of(ROOT / mount) if (ROOT / mount / ".git").exists() else None


@functools.cache
def paths_by_lower() -> dict[str, str]:
    """The brain's tracked files and folders by their lower-case path, for a hint on a case mismatch."""
    index = tracked_paths()
    return {p.lower(): p for p in sorted(index[0] | index[1])} if index else {}


@functools.cache
def _md_index() -> dict[str, tuple[str, ...]]:
    """The .md files by file name, existing or not (md_named checks its hits on disk)."""
    if (listed := _ls_md(True)[0]) is not None:
        paths = list(listed)
    else:                                      # not a git work tree: the disk, .git left out
        paths = []
        for top, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d != ".git"]
            base = Path(top).relative_to(ROOT).as_posix()
            paths += [f if base == "." else f"{base}/{f}" for f in files if f.endswith(".md")]
    index: dict[str, list[str]] = {}
    for p in sorted(paths):
        index.setdefault(p.rsplit("/", 1)[-1], []).append(p)
    return {name: tuple(ps) for name, ps in index.items()}


@functools.cache
def md_named(name: str) -> tuple[str, ...]:
    """The brain-relative paths, sorted, of the .md files a link to the file name `name` (`x.md`) could
    mean: the files on disk that git tracks or would track, so a draft not yet `git add`ed counts (km
    gates a doc before it is staged) and a gitignored file (a scratch draft) does not; a tracked file
    deleted on disk does not either. In a brain that is not a git work tree: every .md on disk outside
    .git. Mounted brains are repositories of their own, git lists none of their files. The name is
    matched exactly, as text (`*`, `?`, `[` are no pattern) and case-exact, which is what a clone on
    a case-sensitive file system sees. Listed, and each name checked on disk, once per run."""
    return tuple(p for p in _md_index().get(name, ()) if (ROOT / p).is_file())


def known_file(rel: str) -> bool:
    """Whether a link written as a path to `rel` (brain-relative, normalised) resolves for everyone who
    clones the brain, in md_named's sense: a .md file on disk that git tracks or would track (a draft
    not yet `git add`ed counts, a gitignored file does not). On disk is enough for a file in a mounted
    brain (a repository of its own, git lists none of its files), for any other file (an image, a PDF:
    git lists the .md files only) and in a brain that is not a git work tree. Case-exact, as md_named.
    A path the file system cannot hold (a name over its length limit, a NUL) is no file."""
    if not rel.endswith(".md") or under(rel, submodule_prefixes()):
        try:
            return (ROOT / rel).is_file()
        except (OSError, ValueError):
            return False
    return rel in md_named(rel.rsplit("/", 1)[-1])


def resolve_slug(nm: str) -> str | None:
    """Where a bare [[slug]] link resolves, for `km validate` and `km promote` alike: the first, in
    sorted order and outside skip_prefixes (a mounted brain, an excluded folder), of the files named
    `slug.md` that md_named finds (exact name, no glob; a gitignored draft is none, as for a link
    written as a path: known_file). None for a name with a `/` or ending in `.md`: such a link is a path."""
    nm = nm.strip()
    if not nm or "/" in nm or nm.endswith(".md"):
        return None
    return next((p for p in md_named(f"{nm}.md") if not p.startswith(SKIP)), None)


def arg_path(arg: str) -> Path:
    """A FILE argument as a resolved path: from the current directory, else from the brain's root (so a
    path relative to the brain works with --root from anywhere), the first that exists inside the brain;
    where none does, the first that exists, else the one from the current directory when that lies in
    the brain, else the one from the root. `km list` reads its PATH arguments the same way."""
    root, here = ROOT.resolve(), Path.cwd().resolve()
    cands = list(dict.fromkeys([(here / arg).resolve(), (root / arg).resolve()]))
    return (next((c for c in cands if c.exists() and c.is_relative_to(root)), None)
            or next((c for c in cands if c.exists()), None)
            or (cands[0] if here.is_relative_to(root) else cands[-1]))


def brain_path(p: Path) -> str | None:
    """`p` resolved, as a brain-relative path; None outside the brain (or where it cannot be resolved)."""
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return None


_NOT_IN_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_DEVICE = re.compile(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?")


def unportable(name: str) -> str | None:
    """Why a file or folder name is one a clone on Windows cannot check out, or None: a character no
    Windows file name holds, a device name Windows reserves with any extension, or a trailing dot or
    space, which Windows drops (`a.` and `a` would be one file)."""
    if bad := sorted(set(_NOT_IN_NAME.findall(name))):
        return (f"holds {', '.join(map(repr, bad))}, which a file name on Windows cannot "
                f"(< > : \" / \\ | ? * and control characters)")
    if _DEVICE.fullmatch(name):
        return "is a device name Windows reserves (CON, PRN, AUX, NUL, COM1-9, LPT1-9), with any extension"
    if name.endswith((".", " ")):
        return "ends in a dot or a space, which Windows drops"
    return None


def unportable_part(rel: str) -> tuple[str, str] | None:
    """The first part of a brain-relative path that a clone on Windows cannot check out, and why."""
    return next(((part, why) for part in rel.split("/") if (why := unportable(part))), None)


def is_article(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return not rel.startswith(SKIP) and name != "_index.md" and name not in EXEMPT and name not in RESERVED


def folder_of(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else "."


@functools.cache
def submodule_prefixes() -> frozenset[str]:
    """Where mounted brains live: brains/ and every path in .gitmodules."""
    prefixes = {"brains"}
    gm = ROOT / ".gitmodules"
    if gm.is_file():
        for ln in gm.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if ln.startswith("path"):
                prefixes.add(ln.split("=", 1)[1].strip().strip("/"))
    return frozenset(prefixes)


def under(rel: str, prefixes) -> bool:
    """Whether a path from the brain root is one of the prefixes or lies below one."""
    return any(rel == p or rel.startswith(p + "/") for p in prefixes)
