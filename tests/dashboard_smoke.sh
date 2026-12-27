#!/usr/bin/env bash
# Smoke test for `km dashboard`: the rules from a recorded snapshot (tests/dashboard_check.py), then
# the command against a stand-in gh: a page from a snapshot, the default place for it (in the git
# directory, never tracked), exit 2 and one line for a snapshot that cannot be read, exit 3 and no
# page when GitHub cannot be read, and a read where every request but the pull request list fails:
# rows marked "not checked", the request count in the footer, only reads; rows files (--rows and the
# drop folder, kept in a saved snapshot, none read where CI is set) and ticket links.
# Run:  bash tests/dashboard_smoke.sh
set -u
source "$(dirname "$0")/lib.sh"
unset CI    # set on a CI runner, where km dashboard reads no rows files; one case below sets it
unset KM_MAINTAINERS   # a workflow passes it; one case below sets it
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
  api\ graphql*issueOrPullRequest*) cat "$FAKE/states.json" 2>/dev/null; exit 1;;   # GraphQL errors for some aliases: data and exit 1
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
kmpy - "$FIX" "$T" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
def put(name, snap):
    open(f"{sys.argv[2]}/{name}", "w").write(snap if isinstance(snap, str) else json.dumps(snap))
put("deep.json", "[" * 100000 + "]" * 100000)
put("deepobj.json", '{"a":' * 20000 + "1" + "}" * 20000)
put("nokey.json", {k: v for k, v in s.items() if k != "overlap"})
put("now.json", {**s, "now": "x"})
put("files.json", {**s, "files": []})
put("prs.json", {**s, "prs": {}})
put("count.json", {**s, "requests": "12"})
put("deeper.json", {**s, "docs": {k: 7 for k in s["docs"]}})
put("labels.json", {**s, "prs": [{**p, "labels": {"nodes": 5}} for p in s["prs"]]})
put("bool.json", {**s, "requests": True})
put("maint.json", {**s, "maintainers": "DAV"})
put("naive.json", {**s, "now": s["now"][:19]})
put("title.json", {**s, "prs": [{**s["prs"][0], "title": ["x"]}] + s["prs"][1:]})
put("prnull.json", {**s, "prs": s["prs"] + [None]})
put("when.json", {**s, "prs": [{**s["prs"][0], "createdAt": "2031-03-05T10:00:00"}] + s["prs"][1:]})
put("owners.json", {**s, "pages": [{"path": "a.md", "owners": None}]})
PY
for f in broken.json:"not a readable JSON file" list.json:"not a JSON object" missing.json:"not a readable JSON file" \
         deep.json:"not a readable JSON file" deepobj.json:"not a readable JSON file" nokey.json:"overlap is missing" \
         now.json:"now is not a time" files.json:"files is not dict" prs.json:"prs is not list" count.json:"requests is not int" \
         deeper.json:"docs of #101 is not a list of docs" labels.json:"#101 labels.nodes is not a list of objects" \
         bool.json:"requests is not int" maint.json:"maintainers is not list" naive.json:"now is not a time" \
         title.json:"#101 title is not a string" prnull.json:"prs holds an entry that is no object" \
         when.json:"#101 createdAt is a time without its offset" owners.json:"pages holds a page that is not one"; do
  why="${f#*:}"; f="${f%%:*}"
  out=$(cd "$T/brain" && km dashboard --as ALI --snapshot "$T/$f" --out "$T/nosnap" 2>&1); code=$?
  [ "$code" = 2 ] && out_has "not a snapshot km dashboard --save wrote ($why)" && [ "$(grep -c . <<< "$out")" = 1 ] \
    && ! out_has "Traceback" && ! [ -e "$T/nosnap" ] \
    && ok "a snapshot that cannot be read ($f: $why) is a usage error, exit 2" || { echo "$out"; no "bad snapshot $f ($code)"; }
done
out=$(cd "$T/brain" && km dashboard --as ALI --snapshot "$T/labels.json" --json 2>&1); code=$?
[ "$code" = 2 ] && out_has "labels.nodes is not a list of objects" && ! out_has "Traceback" && ok "... with --json too" || { echo "$out"; no "bad snapshot --json ($code)"; }
# a snapshot that fits and a bug in a rule: the traceback, never "not a snapshot" (exit 1 from Python, not 2)
out=$(cd "$T/brain" && kmpy - "$FIX" 2>&1 <<'PY'
import sys
from km import dashboard as d
def boom(*a, **k):
    raise TypeError("a bug in a rule")
d.author_matches = boom
sys.argv = ["km dashboard", "--as", "ALI", "--snapshot", sys.argv[1], "--json"]
sys.exit(d.main())
PY
); code=$?
[ "$code" != 0 ] && [ "$code" != 2 ] && out_has "Traceback" && out_has "a bug in a rule" && ! out_has "not a snapshot" \
  && ok "a bug in a rule shows its traceback, not a bad snapshot ($code)" || { echo "$out"; no "rule bug on a good snapshot ($code)"; }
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
grep -q "#110" "$T/out3/ALI.html" && grep -q "changed files not read" "$T/out3/ALI.html" && grep -q "check result not read" "$T/out3/ALI.html" \
  && ok "the row stays, marked not read" || no "not-read row"
n=$(grep -c . "$T/fake/calls")
grep -q "$n requests" "$T/out3/ALI.html" && ok "the footer counts every request ($n)" || no "request count ($n calls)"
! grep -qiE -- "--paginate|--method|-X |mutation" "$T/fake/calls" && ok "only reads, no --paginate" || no "a write or --paginate"
out=$(cd "$T/brain" && PATH="$T/bin:$PATH" km dashboard --as ALI --json 2>/dev/null)
kmpy -c 'import json, sys; r = json.loads(sys.stdin.read())["turn"][0]
sys.exit(not (r["number"] == 110 and r["kind"] and r["action"] and r["link"].startswith("https://github.com/") and r["check_failed"] is None))' <<< "$out" \
  && ok "--json of a live run: the row carries kind, action and check_failed (null: the check was not read), its link on github.com" || { echo "$out"; no "machine fields of a live run"; }
for tz in AAA-14:14 BBB12:-12; do     # POSIX time zones UTC+14 and UTC-12: one of them is on another date than UTC at any hour
  h="${tz#*:}"; tz="${tz%%:*}"
  out=$(cd "$T/brain" && TZ="$tz" PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/out-tz" --save "$T/tz.json" 2>&1); code=$?
  [ "$code" = 0 ] && kmpy - "$T/tz.json" "$h" <<'PY' && ok "a live run keeps its local date in the snapshot (TZ=$tz)" || { echo "$out"; no "today of a live run (TZ=$tz, $code)"; }
import datetime as dt, json, sys
s = json.load(open(sys.argv[1]))
sys.exit(s["today"] != (dt.datetime.fromisoformat(s["now"]) + dt.timedelta(hours=int(sys.argv[2]))).date().isoformat())
PY
done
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
echo "== --wait-mergeable: merge states GitHub has not computed yet"
# waited STATE... : km dashboard against a gh that gives pull request 110 the first STATE, and the next one after
# each wait (`down`: the query for the states alone fails); its sleep only records. FLAGS: the options
mkdir -p "$T/wbin" "$T/fake3"; cp "$T/fake/prs.json" "$T/fake3/"
cat > "$T/wbin/gh" <<'GH'
#!/usr/bin/env bash
state="$(head -1 "$FAKE/states")"
case "$*" in
  "api user"*) echo user >> "$FAKE/asked"; echo alice;;
  *mergeStates*) echo states >> "$FAKE/asked"; printf '%s\n' "$*" > "$FAKE/query"; [ "$state" != down ] || exit 1
    printf '{"data":{"repository":{"pullRequests":{"nodes":[{"number":109,"mergeable":"MERGEABLE"},{"number":110,"mergeable":"%s"}]}}}}' "$state";;
  *pullRequests*) echo list >> "$FAKE/asked"; sed -E "s/\"mergeable\": \"[A-Z]+\"/\"mergeable\": \"$state\"/" "$FAKE/prs.json";;
  *compare*) echo compare >> "$FAKE/asked"; exit 1;;
  *) echo other >> "$FAKE/asked"; exit 1;;
esac
GH
chmod +x "$T/wbin/gh"
waited(){
  rm -f "$T/fake3/asked"; printf '%s\n' "$@" > "$T/fake3/states"
  out=$(cd "$T/brain" && FAKE="$T/fake3" PATH="$T/wbin:$PATH" kmpy - ${FLAGS---wait-mergeable} 2>&1 <<'PY'
import contextlib, datetime as dt, io, json, os, sys, types
from pathlib import Path
from km import dashboard as d
fake, slept, last, read_at = Path(os.environ["FAKE"]), [], [None], []
def sleep(s):
    slept.append(s)
    states = (fake / "states").read_text().split()
    (fake / "states").write_text("\n".join(states[1:] or states) + "\n")
    last[0] = dt.datetime.now(dt.timezone.utc)
d.time = types.SimpleNamespace(sleep=sleep)     # km dashboard's own: subprocess sleeps too
collect = d.collect
d.collect = lambda root, repo, now, *a: read_at.append(now) or collect(root, repo, now, *a)
sys.argv = ["km dashboard", "--as", "ALI", "--json", *sys.argv[1:]]
page = io.StringIO()
with contextlib.redirect_stdout(page):
    code = d.main()
p, asked = json.loads(page.getvalue()), (fake / "asked").read_text().split()
print(f"exit {code} slept {'+'.join(map(str, slept)) or 0} states {asked.count('states')} lists {asked.count('list')} compared {asked.count('compare')}",
      f"note {any('had not yet computed whether 1 pull request conflict' in n for n in p['notes'])}",
      f"rows {len(p['turn'])} counted {p['requests'] == len(asked)} read-after-wait {last[0] is None or read_at[0] >= last[0]}")
PY
)
}
waited MERGEABLE CONFLICTING
out_has "exit 0 slept 0 states 1 lists 1 compared 0 note False rows 1 counted True" && ! out_has "asking again" \
  && ok "every state known at once: no wait, one small request more" || { echo "$out"; no "wait: known at once"; }
grep -q "pullRequests(states:OPEN,first:100,orderBy:{field:CREATED_AT,direction:ASC})" "$T/fake3/query" && grep -q "nodes{number mergeable}" "$T/fake3/query" \
  && ok "the states asked for are those of the 100 oldest open pull requests, the ones the full read takes" || { cat "$T/fake3/query"; no "wait: the query"; }
out=$(sed 's/^MAX_PAGES = [0-9]*/MAX_PAGES = 40/' "$REPO/src/km/dashboard.py" | kmpy -c 'import sys
d = {"__name__": "d"}; exec(sys.stdin.read(), d); print(d["PAGE"] * d["MAX_PAGES"], d["MERGE_STATES"])')
out_has "^1000 " && out_has "first:100," && ok "with more pages read, the states are still asked for 100, GitHub's most per page" || { echo "$out"; no "wait: page size"; }
waited UNKNOWN CONFLICTING
out_has "exit 0 slept 60 states 2 lists 1 compared 1 note False rows 1 counted True read-after-wait True" && out_has "1 pull request conflict: asking again in 60 s" \
  && ok "unknown, then known: one wait, then everything read once, the conflict compared, the time of the data after the wait" || { echo "$out"; no "wait: unknown then known"; }
waited UNKNOWN UNKNOWN MERGEABLE
out_has "exit 0 slept 60+60 states 3 lists 1 compared 0 note False" && ok "known after the second wait: read then, without the note" || { echo "$out"; no "wait: known after two"; }
waited UNKNOWN
out_has "exit 0 slept 60+60 states 3 lists 1 compared 0 note True rows 1 counted True read-after-wait True" \
  && ok "unknown throughout: two waits at most, then the page with the note" || { echo "$out"; no "wait: unknown throughout"; }
waited down
out_has "exit 0 slept 0 states 1 lists 1" && ok "the states unread: no wait, the page is still read" || { echo "$out"; no "wait: states unread"; }
FLAGS= waited UNKNOWN
out_has "exit 0 slept 0 states 0 lists 1 compared 0 note True" && ok "without --wait-mergeable: no wait and no request for the states, the note as before" || { echo "$out"; no "wait: not asked for"; }
echo "== rows from other tools"
ROWS="$REPO/tests/fixtures/dashboard/tracker.json"
out=$(cd "$T/brain" && km dashboard --as BOB --snapshot "$FIX" --rows "$ROWS" --out "$T/rows" 2>&1); code=$?
[ "$code" = 0 ] && grep -q "From tracker" "$T/rows/BOB.html" && grep -q "ABC-7 waits for a part" "$T/rows/BOB.html" \
  && ok "--rows FILE: a labelled section with the source's rows" || { echo "$out"; no "--rows ($code)"; }
out=$(cd "$T/brain" && CI=true km dashboard --as BOB --snapshot "$FIX" --rows "$ROWS" --out "$T/rows-ci" 2>&1); code=$?
[ "$code" = 0 ] && ! grep -q "From tracker" "$T/rows-ci/BOB.html" && grep -q "rows files from other tools are not read where CI is set" "$T/rows-ci/BOB.html" \
  && ok "with CI set, no rows file is read and a note says so" || { echo "$out"; no "rows under CI ($code)"; }
out=$(cd "$T/brain" && CI=true kmpy - "$FIX" "$ROWS" 2>&1 <<'PY'
import sys
from km import dashboard as d, dashboard_rows as rows
read, load = [], rows.load
rows.load = lambda p: read.append(p) or load(p)
sys.argv = ["km dashboard", "--as", "BOB", "--snapshot", sys.argv[1], "--rows", sys.argv[2], "--json"]
code = d.main()
print(f"exit {code}, {len(read)} rows files opened")
PY
)
out_has "exit 0, 0 rows files opened" && ok "with CI set, a --rows file is not even opened" || { echo "$out"; no "--rows opened under CI"; }
out=$(cd "$T/brain" && km dashboard --as BOB --snapshot "$FIX" --rows "$ROWS" --json 2>&1)
out_has '"origin": "source:tracker"' && out_has '"origin": "km"' && ok "--json tags each row with its origin" || no "--json origin"
printf '{not json' > "$T/bad.json"
out=$(cd "$T/brain" && km dashboard --as BOB --snapshot "$FIX" --rows "$T/bad.json" --rows "$T/missing.json" --out "$T/rows2" 2>&1); code=$?
[ "$code" = 0 ] && grep -q "Not checked: not valid JSON (bad.json)" "$T/rows2/BOB.html" && grep -q "Not checked: the file could not be read (missing.json)" "$T/rows2/BOB.html" \
  && ok "a broken or missing rows file: not checked with the reason, the page is still written" || { echo "$out"; no "broken rows ($code)"; }
mkdir -p "$T/brain/.git/km-dashboard-rows"
kmpy - "$T/brain/.git/km-dashboard-rows/tracker.json" <<'PY'
import datetime as dt, json, sys
now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
json.dump({"km_rows": 1, "source": "tracker", "generated_at": now, "complete": True,
           "rows": [{"id": "ABC-2", "for": "alice", "group": "turn", "line": "ABC-2 waits for your answer", "since": now}]},
          open(sys.argv[1], "w"))
PY
rm -f "$T/fake/calls"
out=$(cd "$T/brain" && PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/drop" --save "$T/saved.json" 2>&1); code=$?
[ "$code" = 0 ] && grep -q "ABC-2 waits for your answer" "$T/drop/ALI.html" && [ -z "$(git -C "$T/brain" status --porcelain)" ] \
  && ok "the drop folder in the git directory is read on a live run, nothing in the work tree" || { echo "$out"; no "drop folder ($code)"; }
! grep -q "tracker" "$T/fake/calls" && ok "a rows file adds no request" || no "rows file requests"
kmpy -c 'import json, sys; sys.exit(json.load(open(sys.argv[1])).get("maintainers_kind") != "logins")' "$T/saved.json" \
  && ok "without maintainers: in the schema, a live run saves its maintainers as logins (KM_MAINTAINERS)" || no "maintainers_kind of a live run"
rm -f "$T/fake/calls"
out=$(cd "$T/brain" && PATH="$T/bin:$PATH" KM_MAINTAINERS="dave, alice" km dashboard --as ALI --out "$T/edrop" --save "$T/esaved.json" 2>&1); code=$?
{ [ "$code" = 0 ] && ! grep -q "actions/variables" "$T/fake/calls" \
  && kmpy -c 'import json, sys; s = json.load(open(sys.argv[1])); sys.exit((s.get("maintainers_kind"), s.get("maintainers")) != ("logins", ["alice", "dave"]) or any("maintainers" in n for n in s["notes"]))' "$T/esaved.json"; } \
  && ok "KM_MAINTAINERS in the environment names the maintainers (logins), without the variables API a workflow token may not read" || { echo "$out"; no "KM_MAINTAINERS from the environment ($code)"; }
rm -f "$T/fake/calls"
out=$(cd "$T/brain" && PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/vdrop" --save "$T/vsaved.json" 2>&1)
grep -q "actions/variables/KM_MAINTAINERS" "$T/fake/calls" && ok "without it in the environment, the repository variable is read through the API" || no "variables API read ($out)"
for v in "" " "; do
  rm -f "$T/fake/calls"
  out=$(cd "$T/brain" && PATH="$T/bin:$PATH" KM_MAINTAINERS="$v" km dashboard --as ALI --out "$T/nvdrop" --save "$T/nvsaved.json" 2>&1)
  { grep -q "actions/variables/KM_MAINTAINERS" "$T/fake/calls" \
    && kmpy -c 'import json, sys; s = json.load(open(sys.argv[1])); sys.exit(s.get("maintainers") != [] or not any("who the maintainers are could not be read" in n for n in s["notes"]))' "$T/nvsaved.json"; } \
    && ok "KM_MAINTAINERS='$v' in the environment (an unset variable a workflow passes) counts as unset: read through the API, the note where that fails" || no "empty KM_MAINTAINERS ('$v': $out)"
done
git init -q "$T/mbrain" && git -C "$T/mbrain" remote add origin https://github.com/o/brain.git
printf 'maintainers: [DAV]\n' > "$T/mbrain/schema.local.yaml"
out=$(cd "$T/mbrain" && PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/mdrop" --save "$T/msaved.json" 2>&1); code=$?
[ "$code" = 0 ] && kmpy -c 'import json, sys; s = json.load(open(sys.argv[1])); sys.exit((s.get("maintainers_kind"), s.get("maintainers")) != ("initials", ["DAV"]))' "$T/msaved.json" \
  && ok "with maintainers: in the schema, a live run saves them as initials" || { echo "$out"; no "maintainers_kind initials of a live run ($code)"; }
# a frontmatter value that is a mapping with keys of mixed types (and one whose frontmatter YAML cannot
# build): --save still writes the snapshot
git init -q "$T/kbrain" && git -C "$T/kbrain" remote add origin https://github.com/o/brain.git
mkdir -p "$T/kbrain/plant"
printf -- '---\ntype: note\ntitle: K\nstatus: {a: 1, 1: x, 2026-01-01: d}\nowner: ALI\n---\nbody\n' > "$T/kbrain/plant/keys.md"
printf -- '---\ntype: note\ntitle: B\nstatus: review\nowner: !!bool maybe\n---\nbody\n' > "$T/kbrain/plant/bool.md"
git -C "$T/kbrain" add -A
out=$(cd "$T/kbrain" && PATH="$T/bin:$PATH" kmt dashboard --as ALI --out "$T/kdrop" --save "$T/ksaved.json" 2>&1); code=$?
[ "$code" = 0 ] && kmpy -c 'import json, sys; s = json.load(open(sys.argv[1])); sys.exit("plant/bool.md" not in json.dumps(s["notes"]))' "$T/ksaved.json" \
  && ok "--save writes a snapshot with a frontmatter mapping of mixed key types, and names a page whose frontmatter YAML cannot build" || { echo "$out"; no "save mixed keys ($code)"; }
rm "$T/brain/.git/km-dashboard-rows/tracker.json"
out=$(cd "$T/brain" && km dashboard --as ALI --snapshot "$T/saved.json" --out "$T/drop2" 2>&1); code=$?
[ "$code" = 0 ] && grep -q "ABC-2 waits for your answer" "$T/drop2/ALI.html" && cmp -s "$T/drop/ALI.html" "$T/drop2/ALI.html" \
  && ok "the snapshot keeps the rows: the same page again without the file" || { echo "$out"; no "rows in snapshot ($code)"; }
out=$(cd "$T/brain" && CI=true km dashboard --as ALI --snapshot "$T/saved.json" --out "$T/drop-ci" 2>&1); code=$?
[ "$code" = 0 ] && ! grep -q "ABC-2" "$T/drop-ci/ALI.html" && grep -q "not read where CI is set" "$T/drop-ci/ALI.html" \
  && ok "with CI set, a snapshot's saved rows are not shown either" || { echo "$out"; no "saved rows under CI ($code)"; }
kmpy - "$T/brain/.git/km-dashboard-rows/tracker.json" <<'PY'
import datetime as dt, json, sys
now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
json.dump({"km_rows": 1, "source": "tracker", "generated_at": now, "complete": True,
           "rows": [{"id": "ABC-3", "for": "alice", "group": "turn", "line": "ABC-3 from CI", "since": now}]},
          open(sys.argv[1], "w"))
PY
out=$(cd "$T/brain" && CI=true PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/live-ci" --save "$T/saved-ci.json" 2>&1); code=$?
[ "$code" = 0 ] && ! grep -q "ABC-3" "$T/live-ci/ALI.html" && kmpy -c 'import json, sys; sys.exit(json.load(open(sys.argv[1]))["sources"] != [])' "$T/saved-ci.json" \
  && ok "with CI set, a live run reads no drop folder and saves no rows" || { echo "$out"; no "live run under CI ($code)"; }
# a frontmatter value that is a mapping with keys of mixed types (and one whose frontmatter YAML cannot
# build): --save still writes the snapshot
git init -q "$T/kbrain" && git -C "$T/kbrain" remote add origin https://github.com/o/brain.git
mkdir -p "$T/kbrain/plant"
printf -- '---\ntype: note\ntitle: K\nstatus: {a: 1, 1: x, 2026-01-01: d}\nowner: ALI\n---\nbody\n' > "$T/kbrain/plant/keys.md"
printf -- '---\ntype: note\ntitle: B\nstatus: review\nowner: !!bool maybe\n---\nbody\n' > "$T/kbrain/plant/bool.md"
git -C "$T/kbrain" add -A
out=$(cd "$T/kbrain" && PATH="$T/bin:$PATH" kmt dashboard --as ALI --out "$T/kdrop" --save "$T/ksaved.json" 2>&1); code=$?
[ "$code" = 0 ] && kmpy -c 'import json, sys; s = json.load(open(sys.argv[1])); sys.exit("plant/bool.md" not in json.dumps(s["notes"]))' "$T/ksaved.json" \
  && ok "--save writes a snapshot with a frontmatter mapping of mixed key types, and names a page whose frontmatter YAML cannot build" || { echo "$out"; no "save mixed keys ($code)"; }
rm "$T/brain/.git/km-dashboard-rows/tracker.json"
out=$(cd "$T/brain" && km dashboard --as ALI --snapshot "$FIX" --out "$T/drop3" 2>&1)
! grep -q "From " "$T/drop3/ALI.html" && ok "no rows, no source section" || no "no rows"

echo "== D4: a page that calls a merged pull request open"
git init -q "$T/d4" && git -C "$T/d4" remote add origin https://github.com/o/brain.git && mkdir -p "$T/d4/notes"
printf -- '---\ntype: note\ntitle: Status\naudience: internal\nowner: ALI\nstatus: draft\n---\nPR #7 is still open. #8 offen. o/other#9 open. `#10 open`. #110 open.\n' > "$T/d4/notes/status.md"
printf -- '---\ntype: note\ntitle: Old\naudience: internal\nowner: ALI\nstatus: superseded\n---\n#11 open.\n' > "$T/d4/notes/old.md"
printf -- '---\ntype: note\ntitle: Nobody\naudience: internal\nstatus: draft\n---\n#12 open.\n' > "$T/d4/notes/nobody.md"
git -C "$T/d4" add notes/status.md notes/old.md notes/nobody.md
printf '{"data":{"repository":{"n7":{"__typename":"PullRequest","state":"MERGED"},"n8":null}},"errors":[{"type":"NOT_FOUND","path":["repository","n8"],"message":"Could not resolve to an issue or pull request with the number of 8."}]}' > "$T/fake/states.json"
rm -f "$T/fake/calls"
out=$(cd "$T/d4" && PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/d4out" --save "$T/d4.json" 2>&1); code=$?
[ "$code" = 0 ] && grep -q "Says #7 is open, but #7 was merged" "$T/d4out/ALI.html" && ! grep -q "#8 was" "$T/d4out/ALI.html" \
  && ok "D4: a page that calls a merged pull request open, read from GitHub; a number GitHub does not know raises nothing" || { echo "$out"; no "D4 live ($code)"; }
grep "issueOrPullRequest" "$T/fake/calls" | grep -q "n7:" && ! grep "issueOrPullRequest" "$T/fake/calls" | grep -qE "n(9|10|11|12|110):" \
  && [ "$(grep -c issueOrPullRequest "$T/fake/calls")" = 1 ] \
  && ok "... one request, and no lookup for another repository's number, one in code, an open pull request, or one on a superseded page or a page nobody owns" || { cat "$T/fake/calls"; no "D4 lookups"; }
rm -f "$T/fake/calls"
out=$(cd "$T/d4" && km dashboard --as ALI --snapshot "$T/d4.json" --out "$T/d4snap" 2>&1); code=$?
[ "$code" = 0 ] && grep -q "Says #7 is open, but #7 was merged" "$T/d4snap/ALI.html" && ! [ -e "$T/fake/calls" ] \
  && ok "... and the snapshot keeps the states: the same row without a request" || { echo "$out"; no "D4 from the snapshot ($code)"; }
rm "$T/fake/states.json"
out=$(cd "$T/d4" && PATH="$T/bin:$PATH" km dashboard --as ALI --out "$T/d4down" 2>&1); code=$?
[ "$code" = 0 ] && ! grep -q "Says #7" "$T/d4down/ALI.html" && grep -q "that pages call open still are could not be read" "$T/d4down/ALI.html" \
  && ok "... where the states cannot be read: no D4 row, a note says so" || { echo "$out"; no "D4 unread ($code)"; }

echo "== ticket links"
git init -q "$T/tk"
printf 'ticket_url: "https://tracker.example/browse/{key}"\nticket_prefixes: [ABC]\n' > "$T/tk/schema.local.yaml"
out=$(cd "$T/tk" && km validate 2>&1); code=$?
[ "$code" = 0 ] && ok "km validate accepts ticket links" || { echo "$out"; no "validate ticket links ($code)"; }
kmpy - "$FIX" "$T/tk-snap.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
next(p for p in s["prs"] if p["number"] == 101)["title"] = "ABC-77: Pump curve note"
json.dump(s, open(sys.argv[2], "w"))
PY
out=$(cd "$T/tk" && km dashboard --as ALI --snapshot "$T/tk-snap.json" --out "$T/tkout" 2>&1); code=$?
[ "$code" = 0 ] && grep -q 'href="https://tracker.example/browse/ABC-77">ABC-77<' "$T/tkout/ALI.html" \
  && ok "a key in a pull request title links to the ticket" || { echo "$out"; no "ticket link ($code)"; }
printf 'ticket_url: "http://tracker.example/{key}"\nticket_prefixes: [ABC]\n' > "$T/tk/schema.local.yaml"
out=$(cd "$T/tk" && km validate 2>&1); code=$?
[ "$code" != 0 ] && out_has "ticket_url must be an https address" && ok "km validate refuses a ticket template that is not https" || { echo "$out"; no "validate bad ticket ($code)"; }
printf 'ticket_url: "https://tracker.example/{key}"\nticket_prefixes: "ABC"\n' > "$T/tk/schema.local.yaml"
out=$(cd "$T/tk" && km dashboard --as ALI --snapshot "$FIX" --out "$T/tkbad" 2>&1); code=$?
[ "$code" = 1 ] && out_has "ticket_prefixes must be a list" && ! [ -e "$T/tkbad" ] && ok "km dashboard stops on bad ticket settings" || { echo "$out"; no "dashboard bad ticket ($code)"; }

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
out=$(cd "$T/brain" && km dashboard --as @zed --snapshot "$FIX" --out "$T/atz" 2>&1); code=$?
[ "$code" = 2 ] && out_has "initials never start with @ or team:" && ! [ -e "$T/atz" ] && ok "--as @zed is refused: initials never start with @" || { echo "$out"; no "--as @zed ($code)"; }
out=$(cd "$T/brain" && git config km.initials team:ops && km dashboard --snapshot "$FIX" --out "$T/atz" 2>&1); code=$?
git -C "$T/brain" config --unset km.initials
[ "$code" = 2 ] && out_has "git config km.initials team:ops" && ! [ -e "$T/atz" ] && ok "... and so is km.initials team:ops" || { echo "$out"; no "km.initials team:ops ($code)"; }
printf 'people:\n  zed: "@bob"\n' > "$T/atpeople.yaml"
out=$(cd "$T/team" && cp schema.local.yaml schema.keep && cp "$T/atpeople.yaml" schema.local.yaml && km validate 2>&1); code=$?
(cd "$T/team" && mv schema.keep schema.local.yaml)
[ "$code" != 0 ] && out_has "never start with @ or team:" && ok "km validate refuses initials @bob in the people map" || { echo "$out"; no "validate @ initials ($code)"; }
git init -q "$T/ini" && printf 'people:\n  bob: BOB\n  carol: CAR\n' > "$T/ini/schema.local.yaml" && git -C "$T/ini" config km.initials BOB
out=$(cd "$T/ini" && km dashboard --snapshot "$FIX" --json 2>&1); code=$?
[ "$code" = 0 ] && kmpy -c 'import json, sys; p = json.loads(sys.argv[1])
sys.exit(not (p["viewer"] == "alice" and not p["own_pages"] and not p["pages"]
              and any("km.initials BOB are the initials the people map gives bob, not alice" in n for n in p["notes"])))' "$out" \
  && ok "km.initials that the people map gives another login: no merge, the page is for the login, a note says why" || { echo "$out" | head -5; no "km.initials of another person ($code)"; }
git -C "$T/ini" config km.initials ALI
out=$(cd "$T/ini" && km dashboard --snapshot "$FIX" --json 2>&1)
kmpy -c 'import json, sys; p = json.loads(sys.argv[1]); sys.exit(not (p["viewer"] == "ALI" and p["own_pages"]))' "$out" \
  && ok "... and km.initials nobody else has still name the viewer" || no "km.initials of nobody else"
printf 'people: [alice]\n' > "$T/team/schema.local.yaml"
out=$(cd "$T/team" && km validate 2>&1); code=$?
[ "$code" != 0 ] && out_has "people must map" && ok "km validate refuses a people map that is no mapping" || { echo "$out"; no "validate bad map ($code)"; }
out=$(cd "$T/team" && km dashboard --as ALI --snapshot "$FIX" --out "$T/bad" 2>&1); code=$?
[ "$code" = 1 ] && out_has "people must map" && ! [ -e "$T/bad" ] && ok "km dashboard stops on a broken schema" || { echo "$out"; no "dashboard bad map ($code)"; }
summary dashboard_smoke
