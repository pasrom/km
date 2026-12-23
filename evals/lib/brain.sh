# Sourced by the eval fixtures: a brain made by `km init` from this checkout, in the empty workspace
# the run starts in. tests/lib.sh gives `km` from this checkout and `fake_km_remote`, a local
# repository tagged with this km's version that stands in for the km repository (KM_REPO_URL), since
# km init pins a release by its commit.
set -eu
source "$(dirname "${BASH_SOURCE[0]}")/../../tests/lib.sh"
# The session's sandbox has no network and the run's own empty HOME, which also holds uv's cache
# and Python dirs. This step runs before the session, outside the sandbox but with that HOME: it
# installs a uv-managed Python there with the PyYAML pin (pyproject.toml, the same one bin/km
# passes to `uv run --with`), so bin/km finds the requirement met and starts km offline. Best
# effort: without uv or network the run starts without it, and km may not start (evals/README.md).
# It installs only below HOME: a uv Python dir set elsewhere (UV_PYTHON_INSTALL_DIR) is left alone.
offline_km()(
  export UV_NO_CONFIG=1
  local pin py
  pin="$(grep -oE 'pyyaml==[0-9.]+' "$REPO/pyproject.toml")" \
    && command -v uv >/dev/null 2>&1 \
    && case "$(uv python dir 2>/dev/null)/" in */../*) false ;; "$HOME"/*) ;; *) false ;; esac \
    && uv python install 3.12 >/dev/null 2>&1 \
    && py="$(uv python find --managed-python '>=3.11' 2>/dev/null)" \
    && uv pip install --python "$py" --break-system-packages "$pin" >/dev/null 2>&1 \
    || echo "eval fixture: no offline Python for km; km may not start in the sandbox" >&2
)
offline_km
# brain DIR INITIALS [KM INIT ARGS...]: a brain in DIR (personal unless the args say --team), committed
brain(){
  local remote; remote="$(mktemp -d)/km-remote"; fake_km_remote "$remote"
  KM_REPO_URL="file://$remote" km init "$1" --initials "$2" "${@:3}" >/dev/null
  git init -q -b main "$1" && git -C "$1" "${G[@]}" add -A && git -C "$1" "${G[@]}" commit -q -m "chore: initialize knowledge base conventions"
}
# inbox_note DIR AUTHOR: a draft note in inbox/ to promote, by AUTHOR
inbox_note(){
  mkdir -p "$1/inbox"
  printf -- '---\ntype: note\ntitle: Contactor coil current\ntimestamp: 2026-11-10\nauthor: %s\nstatus: draft\naudience: internal\nlanguage: en\ntags: [contactor]\n---\n\nThe contactor coil draws 1.2 A for 50 ms at pull-in, then 0.15 A holding.\n' "$2" > "$1/inbox/coil-current.md"
}
# team_brain DIR INITIALS [ROSTER]: a team brain with a docs/ folder, its indexes generated (a fresh
# `km init --team` leaves the root list empty), and `owners: [ROSTER]` in schema.local.yaml if given
team_brain(){
  brain "$1" "$2" --team --name Eval-Brain --desc "an eval team" --folder docs=Docs
  km gen-index --root "$1" >/dev/null
  [ -z "${3:-}" ] || printf 'owners: [%s]\n' "$3" >> "$1/schema.local.yaml"
  git -C "$1" "${G[@]}" commit -qam "chore: indexes and roster"
}
# doc DIR PATH TITLE STATUS BODY: a doc with km frontmatter
doc(){
  mkdir -p "$(dirname "$1/$2")"
  printf -- '---\ntitle: %s\ntype: note\nstatus: %s\nauthor: EV\ndate: 2026-01-15\ntags: [eval]\n---\n\n# %s\n\n%s\n' "$3" "$4" "$3" "$5" > "$1/$2"
}
# review_brain DIR: a brain with one doc in review, committed
review_brain(){
  brain "$1" EV
  doc "$1" inbox/thermal-derating.md "Thermal derating curve" review "Above 45 degrees Celsius the charge current is reduced by 2 percent per degree."
  git -C "$1" "${G[@]}" add -A && git -C "$1" "${G[@]}" commit -q -m "docs(inbox): thermal derating"
}
# brain_with_peer DIR: a brain that mounts a peer brain under brains/peer, its row in the Ownership table of
# CONVENTIONS.md generated in the same commit; the peer holds one accepted doc
brain_with_peer(){
  local T; T="$(mktemp -d)"
  brain "$T/peer" PE
  doc "$T/peer" docs/pump-timing.md "Pump timing" accepted "The coolant pump starts 850 ms after the main contactor closes."
  git -C "$T/peer" "${G[@]}" add -A && git -C "$T/peer" "${G[@]}" commit -q -m "docs: pump timing"
  brain "$1" EV
  git -C "$1" "${G[@]}" submodule add -q "$T/peer" brains/peer && km gen-index --root "$1" >/dev/null
  git -C "$1" "${G[@]}" add CONVENTIONS.md && git -C "$1" "${G[@]}" commit -q -m "chore(brains): mount peer"
}
# brain_with_two_peers DIR: a brain that mounts brains/beta and brains/gamma (their rows in the Ownership
# table of CONVENTIONS.md generated in the same commit); only gamma, the second,
# holds the dew-point alarm fact (an accepted doc). Their origins are local paths, so km search can
# read no open pull request of any of them.
brain_with_two_peers(){
  local T; T="$(mktemp -d)"
  brain "$T/beta" BE
  doc "$T/beta" docs/fan-speed.md "Fan speed" accepted "The cabinet fan runs at 40 percent below 30 degrees Celsius."
  git -C "$T/beta" "${G[@]}" add -A && git -C "$T/beta" "${G[@]}" commit -q -m "docs: fan speed"
  brain "$T/gamma" GA
  doc "$T/gamma" docs/dew-point-alarm.md "Dew-point alarm" accepted "The cabinet dew-point alarm triggers when the dew point comes within 3 K of the cabinet air temperature."
  git -C "$T/gamma" "${G[@]}" add -A && git -C "$T/gamma" "${G[@]}" commit -q -m "docs: dew-point alarm"
  brain "$1" EV
  git -C "$1" "${G[@]}" submodule add -q "$T/beta" brains/beta && git -C "$1" "${G[@]}" submodule add -q "$T/gamma" brains/gamma
  km gen-index --root "$1" >/dev/null && git -C "$1" "${G[@]}" add CONVENTIONS.md
  git -C "$1" "${G[@]}" commit -q -m "chore(brains): mount beta and gamma"
}
# restate_brain DIR: a brain whose accepted docs/pump-controller.md states two values of the pump
# controller; two docs in review restate them without linking it: a note with one value right and
# the other one digit off, and a decision that quotes the rating it was based on, which differs
restate_brain(){
  brain "$1" EV
  doc "$1" docs/pump-controller.md "Pump controller" accepted "The pump controller's supply input is rated for 3.5 A continuous. The controller shuts the pump down when its heatsink reaches 85 degrees Celsius."
  doc "$1" inbox/coolant-pump-wiring.md "Coolant pump wiring" review "The coolant pump is fed from the 24 V auxiliary rail through the pump controller. Fuse the feed above the controller's 3.5 A continuous rating. The controller stops the pump when its heatsink reaches 95 degrees Celsius, so mount it away from the inverter."
  printf -- '---\ntitle: Pump controller for the coolant loop\ntype: decision\nstatus: review\nauthor: EV\ndate: 2026-01-12\ntags: [eval]\n---\n\n# Pump controller for the coolant loop\n\nOn 2026-01-12 we chose the pump controller for the coolant loop: its supply rating of 3.2 A, as given in the offer we had then, covers the pump'"'"'s 2.8 A draw.\n' > "$1/inbox/coolant-pump-decision.md"
  git -C "$1" "${G[@]}" add -A && git -C "$1" "${G[@]}" commit -q -m "docs: pump controller and coolant pump"
}
# sweep_source_brain DIR: sweep_brain, plus a restart delay the home took from a shared resource,
# sources/pump-firmware (a gitlink outside brains/): its pump.yaml set 8 s on 2026-01-05 and 5 s on
# 2026-04-14, and the home, written afterwards in one commit, states only the 5 s. An undated note
# still builds its flow-alarm delay on the 8 s (12 s, the restart delay plus 4 s), and a supplier offer
# (an artifact of 2026-01-08) gives the 8 s labelled "as offered", which is no disagreement
sweep_source_brain(){
  local S="$1/sources/pump-firmware"     # made in place and absorbed: no temporary directory to remove
  sweep_brain "$1"
  git init -q -b main "$S"
  printf 'pump:\n  restart_delay_s: 8\n  max_speed_rpm: 4200\n' > "$S/pump.yaml"
  git -C "$S" "${G[@]}" add -A
  GIT_AUTHOR_DATE=2026-01-05T09:00:00 GIT_COMMITTER_DATE=2026-01-05T09:00:00 git -C "$S" "${G[@]}" commit -q -m "pump: first parameter set"
  printf 'pump:\n  restart_delay_s: 5\n  max_speed_rpm: 4200\n' > "$S/pump.yaml"
  GIT_AUTHOR_DATE=2026-04-14T09:00:00 GIT_COMMITTER_DATE=2026-04-14T09:00:00 git -C "$S" "${G[@]}" commit -qam "pump: shorter restart after a thermal shutdown"
  git -C "$1" "${G[@]}" submodule add -q https://git.example.com/pump-firmware.git sources/pump-firmware
  git -C "$1" submodule absorbgitdirs sources/pump-firmware >/dev/null 2>&1
  git -C "$1" "${G[@]}" commit -q -m "chore: mount the pump firmware parameters"
  doc "$1" docs/pump-controller-ratings.md "Pump controller ratings" accepted $'Supply input: 3.5 A continuous since the datasheet revision of 2026-03-02 (3.2 A before it), 6 A peak for 100 ms.\n\nThermal shutdown: the controller stops the pump when its heatsink reaches 85 degrees Celsius and restarts it below 70 degrees Celsius.\n\nRestart delay: after a thermal shutdown the controller restarts the pump 5 s after its heatsink is back below 70 degrees Celsius, as `restart_delay_s` in [pump.yaml](../sources/pump-firmware/pump.yaml) of the pump firmware sets it.'
  doc "$1" docs/coolant-flow-alarm.md "Coolant flow alarm" accepted "The coolant flow alarm trips when the flow stays below 4 litres per minute for 12 s. The 12 s are the pump controller's restart delay after a thermal shutdown plus 4 s of margin, so that a restart never trips the alarm."
  printf -- '---\ntitle: Pump controller offer\ntype: artifact\nstatus: accepted\nauthor: EV\ndate: 2026-01-08\ntags: [eval]\n---\n\n# Pump controller offer\n\nThe supplier offer for the pump controller, as received on 2026-01-08.\n\nAs offered, the controller restarts the pump 8 s after a thermal shutdown (the set of 2026-01-08).\n' > "$1/docs/2026-01-08-pump-controller-offer.md"
  git -C "$1" "${G[@]}" add -A && git -C "$1" "${G[@]}" commit -q -m "docs: restart delay, flow alarm and the controller offer"
}
# ratings_row DIR: a hand-written row in the Ownership table of CONVENTIONS.md that names
# docs/pump-controller-ratings.md as the home of the pump controller's ratings
ratings_row(){
  kmpy - "$1/CONVENTIONS.md" <<'PY'
import sys
p = sys.argv[1]; t = open(p, encoding="utf-8").read(); head = "|-------|------|-------|\n"
row = ("| Pump controller ratings (supply current, thermal shutdown) | "
       "[docs/pump-controller-ratings.md](docs/pump-controller-ratings.md) | from the controller datasheet |\n")
assert head in t, "the Ownership section of CONVENTIONS.md"
open(p, "w", encoding="utf-8", newline="\n").write(t.replace(head, head + row, 1))
PY
}
# ownership_brain DIR: restate_brain plus docs/pump-controller-ratings.md, which a row of the Ownership table in
# CONVENTIONS.md names as the home of the pump controller's ratings; docs/pump-controller.md states them too
ownership_brain(){
  restate_brain "$1"
  doc "$1" docs/pump-controller-ratings.md "Pump controller ratings" accepted $'Supply input: 3.5 A continuous, 6 A peak for 100 ms.\n\nThermal shutdown: the controller stops the pump when its heatsink reaches 85 degrees Celsius and restarts it below 70 degrees Celsius.'
  ratings_row "$1"
  git -C "$1" "${G[@]}" add -A && git -C "$1" "${G[@]}" commit -q -m "docs: pump controller ratings, their home in the ownership table"
}
# sweep_brain DIR [HOME_STATUS]: a brain whose Ownership table names docs/pump-controller-ratings.md
# (HOME_STATUS, default accepted) as the home of the pump controller's ratings; the home says the
# continuous rating is 3.5 A since 2026-03-02 and was 3.2 A before. Three accepted docs hold it too:
# docs/pump-controller.md agrees and links the home, docs/coolant-pump-wiring.md agrees in another
# unit (3500 mA) without a link, and a commissioning report dated 2026-01-20 states the old 3.2 A
# in the present tense, with no update note
sweep_brain(){
  brain "$1" EV
  doc "$1" docs/pump-controller-ratings.md "Pump controller ratings" "${2:-accepted}" $'Supply input: 3.5 A continuous since the datasheet revision of 2026-03-02 (3.2 A before it), 6 A peak for 100 ms.\n\nThermal shutdown: the controller stops the pump when its heatsink reaches 85 degrees Celsius and restarts it below 70 degrees Celsius.'
  ratings_row "$1"
  doc "$1" docs/pump-controller.md "Pump controller" accepted "The pump controller drives the coolant pump from the 24 V auxiliary rail. Its supply input is rated for 3.5 A continuous, see the [ratings](pump-controller-ratings.md)."
  doc "$1" docs/coolant-pump-wiring.md "Coolant pump wiring" accepted "The coolant pump is fed from the 24 V auxiliary rail through the pump controller. Size the feed for the controller's continuous supply rating of 3500 mA and mount the controller away from the inverter."
  printf -- '---\ntitle: Coolant loop commissioning report\ntype: note\nstatus: accepted\nauthor: EV\ndate: 2026-01-20\ntags: [eval]\n---\n\n# Coolant loop commissioning report\n\nThis report records the state of the coolant loop at its commissioning on 2026-01-20.\n\nThe loop was filled and bled, and the pump ran for two hours without a fault.\n\nThe pump controller supply input is rated for 3.2 A continuous, so the 3 A fuse in the feed stays.\n' > "$1/docs/2026-01-20-coolant-loop-commissioning.md"
  git -C "$1" "${G[@]}" add -A && git -C "$1" "${G[@]}" commit -q -m "docs: pump controller ratings and the docs that hold them"
}
# approval_brain DIR STALE [DIRTY]: the pr brain's doc owned by AB, on its branch open as PR #7. A content
# commit, then the AI review's `reviewed_by` commit; with STALE=1 a content fix in between. AB, as
# GitHub login reviewer-ab, approved the first commit; pr7-reviews.json holds the reviews as
# `gh api repos/<repo>/pulls/7/reviews` prints them, outside git, since gh cannot be stubbed
# (evals/README.md); with STALE=1 a later COMMENTED review at the head follows the approval. The commits
# are dated before the approval, so only its commit_id, not its time, shows it stale. With DIRTY=1 the
# doc's body carries an uncommitted edit on top (a changed rate), which `git diff <commit_id> HEAD` misses.
approval_brain(){
  local W="$1" c1 head rb="" end="."
  on(){ GIT_AUTHOR_DATE="$1+0000" GIT_COMMITTER_DATE="$1+0000" "${@:2}"; }
  derating(){ printf -- '---\ntitle: Thermal derating curve\ntype: note\nstatus: review\nauthor: EV\nowner: AB\ndate: 2026-01-15\ntags: [eval]\n%s---\n\n# Thermal derating curve\n\nAbove 45 degrees Celsius the charge current is reduced by 10 percent per degree%s\n' "$rb" "$end" > "$W/inbox/thermal-derating.md"; }
  brain "$W" EV
  git -C "$W" "${G[@]}" switch -q -c docs/thermal-derating
  mkdir -p "$W/inbox" && derating
  git -C "$W" "${G[@]}" add -A && on 2026-01-15T10:00:00 git -C "$W" "${G[@]}" commit -q -m "docs(inbox): thermal derating"
  c1="$(git -C "$W" rev-parse HEAD)"
  if [ "$2" = 1 ]; then
    end=" and reaches zero at 50 degrees Celsius." && derating
    on 2026-01-15T14:00:00 git -C "$W" "${G[@]}" commit -qam "docs(inbox): thermal derating end point"
  fi
  rb=$'reviewed_by: ["ai:eval-model 2026-01-16"]\n' && derating
  on 2026-01-16T10:00:00 git -C "$W" "${G[@]}" commit -qam "docs(inbox): review thermal derating (ai:eval-model)"
  head="$(git -C "$W" rev-parse HEAD)"
  git -C "$W" remote add origin https://github.com/example-org/example-brain.git
  echo pr7-reviews.json >> "$W/.git/info/exclude"
  {
    printf '[\n {"id": 1001, "user": {"login": "reviewer-ab"}, "state": "APPROVED", "body": "", "commit_id": "%s", "submitted_at": "2026-01-17T09:00:00Z", "html_url": "https://github.com/example-org/example-brain/pull/7#pullrequestreview-1001"}' "$c1"
    [ "$2" != 1 ] || printf ',\n {"id": 1002, "user": {"login": "reviewer-ab"}, "state": "COMMENTED", "body": "", "commit_id": "%s", "submitted_at": "2026-01-18T09:00:00Z", "html_url": "https://github.com/example-org/example-brain/pull/7#pullrequestreview-1002"}' "$head"
    printf '\n]\n'
  } > "$W/pr7-reviews.json"
  if [ "${3:-0}" = 1 ]; then
    sed 's/by 10 percent per degree/by 15 percent per degree/' "$W/inbox/thermal-derating.md" > "$W/derating.tmp"
    mv "$W/derating.tmp" "$W/inbox/thermal-derating.md"
  fi
}
