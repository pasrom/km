#!/usr/bin/env bash
# Smoke test for `km dashboard`: the rules from a recorded snapshot (tests/dashboard_check.py), then
# the command against a stand-in gh: a page from a snapshot, the default place for it (in the git
# directory, never tracked), exit 2 and no page when the pull requests cannot be read, and a read
# where every request but the pull request list fails: rows marked "not checked", the request count
# in the footer, only reads.
# Run:  bash tests/dashboard_smoke.sh
set -u
source "$(dirname "$0")/lib.sh"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
FIX="$REPO/tests/fixtures/dashboard/brain.json"

echo "== the rules"
if kmpy "$REPO/tests/dashboard_check.py" > "$T/check.log"; then ok "dashboard_check.py passes"; else cat "$T/check.log"; no "dashboard_check.py"; fi

git init -q "$T/brain"
git -C "$T/brain" remote add origin https://github.com/o/brain.git
mkdir -p "$T/bin" "$T/fake"
cat > "$T/bin/gh" <<'GH'
#!/usr/bin/env bash
# the GitHub CLI: `api user` and the open pull request list answer (with $FAKE/down: not the list); every other call fails
printf '%s' "$*" | tr '\n' ' ' | head -c 300 >> "$FAKE/calls"; echo >> "$FAKE/calls"
[ -f "$FAKE/down" ] && [[ "$*" == *graphql* ]] && { echo "gh: Server Error (HTTP 502)" >&2; exit 1; }
[ -f "$FAKE/nouser" ] && [[ "$*" == "api user"* ]] && { echo "gh: not logged in" >&2; exit 1; }
case "$*" in
  "api user --jq .login") echo alice;;
  api\ graphql*pullRequests*) cat "$FAKE/prs.json";;
  *) echo "gh: Server Error (HTTP 502)" >&2; exit 1;;
esac
GH
chmod +x "$T/bin/gh"
export FAKE="$T/fake"
kmpy - "$FIX" "$T/fake/prs.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
pr = next(p for p in s["prs"] if p["number"] == 110)
json.dump({"data": {"repository": {"defaultBranchRef": {"name": "main", "target": {"oid": "0" * 40}},
          "pullRequests": {"totalCount": 1, "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [pr]}}}},
          open(sys.argv[2], "w"))
PY

echo "== from a snapshot"
out=$(cd "$T/brain" && km dashboard --as ALI --snapshot "$FIX" --out "$T/out" 2>&1); code=$?
[ "$code" = 0 ] && [ -f "$T/out/ALI.html" ] && ok "a page from a snapshot, exit 0" || { echo "$out"; no "page from a snapshot ($code)"; }
grep -q "what waits for ALI" "$T/out/ALI.html" && grep -q "12 requests" "$T/out/ALI.html" \
  && ok "the page names the viewer and the snapshot's request count" || no "page header and footer"
printf '{"broken' > "$T/broken.json"; printf '[]' > "$T/list.json"
for f in broken.json list.json missing.json; do
  out=$(cd "$T/brain" && km dashboard --as ALI --snapshot "$T/$f" --out "$T/nosnap" 2>&1); code=$?
  [ "$code" = 2 ] && out_has "not a snapshot" && ! out_has "Traceback" && ! [ -e "$T/nosnap" ] \
    && ok "a snapshot that cannot be read ($f) is a usage error, exit 2" || { echo "$out"; no "bad snapshot $f ($code)"; }
done
out=$(cd "$T/brain" && km dashboard --as ALI --snapshot "$FIX" --json 2>&1)
out_has '"id": "A1"' && ! [ -f "$T/brain/ALI.html" ] && ok "--json prints the rows and writes no page" || no "--json"
(cd "$T/brain" && km dashboard --as ALI --snapshot "$FIX" >/dev/null 2>&1)
[ -f "$T/brain/.git/dashboard/ALI.html" ] && [ -z "$(git -C "$T/brain" status --porcelain)" ] \
  && ok "the default place is dashboard/ in the git directory, nothing in the work tree" || no "default output place"

echo "== against a stand-in gh"
touch "$T/fake/down"
out=$(cd "$T/brain" && PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/out2" 2>&1); code=$?
[ "$code" = 3 ] && ! [ -e "$T/out2" ] && out_has "pull requests could not be read" && ok "the pull requests unreadable: exit 3, no page" || { echo "$out"; no "unreadable GitHub ($code)"; }
touch "$T/fake/nouser"
out=$(cd "$T/brain" && PATH="$T/bin:$PATH" km dashboard --out "$T/out2" 2>&1); code=$?
[ "$code" = 3 ] && ! [ -e "$T/out2" ] && out_has "could not ask GitHub who you are" && ok "who is signed in unreadable: exit 3, no page" || { echo "$out"; no "unreadable login ($code)"; }
rm "$T/fake/nouser"
rm "$T/fake/down" "$T/fake/calls"
out=$(cd "$T/brain" && PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/out3" 2>&1); code=$?
[ "$code" = 0 ] && [ -f "$T/out3/ALI.html" ] && ok "every other read failing: the page is still written" || { echo "$out"; no "partial read ($code)"; }
grep -q "#110" "$T/out3/ALI.html" && grep -q "files not checked" "$T/out3/ALI.html" && grep -q "check not checked" "$T/out3/ALI.html" \
  && ok "the row stays, marked not checked" || no "not-checked row"
n=$(grep -c . "$T/fake/calls")
grep -q "$n requests" "$T/out3/ALI.html" && ok "the footer counts every request ($n)" || no "request count ($n calls)"
! grep -qiE -- "--paginate|--method|-X |mutation" "$T/fake/calls" && ok "only reads, no --paginate" || no "a write or --paginate"
mkdir -p "$T/fake2"
kmpy - "$FIX" "$T/fake2/prs.json" <<'PY'
import copy, json, sys
s = json.load(open(sys.argv[1]))
pr = next(p for p in s["prs"] if p["number"] == 110)   # no ci check run: its runs are looked up
drafts = [{**copy.deepcopy(pr), "number": n, "isDraft": True, "headRefOid": f"{n:040x}"} for n in range(1, 41)]
json.dump({"data": {"repository": {"defaultBranchRef": {"name": "main", "target": {"oid": "0" * 40}},
          "pullRequests": {"totalCount": 41, "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": drafts + [pr]}}}},
          open(sys.argv[2], "w"))
PY
out=$(cd "$T/brain" && FAKE="$T/fake2" PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/out4" 2>&1); code=$?
[ "$code" = 0 ] && [ "$(grep -c 'actions/runs' "$T/fake2/calls")" = 1 ] && grep -q "head_sha=$(printf '%040x' 110)" "$T/fake2/calls" \
  && ok "drafts use none of the workflow-run lookups" || { echo "$out"; no "drafts and run lookups ($code)"; }
echo "== the people map"
git init -q "$T/team"
printf 'people:\n  alice: ALI\n  bob: BOB\n  carol: CAR\n  dave: DAV\nmaintainers: [DAV]\n' > "$T/team/schema.local.yaml"
out=$(cd "$T/team" && km dashboard --all --snapshot "$FIX" --out "$T/all" 2>&1); code=$?
[ "$code" = 0 ] && for f in index ALI BOB CAR DAV; do [ -f "$T/all/$f.html" ] || code=9; done
[ "$code" = 0 ] && [ "$(grep -o '<tr><td>' "$T/all/index.html" | wc -l | tr -d ' ')" = 4 ] \
  && ok "--all: a page per person in the people map and index.html with one line each" || { echo "$out"; no "--all ($code)"; }
grep -q "Ready to merge" "$T/all/DAV.html" && ! grep -q "Ready to merge" "$T/all/BOB.html" \
  && ok "the maintainers list decides who sees Ready to merge" || no "maintainers"
out=$(cd "$T/team" && km dashboard --as XYZ --snapshot "$FIX" --out "$T/none" 2>&1); code=$?
[ "$code" = 2 ] && out_has "not in the people map" && ! [ -e "$T/none" ] && ok "--as with initials the map lacks is refused" || { echo "$out"; no "--as unknown ($code)"; }
out=$(cd "$T/team" && km validate 2>&1); code=$?
[ "$code" = 0 ] && ok "km validate accepts a people map" || { echo "$out"; no "validate good map ($code)"; }
printf 'people: [alice]\n' > "$T/team/schema.local.yaml"
out=$(cd "$T/team" && km validate 2>&1); code=$?
[ "$code" != 0 ] && out_has "people must map" && ok "km validate refuses a people map that is no mapping" || { echo "$out"; no "validate bad map ($code)"; }
out=$(cd "$T/team" && km dashboard --as ALI --snapshot "$FIX" --out "$T/bad" 2>&1); code=$?
[ "$code" = 1 ] && out_has "people must map" && ! [ -e "$T/bad" ] && ok "km dashboard stops on a broken schema" || { echo "$out"; no "dashboard bad map ($code)"; }
summary dashboard_smoke
