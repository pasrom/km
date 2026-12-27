"""km promote — safe: gate before placing, never destroy content silently.

Part of the km package, run as `km promote`. Creates a `status: review` doc in
the brain from a note, which stays as it is (--stub-source: becomes a stub), dedups by topic slug,
and prints a pointer (paste back into personal scratch instead of keeping a copy). Safety rules:
  * The slug must be a single path segment, and it and every --folder part a name Windows can hold
    too (km.common.unportable: none of < > : " / \\ | ? * or a control character, no device name such
    as CON or AUX, no trailing dot or space); the target is
    containment-checked (inside the repo, not inside a peer brain/submodule) BEFORE anything is
    written, and a file already there that the dedup does not count (gitignored) is never overwritten.
  * The candidate is gated in a temp file inside the repo, then atomically renamed onto the
    target on PASS; a failing promote writes nothing and never clobbers.
  * An existing served doc is NOT overwritten without --replace, and --replace INVALIDATES the
    approval (status -> review, approved_* and reviewed_by dropped, timestamp bumped).
  * Slug collisions are a HARD STOP; a non-served target is refused; a peer-brain target is
    refused (correct a foreign brain via a PR against its own repo, never in the parent).
  * A verbatim-block is never --replace'd (change it only via supersede).
  * The source's own frontmatter is carried forward (type/title/author/tags/...); the _PROVENANCE
    fields (status, approval, supersede, a pending contribution) are dropped and re-stamped, so a
    source WITH frontmatter never yields a double header. A new doc needs --folder and a type+author
    (from --flags or the source).
  * author resolves --author > source frontmatter > author_default (schema.local.yaml).
  * A new doc's owner resolves --owner > source frontmatter > the author (said so when defaulted);
    --replace keeps the existing doc's owner unless --owner is given.
  * --stub-source rewrites an IN-REPO source note into a superseded stub pointing at the promoted
    doc; the stub is built from the source's own frontmatter and gated the same way, skipped (source
    untouched) if it would be invalid. A source in another repo or a non-article (README/index/...)
    is left untouched. Runs only after the promote passes the gate.
  * Cross-repo promote (source OUTSIDE this repo or inside a mounted brain, e.g. a personal brain ->
    a team brain): --author is required where the source names no author (the target's author_default is
    not used for it); related/sources/translates/project/evidence and a non-web resource: are dropped (they
    reference the source), and any body link that does NOT resolve in the target is refused (a dead
    link / a leaked source path; code fences excluded). --replace keeps the existing doc's author.
    --ticket (optional, any key, need not be a Jira ticket) stamps the `ticket` field.

Usage: km promote [--root DIR] <slug> <src> --folder DIR [--type T] [--title T] [--author A] [--owner O] [--audience A] [--ticket KEY] [--replace] [--stub-source]
       km promote [--root DIR] stub <src> --to <path>   # only the stub, e.g. once a contribution PR merged
"""
from __future__ import annotations

import argparse
import datetime
import os
import sys
import tempfile
from pathlib import Path

import yaml

from km.common import (APPROVAL_FIELDS, RETIRED_STATUS, ROOT, SCHEMA, SERVED_STATUS, brain_path, default_review_by,
                       md_named, off_roster, owners_of, owners_problem, review_by_default_problem, submodule_prefixes, under, unportable,
                       unportable_part, yaml_problem, yaml_reason)
from km.edit import run_gate
from km.paths import write_text


def find_hits(slug: str, prefixes: set[str], exclude: Path | None = None) -> list[Path]:
    """The docs already in the brain that the slug names, wherever they sit: the files `<slug>.md`
    km.common.md_named finds (exact name; a gitignored file is none), outside the mounted brains and
    other than the source note itself."""
    return [ROOT / rel for rel in md_named(f"{slug}.md")
            if not under(rel, prefixes) and (exclude is None or (ROOT / rel).resolve() != exclude)]


class Unparsable(Exception):
    """A note or doc whose frontmatter does not parse: carrying it over would lose fields."""


def split_fm(path: Path, name: str) -> tuple[dict, str]:
    """(frontmatter, body) of a note or doc: a '---' block at the top (an empty one too, trailing
    spaces on the fences allowed), read as km reads docs, so a byte order mark and CRLF line endings
    do not hide it; {} and the whole text when there is none. A file that is not UTF-8 or a block
    that does not parse raises Unparsable: carrying it over would lose fields."""
    try:
        txt = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError as exc:
        raise Unparsable(f"{name} is not UTF-8 text ({exc.reason} at byte {exc.start})") from None
    lines = txt.split("\n")
    if lines[0].rstrip() != "---":
        return {}, txt
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return {}, txt
    if why := yaml_problem("\n".join(lines[1:end]), aliases=True):   # nested aliases would expand without end
        raise Unparsable(f"the frontmatter of {name} is not read: {why}")
    try:
        fm = yaml.safe_load("\n".join(lines[1:end]))
    except Exception as exc:   # noqa: BLE001 - a value YAML cannot build: a date (ValueError), `!!bool maybe` (KeyError)
        raise Unparsable(f"the frontmatter of {name} does not parse: {yaml_reason(exc, 2)}") from None
    if fm is not None and not isinstance(fm, dict):
        raise Unparsable(f"the frontmatter of {name} is not a mapping of fields")
    return (fm or {}), "\n".join(lines[end + 1:]).lstrip("\n")


def temp_beside(path: Path, kind: str) -> Path:
    """A new, empty file next to `path`, created exclusively under a name no file has (so nothing is
    ever overwritten or removed but this file), ending in .md so `km validate` checks it as a doc there."""
    fd, name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=f".{kind}-tmp.md", dir=path.parent)
    os.close(fd)
    try:                                   # mkstemp makes it 0600: give it the mode `path` has, or a new file's
        mode = path.stat().st_mode & 0o7777
    except OSError:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    os.chmod(name, mode)
    return Path(name)


def dump(fm: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True) + "---\n\n" + body.strip() + "\n"


def type_enum() -> set[str] | None:
    """Allowed `type` values from the merged schema, or None (the gate still backstops)."""
    enum = ((SCHEMA.get("fields") or {}).get("type") or {}).get("enum")
    return {str(v) for v in enum} if isinstance(enum, list) else None


_REVIEW = (*APPROVAL_FIELDS, "reviewed_by")   # sign-off and pre-reviews: they hold for the text they saw
_PROVENANCE = ("status", *_REVIEW, "supersedes", "superseded_by", "contribution")
_STUB_DROPS = _PROVENANCE + ("audience", "review_by")   # a stub is never served
_NOT_STUBBABLE = {"README.md", "CLAUDE.md", "CONVENTIONS.md", "SKILL.md", "index.md", "log.md", "_index.md"}


def _stub_source(src: Path, target_rel: str, prefixes: set[str], src_fm: dict, ident: dict, today: str) -> bool:
    """After a successful promote, rewrite an IN-REPO source note into a superseded redirect stub.
    Built from the source's OWN frontmatter (so type_rules-required fields survive) with `ident` as
    the fallback for a source that had none, then GATED the same way the target is (tmp + validate +
    atomic replace) and skipped with a printed reason if it would be invalid. A source outside the
    repo, inside a submodule, exempt/reserved/non-md, or already superseded/obsolete is left
    untouched. The promote has already succeeded, so any stub problem is a warning, never an exit."""
    if not src.name.endswith(".md") or src.name in _NOT_STUBBABLE:
        print(f"stub: source {src.name} is exempt/reserved/non-md; left untouched.")
        return False
    if (src_rel := brain_path(src)) is None:
        print(f"stub: source is outside this repo ({src}); stub it in its own repo.")
        return False
    if under(src_rel, prefixes):
        print(f"stub: source {src_rel} is inside a peer brain/submodule; not touched.")
        return False
    if src_rel == target_rel:
        return False
    if src_fm.get("status") in RETIRED_STATUS:
        print(f"stub: source {src_rel} is already {src_fm['status']}; not re-stubbed.")
        return True
    stub = {k: v for k, v in src_fm.items() if k not in _STUB_DROPS}
    stub.setdefault("type", ident.get("type"))
    stub.setdefault("title", ident.get("title"))
    stub.setdefault("author", ident.get("author"))
    stub.setdefault("tags", ident.get("tags") or [src.stem])
    stub["timestamp"] = today
    stub["status"] = "superseded"
    stub["superseded_by"] = target_rel
    tmp = None
    try:
        tmp = temp_beside(src, "stub")
        write_text(tmp, dump(stub, f"Moved to the served brain. See [{target_rel}]({target_rel})."))
        r = run_gate(tmp)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            print("stub: SKIPPED — the stub would fail the gate; source left untouched:")
            print(r.stdout)
            return False
        tmp.replace(src)   # atomic; the source is never left half-written
    except OSError as exc:
        if tmp:
            tmp.unlink(missing_ok=True)
        print(f"stub: could not rewrite source ({exc.__class__.__name__}); source left untouched.")
        return False
    print(f"stub: {src_rel} -> superseded, superseded_by: {target_rel}")
    return True


def _nz(v):
    """A non-empty string, else None."""
    return v if isinstance(v, str) and v.strip() else None


def outward_links(body: str, target_dir: Path) -> list[str]:
    """Links in `body` that do NOT resolve inside ROOT (dead / source-repo paths), read as `km validate`
    reads them: its extractor (code stripped first) and link_path, with the gate's existence test (a file a
    clone of ROOT has, a doc not yet staged included; a gitignored one is none). A URL or an #anchor
    alone is external; a [[wiki]] target must lead to a doc (link_doc: as a path, then by name)."""
    from km.validate import gate_known, link_doc, link_path, link_targets   # its import reads the schema
    base = "" if (rel := brain_path(target_dir)) in (None, ".") else rel
    out: dict[str, None] = {}
    for raw, wiki in link_targets(body):
        if wiki and link_doc(base, raw, wiki=True):
            continue
        tp, _clean, kind = link_path(base, raw, wiki, known=gate_known)
        if kind == "external" or (tp and not wiki):
            continue
        out[f"[[{raw.strip()}]]" if wiki else raw.strip()] = None
    return list(out)


def stub_main(argv: list[str]) -> int:
    """`stub <src> --to <path>`: rewrite an in-repo doc into a gated superseded stub pointing at
    <path> (repo-root-relative, e.g. brains/<name>/<folder>/<slug>.md), with no promote. Used when a
    contribution PR merged: the canonical doc now lives in the other brain."""
    ap = argparse.ArgumentParser(prog="km promote stub")
    ap.add_argument("source")
    ap.add_argument("--to", required=True, help="repo-root-relative path of the canonical doc")
    a = ap.parse_args(argv)
    src = Path(a.source)
    if not src.is_file():
        sys.exit(f"stub: {src} not found")
    try:
        src_fm, _ = split_fm(src, str(src))
    except Unparsable as exc:
        print(f"stub: {exc}; fix it and run the stub again")
        return 1
    ok = _stub_source(src, a.to, submodule_prefixes(), src_fm, {}, datetime.date.today().isoformat())
    return 0 if ok else 1


def main() -> int:
    if sys.argv[1:2] == ["stub"]:
        return stub_main(sys.argv[2:])
    ap = argparse.ArgumentParser(description="Promote a scratch note into the brain as a status: review doc.")
    ap.add_argument("slug")
    ap.add_argument("source")
    ap.add_argument("--folder", default=None, help="target folder (required when creating a new doc)")
    ap.add_argument("--type", dest="doctype", default=None, help="doc type (else taken from the source frontmatter)")
    ap.add_argument("--title", default=None, help="title override (else source frontmatter, else the slug)")
    ap.add_argument("--author", default=None, help="author (else taken from the source frontmatter)")
    ap.add_argument("--owner", default=None, help="who keeps the doc true (a new doc: else the source's owner, else the author)")
    ap.add_argument("--audience", default=None, help="who the doc is for, e.g. internal (else the source's; never defaulted)")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--stub-source", action="store_true", help="rewrite an in-repo source note into a superseded stub pointing at the promoted doc")
    ap.add_argument("--ticket", default=None, help="Jira/work-item key -> the `ticket` frontmatter field")
    a = ap.parse_args()
    if why := review_by_default_problem() or owners_problem():
        print(f"promote: REFUSED — schema.local.yaml: {why}")
        return 2

    if not a.slug or a.slug != Path(a.slug).name:
        print(f"promote: REFUSED — slug must be a single path segment (no '/' or '..'), got {a.slug!r}")
        return 2
    if why := unportable(f"{a.slug}.md"):   # the file name it becomes
        print(f"promote: REFUSED — slug {a.slug!r}: {a.slug}.md {why}, so no Windows clone could check it out; "
              f"pick another slug.")
        return 2

    if not Path(a.source).is_file():
        print(f"promote: REFUSED — {a.source} not found")
        return 2
    try:
        src_fm, body = split_fm(Path(a.source), a.source)   # strip source frontmatter -> no doubling
    except Unparsable as exc:
        print(f"promote: REFUSED — {exc}; fix the note and promote again")
        return 2
    body = body.strip()
    today = datetime.date.today().isoformat()
    prefixes = submodule_prefixes()
    src_resolved = Path(a.source).resolve()
    # cross-repo = outside this repo OR inside a mounted brain
    cross_repo = (src_in := brain_path(src_resolved)) is None or under(src_in, prefixes)

    hits = find_hits(a.slug, prefixes, exclude=src_resolved)   # the source is never its own "existing doc"
    if len(hits) > 1:
        print(f"promote: REFUSED — slug '{a.slug}' collides across {len(hits)} files:")
        for h in hits:
            print(f"  - {h.relative_to(ROOT).as_posix()}")
        return 2

    existing = hits[0] if hits else None
    owner_note = None   # how a new doc got its owner, when no --owner named one: the author, or the source's cross-repo
    if existing:
        ex_rel = existing.relative_to(ROOT).as_posix()
        try:
            ex_fm, _old = split_fm(existing, ex_rel)
        except Unparsable as exc:
            print(f"promote: REFUSED — {exc}: the doc in the brain is broken; fix it first (km validate shows it)")
            return 2
        if ex_fm.get("type") == "verbatim-block":
            print(f"promote: REFUSED — {ex_rel} is a verbatim-block; change it only via supersede, not --replace.")
            return 2
        if ex_fm.get("status") != SERVED_STATUS:
            print(f"promote: REFUSED — target {ex_rel} is not served (status={ex_fm.get('status')!r}).")
            return 2
        if not a.replace:
            print(f"promote: REFUSED — {ex_rel} exists. Re-run with --replace")
            print("         (that invalidates its approval and sets status: review).")
            return 2
        fm = ex_fm
        fm["status"] = "review"
        for _k in _REVIEW:   # a review of the old text no longer holds
            fm.pop(_k, None)
        fm["timestamp"] = today
        if _nz(a.owner):   # else the existing doc keeps its owner
            fm["owner"] = a.owner
        target = existing
        ident = {"type": src_fm.get("type"), "title": src_fm.get("title"),
                 "author": src_fm.get("author"), "tags": src_fm.get("tags")}
        action = "replaced existing served doc (approval invalidated -> status: review)"
    else:
        if not a.folder:
            print("promote: REFUSED — a new doc needs --folder DIR (there is no default).")
            return 2
        doctype = a.doctype or src_fm.get("type")
        if not doctype:
            print("promote: REFUSED — no type; pass --type or give the source frontmatter a type.")
            return 2
        allowed = type_enum()
        if not isinstance(doctype, str) or allowed and doctype not in allowed:   # a list or a mapping is no type
            print(f"promote: REFUSED — type {doctype!r} not in the schema enum ({', '.join(sorted(allowed))}).")
            return 2
        author = _nz(a.author) or _nz(src_fm.get("author"))   # a list/blank author never counts
        if not author and not cross_repo:   # the target's author_default only applies to its OWN notes
            author = _nz(SCHEMA.get("author_default"))
        if not author:
            hint = ("the source names none, and a cross-repo promote does not use the target's author_default: pass --author"
                    if cross_repo else
                    "pass --author, give the source an author, or set a string author_default in schema.local.yaml")
            print(f"promote: REFUSED — no author; {hint}.")
            return 2
        title = a.title or src_fm.get("title") or a.slug.replace("-", " ").title()
        target = ROOT / a.folder / f"{a.slug}.md"
        # carry the source's own frontmatter, dropping provenance that must not survive a promote
        fm = {k: v for k, v in src_fm.items() if k not in _PROVENANCE}
        fm["type"] = doctype
        fm["title"] = title
        fm["timestamp"] = today
        fm["author"] = author
        fm["status"] = "review"
        fm.setdefault("tags", [a.slug])
        if _nz(a.owner):
            fm["owner"] = a.owner
        elif not (src_owners := owners_of(fm)):   # else the source's, a list too
            fm["owner"] = author
            owner_note = f"set to {author} (the author)"
        elif cross_repo:   # named in another brain: say so, it may not be someone of this one
            owner_note = f"kept from the source: {', '.join(src_owners)}"
        if "review_by" not in fm and (rb := default_review_by(doctype, datetime.date.today())):   # none: no expiry
            fm["review_by"] = rb.isoformat()
        if cross_repo:   # these reference the SOURCE repo and do not resolve in the target; and the
            # target decides for itself whether an AI review may approve the doc (unset = its approval_default)
            for _k in ("related", "sources", "translates", "project", "evidence", "approval"):
                fm.pop(_k, None)
            if isinstance(fm.get("resource"), str) and not fm["resource"].startswith(("http://", "https://")):
                fm.pop("resource", None)   # a non-web resource: URI points into the source machine/repo
        ident = {"type": doctype, "title": title, "author": author, "tags": fm.get("tags")}
        action = "created new doc (status: review — submitted, not yet approved)"

    # containment: the target must live inside the repo and NOT inside a peer brain/submodule,
    # checked BEFORE any write (so a crafted slug/--folder can never escape the repo).
    if (rel_target := brain_path(target)) is None:   # with `/` on Windows too: under(), the stub, the messages
        print(f"promote: REFUSED — target escapes the repository: {target}")
        return 2
    if under(rel_target, prefixes):
        print(f"promote: REFUSED — target {rel_target} is inside a peer brain/submodule.")
        print("         Correct a foreign brain via a PR against its own repo, never in the parent.")
        return 2
    if existing is None and (bad := unportable_part(rel_target)):
        print(f"promote: REFUSED — target {rel_target}: the folder {bad[0]!r} {bad[1]}, so no Windows clone could "
              f"check it out; pick another --folder.")
        return 2
    if target.resolve() == src_resolved:
        print("promote: REFUSED — source and target are the same file.")
        return 2
    if existing is None and target.exists():   # a file the dedup does not count (gitignored, a name in another case)
        print(f"promote: REFUSED — {rel_target} exists but is no doc of the brain (gitignored, or its name differs "
              f"in case); move it away or pick another slug, nothing written.")
        return 2

    if a.ticket:
        fm["ticket"] = a.ticket
    if a.audience:
        fm["audience"] = a.audience
    if cross_repo:   # a body link that does not resolve in the target is dead / leaks a source-repo path
        _bad = outward_links(body, target.parent)
        if _bad:
            print("promote: REFUSED — cross-repo: body links that do not resolve in the target (dead / source-repo paths); rewrite or remove them:")
            for _l in _bad[:10]:
                print(f"  - {_l}")
            return 2

    if off := off_roster(fm):   # a replaced doc's own owner too: whoever left must be replaced
        print(f"promote: REFUSED — owner {', '.join(off)} is not on the owners roster (schema.local.yaml); "
              f"pass --owner <someone on it> for {rel_target}, nothing written.")
        return 2

    content = dump(fm, body)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_beside(target, "promote")
    try:
        write_text(tmp, content)
        r = run_gate(tmp)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    if r.returncode != 0:
        tmp.unlink(missing_ok=True)
        print("promote: REFUSED — candidate fails the gate, nothing written:")
        print(r.stdout.replace(tmp.name, target.name))   # name the doc, not the temp file the gate saw
        return 1
    tmp.replace(target)  # atomic; never leaves a truncated target on interruption

    print(f"promote: {action}")
    print(f"         -> {rel_target}  (gate PASS)")
    if owner_note:
        print(f"owner {owner_note}; pass --owner to name someone else")
    if a.stub_source:
        _stub_source(Path(a.source), rel_target, prefixes, src_fm, ident, today)
    else:
        print(f"pointer: replace the source note in your scratch with ->  see [{rel_target}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
