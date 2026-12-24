#!/usr/bin/env bash
# Smoke test for `km signoff` (the human-approval bot's check km/signoff): a doc at level human is
# signed off by a person's approval only when every rule holds, and each rule, broken alone, leaves it unsigned with its own reason. GitHub is a stand-in gh on PATH
# that serves a fake pull request: Alice changes a customer page owned by BBB; Bob (BBB in the people
# map) approved it at the head.
# Run:  bash tests/signoff_check_smoke.sh
set -u
source "$(dirname "$0")/lib.sh"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
command -v jq >/dev/null || { echo "  FAIL: signoff_check_smoke needs jq (its stand-in gh applies --jq with it)"; exit 1; }
mkdir -p "$T/bin"
cat > "$T/bin/gh" <<'GH'
#!/usr/bin/env bash
# serves $FAKE: each API path as a file named after it (/ ? = & as _), the Nth read of a path from
# <file>.N where that exists; --jq applied by jq as gh does; a missing file is a 404, <file>.fail a
# server error; a contents read with --jq (its metadata) from <file>__json
jqx=""; prev=""; p=""
for a in "$@"; do case "$a" in repos/*) p="$a";; esac; [ "$prev" = --jq ] && jqx="$a"; prev="$a"; done
f="$(printf '%s' "${p#repos/o/r}" | tr '/?=&' '____')"; f="${f#_}"; f="${f:-repo}"
case "$p" in repos/o/r/contents/*) [ -n "$jqx" ] && f="${f}__json";; esac
# a write (-X METHOD) or a workflow dispatch is logged to $FAKE/writes, with its input and the token
[ "$1" = workflow ] && { echo "workflow $* token=${GH_TOKEN:-}" >> "$FAKE/writes"; exit 0; }
case " $* " in *" -X "*) in="$(cat)"; echo "$(sed 's/.* -X \([A-Z]*\) .*/\1/' <<<" $* ") $f $(jq -c . <<<"$in") token=${GH_TOKEN:-}" >> "$FAKE/writes"
  if [ -n "$jqx" ]; then jq -r "$jqx" <<<"$in"; fi; exit 0;; esac
n=$(( $(cat "$FAKE/$f.reads" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$FAKE/$f.reads"
[ -f "$FAKE/$f.$n" ] && f="$f.$n"
[ -f "$FAKE/$f.fail" ] && { echo "gh: Server Error (HTTP 502)" >&2; exit 1; }
[ -f "$FAKE/$f" ] || { echo "gh: Not Found (HTTP 404)" >&2; exit 1; }
if [ -n "$jqx" ]; then jq -r "$jqx" "$FAKE/$f"; else cat "$FAKE/$f"; fi
GH
chmod +x "$T/bin/gh"
HEAD=$(printf 'a%.0s' {1..40}); BASE=$(printf 'b%.0s' {1..40}); OLD=$(printf 'c%.0s' {1..40})
BLOB=$(printf '1%.0s' {1..40}); OLDBLOB=$(printf '2%.0s' {1..40}); AIBLOB=$(printf '3%.0s' {1..40})
# page OWNER AUDIENCE [STATUS] [EXTRA]: a doc's text
page(){ printf -- '---\ntype: note\ntitle: "Lamp"\nowner: %s\nstatus: %s\naudience: %s\n%b---\nThe lamp.\n' "$1" "${3:-review}" "$2" "${4:-}"; }
setup(){ F="$T/f$1"; rm -rf "$F"; mkdir -p "$F"; export FAKE="$F"
  echo '{"default_branch":"main"}' > "$F/repo"
  printf '{"state":"open","user":{"login":"Alice"},"head":{"sha":"%s"},"base":{"ref":"main","sha":"%s"},"changed_files":1}\n' "$HEAD" "$BASE" > "$F/pulls_9"
  printf '{"object":{"sha":"%s"}}\n' "$BASE" > "$F/git_ref_heads_main"
  printf 'people:\n  bob: BBB\n  Alice: AAA\n  carol: CCC\n  dave: DDD\nmaintainers: [DDD]\n' > "$F/contents_schema.local.yaml_ref_$BASE"
  files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}'
  page BBB customer review 'reviewed_by: ["ai:x 2026-01-01"]\n' > "$F/git_blobs_$BLOB"
  page BBB customer accepted > "$F/contents_product_a.md_ref_$BASE"
  reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}'
  echo '[]' > "$F/pulls_9_comments_per_page_100"
  echo '[{"event":"commented"}]' > "$F/issues_9_timeline_per_page_100"
  echo '[{"author":{"login":"Alice"},"committer":{"login":"web-flow"},"commit":{"verification":{"verified":true}}}]' > "$F/pulls_9_commits_per_page_100"
  openprs '{"number":9,"head":{"sha":"'"$HEAD"'"}}'
}
openprs(){ local IFS=,; printf '[%s]\n' "$*" > "$F/pulls_state_open_per_page_100"; }
# files FILE...: the pull request's files against the tip, its merge base MB (default: the tip itself)
files(){ local IFS=,; printf '{"merge_base_commit":{"sha":"%s"},"files":[%s]}\n' "${MB:-$BASE}" "$*" > "$F/compare_$BASE...${HEAD}_per_page_1"; }
# blobs: each file served at the tip also answers a metadata read (its blob id), as GitHub's contents API does
blobs(){ local c; for c in "$F"/contents_*_ref_"$BASE"; do [ -f "$c" ] && [ ! -f "${c}__json" ] && echo '{"sha":"'"$(cksum < "$c" | cut -c1-8)$(printf '0%.0s' {1..32})"'"}' > "${c}__json"; done; true; }
# (a review's user is a person's account, type User, unless it says otherwise)
reviews(){ local IFS=,; printf '[%s]\n' "$*" | jq -c 'map(.user.type //= "User")' > "$F/pulls_9_reviews_per_page_100"; }
# the doc as Bob reviewed it at OLD (blob OLDBLOB, its text from stdin)
# (the pull request had changed the doc at OLD: its compare with the base lists it)
at_old(){ reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$OLD"'","body":""}'
  echo '{"files":[{"filename":"product/a.md"}]}' > "$F/compare_$BASE...${OLD}_per_page_1"
  echo '{"sha":"'"$OLDBLOB"'"}' > "$F/contents_product_a.md_ref_${OLD}__json"; cat > "$F/contents_product_a.md_ref_$OLD"; }
run(){ blobs; out="$(cd "$T" && PATH="$T/bin:$PATH" km signoff o/r 9 "$@" 2>&1)"; rc=$?; }
signed(){ run; if [ "$rc" = 0 ] && [ "$(head -1 <<<"$out")" = success ] && grep -qF "\"product/a.md\": signed off by Bob (BBB), review 5" <<<"$out"; then ok "$1"
  else no "$1 (exit $rc: $out)"; fi; }
# unsigned WHAT PATTERN: failure, and the doc's line matches PATTERN
unsigned(){ run; if [ "$rc" = 1 ] && [ "$(head -1 <<<"$out")" = failure ] && grep -qE -- "^\"product/a.md\": not signed off: .*$2" <<<"$out"; then ok "$1"
  else no "$1 (exit $rc: $out)"; fi; }

setup 0; signed "positive control: the owner's plain approval at the head signs the doc off"
setup 0; run --github-output "$T/out"
{ grep -qx post=1 "$T/out" && grep -qx conclusion=success "$T/out" && grep -qx "head=$HEAD" "$T/out" \
  && [ "$(sed -n 's/^text=//p' "$T/out" | base64 -d | grep '^{' | jq -r 'select(.doc) | [.doc, .by, .initials, .review, .commit] | join(" ")')" = "product/a.md Bob BBB 5 $HEAD" ] \
  && [ "$(sed -n 's/^text=//p' "$T/out" | base64 -d | grep -m1 '^{' | jq -c .)" = '{"pr":9,"base_ref":"main","base_sha":"'"$BASE"'"}' ] \
  && [ "$(sed -n 's/^seen=//p' "$T/out" | base64 -d)" = "$HEAD 5:APPROVED:0" ]; } \
  && ok "--github-output: post, conclusion, head, the review state it rests on, and one JSON line per signed doc" || no "--github-output ($(cat "$T/out"))"

setup 1; reviews '{"id":5,"user":{"login":"alice"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}'
unsigned "the author's own approval does not sign (any case of the login)" "alice: the pull request's author"
setup 2; echo '[{"author":{"login":"Alice"},"committer":{"login":"bob"}}]' > "$F/pulls_9_commits_per_page_100"
unsigned "a reviewer who committed to the pull request does not sign" "Bob: authored or committed a commit"
setup 2b; echo '[{"author":{"login":"Alice"},"committer":{"login":"web-flow"}},{"author":null,"committer":{"login":"web-flow"}}]' > "$F/pulls_9_commits_per_page_100"
unsigned "a commit linked to no account makes no approval count (who made it cannot be told)" "a commit of the pull request is linked to no account"
setup 2c; echo '[{"author":{"login":"web-flow"},"committer":{"login":"web-flow"},"commit":{"verification":{"verified":true}}}]' > "$F/pulls_9_commits_per_page_100"
unsigned "web-flow as a commit's author counts as no account" "a commit of the pull request is linked to no account"
setup 2d; echo '[{"author":{"login":"Alice"},"committer":{"login":"web-flow"},"commit":{"verification":{"verified":false}}}]' > "$F/pulls_9_commits_per_page_100"
unsigned "web-flow as the committer of a commit GitHub did not verify counts as no account" "a commit of the pull request is linked to no account"
setup 2e; reviews '{"id":5,"user":{"login":"Bob","type":"Bot"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}'
unsigned "a review from a bot or App account does not sign, whatever the people map says" "Bob: not a person's account \(Bot\)"
setup 2f; reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":"","submitted_at":"2026-01-02T00:00:00Z"}'
echo '[{"event":"base_ref_changed","created_at":"2026-01-03T00:00:00Z"}]' > "$F/issues_9_timeline_per_page_100"
unsigned "an approval given before the base last changed does not sign" "no approving review"
echo '[{"event":"automatic_base_change_succeeded","created_at":"2026-01-01T00:00:00Z"}]' > "$F/issues_9_timeline_per_page_100"
signed "...one given after it does"
echo '[{"event":"base_ref_changed","created_at":"later"}]' > "$F/issues_9_timeline_per_page_100"; run
[ "$rc" = 1 ] && grep -q "its timeline (base changes) could not be read" <<<"$out" && ok "...and a base change whose time cannot be read fails closed" || no "base change time ($out)"
setup 2g; openprs '{"number":9,"head":{"sha":"'"$HEAD"'"}}' '{"number":8,"head":{"sha":"'"$HEAD"'"}}'; run --github-output "$T/out2g"
{ [ "$rc" = 1 ] && grep -qx post=1 "$T/out2g" && grep -q "another open pull request has the same head commit" <<<"$out"; } \
  && ok "another open pull request on the same head: a failure is posted (the check is the commit's)" || no "shared head ($out)"
setup 3; printf 'people:\n  carol: CCC\n' > "$F/contents_schema.local.yaml_ref_$BASE"
unsigned "a reviewer outside the people map does not sign" "Bob: not in the people map"
setup 3b; rm "$F/contents_schema.local.yaml_ref_$BASE"
unsigned "without a people map nobody signs" "Bob: not in the people map"
setup 4; page CCC customer accepted > "$F/contents_product_a.md_ref_$BASE"; page CCC customer review > "$F/git_blobs_$BLOB"
unsigned "a reviewer who neither owns the doc nor is a maintainer does not sign" "Bob \(BBB\): neither an owner of the doc nor a maintainer"
echo '[{"event":"review_requested","requested_reviewer":{"login":"BOB"},"actor":{"login":"Alice"}}]' > "$F/issues_9_timeline_per_page_100"
unsigned "...nor one the author requested as a reviewer (a request grants nothing)" "Bob \(BBB\): neither an owner of the doc nor a maintainer"
reviews '{"id":5,"user":{"login":"Dave"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}'; run
[ "$rc" = 0 ] && grep -qF '"product/a.md": signed off by Dave (DDD)' <<<"$out" && ok "...a maintainer of the base's schema does" || no "maintainer signs ($out)"
setup 5; page CCC customer accepted > "$F/contents_product_a.md_ref_$BASE"
unsigned "the owner at the base counts, not an owner the pull request writes in" "neither an owner of the doc nor a maintainer"
setup 5b; files '{"filename":"product/a.md","status":"added","sha":"'"$BLOB"'"}'
signed "a new doc's owner is read at the head"
setup 6; reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":"only if the table is fixed"}'
unsigned "an approval with text does not sign" "the approval has text or inline comments"
setup 7; echo '[{"pull_request_review_id":5}]' > "$F/pulls_9_comments_per_page_100"
unsigned "an approval with an inline comment does not sign" "the approval has text or inline comments"
setup 8; reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}' \
  '{"id":6,"user":{"login":"Bob"},"state":"CHANGES_REQUESTED","commit_id":"'"$HEAD"'","body":"no"}'
unsigned "a later change request by the same reviewer takes the approval back" "no approving review"
setup 9; reviews '{"id":5,"user":{"login":"Bob"},"state":"DISMISSED","commit_id":"'"$HEAD"'","body":""}'
unsigned "a dismissed approval does not sign" "no approving review"
setup 9b; reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}' \
  '{"id":6,"user":{"login":"Bob"},"state":"COMMENTED","commit_id":"'"$HEAD"'","body":"nice"}'
signed "a later comment does not take the approval back"
# an approval counts only for the doc it was given on: the blob at the commit reviewed is the head's
# (the doc as Bob reviewed it at OLD is the head's own text: the same blob)
same_at_old(){ at_old; echo '{"sha":"'"$BLOB"'"}' > "$F/contents_product_a.md_ref_${OLD}__json"; }
setup 10; page BBB customer review | same_at_old
signed "an approval at an earlier commit counts when the doc there is the head's, blob for blob"
grep -q "at ccccccc; the same text at the head" <<<"$out" && ok "...and the summary says so" || no "same-blob note ($out)"
setup 10b; page BBB customer review | same_at_old; echo '{"files":[{"filename":"product/b.md"}]}' > "$F/compare_$BASE...${OLD}_per_page_1"
unsigned "an approval at a commit where the pull request had not changed the doc does not count (the reviewer was not shown it)" "had not changed the doc at the commit reviewed"
# any change after the review lapses it: an AI review added, a YAML comment, a sign-off written in, the body
setup 10c; page BBB customer review | at_old
unsigned "reviewed_by changed after the review lapses it (its value is free text)" "is not the doc at the head: an approval counts only for the text it was given on"
setup 10d; page BBB customer review | at_old; sed -i.bak 's/^owner: BBB$/owner: BBB\n# the limit below is obsolete, use 400 A/' "$F/git_blobs_$BLOB"
unsigned "a YAML comment added after the review lapses it (a parser never sees it)" "is not the doc at the head"
setup 11; page BBB customer review | sed 's/The lamp./The lamp is red./' | at_old
unsigned "content changed after the approval lapses it" "is not the doc at the head"
setup 14; reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$OLD"'","body":""}'
unsigned "a doc not there at the commit reviewed is not signed" "the doc was not there at the commit reviewed"
setup 15; page BBB customer review | at_old; touch "$F/contents_product_a.md_ref_${OLD}__json.fail"
unsigned "a doc at the commit reviewed that cannot be read is not signed" "could not be read"
# the default branch changed a file of the pull request since its branch point: the merge would land a
# combination nobody saw (B2); a move of the default branch that touches none of its files changes nothing
setup 16; MB="$OLD" files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}'; echo '{"sha":"'"$OLDBLOB"'"}' > "$F/contents_product_a.md_ref_${OLD}__json"; run --github-output "$T/out16"
{ [ "$rc" = 1 ] && grep -qx post=1 "$T/out16" && grep -q "main changed product/a.md since this pull request's branch point" <<<"$out"; } \
  && ok "the default branch changed the doc since the branch point: a failure (the merge would land a text nobody reviewed)" || no "merge base ($out)"
setup 16b; MB="$OLD" files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}'; blobs; cp "$F/contents_product_a.md_ref_${BASE}__json" "$F/contents_product_a.md_ref_${OLD}__json"
signed "...one that changed none of its files since: signed as before"
setup 16c; sed -i.bak 's/"changed_files":1/"changed_files":2/' "$F/pulls_9"; MB="$OLD" files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}' '{"filename":"product/a_media/fig.png","previous_filename":"product/a_media/old.png","status":"renamed","sha":"'"$AIBLOB"'"}'
blobs; cp "$F/contents_product_a.md_ref_${BASE}__json" "$F/contents_product_a.md_ref_${OLD}__json"; echo x > "$F/contents_product_a_media_old.png_ref_${BASE}"; echo '{"sha":"'"$OLDBLOB"'"}' > "$F/contents_product_a_media_old.png_ref_${OLD}__json"; run
[ "$rc" = 1 ] && grep -q "main changed product/a_media/old.png since" <<<"$out" && ok "...and that covers a renamed file that is no doc, by its old path too" || no "merge base rename ($out)"
# other docs and files
setup 17; printf -- '---\ntype: note\ntitle: "N"\nowner: AAA\nstatus: accepted\naudience: internal\napproval: ai\n---\nx\n' > "$F/git_blobs_$AIBLOB"
files '{"filename":"product/n.md","status":"added","sha":"'"$AIBLOB"'"}'; reviews
run; [ "$rc" = 0 ] && [ "$(head -1 <<<"$out")" = neutral ] && grep -q "^nothing for the bot: no doc at level human waits for a GitHub approval at aaaaaaa" <<<"$out" \
  && grep -qF '"product/n.md": level ai' <<<"$out" && ok "a pull request with no doc at level human is neutral, nothing for the bot (an approval click never breaks the ai path)" || no "ai only ($out)"
# a doc at level human signed off in a commit of the pull request (km approve): ci's sign-off check judges
# it, so the bot posts a success that lists no row for it (automerge still leaves it to a person)
# committed [BY] [STATUS]: the head's doc accepted with approved_by BY and the digest of its text
committed(){ local extra="approved_by: \"${1:-BBB}\"\napproved_at: 2026-01-02\n" d
  d="$(page BBB customer "${2:-accepted}" "$extra" | kmpy -c 'import sys; from km.common import approved_digest, split_frontmatter
fm, _, body = split_frontmatter(sys.stdin.read()); print(approved_digest(fm, body))')"
  page BBB customer "${2:-accepted}" "${extra}approved_digest: \"$d\"\n" > "$F/git_blobs_$BLOB"; }
setup 23; committed; reviews; run --github-output "$T/out23"
{ [ "$rc" = 0 ] && [ "$(head -1 <<<"$out")" = neutral ] && grep -qx conclusion=neutral "$T/out23" && grep -q "^nothing for the bot: no doc at level human waits for a GitHub approval" <<<"$out" \
  && grep -qF '"product/a.md": no approval signs it, and it carries a sign-off committed in the pull request' <<<"$out" \
  && [ "$(sed -n 's/^text=//p' "$T/out23" | base64 -d | grep '"doc"' | jq -c .)" = '{"doc":"product/a.md","committed":"a sign-off committed in the pull request, not by the bot: ci judges it, a person merges"}' ] \
  && [ "$(sed -n 's/^text=//p' "$T/out23" | base64 -d | kmpy -c 'import sys; from km.signoff import signed_rows; print(len(signed_rows(sys.stdin.read())))')" = 0 ]; } \
  && ok "a doc at level human with a committed sign-off and no approval: neutral, nothing for the bot, with no signed row for automerge" || no "committed ($out)"
kmpy -c 'import sys; from km.signoff import signed_rows
sys.exit(len(signed_rows("{\"doc\": \"a.md\", \"by\": \"Bob\", \"review\": 5, \"committed\": \"x\"}")))' \
  && ok "...and a row marked committed is never read as signed, even with a signer and a review" || no "signed_rows reads a committed row"
setup 23b; committed; reviews; sed -i.bak 's/The lamp./The lamp is red./' "$F/git_blobs_$BLOB"
unsigned "...not when its text changed after that sign-off (the digest no longer matches)" "no approving review"
setup 23c; committed "ai:model"; reviews
unsigned "...not with an AI approver on a doc at level human" "no approving review"
setup 23d; committed BBB review; reviews
unsigned "...not in review, whatever reviewed_by says (ci passes it, a person has yet to approve)" "no approving review"
setup 23e; committed; reviews; printf 'gate:\n  served_status: published\n' >> "$F/contents_schema.local.yaml_ref_$BASE"
unsigned "...not when the base's gate serves another status" "no approving review"
setup 23f; committed; reviews; sed -i.bak 's/^approved_at: 2026-01-02$/approved_at: \&a 2026-01-02/' "$F/git_blobs_$BLOB"
unsigned "...not when its frontmatter is not read safely (a YAML anchor)" "no approving review"
setup 23g; committed; reviews; sed -i.bak 's/"changed_files":1/"changed_files":2/' "$F/pulls_9"
files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}' '{"filename":"CLAUDE.md","status":"modified","sha":"'"$AIBLOB"'"}'
run; { [ "$rc" = 1 ] && [ "$(head -1 <<<"$out")" = failure ] && grep -qF '"CLAUDE.md": a control file: not judged here' <<<"$out"; } \
  && ok "...and a control file beside it is still a failure (the maintainer's merge)" || no "committed + control file ($out)"
setup 23h; committed; signed "an approval that signs the doc is listed first, even beside a committed sign-off (automerge can take it)"
setup 23i; committed; sed -i.bak 's/"changed_files":1/"changed_files":2/' "$F/pulls_9"
page BBB customer review > "$F/git_blobs_$AIBLOB"; page BBB customer accepted > "$F/contents_product_b.md_ref_$BASE"
files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}' '{"filename":"product/b.md","status":"modified","sha":"'"$AIBLOB"'"}'
reviews; run; [ "$rc" = 1 ] && grep -q "^1 of 2 docs at level human signed off, 1 of them by a sign-off committed in the pull request" <<<"$out" \
  && grep -qF '"product/b.md": not signed off' <<<"$out" && ok "...and a doc beside it with neither still fails the check" || no "committed + unsigned ($out)"
setup 18; sed -i.bak 's/"changed_files":1/"changed_files":2/' "$F/pulls_9"
files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}' '{"filename":"CLAUDE.md","status":"modified","sha":"'"$AIBLOB"'"}'
run; { [ "$rc" = 1 ] && grep -qF '"CLAUDE.md": a control file: not judged here' <<<"$out" && grep -qF '"product/a.md": signed off by Bob' <<<"$out"; } \
  && ok "a control file beside the doc is listed, not judged, and no success is posted (a person merges)" || no "control file ($out)"
setup 18b; sed -i.bak 's/"changed_files":1/"changed_files":2/' "$F/pulls_9"; printf 'index_skip_prefixes: [product/]\n' >> "$F/contents_schema.local.yaml_ref_$BASE"
files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}' '{"filename":"product/_index.md","status":"modified","sha":"'"$AIBLOB"'"}'
printf -- '---\ntype: reference\ntitle: "p"\n---\n\n# p\n\n## Documents\n\n- [x](a.md)\n' > "$F/git_blobs_$AIBLOB"; cp "$F/git_blobs_$AIBLOB" "$F/contents_product__index.md_ref_$BASE"
run; { [ "$rc" = 1 ] && grep -qF '"product/_index.md": an index under index_skip_prefixes' <<<"$out"; } \
  && ok "an index under index_skip_prefixes is not verified, so no success (even with only its list changed)" || no "index skip ($out)"
setup 18c; sed -i.bak 's/"changed_files":1/"changed_files":2/' "$F/pulls_9"; page BBB customer review | at_old
files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}' '{"filename":"product/a_media/fig.png","status":"added","sha":"'"$AIBLOB"'"}'
unsigned "with a file that is no doc changed, an approval before the head does not carry (it did not see that file)" "also changes files that are no doc, which only an approval at the head covers"
setup 18d; sed -i.bak 's/"changed_files":1/"changed_files":2/' "$F/pulls_9"
files '{"filename":"product/a.md","status":"modified","sha":"'"$BLOB"'"}' '{"filename":"product/a_media/fig.png","status":"added","sha":"'"$AIBLOB"'"}'
signed "...an approval at the head does"
setup 19; touch "$F/pulls_9_reviews_per_page_100.fail"; run --github-output "$T/out19"
{ [ "$rc" = 1 ] && [ "$(head -1 <<<"$out")" = failure ] && grep -q "its reviews could not be read" <<<"$out" && grep -qx post=1 "$T/out19"; } \
  && ok "a failed read posts a failure (fails closed)" || no "read failure ($out)"
setup 20; cp "$F/pulls_9" "$F/pulls_9.2"; sed -i.bak "s/\"sha\":\"$HEAD\"/\"sha\":\"$OLD\"/" "$F/pulls_9.2"; run --github-output "$T/out20"
{ [ "$rc" = 1 ] && grep -qx post= "$T/out20" && grep -q "changed while it was read" <<<"$out"; } \
  && ok "the head moving while it was read posts nothing (the push's own run decides)" || no "head moved ($out)"
setup 20b; sed -i.bak 's/"ref":"main"/"ref":"feature"/' "$F/pulls_9"; run --github-output "$T/out20b"
{ [ "$rc" = 1 ] && grep -qx post=1 "$T/out20b" && grep -q "its base is feature, not the default branch" <<<"$out"; } \
  && ok "a pull request into another branch gets a failure (only one into the default branch is signed)" || no "other base ($out)"
setup 21; reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}' \
  '{"id":7,"user":{"login":"Carol"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":"`@x` <b>"}'
run; ! grep -q '`@x`\|<b>' <<<"$out" && ok "a review's text never reaches the summary" || no "review text echoed ($out)"
setup 21b; blobs; out="$(cd "$T" && PATH="$T/bin:$PATH" kmpy -c 'import sys, km.signoff as s
def boom(*a): raise RecursionError("x")
s.base_schema = boom; sys.argv = ["km signoff", "o/r", "9", "--github-output", sys.argv[1]]; sys.exit(s.main())' "$T/out21b" 2>&1)"; rc=$?
{ [ "$rc" = 1 ] && grep -qx post=1 "$T/out21b" && grep -qx conclusion=failure "$T/out21b" && grep -qx "head=$HEAD" "$T/out21b" \
  && grep -q "stopped on an unexpected error (RecursionError): the bot fails closed" <<<"$out"; } \
  && ok "an unexpected error is a failure posted on the head (it replaces an older success)" || no "unexpected error ($out)"
kmpy -c 'import km.signoff as s
def boom(*a, **k): raise TypeError("x")
s.approved_digest = boom
t = "---\nstatus: accepted\napproved_by: BBB\napproved_digest: \"x\"\n---\nb\n"
raise SystemExit(s.committed(t, {}))' && ok "a digest that raises is no committed sign-off (fails closed)" || no "committed raises"
setup 22; sed -i.bak 's/"state":"open"/"state":"closed"/' "$F/pulls_9"; run --github-output "$T/out22"
grep -qx post= "$T/out22" && ok "a closed pull request posts nothing" || no "closed ($(cat "$T/out22"))"
run(){ out="$(cd "$T" && PATH="$T/bin:$PATH" km signoff o/r 9x 2>&1)"; rc=$?; }; run
[ "$rc" = 2 ] && ok "a NUMBER that is not one is a usage error" || no "usage ($rc)"

# --- the workflow's scripts (signoff.yml): resolve finds the pull request, act posts only what decide judged ---
wstep(){ kmpy -c 'import sys, yaml; steps = yaml.safe_load(open(sys.argv[1]))["jobs"][sys.argv[2]]["steps"]
print(next(s["run"] for s in steps if s.get("name", "").startswith(sys.argv[3])))' "$REPO/src/km/templates/team/signoff.yml" "$@"; }
wstep resolve "the pull request" > "$T/resolve.sh"; wstep act "post km/signoff" > "$T/act.sh"
resolve(){ rm -f "$T/gho"; out="$(cd "$T" && PATH="$T/bin:$PATH" GITHUB_OUTPUT="$T/gho" REPO=o/r EVENT="$1" NUMBER="${2:-}" SHA="$HEAD" bash "$T/resolve.sh" 2>&1)"; rc=$?
  got="$(cat "$T/gho" 2>/dev/null)"; }
setup 30; openprs '{"number":9,"head":{"sha":"'"$HEAD"'"}}' '{"number":8,"head":{"sha":"'"$OLD"'"}}'; resolve workflow_run
[ "$rc" = 0 ] && [ "$got" = pr=9 ] && ok "resolve: the one open pull request whose head the review run names (whatever head repository the run names)" || no "resolve ($out; $got)"
setup 31; openprs '{"number":9,"head":{"sha":"'"$HEAD"'"}}' '{"number":8,"head":{"sha":"'"$HEAD"'"}}'; resolve workflow_run
[ "$rc" = 0 ] && [ "$got" = pr=8 ] && ok "resolve: two open pull requests with that head, one judged (km signoff then posts a failure)" || no "resolve two ($got)"
setup 31b; openprs; resolve workflow_run; [ "$rc" = 0 ] && [ -z "$got" ] && ok "resolve: no open pull request with that head, nothing to do" || no "resolve none ($got)"
setup 32; resolve workflow_dispatch '9;x'; [ "$rc" = 0 ] && [ -z "$got" ] && ok "resolve: a number that is none, nothing posted" || no "resolve bad number ($got)"
setup 33; resolve pull_request_target 9; [ "$got" = pr=9 ] && ok "resolve: a push to the pull request names it" || no "resolve push ($got)"
# act CONCLUSION: act's script with decide's outputs as `km signoff --github-output` wrote them to $T/gho
act(){ local v; v(){ sed -n "s/^$1=//p" "$T/gho"; }
  out="$(cd "$T" && PATH="$T/bin:$PATH" GH_TOKEN=gh-token CHECK_TOKEN=app-token REPO=o/r PR=9 DEFAULT=main HEAD="$(v head)" BASE_REF="$(v base_ref)" SEEN="$(v seen)" \
    CONCLUSION="${1:-$(v conclusion)}" TITLE="$(v title)" SUMMARY="$(v summary)" TEXT="$(v text)" AUTOMERGE="${AUTOMERGE-1}" bash "$T/act.sh" 2>&1)"; rc=$?; }
decided(){ blobs; rm -f "$T/gho"; (cd "$T" && PATH="$T/bin:$PATH" km signoff o/r 9 --github-output "$T/gho" >/dev/null 2>&1); rm -f "$F"/*.reads; }
setup 34; reviews '{"id":5,"user":{"login":"Bob"},"state":"APPROVED","commit_id":"'"$HEAD"'","body":""}' \
  '{"id":7,"user":{"login":"Carol"},"state":"COMMENTED","commit_id":"'"$HEAD"'","body":"sch\u00f6n \ud834\udd1e"}'
decided; act
{ [ "$rc" = 0 ] && grep -q '^POST check-runs .*"name":"km/signoff","head_sha":"'"$HEAD"'","status":"completed","conclusion":"success".* token=app-token$' "$F/writes" \
  && grep -q '"text":"```\\n{\\"pr\\": 9, .*\\n{\\"doc\\": \\"product/a.md\\"' "$F/writes" && grep -q "^workflow workflow run automerge.yml -R o/r --ref main -f pr=9 token=gh-token$" "$F/writes"; } \
  && ok "act: what decide judged is unchanged (km signoff's seen and the script agree, text with characters beyond ASCII too), so it posts with the App's token and starts automerge" \
  || no "act posts ($out; $(cat "$F/writes" 2>/dev/null))"
setup 35; decided; reviews '{"id":5,"user":{"login":"Bob"},"state":"DISMISSED","commit_id":"'"$HEAD"'","body":""}'; act
[ "$rc" = 0 ] && [ ! -e "$F/writes" ] && grep -q "changed after the decision" <<<"$out" && ok "act: a review changed after the decision, nothing posted" || no "act review changed ($out)"
setup 36; decided; sed -i.bak "s/\"sha\":\"$HEAD\"/\"sha\":\"$OLD\"/" "$F/pulls_9"; act
[ "$rc" = 0 ] && [ ! -e "$F/writes" ] && ok "act: a push after the decision, nothing posted" || no "act head moved ($out)"
setup 36b; decided; sed -i.bak 's/"ref":"main"/"ref":"feature"/' "$F/pulls_9"; act
[ "$rc" = 0 ] && [ ! -e "$F/writes" ] && grep -q "head or the base of #9 is not what decide judged" <<<"$out" && ok "act: a base changed after the decision, nothing posted" || no "act base changed ($out)"
setup 36c; decided; sed -i.bak "s/$HEAD/$OLD/" "$F/pulls_9"; act failure
[ "$rc" = 0 ] && grep -q '^POST check-runs .*"conclusion":"failure"' "$F/writes" && ok "act: a failure is posted on the judged head even when the pull request moved on (it replaces an older success)" || no "act failure moved ($out)"
setup 36d; openprs '{"number":9,"head":{"sha":"'"$HEAD"'"}}' '{"number":8,"head":{"sha":"'"$HEAD"'"}}'; decided; act
[ "$rc" = 0 ] && grep -q '^POST check-runs .*"conclusion":"failure".*same head commit' "$F/writes" && ok "act: a shared head's failure is posted" || no "act shared head ($out; $(cat "$F/writes" 2>/dev/null))"
setup 36e; touch "$F/pulls_9_comments_per_page_100.fail"; decided; act
[ "$rc" = 0 ] && grep -q '^POST check-runs .*"conclusion":"failure"' "$F/writes" && ok "act: a decide that could not read posts a failure" || no "act unreadable ($out; $(cat "$F/writes" 2>/dev/null))"
setup 37; decided; act failure
{ [ "$rc" = 0 ] && grep -q '"conclusion":"failure"' "$F/writes" && ! grep -q '^workflow' "$F/writes"; } && ok "act: a failure is posted and starts no automerge" || no "act failure ($(cat "$F/writes"))"
setup 37b; committed; reviews; decided; act
{ [ "$rc" = 0 ] && grep -q '^POST check-runs .*"conclusion":"neutral"' "$F/writes" && ! grep -q '^workflow' "$F/writes"; } \
  && ok "act: a neutral (nothing for the bot) is posted and starts no automerge" || no "act neutral ($out; $(cat "$F/writes" 2>/dev/null))"
setup 37c; committed; reviews; decided; sed -i.bak "s/\"sha\":\"$HEAD\"/\"sha\":\"$OLD\"/" "$F/pulls_9"; act
[ "$rc" = 0 ] && [ ! -e "$F/writes" ] && ok "act: a neutral, like a success, is not posted after a push" || no "act neutral moved ($out)"
setup 38; decided; AUTOMERGE= act; ! grep -q '^workflow' "$F/writes" && ok "act: without KM_AUTOMERGE=1 it starts no automerge" || no "act no automerge"
setup 39; decided; act bogus; [ "$rc" = 1 ] && [ ! -e "$F/writes" ] && ok "act: a conclusion other than success or failure posts nothing" || no "act bogus ($rc)"

summary signoff_check_smoke
