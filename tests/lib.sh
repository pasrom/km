# Sourced by the smoke tests: `km` from this checkout, and pass/fail bookkeeping.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && { pwd -W 2>/dev/null || pwd; })"   # -W: a path Python on Windows reads
SEP=":"; pwd -W >/dev/null 2>&1 && SEP=";"                                            # PYTHONPATH's separator
PY="${PYTHON:-python3}"
G=(-c user.name=t -c user.email=t@t -c commit.gpgsign=false -c protocol.file.allow=always)   # git options for a test repo
# Any read, write or subprocess call in km that relies on the system's default encoding fails the
# tests: on Windows that default is cp1252, not UTF-8.
km(){ PYTHONWARNDEFAULTENCODING=1 PYTHONWARNINGS=error::EncodingWarning \
      PYTHONPATH="$REPO/src${PYTHONPATH:+$SEP$PYTHONPATH}" "$PY" -P -m km "$@"; }
pass=0; fail=0
ok(){ echo "  ok:   $1"; pass=$((pass+1)); }
no(){ echo "  FAIL: $1"; fail=$((fail+1)); }
summary(){ echo "$1: $pass passed, $fail failed"; [ "$fail" -eq 0 ]; }
kmpy(){ PYTHONPATH="$REPO/src${PYTHONPATH:+$SEP$PYTHONPATH}" "$PY" "$@"; }
out_has(){ LC_ALL=C grep -aq "$1" <<< "$out"; }   # $out may be in a non-UTF-8 encoding: match bytes
# A stand-in for the km repository with release tags, for `km init`/`km upgrade`, which pin a
# release by its commit: v0.9.0 (lightweight) and this km's version (annotated, as releases may be).
fake_km_remote(){
  local d="$1"
  git init -q "$d" && git -C "$d" "${G[@]}" commit -q --allow-empty -m one && git -C "$d" tag v0.9.0
  git -C "$d" "${G[@]}" commit -q --allow-empty -m two && git -C "$d" "${G[@]}" tag -a -m release "v$(km --version)"
}
# repin OLD_SHA OLD_VERSION NEW_SHA NEW_VERSION FILE...: rewrite a km pin in both formats (see km.pins)
repin(){ local f; for f in "${@:5}"; do sed -i.bak "s|$1 # $2|$3 # $4|; s|$1  # frozen: $2|$3  # frozen: $4|" "$f" && rm -f "$f.bak"; done; }
# windows_like "K=V ...": whether that environment behaves like Windows: file names in UTF-8,
# everything else in a code page (cp1252 there). macOS has such locales; on Linux a non-UTF-8 locale
# makes file names non-UTF-8 as well, which Windows never does.
windows_like(){ with_env "$1" "$PY" -c 'import locale, sys
sys.exit(sys.getfilesystemencoding() != "utf-8" or "utf" in locale.getpreferredencoding(False).lower())' 2>/dev/null; }
# with_env "K=V K=V" CMD...: run CMD (a shell function too) with those exported and UTF-8 mode off
with_env(){ ( export $1 PYTHONUTF8=0; "${@:2}" ) }
# kmt ARGS...: km ARGS in a child process killed with its own children after 20 s (exit 124, "hang"
# printed): a crafted frontmatter must never hang a command
kmt(){ PYTHONWARNDEFAULTENCODING=1 PYTHONWARNINGS=error::EncodingWarning kmpy -c 'import os, signal, subprocess, sys
p = subprocess.Popen([sys.executable, "-P", "-m", "km", *sys.argv[1:]], start_new_session=os.name != "nt")
try:
    sys.exit(p.wait(timeout=20))
except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL) if os.name != "nt" else p.kill()
    print("hang"); sys.exit(124)' "$@"; }
# alias_bomb: a YAML block list (indented by two) of nested aliases, ten references a level: it parses at
# once, but a field holding it expands to 10^12 entries when turned into text
alias_bomb(){ local i s="  - &a0 [x]\n"; for i in $(seq 1 12); do s+="  - &a$i [$(printf "*a$((i - 1)), %.0s" {1..9})*a$((i - 1))]\n"; done; printf '%s' "$s"; }
