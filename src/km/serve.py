"""Build the SERVED bundle: the filtered, machine-readable feed AI/RAG tools read (people read the
repo itself).

'Served' = git-tracked AND the served status (gate.served_status, default accepted) AND an allowed
audience (CONVENTIONS.md). Writes per-audience JSONL bundles + a manifest under dist/served/
(gitignored; CI uploads it as an artifact). Blame-free (no author/commit history), permission-aware (customer bundle excludes
internal docs), git-free to consume.

Run:  km serve [--root DIR]
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

from km.common import (_FM, CUSTOMER_AUDIENCE, duplicate_keys, with_aliases, INTERNAL_AUDIENCE, ROOT, SERVED_STATUS, fm_text, is_article, plain,
                       read, split_frontmatter, tracked_md, unread_reason)
from km.paths import write_text

OUT = ROOT / "dist" / "served"
ALLOWED_AUDIENCE = {INTERNAL_AUDIENCE, CUSTOMER_AUDIENCE}


def write_jsonl(path: Path, records: list[dict]) -> None:
    # default=str: a value YAML reads as a date (`tags: [2026-11-10]`, `ticket: 2026-11-10`) as its text;
    # plain: a mapping key YAML reads as a date or number (`ticket: {2026-11-10: x}`) as its text
    write_text(path, "".join(json.dumps(plain(r), ensure_ascii=False, sort_keys=True, default=str) + "\n" for r in records))


def main() -> int:
    argparse.ArgumentParser(prog="km serve", allow_abbrev=False,
                            description="Build the served bundle under dist/served/.").parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    accepted: list[dict] = []
    skipped_bad_audience = 0
    unread: list[str] = []
    for rel in tracked_md():
        if not is_article(rel):
            continue
        fm, raw, body = split_frontmatter(text := read(rel))
        if fm is None and unread_reason(text):
            unread.append(rel)
        elif fm and duplicate_keys(_FM.match(raw).group(2)):   # says two things: which one was approved?
            unread.append(rel)
            continue
        if not fm or fm.get("status") != SERVED_STATUS:
            continue
        aliased = with_aliases(fm)   # as km validate and the levels read it; `date` is the base schema's own alias
        audience, updated = aliased.get("audience", INTERNAL_AUDIENCE), aliased.get("timestamp")
        if audience not in ALLOWED_AUDIENCE:
            skipped_bad_audience += 1
            continue
        accepted.append({
            "path": rel,
            "title": fm_text(fm, raw, "title"),   # as written: YAML reads `title: 1.10` as 1.1, `2026-11-10` as a date
            "type": fm.get("type"),
            "tags": fm.get("tags") or [],
            "audience": audience,
            "language": fm.get("language"),
            "ticket": fm.get("ticket"),
            "updated": str(updated) if updated is not None else None,
            "body": re.sub(r"<!--.*?-->", "", body, flags=re.S).strip(),   # HTML comments never ship
        })

    accepted.sort(key=lambda r: r["path"])
    customer = [r for r in accepted if r["audience"] == CUSTOMER_AUDIENCE]   # customer-safe subset
    write_jsonl(OUT / "internal.jsonl", accepted)                           # the internal view: every served doc
    write_jsonl(OUT / "customer.jsonl", customer)
    manifest = {
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "counts": {"internal": len(accepted), "customer": len(customer)},
        "skipped_bad_audience": skipped_bad_audience,
    }
    write_text(OUT / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    if unread:
        print(f"km serve: left out {len(unread)} doc(s) whose frontmatter is not read or gives a key twice "
              f"(`km validate` says why): {', '.join(unread)}", file=sys.stderr)
    print(f"served: internal={len(accepted)} customer={len(customer)} "
          f"(bad-audience skipped {skipped_bad_audience}) -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
