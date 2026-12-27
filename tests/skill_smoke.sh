#!/usr/bin/env bash
# Smoke test for the skill: the core keeps its limits, no Markdown line is cut by the Read tool, and
# its pointers to the reference files resolve (tests/skill_inventory.py); the restatements counter in
# review-and-pr.md counts sample pull requests (needs jq, skipped without it).
set -u
source "$(dirname "$0")/lib.sh"
cd "$REPO"
out="$(kmpy tests/skill_inventory.py 2>&1)"; rc=$?; echo "$out" | tail -1
[ "$rc" = 0 ] && ok "the core keeps its limits, every reference resolves, every /km verb has a dispatch row" || { echo "$out" | grep FAIL; no "skill inventory"; }
# the check bites: a copy of the skill without the review/approve row fails, though "review" stays in another row's text
C="$(mktemp -d)"; trap 'rm -rf "$C"' EXIT
mkdir -p "$C/skills" && cp -R skills/km "$C/skills/" && cp README.md "$C/" && cp -R docs "$C/"
grep -v '^| `review <doc>' skills/km/SKILL.md > "$C/skills/km/SKILL.md"
out="$(kmpy tests/skill_inventory.py --skill "$C/skills/km" 2>&1)"
{ grep -q "no row for /km approve" <<< "$out" && grep -q "no row for /km review" <<< "$out"; } \
  && ok "a verb whose row is gone fails, also one the README never names" || no "missing dispatch row ($out)"
# the size checks bite: a core over CORE_BYTES, a reference file over CONTENTS_BYTES without its
# contents list, and a line over MAX_LINE characters (a multi-byte one, so characters are counted)
cp skills/km/SKILL.md "$C/skills/km/SKILL.md" && printf 'x%.0s' $(seq 12001) >> "$C/skills/km/SKILL.md"
grep -v '^## Contents' skills/km/reference/brains.md > "$C/skills/km/reference/brains.md"
{ printf '\n'; printf 'x%.0s' $(seq 1901); printf '\n'; } >> "$C/skills/km/reference/queue.md"
{ printf '\n'; printf 'ü%.0s' $(seq 1000); printf '\n'; } >> "$C/skills/km/reference/github-reads.md"
out="$(kmpy tests/skill_inventory.py --skill "$C/skills/km" 2>&1)"
grep -q "SKILL.md is [0-9]* bytes, limit" <<< "$out" && ok "a core over CORE_BYTES fails" || no "core size ($out)"
grep -q "brains.md is [0-9]* bytes, over [0-9]*, and has no '## Contents' list" <<< "$out" \
  && ok "a large reference file without a contents list fails" || no "contents list ($out)"
{ grep -q "queue.md:[0-9]* is 1901 characters" <<< "$out" && ! grep -q "github-reads.md:[0-9]* is" <<< "$out"; } \
  && ok "a line over the limit fails, counted in characters" || no "line length ($out)"
# the restatements counter in review-and-pr.md reads the line the review writes. Per PR and origin
# the larger of the body's last line and the sum of the review lines counts, so a body's `none` hides
# no reviewer's count and a finding both saw counts once; markup, case, spacing and CRLF are read
# through, and what cannot be read is printed, not dropped
if command -v jq >/dev/null 2>&1; then
  prog="$(awk '/gh pr list -R <repo> --state all/{on=1; next} on && /^ *```$/{exit} on' skills/km/reference/review-and-pr.md | sed '$ s/'"'"'$//')"
  count(){ jq -r "$prog" 2>&1; }
  out="$(count <<'JSON'
[{"number": 1, "body": "x\r\nrestatements: other 9\r\nLast reviewed: abc\r\nrestatements: firmware 2, customer document 1\r\n", "reviews": [{"body": "v\nrestatements: firmware 5"}]},
 {"number": 2, "body": "no line", "reviews": [{"body": "1 blocking\nrestatements: datasheet 1, firmware 1"}, {"body": ""}, {"body": "ok\nrestatements: none"}]},
 {"number": 3, "body": "restatements: none", "reviews": [{"body": "restatements: measurement 2"}, {"body": null}]},
 {"number": 4, "body": null, "reviews": []}]
JSON
)"
  [ "$out" = "restatements: firmware 6, datasheet 1, measurement 2, customer document 1" ] \
    && ok "the restatements counter takes per PR and origin the larger of body and reviews, in the tag's order" || no "restatements counter ($out)"
  out="$(count <<'JSON'
[{"number": 5, "body": "  **Restatements:**  Firmware  2,datasheet 1 ,  `unknown 3`\n", "reviews": []},
 {"number": 6, "body": "> restatements: firmwear 2, other, measurement 1", "reviews": [{"body": "- restatements: other 1 2"}]}]
JSON
)"
  want="restatements: firmware 2, datasheet 1, measurement 1, unknown 3
not parsed, #6: firmwear 2
not parsed, #6: other
not parsed, #6: other 1 2"
  [ "$out" = "$want" ] && ok "the counter reads through markup, case and spacing, and prints what it cannot read" || no "restatements counter, normalising ($out)"
  [ "$(echo '[]' | count)" = "restatements: none" ] && ok "no pull request gives none" || no "restatements counter on an empty list"
  grep -q '`restatements: firmware 2, datasheet 1`' skills/km/reference/review-and-pr.md && ok "the review step names the line the counter reads" || no "restatements line format"
else
  echo "  skip: no jq, the restatements counter is not run"
fi
summary skill_smoke
