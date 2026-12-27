#!/usr/bin/env bash
# Smoke test for the documentation: every relative link and anchor in README.md, CONTRIBUTING.md,
# CHANGELOG.md and docs/ leads somewhere, and the README keeps the two headings and the links that km's
# templates and messages point at. URLs are not fetched.
set -uo pipefail
source "$(dirname "$0")/lib.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
cat > "$T/links.py" <<'EOF'
import re, sys
from pathlib import Path
from urllib.parse import unquote
root = Path(sys.argv[1]).resolve()
PINNED = {"github-apps-for-the-team-workflows", "running-on-your-own-runners"}   # the README anchors km points at
PROMISED = {"docs/workflows.md#conditions", "docs/sign-off.md#the-approval-bot", "docs/workflows.md#cost",
            "docs/github-apps.md", "docs/self-hosted-runners.md"}   # "km's README has ..." in templates and messages

def body(path):          # without fenced code, where a link or a heading is an example
    return re.sub(r"(?ms)^ *```.*?^ *```[ \t]*$", "", path.read_text(encoding="utf-8"))

def anchors(path):       # as GitHub builds them from the headings
    heads = re.findall(r"(?m)^#{1,6} (.+)$", body(path))
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in heads}

bad = [f"README.md: no heading #{a}" for a in sorted(PINNED - anchors(root / "README.md"))]
bad += [f"README.md: no link to {p}" for p in sorted(PROMISED - set(re.findall(r"\]\(([^)\s]+)\)", body(root / "README.md"))))]
count = 0
for page in [root / n for n in ("README.md", "CONTRIBUTING.md", "CHANGELOG.md")] + sorted((root / "docs").glob("*.md")):
    text = re.sub(r"`[^`\n]*`", "", body(page))
    for link in re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset|href)="([^"]+)"', text):
        if re.match(r"[a-z]+:", link):
            continue
        count += 1
        name, _, anchor = unquote(link).partition("#")
        target = (page.parent / name).resolve() if name else page
        if not target.exists():
            bad.append(f"{page.name}: no file {link}")
        elif anchor and anchor not in anchors(target):
            bad.append(f"{page.name}: no anchor {link}")
print("\n".join(bad) or f"{count} links")
sys.exit(1 if bad or not count else 0)
EOF
out="$("$PY" "$T/links.py" "$REPO" 2>&1)" && ok "every link between the pages leads somewhere ($out)" || no "documentation links: $out"
mkdir "$T/r" && cp "$REPO"/*.md "$REPO/LICENSE" "$T/r/" && cp -R "$REPO/docs" "$T/r/docs"
printf '[a](docs/gone.md) [b](docs/search.md#gone)\n' >> "$T/r/README.md"
out="$("$PY" "$T/links.py" "$T/r" 2>&1)"
grep -q "no file docs/gone.md" <<<"$out" && grep -q "no anchor docs/search.md#gone" <<<"$out" \
  && ok "a dead link and a dead anchor are found" || no "dead links not found ($out)"
summary docs-smoke
