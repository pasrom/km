"""Whether a pull request's `km:ready` label counts for the review queue: `km ready REPO NUMBER [--head SHA]`.

The label counts when a person other than the pull request's author applied it last. Set by the
author (or the author's Claude, which acts with the author's login), or by a bot or an app (which
may act for the author), it counts when the pull request touches no control file and every doc it
changes is at approval level `ai` at its head, and at the base too where it was there (a level the
pull request lowered does not count): an AI review may then sign each one off, and CI (`km validate
--signoff-since`) checks that it was. Other files (an image, a PDF, a generator script next to a
page in a doc folder) do not stop it. A control file is one CI runs or reads, or one that steers an
agent, an editor or a hook on a contributor's machine (the rule above CONTROL_NAMES: any dot path,
any top-level file that is not a doc, agent instructions at any depth), on either side of a rename;
so is a changed submodule, and any symlink in the trees read. An `_index.md` that keeps
its path and changes only its `## Documents` list is left aside: `km gen-index` writes that list and
CI checks it (outside index_skip_prefixes, which gen-index skips). So is a new one that is, outside
that list, the text `km gen-index` creates for its path (gen_index.scaffolds; not the root index).
Any other `_index.md` change is level human whatever its frontmatter says: km validate checks no
sign-off on an index. The levels are km's rule (common.approval_level) on each
doc's frontmatter, read from GitHub without checking the pull request out, with the brain's
approval_default, field aliases, skip_prefixes, index_skip_prefixes, exempt_files and
reserved_no_frontmatter from schema.local.yaml at the base commit. It judges the commits the first
read of the pull request names (the file list from comparing them, the trees of the head, the merge
base and the base, docs by blob id, base texts at the base commit) and reads the pull request and
its label events again at the end: a push, a base change or a label change meanwhile does not count.

Metadata, not authentication: it catches a self-granted label, not a determined author (a second
account, a person who labels without reading).

Fails closed: anything it cannot read or decide counts as level human. That is a failed or cut read
(the file list, a tree, the base schema, a doc), a doc without frontmatter or whose frontmatter does
not parse, holds a YAML anchor or merge key, nests deeper than common.MAX_DEPTH or is over the size
limit (common.frontmatter_problem, named in the line), a removed doc or one moved out
of the docs or into them, on the levels path a head other than `--head`, a label applied by a deleted
account, and a pull request that changes no doc.

Prints one line, `counts: ...` or `does not count: ...`, never a frontmatter value; a broken local
schema.local.yaml is such a line too. Exit 0 when the label counts, 1 when not, 2 on a usage error.
"""
from __future__ import annotations

import argparse
import posixpath
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import yaml

from km import common
from km.cites import fold
from km.common import (_FM, OVERLAY_NAMES, approval_default_of, approval_level, frontmatter_problem, merged_schema,
                       split_frontmatter, under, was_doc)
from km.gen_index import kept_parts, scaffolds
from km.paths import printable
from km.remotes import SHA, gh_run, json_lines

LABEL = "km:ready"
TIMEOUT = 30                     # seconds per GitHub call
MAX_FILES = 300                  # the compare API lists at most 300 files: that many may be cut
# a YAML anchor (an alias bomb) or a merge key, which the workflow review-request-guide leaves to CI too
UNSAFE = re.compile(r"(^|[^\w])&\S|(<<|\"<<\"|'<<')\s*(:|$)", re.M)
GHOST = "ghost"                  # the login GitHub shows for a deleted account
# Control files: a pull request touching one needs another person's label, whatever its docs' levels.
# They are what CI runs or reads and what steers an agent, an editor or a hook on a contributor's
# machine. Rather than a list of tools that grows with each new one, the rule is structural:
# - any path with a segment that starts with a dot: .github/ (workflows and their scripts), .gitmodules,
#   .pre-commit-config.yaml, .gitattributes, .claude/, .vscode/, .husky/, .envrc, .cursorrules and
#   every other tool's config, at any depth;
# - any file at the top of the repository that is not a doc: schema.local.yaml, Makefile, lefthook.yml,
#   mise.toml, CLAUDE.md, README.md; a brain keeps its pages in folders;
# - the agent instructions and conventions below at any depth, a doc or not: an agent reads them in
#   the folder it works in; and CODEOWNERS, which decides whose review GitHub asks for;
# - CONTROL_PATHS: what CI reads outside those (scripts/, where a brain from the copy-in days keeps the
#   km scripts its CI still runs, so any file there can shadow one of their imports; the dist/ that km
#   serve writes into without emptying it and CI uploads whole), and the gate's
#   forbidden_terms_file, which km validate reads;
# - a changed submodule (its pointer changes what a mount holds) and any symlink in the trees by_level
#   reads, changed or not: a link may point at a control file.
# Files in the doc folders (images, PDFs, a generator script in _media/) are not control files.
# The team workflow approve-fork-ci mirrors this rule in jq (tests/team_smoke.sh keeps the two in step).
# Matched on the path as cites.fold folds it (NFC, casefolded): a checkout on a case-insensitive file
# system opens claude.md as CLAUDE.md.
CONTROL_NAMES = {"claude.md", "claude.local.md", "agents.md", "agents.override.md", "agent.md", "gemini.md",
                 "conventions.md", "codeowners"}   # CODEOWNERS: GitHub reads it in docs/ and .github/ too
INERT = {".gitkeep", ".ds_store"}    # dot files in a doc folder that nothing reads
CONTROL_PATHS = ("scripts", "dist")
# What the automerge workflow lets through beside the docs: files nothing runs, by their ending. A
# script next to a page (a generator in _media/), a hook or a Makefile is for a person to merge.
# An SVG counts as media too: nothing in CI or the bot renders or runs it.
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".bmp", ".tif", ".tiff", ".ico", ".pdf", ".csv", ".tsv"}


def media(path: str) -> bool:
    """A media file the automerge workflow lets through, or a dot file nothing reads (INERT)."""
    low = fold(path)
    return posixpath.splitext(low)[1] in MEDIA or low.rsplit("/", 1)[-1] in INERT


def gh_text(*args: str) -> tuple[str | None, bool]:
    """(stdout of the GitHub CLI, or None when it failed, did not answer or is missing; whether it
    failed with HTTP 404, the one failure that says the file is not there)."""
    res = gh_run(*args, timeout=TIMEOUT)
    if res is None or res.returncode:
        return None, res is not None and b"(HTTP 404)" in res.stderr
    return res.stdout.decode("utf-8", errors="replace"), False


def raw(repo: str, path: str) -> tuple[str | None, bool]:
    return gh_text("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repo}/{path}")


def lines(*args: str) -> list | None:
    """gh's output as one JSON value per line (`--jq '... | tojson'`), or None when the call failed or a
    line does not parse."""
    text = gh_text(*args)[0]
    return None if text is None else json_lines(text)


# timeline events of a base change (approve-fork-ci's jq lists the same)
BASE_CHANGES = ("base_ref_changed", "automatic_base_change_succeeded", "automatic_base_change_failed")
ISO = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def base_changes(repo: str, number: str) -> list[str] | None:
    """When the pull request's base was changed (ISO times, oldest first); None when the timeline or a
    time could not be read."""
    events = ", ".join(f'"{e}"' for e in BASE_CHANGES)
    got = lines("api", "--paginate", f"repos/{repo}/issues/{number}/timeline?per_page=100", "--jq",
                f".[] | select(.event | IN({events})) | .created_at | tojson")
    if got is None or not all(isinstance(t, str) and ISO.fullmatch(t) for t in got):
        return None
    return sorted(got)


def index_skipped(path: str, schema: dict) -> bool:
    """Whether PATH is an index under the schema's index_skip_prefixes, which gen-index skips, so nothing
    checks its list."""
    skip = tuple(x for x in (schema.get("index_skip_prefixes") or []) if isinstance(x, str))
    return is_index(path) and path.startswith(skip)


def base_schema(repo: str, base: str) -> dict | None:
    """The brain's merged schema at the base commit (the overlay km reads there, as validate.schema_at):
    km's base schema alone where GitHub answers 404 for each overlay name; None where an overlay could
    not be read or is not a mapping, since its aliases and approval_default would then be unknown."""
    for name in OVERLAY_NAMES:
        text, missing = raw(repo, f"contents/{name}?ref={base}")
        if missing:
            continue
        if text is None:
            return None
        try:
            local = yaml.safe_load(text)
        except Exception:   # noqa: BLE001 - also a value YAML cannot build (a date such as 2026-02-30)
            return None
        return merged_schema(local) if isinstance(local, dict) or local is None else None
    return merged_schema(None)


# a broken local schema.local.yaml is reported by main in its one line, not by km.cli (as km.validate does)
SCHEMA_BROKEN = common.PROBLEMS[0] if common.PROBLEMS else ""
common.PROBLEMS.clear()


def is_index(path: str) -> bool:
    return path.rsplit("/", 1)[-1] == "_index.md"


def is_doc(path: str, schema: dict) -> bool:
    """A doc, or a folder's _index.md outside skip_prefixes (judged by its own rule, see by_level)."""
    if is_index(path):
        return not path.startswith(tuple(x for x in (schema.get("skip_prefixes") or []) if isinstance(x, str)))
    return path.endswith(".md") and was_doc(path, schema)


def terms_file(schema: dict) -> str | None:
    """The gate's forbidden_terms_file, which km validate reads, folded as control() compares it."""
    gate = schema.get("gate")
    tf = gate.get("forbidden_terms_file") if isinstance(gate, dict) else None
    return posixpath.normpath(fold(tf)) if isinstance(tf, str) else None


def control(path: str, schema: dict, terms: str | None) -> bool:
    """Whether `path` is a control file (the rule above CONTROL_NAMES), judged on its name as a
    case-insensitive file system compares it; `terms` is the gate's forbidden_terms_file."""
    low = fold(path)
    parts = low.split("/")
    if len(parts) == 1:                  # a doc at the top is none if its name is exempt in another case (readme.md)
        exempt = {fold(n) for n in (schema.get("exempt_files") or []) if isinstance(n, str)}
        if low in exempt or not is_doc(path, schema):
            return True
    if parts[-1] in CONTROL_NAMES or under(low, CONTROL_PATHS) or low == terms:
        return True
    return any(p.startswith(".") for p in parts[:-1]) or parts[-1].startswith(".") and parts[-1] not in INERT


def kept(text: str | None) -> tuple[str, str] | None:
    """What `km gen-index` keeps of an _index.md (gen_index.kept_parts, on the text as it reads it), or
    None, so it is level human: without frontmatter (a BOM before it too) or the heading, with
    a carriage return (gen-index reads it away and may then find another heading), or with the heading
    it finds inside the frontmatter."""
    if text is None or "\r" in text or not (m := _FM.match(text)):
        return None
    parts = kept_parts(text)
    return parts if parts and len(parts[0]) > len(m.group(1)) else None


def safe_frontmatter(text: str | None) -> tuple[dict, str] | None:
    """(frontmatter, body) of a doc's text read from a pull request, or None where it cannot be read
    safely: no text, a size, nesting or alias problem, an anchor or merge key, no mapping."""
    if text is None or frontmatter_problem(text):   # size, nesting, an alias: not parsed at all
        return None
    text = text.lstrip("﻿").replace("\r\n", "\n")
    m = _FM.match(text)                             # the block split_frontmatter parses
    if not m or UNSAFE.search(m.group(2)):
        return None
    fm, _, body = split_frontmatter(text)
    return (fm, body) if isinstance(fm, dict) else None


def level(text: str | None, schema: dict) -> str:
    """The approval level of a doc's text under `schema`: human for anything that cannot be read safely."""
    got = safe_frontmatter(text)
    return "human" if got is None else approval_level(got[0], approval_default_of(schema), schema)


def label_events(repo: str, number: str) -> list | None:
    """Who applied the label, each time: login, actor type and whether through an app, oldest first; also
    an unlabeled event, so a label removed meanwhile changes the list."""
    return lines("api", "--paginate", f"repos/{repo}/issues/{number}/events", "--jq",
                 f'.[] | select((.event == "labeled" or .event == "unlabeled") and .label.name == "{LABEL}")'
                 ' | {event, login: .actor.login, type: .actor.type, app: (.performed_via_github_app != null)} | tojson')


def verdict(repo: str, number: str, head: str | None, ai_only: bool = False, base: str | None = None,
            humans: list[str] | None = None, ais: list[str] | None = None) -> tuple[bool, str]:
    """(whether the label counts, why). AI_ONLY (the automerge workflow's question, narrower than the
    queue's): whoever set it, it counts only on the levels path, no control file and every changed doc
    at level ai, and every other changed file is a media file (MEDIA); BASE, a commit judged in place of
    the pull request's base (the default branch's tip the workflow runs at). HUMANS (with AI_ONLY): a
    changed doc at level human does not stop it but is added to this list, for the caller to require a
    person's sign-off on each (km automerge's km/signoff check). AIS: each changed doc at level ai is
    added to it (an index whose list alone changed is neither)."""
    pr = lines("api", f"repos/{repo}/pulls/{number}", "--jq",   # the fields used, no more to parse
               "{user: {login: .user.login}, head: {sha: .head.sha}, base: {sha: .base.sha}, changed_files} | tojson")
    if not pr or not isinstance(pr[0], dict):
        return False, "could not read the pull request"
    pr = pr[0]
    author = str((pr.get("user") or {}).get("login") or "")
    events = label_events(repo, number)
    last = events[-1] if events else None
    if not events or not isinstance(last, dict) or last.get("event") != "labeled":
        return False, f"no {LABEL} label event could be read"
    actor = str(last.get("login") or "")
    who, author = actor.lower(), author.lower()
    if not (who and author) or GHOST in (who, author):   # nobody can tell who it was
        return False, "the label's actor or the pull request's author is unknown"
    # a bot or an app acts for whoever runs it, maybe the author: judged like the author's own label
    automated = last.get("type") == "Bot" or last.get("app") or who.endswith("[bot]")
    if who != author and not automated and not ai_only:
        return True, f"{LABEL} applied by {printable(actor)}, not the author"
    counts, why = by_level(repo, number, head, pr, events, media_only=ai_only, base_at=base,
                           humans=humans if ai_only else None, ais=ais)
    by = "a bot or app" if automated else "its author" if who == author else printable(actor)
    return counts, f"set by {by}, and {why}"


def tree_links(repo: str, sha: str) -> dict | None:
    """The symlinks and submodules in the tree of a commit, {path: mode}, or None where the tree could
    not be read in full (the API cuts a large one)."""
    got = lines("api", f"repos/{repo}/git/trees/{sha}?recursive=1", "--jq",
                '{truncated, links: [.tree[] | select(.mode == "120000" or .mode == "160000") | [.path, .mode]]} | tojson')
    if not got or not isinstance(got[0], dict) or got[0].get("truncated") is not False \
            or not isinstance(got[0].get("links"), list) or not all(isinstance(x, list) and len(x) == 2 for x in got[0]["links"]):
        return None
    return {str(p): str(m) for p, m in got[0]["links"]}


def by_level(repo: str, number: str, head: str | None, pr: dict, events: list, media_only: bool = False,
             base_at: str | None = None, humans: list[str] | None = None, ais: list[str] | None = None) -> tuple[bool, str]:
    """Whether a label its author, a bot or an app set counts: no control file changed, every changed
    doc at level ai (MEDIA_ONLY: and every other file a media file), judged against BASE_AT or the
    pull request's base. HUMANS: a doc at level human (not an index) is added to it instead. AIS: each
    doc at level ai is added to it."""
    sha, pr_base = (pr.get("head") or {}).get("sha"), (pr.get("base") or {}).get("sha")
    base = base_at or pr_base
    if head and sha != head:
        return False, "the head moved"
    if not (isinstance(sha, str) and SHA.fullmatch(sha) and isinstance(base, str) and SHA.fullmatch(base)):
        return False, "the head or base commit could not be read"
    # the commits read now, not the live pull request: a push during the reads is caught at the end
    cmp = lines("api", f"repos/{repo}/compare/{base}...{sha}?per_page=1", "--jq",
                "{mb: .merge_base_commit.sha, files: [.files[] | {filename, previous_filename, status, sha}]} | tojson")
    files, mb = (cmp[0].get("files"), cmp[0].get("mb")) if cmp and isinstance(cmp[0], dict) else (None, None)
    if not isinstance(files, list) or len(files) != pr.get("changed_files") or len(files) >= MAX_FILES:
        return False, "its file list could not be read in full"
    schema = base_schema(repo, base)
    if schema is None:
        return False, "schema.local.yaml at the base could not be read"
    terms = terms_file(schema)
    docs, paths = [], set()                         # first every check without a read, then the reads
    for f in files:
        path, status = str(f.get("filename") or ""), f.get("status")
        old = str(f.get("previous_filename") or path)
        paths |= {path, old}
        if bad := next((p for p in (path, old) if control(p, schema, terms)), None):
            return False, f"it changes {printable(bad)}, a control file"
        doc_now, doc_then = is_doc(path, schema), is_doc(old, schema)
        if not (doc_now or doc_then):
            if is_index(path) or is_index(old):     # an index km does not judge (under skip_prefixes)
                return False, f"it changes {printable(path)}, an index outside the docs"
            if media_only and (bad := next((p for p in (path, old) if not media(p)), None)):
                return False, f"it changes {printable(bad)}, neither a doc nor a media file: a person merges"
            continue                                # a file next to the pages: an image, a script, data
        if doc_now != doc_then:
            return False, f"it moves {printable(old)} to {printable(path)}, " \
                          f"{'into' if doc_now else 'out of'} the docs"
        if status == "removed":
            return False, f"it removes {printable(path)}"
        if (is_index(path) or is_index(old)) and old != path:
            return False, f"it moves {printable(old)} to {printable(path)}, and a moved index counts as level human"
        if index_skipped(path, schema):
            return False, f"{printable(path)} is an index under index_skip_prefixes, whose list nothing checks: level human"
        docs.append((path, f.get("sha"), None if status == "added" else old))
    if not docs:
        return False, "it changes no doc"
    def texts(doc):                                 # (at the head, at the base or "" where it was not)
        _, blob, old = doc
        head_text = raw(repo, f"git/blobs/{blob}")[0] if isinstance(blob, str) and SHA.fullmatch(blob) else None
        return head_text, "" if old is None else raw(repo, f"contents/{urllib.parse.quote(old)}?ref={base}")[0]
    with ThreadPoolExecutor(max_workers=8) as pool:
        # the trees of the two sides compare diffs (the head and the merge base) and of the base the
        # pull request merges into, which may hold a link the merge base does not
        modes = [pool.submit(tree_links, repo, c) for c in (sha, mb, base)] if isinstance(mb, str) and SHA.fullmatch(mb) else []
        read = list(pool.map(texts, docs))
    got = [m.result() for m in modes]
    links = [t for t in got if t is not None]
    if not got or len(links) != len(got):
        return False, "the trees of its commits could not be read in full"
    if bad := sorted(paths & {p for t in links for p in t}):
        return False, f"it changes {printable(bad[0])}, a symlink or submodule"
    # any symlink, changed or not, in any of the trees: what it points at may be a control file. A
    # mount (submodule) that does not change holds no file of this brain.
    if bad := sorted({p for t in links for p, m in t.items() if m == "120000"}):
        return False, f"the brain holds the symlink {printable(bad[0])}, which may stand for a control file"
    n = 0
    for (path, _, old), (now, then) in zip(docs, read):
        if is_index(path):
            # only the generated list changed, or km gen-index created it; `km gen-index --check` in CI
            if (k := kept(now)) is not None and (k == kept(then) if old else k in map(kept, scaffolds(path))):
                continue
            return False, f"{printable(path)} is an index {'changed beyond its list' if old else 'not as km gen-index creates it'}, " \
                          "which counts as level human"
        for side, text in (("", now), (" at the base", then if old else None)):
            if text is not None and (why := frontmatter_problem(text)):
                return False, f"{printable(path)}{side}: its frontmatter is not read ({why}), so it counts as level human"
        if (lv := level(now, schema)) != "ai" or (old and level(then, schema) != "ai"):
            if humans is None:
                return False, f"{printable(path)} is at level human" + (" at the base" if lv == "ai" else "")
            if old and old != path:          # a sign-off names a path: whether its reviewer saw the move is not known
                return False, f"it moves {printable(old)}, a doc at level human, to {printable(path)}: a person merges"
            humans.append(path)
        elif ais is not None:
            ais.append(path)
        n += 1
    if not n:
        return False, "it changes no doc"
    again = lines("api", f"repos/{repo}/pulls/{number}", "--jq", "[.head.sha, .base.sha] | tojson")
    if again != [[sha, pr_base]]:
        return False, "the head or base moved while it was read"
    if label_events(repo, number) != events:
        return False, f"the {LABEL} label changed while it was read"
    if humans:
        return True, f"no control file changed, {n - len(humans)} changed docs are at level ai and {len(humans)} at level human"
    return True, f"no control file changed and all {n} changed docs are at level ai"


def main() -> int:
    ap = argparse.ArgumentParser(prog="km ready", allow_abbrev=False,
                                 description=f"Whether a pull request's {LABEL} label counts (the review queue).")
    ap.add_argument("repo", metavar="OWNER/NAME")
    ap.add_argument("number", metavar="NUMBER")
    ap.add_argument("--head", metavar="SHA", help="the head commit the queue saw: where the levels decide (the author, a bot or an app set the label), another head does "
                                                 "not count; another person's label counts at any head")
    args = ap.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo) or not args.number.isdigit():
        ap.error("OWNER/NAME and a pull request NUMBER")
    if SCHEMA_BROKEN:
        counts, why = False, f"the local schema is broken: {printable(SCHEMA_BROKEN.splitlines()[0])}"
    else:
        counts, why = verdict(args.repo, args.number, args.head)
    print(f"{'counts' if counts else 'does not count'}: {why}")
    return 0 if counts else 1


if __name__ == "__main__":
    sys.exit(main())
