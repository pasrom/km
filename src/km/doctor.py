"""Check that this computer is set up to work on a brain: `km doctor [--root DIR] [--offline]`.

Every expected value comes from the brain itself or from git's and Claude Code's own files, never
from km: the origin and the mounted brains (.gitmodules) it must reach, the km version it pins, and
the plugins its `.claude/settings.json` enables. For a brain on GitHub also gh's login, and for an
https origin that git pushes with it. One line per check; a failed one says how to fix
it. Network checks run without prompts and with a time limit, so a missing login fails instead of
hanging; --offline skips them. Exit 1 when a check failed.

Runs without PyYAML, so it works on a computer that is only half set up.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

from km import KM_REF
from km.paths import (ahead_behind, command, git, git_path, left_out, printable, repo_root, rev, sets_no_eol, skip_mount,
                      submodule_config)
from km.pins import read_pins, version_key, workflow_files
from km import remotes, runner
from km.remotes import (Upstream, find_upstream, first_line, gh, github_repo, no_login, no_network, remote,
                        resolve_url, shown)

UV_DOCS = "https://docs.astral.sh/uv/getting-started/installation/"
NETWORK_FIX = "check the network or VPN; --offline skips the network checks"
results: list[tuple[str, str, str]] = []


def report(status: str, what: str, fix: str = "") -> None:
    results.append((status, what, fix))


def as_dict(value) -> dict:
    """A JSON object, or {} for anything else a hand-edited file may hold there."""
    return value if isinstance(value, dict) else {}


def unreachable(name: str, url: str, err: str, also: str = "") -> None:
    """Report a remote that did not answer: offline, an unknown ssh host key, or no login / no access.
    `also` is a further way out of the last case."""
    first = first_line(err)
    if no_network(err):
        report("FAIL", f"{name}: {shown(url)} cannot be reached ({first})", NETWORK_FIX)
    elif "host key verification failed" in err.lower():
        report("FAIL", f"{name}: this computer does not know the host key of {shown(url)}",
               "connect once in a terminal (`git ls-remote` with that URL) and confirm the host key")
    else:
        report("FAIL", f"{name}: no access to {shown(url)} ({first})",
               "sign in to the host once (open the URL in a browser, or `git clone` it in a terminal "
               "and log in), and ask the owner for read access if that does not help" + also)


def check_identity(root: Path) -> None:
    missing = [k for k in ("user.name", "user.email") if not git("config", "--get", k, cwd=root).stdout.strip()]
    if missing:
        report("FAIL", f"git does not know your {' and '.join(k.split('.')[1] for k in missing)}",
               " and ".join(f'`git config --global {k} "..."`' for k in missing)
               + "; use the email address of your account on the git host")
    else:
        report("ok", "git knows your name and email")


def check_uv() -> None:
    """km runs through uv; without it, on a Python 3.11+ with PyYAML. Neither: no km command but this
    one starts."""
    if shutil.which("uv"):
        report("ok", "uv is installed")
        return
    local = Path.home() / ".local" / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    if local.is_file():
        report("FAIL", f"uv is installed in {local.parent} but that folder is not on the PATH",
               "close and reopen the app or terminal; if that does not help, add the folder to the PATH")
    elif importlib.util.find_spec("yaml") is None:
        report("FAIL", "uv is not installed, and this Python has no PyYAML: km cannot run", f"install uv: {UV_DOCS}")
    else:
        report("note", "uv is not installed; km runs on this Python and cannot run the km version a "
                       "brain pins when it differs", f"install uv: {UV_DOCS}")


def sha_of(listing: str, ref: str) -> str | None:
    """The commit `ls-remote` lists for `ref`, or None."""
    return next((sha for sha, _, name in (ln.partition("\t") for ln in listing.splitlines()) if name == ref), None)


def has(root: Path, theirs: str, mine: str) -> bool:
    """Whether `mine` has everything `theirs` has; a commit this clone never fetched counts as not."""
    return theirs == mine or ((r := ahead_behind(root, mine, theirs)) is not None and r[1] == 0)


def check_origin(root: Path, offline: bool) -> str:
    """Origin answers, and the checked-out branch has everything the brain's upstream has: origin
    itself, or, for a fork, the upstream brain (then the fork's default branch on the host is
    checked too). Returns the origin URL, "" when there is none: a note for a personal brain that is only
    on this computer (no remote, no workflow), a failure for any other."""
    url = git("remote", "get-url", "origin", cwd=root).stdout.strip()
    if not url and not workflow_files(root) and not git("remote", cwd=root).stdout.strip():
        report("note", "the brain has no remote: it is only on this computer",
               "nothing to do; for a copy elsewhere, `git remote add origin` with the URL of an empty private "
               "repository, then push")
        return ""
    if not url:
        report("FAIL", "the brain has no origin to pull from and push to",
               "clone the brain from its git host instead of copying the folder")
        return ""
    branch = git("symbolic-ref", "-q", "--short", "HEAD", cwd=root).stdout.strip()
    if offline:
        report("skip", f"origin {shown(url)} (offline)")
        return url
    up = find_upstream(root)
    code, out, err = remote("ls-remote", "origin", "HEAD", *({f"refs/heads/{b}" for b in (branch, up.branch) if b}), cwd=root)
    if code != 0:
        unreachable("origin", url, err)
        return url
    report("ok", f"origin {shown(url)} answers")
    if up.remote != "origin":
        check_upstream(root, up, branch, out)
        return url
    if not branch:
        report("skip", "up to date: no branch checked out")
        return url
    theirs = sha_of(out, f"refs/heads/{branch}")
    if theirs is None:
        report("skip", f"up to date: branch {branch} exists only here")
    elif has(root, theirs, rev(root, "HEAD")):
        report("ok", f"branch {branch} has everything origin has")
    else:                             # behind, or diverged: a rebase onto origin's branch fixes both
        report("FAIL", f"branch {branch} lacks changes that are on origin",
               f"ask Claude to update the brain (`km sync` on a clean {branch}), or `git pull --rebase origin {branch}`")
    return url


def check_upstream(root: Path, up: Upstream, branch: str, origin_refs: str) -> None:
    """There is an upstream beside origin: the checked-out branch, and for a fork its default branch
    on the host, against the upstream brain's default branch. `km sync` fast-forwards both where it can."""
    want = f"refs/heads/{up.branch}"
    code, out, err = remote("ls-remote", up.url, want, cwd=root)
    if code != 0:
        unreachable("upstream", up.url, err)
        return
    theirs = sha_of(out, want)
    if theirs is None:
        report("FAIL", f"upstream {shown(up.url)} has no branch {up.branch}",
               "`km sync` re-reads the default branch after a rename; otherwise ask the brain's maintainer which it is")
        return
    report("ok", f"upstream {shown(up.url)} answers")
    mine = sha_of(origin_refs, want)
    if up.fork is None:
        pass                          # origin is no fork gh knows of: its default branch is not km sync's to move
    elif mine is not None and has(root, theirs, mine):
        report("ok", f"your fork's {up.branch} has everything upstream has")
    else:
        report("FAIL", f"your fork's {up.branch} lacks changes that are on the upstream brain",
               "run `km sync` (or ask Claude to sync the brain): it updates the fork when that is a fast-forward")
    if not branch:
        report("skip", "up to date: no branch checked out")
    elif has(root, theirs, rev(root, "HEAD")):
        report("ok", f"branch {branch} has everything upstream has")
    elif branch == up.branch:
        report("FAIL", f"branch {branch} lacks changes that are on the upstream brain",
               f"run `km sync` (or ask Claude to sync the brain): it fast-forwards a clean {branch}")
    else:                             # a work branch starts from some commit and is behind by design: not a failure
        report("note", f"branch {branch} lacks changes that are on the upstream brain",
               f"run `km sync`, then rebase {branch} onto upstream's {up.branch} when you are ready")


def check_worktree(root: Path) -> None:
    changed = git("status", "--porcelain", "--ignore-submodules=all", cwd=root).stdout.splitlines()
    if changed:
        report("note", f"{len(changed)} changed or new file(s) not committed yet",
               "commit them, contribute them, or discard them; `git status` lists them")
    else:
        report("ok", "no uncommitted changes")


def check_submodules(root: Path, origin: str, offline: bool) -> None:
    """Each mount answers and is checked out. A brain may mount a repository some of its readers
    cannot read: one this computer leaves out (see left_out), or never initialised, is then a
    note, not a failure."""
    if not (root / ".gitmodules").is_file():
        return
    urls, paths = submodule_config(root, "url"), submodule_config(root, "path")
    if not urls:
        report("note", ".gitmodules lists no mounted brain git can read", "`git config -f .gitmodules --list` shows why")
    for name, url in urls.items():
        path = printable(paths.get(name, name))       # for the text; commands take the raw value, or none
        if chosen := left_out(root, name):            # this computer leaves it out: whether it answers does not matter
            report("note", f"mounted {path} is skipped here ({chosen})")
            continue
        # after `git submodule init` the brain's own config holds the URL in use, relative ones resolved
        own = git("config", "--get", f"submodule.{name}.url", cwd=root).stdout.strip()
        url = own or resolve_url(url, origin)
        code, err = None, ""
        if not offline and not url.startswith(("./", "../")):
            code, _, err = remote("ls-remote", url, "HEAD", cwd=root)
        there = (root / paths.get(name, name) / ".git").exists()
        if code not in (None, 0) and not own and not no_network(err) and not no_login(err):
            report("note", f"mounted {path} is not initialised here and {shown(url)} does not answer ({first_line(err)})",
                   "sign in to the host once if you have not (open the URL in a browser, or `git clone` it in a "
                   "terminal); if you need it, ask the brain's owner for read access; if not, leave it out here, "
                   f"so km sync does not try to check it out: {skip_mount(name)}")
        elif code not in (None, 0):
            unreachable(f"mounted {path}", url, err, f"; or, if you do not need it, leave it out on this computer: "
                        f"{skip_mount(name)} (`git submodule update --init` and km sync then skip it)")
        elif not there:
            report("note", f"mounted {path} is not checked out", command("git submodule update --init {path}",
                   path=paths.get(name, name)) or "check it out with `git submodule update --init`")
        elif code == 0:
            report("ok", f"mounted {path} answers")
        else:
            report("skip", f"mounted {path}" + (" (offline)" if offline else " (not checked: no origin to resolve its URL)"))


def config_dir() -> Path:
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(env).expanduser() if env else Path.home() / ".claude"


def load_json(path: Path) -> dict:
    try:
        return as_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def install_records(cfg: Path) -> dict:
    return as_dict(load_json(cfg / "plugins" / "installed_plugins.json").get("plugins"))


def check_km_version(root: Path) -> None:
    pins = read_pins(root)
    hook = pins.pop(".pre-commit-config.yaml", set())
    pinned = {p.version or str(p) for p in (set().union(*pins.values()) if pins else hook)}
    if not pinned:
        report("skip", f"km {KM_REF}: the brain pins no km version")
    elif pinned == {KM_REF}:
        report("ok", f"km {KM_REF} is the version the brain pins")
    elif all((version_key(v) or ()) > (version_key(KM_REF) or ()) for v in pinned):
        ids = sorted(p for p in install_records(config_dir()) if p.split("@")[0] == "km")
        how = f"`claude plugin update {ids[0]}`" if ids else "`/plugin` in Claude Code"
        report("FAIL", f"km {KM_REF} is older than the brain's {', '.join(sorted(map(str, pinned)))}",
               f"update the km plugin ({how}), then restart Claude; if no update is offered, "
               "ask the brain's maintainer")
    elif shutil.which("uv"):
        report("note", f"km {KM_REF}; the brain pins {', '.join(sorted(map(str, pinned)))}",
               "km runs the pinned version through uv; a maintainer moves the pins with `km upgrade`")
    else:
        report("note", f"km {KM_REF}; the brain pins {', '.join(sorted(map(str, pinned)))}, which km cannot "
                       "run without uv, so its results may differ from CI", f"install uv: {UV_DOCS}")


def installed(plugin: str, root: Path, cfg: Path) -> str | None:
    """Where the plugin is installed for this brain from: "user", "project" (a project the brain lies
    in), "synced" (by its organization, `<cfg>/plugins/synced/<bucket>/<name>[~gN]/`), or None."""
    entries = install_records(cfg).get(plugin, [])
    for e in entries if isinstance(entries, list) else [entries]:
        e = as_dict(e)
        project = e.get("projectPath")
        if e.get("scope", "user") == "user":
            return "user"
        if isinstance(project, str) and project and Path(project).resolve() in (root, *root.parents):
            return "project"
    name = plugin.split("@")[0]
    synced = cfg / "plugins" / "synced"
    if synced.is_dir() and any(d.is_dir() and d.name.split("~")[0] == name for d in synced.glob("*/*")):
        return "synced"
    return None

def check_plugins(root: Path) -> None:
    settings = load_json(root / ".claude" / "settings.json")
    wanted = [p for p, on in as_dict(settings.get("enabledPlugins")).items() if on is True]
    if not wanted:
        return
    cfg = config_dir()
    try:                                  # a list this computer has and can read; otherwise unknown
        known, listed = as_dict(json.loads((cfg / "plugins" / "known_marketplaces.json").read_text(encoding="utf-8"))), True
    except (OSError, ValueError):
        known, listed = {}, False
    extra = as_dict(settings.get("extraKnownMarketplaces"))
    for plugin in wanted:
        market = plugin.partition("@")[2]
        src = as_dict(as_dict(extra.get(market)).get("source"))
        where = src.get("repo") or src.get("url")     # not a "directory" source: a path on its author's computer
        add = f"`/plugin marketplace add {shown(where)}`" if isinstance(where, str) else None
        unknown = bool(market) and market not in known
        source = installed(plugin, root, cfg)
        if source in ("user", "project") and unknown and listed:
            # installed from a marketplace this computer no longer knows: it gets no updates
            report("FAIL", f"plugin {plugin} is installed, but its marketplace {market} is not registered: no updates arrive",
                   f"in Claude Code: {add or '`/plugin marketplace add` with its address'}")
        elif source:
            report("ok", f"plugin {plugin} is installed")
        else:
            then = f"{add}, then " if unknown and add else ""
            report("FAIL", f"plugin {plugin} is not installed", f"in Claude Code: {then}`/plugin install {plugin}`, "
                   "or add it in the Claude app under Customize, Plugins; then restart Claude")


def _hook_state(hook: Path) -> tuple[bool, bool]:
    """Whether `hook` is a git hook pre-commit wrote, and whether git can run it (git skips a hook it
    cannot execute)."""
    try:
        ours = any(m in hook.read_text(encoding="utf-8", errors="replace") for m in ("pre-commit.com", "pre_commit"))
    except OSError:
        return False, False
    return ours, os.name == "nt" or os.access(hook, os.X_OK)


def install_hook_types(config: str) -> list[str]:
    """The hook types `pre-commit install` writes for this config: its `default_install_hook_types`
    (a one-line or a block list, items quoted or not), pre-commit alone when it sets none."""
    m = re.search(r"(?m)^default_install_hook_types:[ \t]*(\[([^\]]*)\]|\n((?:[ \t]+-[^\n]*\n?)+))", config)
    if not m:
        return ["pre-commit"]
    items = m.group(2).split(",") if m.group(2) is not None else re.findall(r"(?m)^[ \t]+-[ \t]*(.*)$", m.group(3))
    return [t for t in (i.strip().strip("'\"") for i in items) if t]


def check_hook(root: Path) -> None:
    """The brain's pre-commit config does nothing until `pre-commit install` put it in git's hooks:
    then km validate (and in a team brain the refusal of a commit on main) never runs locally.
    `pre-commit install` writes one git hook per type in `default_install_hook_types` (pre-commit
    alone when unset; a team brain names pre-push too), so each of those is checked."""
    config = root / ".pre-commit-config.yaml"
    if not config.is_file():
        return
    hooks = git_path(root, "hooks")                                    # honours core.hooksPath
    for kind in install_hook_types(config.read_text(encoding="utf-8", errors="replace")):
        hook = hooks / kind
        ours, runnable = _hook_state(hook)
        if ours and runnable:
            report("ok", f"the {kind} hook is installed")
        elif ours:
            report("FAIL", f"the {kind} hook is there but not executable, so git skips it", f'`chmod +x "{hook}"`')
        elif git("config", "--get", "core.hooksPath", cwd=root).stdout.strip():
            report("FAIL", f"the {kind} hook is not installed, and git takes its hooks from core.hooksPath "
                           "(another hook manager), where `pre-commit install` refuses to write",
                   "run pre-commit from that hook manager, or `git config --unset core.hooksPath` (where it is set) "
                   "and then `pre-commit install`")
        else:
            how = "`pre-commit install`" if shutil.which("pre-commit") else "`uv tool install pre-commit`, then `pre-commit install`"
            what = "the brain's checks do not run when you commit" if kind == "pre-commit" else "nothing refuses a push to main locally"
            report("FAIL", f"the {kind} hook is not installed: {what}", f"{how} in the brain")


def check_line_endings(root: Path) -> None:
    """Text files in CRLF: without the brain's eol attribute, git writes them so where autocrlf is on
    (Git for Windows' default). Files the brain keeps in CRLF on purpose (eol=crlf, -text) do not count."""
    unset = sets_no_eol(root)
    autocrlf = git("config", "--type=bool", "--get", "core.autocrlf", cwd=root).stdout.strip() == "true"
    here, committed = [], []                       # CRLF only in this working tree / CRLF in the repo
    for rec in git("ls-files", "--eol", "-z", cwd=root).stdout.split("\0"):
        info, _, path = rec.partition("\t")
        if len(info.split()) < 2:
            continue
        index, tree, *attr = info.split()
        if "eol=crlf" in attr or "attr/-text" in attr:
            continue
        if index == "i/crlf":
            committed.append(path)
        elif tree == "w/crlf":
            here.append(path)
    if unset and autocrlf:
        report("FAIL", "the brain sets no line ending, so git on this computer writes text files in CRLF",
               "add `* text=auto eol=lf` to the brain's .gitattributes (`km upgrade` adds the file where it is missing)")
    elif committed:
        report("note", f"{len(committed)} file(s) are committed with CRLF line endings, e.g. {committed[0]}",
               ("add `* text=auto eol=lf` to .gitattributes, then " if unset else "")
               + "`git add --renormalize .` and commit")
    elif here:
        report("note", f"{len(here)} file(s) have CRLF line endings here, e.g. {here[0]}; a commit stores them as LF",
               "for LF here too, on a clean tree: `git rm -rq --cached .`, then `git reset -q --hard`")
    else:
        report("ok", "text files have LF line endings")

def ask(what: str, *args: str, status: str = "FAIL") -> tuple[int, str] | None:
    """gh, found on the PATH; None, reported, when it gave no answer in time: a slow or missing
    network, not a missing login or access."""
    code, out = gh(*args)
    if code == -1:
        report(status, f"gh gave no answer within {remotes.TIMEOUT:g} s {what}", NETWORK_FIX)
        return None
    return code, out


def credential_helpers(root: Path, url: str) -> list[str]:
    """The credential helpers git calls for `url`, in order: every `credential.helper` and
    `credential.<pattern>.helper` whose pattern matches (scheme, host in any case, port, a user if
    the pattern names one, a leading part of the path), in the order git reads its config; an empty
    value drops the ones before it. Host globs (`*.example.com`) are not matched."""
    target = urlsplit(url)
    helpers: list[str] = []
    out = git("config", "-z", "--get-regexp", r"^credential\..*helper$", cwd=root).stdout
    for key, _, value in (rec.partition("\n") for rec in out.split("\0") if rec):
        pattern = key[len("credential."):-len(".helper")]
        if pattern:
            p = urlsplit(pattern)
            path = p.path.rstrip("/")
            if (p.scheme.lower(), p.hostname, p.port) != (target.scheme.lower(), target.hostname, target.port) \
                    or (p.username and p.username != target.username) \
                    or (path and target.path != path and not target.path.startswith(path + "/")):
                continue
        if value.strip():
            helpers.append(value.strip())
        else:
            helpers.clear()
    return helpers


def check_git_login(root: Path, origin: str) -> None:
    """A push to an https URL on GitHub (origin's push URL) logs in through git's credential helpers
    for that URL; `gh auth setup-git` puts gh's login among them. Another helper may hold a GitHub
    login too, which km cannot tell, nor whether a login written into the URL is still valid. A push
    over ssh needs none. The URL is never printed: it may hold a token."""
    push = git("remote", "get-url", "--push", "origin", cwd=root).stdout.strip() or origin   # after pushurl, pushInsteadOf
    if not (github_repo(push) and push.lower().startswith("https://") and shutil.which("gh")):
        return
    if urlsplit(push).password:
        report("note", "git pushes to github.com with a login written into origin's URL; km cannot tell whether it is still valid",
               "`gh auth setup-git`, and origin's URL without the login, so git pushes with gh's login")
        return
    helpers = credential_helpers(root, push)
    fix = "`gh auth setup-git`, so git pushes with gh's login"
    if any("auth git-credential" in h for h in helpers):    # what `gh auth setup-git` writes, on Windows with gh's full path
        report("ok", "git pushes to github.com with gh's login")
    elif helpers:
        name = (helpers[0].lstrip("!").split() or ["a command"])[0]
        report("note", f"git pushes to github.com with its own login helper ({printable(name)}); "
                       "km cannot tell whether it holds your GitHub login", fix)
    else:
        report("FAIL", "git has no login for github.com: a push to the brain would ask for a password and fail", fix)


# Your forks with their parents, in one call: a fork can carry another name than its parent.
FORKS = ("query { viewer { repositories(isFork: true, first: 100, ownerAffiliations: OWNER) "
         "{ nodes { nameWithOwner parent { nameWithOwner } } } } }")


def check_github(origin: str, offline: bool) -> str | None:
    """On a GitHub brain, `/km pr`, a contribution and the search of open pull requests run through
    gh. Without push access to origin, a contribution goes through a fork. Returns the repository's
    owner/name when gh can see it."""
    repo = github_repo(origin)
    if not repo:
        return
    if not shutil.which("gh"):
        report("FAIL", "the GitHub CLI (gh) is not installed: pull requests and their search need it",
               "install it: https://cli.github.com, then `gh auth login`")
        return
    if offline:
        report("skip", "gh login and access (offline)")
        return
    if (res := ask("for the login", "api", "--hostname", "github.com", "user", "--jq", ".login")) is None:
        return
    code, login = res
    if code != 0 or not login:
        if (res := ask("for the login", "auth", "status", "--hostname", "github.com")) is None:
            return
        if res[0] != 0:
            report("FAIL", "gh is not signed in to github.com",
                   "`gh auth login` (choose github.com, HTTPS, and sign in in the browser)")
        else:
            report("FAIL", "gh is signed in but github.com did not answer", "check the network or VPN; --offline skips this")
        return
    report("ok", f"gh is signed in as {login}")
    if (res := ask(f"for {'/'.join(repo)}", "api", "--hostname", "github.com", f"repos/{'/'.join(repo)}",
                   "--jq", "[.permissions.push, .full_name] | @tsv")) is None:
        return
    code, out = res
    if code != 0:
        report("FAIL", f"gh cannot see {'/'.join(repo)} as {login}", "ask the brain's owner for read access")
        return
    push, _, full = out.partition("\t")           # full_name: the current name, after a rename or transfer
    if push == "true":
        report("ok", f"you can push branches to {full}")
        return full
    res = ask(f"for your forks of {full}", "api", "--hostname", "github.com", "graphql", "-f", f"query={FORKS}", "--jq",
              f'.data.viewer.repositories.nodes[] | select((.parent.nameWithOwner // "" | ascii_downcase) == '
              f'"{full.lower()}") | .nameWithOwner', status="note")
    if res and res[1]:
        report("ok", f"you contribute through your fork {res[1].split()[0]}")
    elif res:
        report("note", f"you can read {full} but not push to it, and have no fork of it yet",
               "a contribution creates one (`gh repo fork --remote=false`); nothing to do before then")
    return full


# an environment's deployment rules as names: a branch rule by its name, any other (a tag rule) with its type
BRANCH_RULES = '[.branch_policies[] | if .type == "branch" then .name else "\\(.type) \\(.name)" end] | join(" ")'


def check_environments(root: Path, repo: str) -> None:
    """A brain with mounts and the bump-mounted-pins workflow needs the environment that holds the
    workflow's app key, restricted to the default branch (the workflow's header says how to set it
    up); the automerge and signoff workflows' App keys, where those environments exist, the same. A note,
    since only a maintainer can fix it."""
    todo = [(name, if_missing) for name, if_missing, wanted in (
        ("mounted-pins", ("the mounted pins do not move",
                          "a maintainer sets it up as the top of .github/workflows/bump-mounted-pins.yml describes"),
         (root / ".gitmodules").is_file() and (root / ".github/workflows/bump-mounted-pins.yml").is_file()),
        ("automerge", None, (root / ".github/workflows/automerge.yml").is_file()),
        ("signoff", None, (root / ".github/workflows/signoff.yml").is_file())) if wanted]
    if not todo or (res := ask(f"for the default branch of {repo}", "api", "--hostname", "github.com",
                               f"repos/{repo}", "--jq", ".default_branch", status="note")) is None:
        return
    code, default = res
    if code != 0 or not default:
        report("note", f"gh could not read the default branch of {repo}: its environments are not checked")
        return
    for name, if_missing in todo:
        check_environment(repo, name, if_missing, default)


def check_environment(repo: str, name: str, if_missing: tuple[str, str] | None, default: str) -> None:
    """The environment NAME of REPO restricted to its DEFAULT branch alone (a branch rule, not a tag
    rule of that name); a missing one gets a note with IF_MISSING (what that means, the fix), or none
    where it is None (an optional one)."""
    env = f"repos/{repo}/environments/{name}"
    what = f"for the environment {name} of {repo}"
    if (res := ask(what, "api", "--hostname", "github.com", env, "--jq", '.deployment_branch_policy | if . == null '
                   'then "open" elif .custom_branch_policies then "custom" else "protected" end', status="note")) is None:
        return
    code, policy = res
    if code != 0:
        if if_missing:
            report("note", f"{repo} has no environment {name} (or gh cannot see it): {if_missing[0]}", if_missing[1])
        return
    names = ""
    if policy == "custom":                   # a second call only for a list of chosen branches
        if (res := ask(what, "api", "--hostname", "github.com", f"{env}/deployment-branch-policies", "--jq",
                       BRANCH_RULES, status="note")) is None:
            return
        names = res[1]
    if names == default:
        report("ok", f"{repo} has the environment {name}, restricted to the default branch {default}")
    else:
        what = {"open": "every branch", "protected": "every protected branch"}.get(policy, names or "no branch")
        report("note", f"the environment {name} of {repo} is open to {what}, not to the default branch {default} alone: "
                       f"a workflow pushed on such a branch can read the app key",
               f"Settings, Environments, {name}: deployment branches, selected branches, `{default}` only")


# km.init.TEAM's workflows, by name: km.init needs PyYAML, which km doctor runs without
TEAM_WORKFLOWS = ("ci", "staleness", "main-guard", "approve-fork-ci", "review-request-guide", "automerge", "signoff",
                  "signoff-review", "dashboard", "bump-mounted-pins")


def check_runner(root: Path) -> tuple[str, bool] | None:
    """The brain's runner (km.runner) beside km's team ci.yml (one that installs km through pasrom/km@):
    a failure for a setting km cannot use, a note for a team workflow that runs elsewhere or still reads
    the variable KM_RUNNER, and one naming a runner other than GitHub's, which a fork's pull request
    runs ci on. Returns the runner's label and whether a workflow still reads the variable, None where this
    is no such brain or the setting is unusable."""
    wf = root / ".github/workflows"
    texts = {f"{n}.yml": (wf / f"{n}.yml").read_text(encoding="utf-8", errors="replace")
             for n in TEAM_WORKFLOWS if (wf / f"{n}.yml").is_file()}
    if "pasrom/km@" not in texts.get("ci.yml", ""):
        return None
    try:
        yaml_load = importlib.import_module("yaml").safe_load if importlib.util.find_spec("yaml") else None
        label = runner.setting(root, yaml_load) or runner.DEFAULT    # as km upgrade reads it, where PyYAML is at hand
    except ValueError as e:
        report("FAIL", str(e), "set it to one runner label, or remove the line for ubuntu-latest")
        return None
    if reading := [n for n, t in texts.items() if runner.READS_VARIABLE.search(t)]:
        report("note", f"the runs-on line of {' and '.join(reading)} reads the variable KM_RUNNER, which GitHub does not "
                       f"pass to a fork's pull request run: that ci runs on {runner.DEFAULT}",
               "put the runner's label in schema.local.yaml as `runner: <label>` and run `km upgrade`")
    ci_on = sorted({printable(v) for v in runner.runs_on(texts["ci.yml"])} - {runner.DEFAULT, runner.OLD_EXPR, label})
    if elsewhere := [n for n, t in texts.items() if runner.labels(t) - {label} and not (n == "ci.yml" and ci_on)]:
        report("note", f"{' and '.join(elsewhere)} run{'s' * (len(elsewhere) == 1)} on another runner than the brain's, {label} "
                       f"(`runner:` in schema.local.yaml, else {runner.DEFAULT})",
               "run `km upgrade`; it leaves a workflow the brain changed, which takes a hand edit, and a label of ci.yml "
               "or staleness.yml without the setting, which takes the setting")
    isolated = "use ephemeral, isolated runners only, one job per fresh machine (km's README, \"Running on your own runners\")"
    if label != runner.DEFAULT:
        report("note", f"the team workflows run on the runner {label} (schema.local.yaml; bump-mounted-pins reads "
                       f"MOUNTED_PINS_RUNNER first): a fork's pull request runs ci on it too", isolated)
    if ci_on:
        report("note", f"ci.yml runs on {', '.join(ci_on)}, not on the brain's runner {label}: a fork's pull request "
                       f"runs ci there too", f"{isolated}; to move it to the brain's runner, set `runner:` and run `km upgrade`")
    return label, bool(reading)


def check_runner_variable(repo: str, label: str, reading: bool) -> None:
    """The variable KM_RUNNER of the repository, else of its organisation, as far as gh may read them: km
    reads it nowhere now, so a note says to move it into the setting, or to delete it once it is there and
    no workflow `reading` it is left.
    Unset or unreadable, nothing is said; a repository variable gh may not read is not stood in for by the
    organisation's."""
    for args in ((f"repos/{repo}/actions/variables/KM_RUNNER", "--jq", ".value"),
                 ("--paginate", f"repos/{repo}/actions/organization-variables",
                  "--jq", '.variables[] | select(.name == "KM_RUNNER") | .value')):
        if (res := ask(f"for the variable KM_RUNNER of {repo}", "api", "--hostname", "github.com", *args,
                       status="note")) is None:
            return
        if res[0] == 0 and (old := printable(res[1].strip())):
            break
        if res[0] != 0 and "Not Found" not in res[1]:
            return                                    # not readable (a 403): the organisation's would mislead
    else:
        return
    report("note", f"the variable KM_RUNNER names the runner {old}, but km reads it nowhere now "
                   f"(GitHub does not pass it to a fork's pull request run); the brain's runner is {label}",
           ("run `km upgrade`, then delete the variable" if reading else "delete the variable") if old == label else
           f"set `runner: {_label_or(old)}` in schema.local.yaml, run `km upgrade`, then delete the variable")


def _label_or(value: str) -> str:
    """`value` where the runner setting takes it, else what to write instead."""
    try:
        return runner.check(value)
    except ValueError:
        return "<one label>"


def main() -> int:
    ap = argparse.ArgumentParser(prog="km doctor", description="check that this computer is set up to work on a brain")
    ap.add_argument("--offline", action="store_true", help="skip the checks that need the network")
    args = ap.parse_args()
    root = repo_root()
    print(f"km doctor: {root}")
    if not shutil.which("git"):
        report("FAIL", "git is not installed", "install git: https://git-scm.com/downloads")
    elif git("rev-parse", "--is-inside-work-tree", cwd=root).stdout.strip() != "true":
        report("FAIL", f"{root} is not a git repository", "clone the brain with git and run km doctor inside it")
    else:
        check_identity(root)
        origin = check_origin(root, args.offline)
        check_worktree(root)
        check_submodules(root, origin, args.offline)
        check_hook(root)
        check_line_endings(root)
        ran = check_runner(root)
        if repo := check_github(origin, args.offline):
            check_environments(root, repo)
            if ran:
                check_runner_variable(repo, *ran)
        check_git_login(root, origin)
        check_km_version(root)
        check_plugins(root)
    check_uv()
    for status, what, fix in results:
        print(f"  {status:<5} {what}")
        if fix and status != "ok":
            print(f"        fix: {fix}")
    failed = sum(status == "FAIL" for status, _, _ in results)
    print(f"{failed} problem(s) to fix." if failed else "Everything needed is set up.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
