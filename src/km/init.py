"""Create a brain from km's templates. km itself is not copied in: the brain pins a km release by
its commit (see km.pins) and runs `km` from there. The release is this km's own, or --pin VERSION.

  km init DIR --initials XX [--folder DIR=PURPOSE ...]
      A personal brain: CONVENTIONS.md, CLAUDE.md (kept if present), inbox/, schema.local.yaml,
      the pre-commit hook and a .gitattributes for LF (kept if present). Refuses a repo that already
      has a CONVENTIONS.md.

  km init DIR --team --name NAME --desc TEXT --initials XX --folder DIR=PURPOSE [--folder ...]
              [--rule TEXT ...] [--profile SLUG] [--runner LABEL]
      A team brain: also the root and folder indexes, README, .gitignore, its workflows (ci,
      staleness, main-guard, approve-fork-ci, review-request-guide, automerge (off until KM_AUTOMERGE=1),
      signoff with signoff-review (off until KM_SIGNOFF_APP_ID is set), dashboard (off until
      KM_DASHBOARD=1), bump-mounted-pins with its script), a Dependabot
      config, and the pre-commit hooks that refuse a commit or push on main and regenerate the
      indexes (km-gen-index, when the pinned km has it). --runner sets `runner:` in
      schema.local.yaml, the runner every workflow job runs on (see km.runner). Refuses to run if any
      file it would write already exists.

Both render and check everything before writing anything, and refuse a release whose commit
cannot be looked up (not released yet, or no network). Files only: git add, the first
`km gen-index` and the commit are left to the caller.
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

import yaml

from km import KM_REF, runner
from km.paths import TEMPLATES, sets_no_eol, write_text
from km.pins import ITEM, KM_REPO_LINE, km_entries, pin_target, resolve, version_key

PERSONAL = {                          # template -> path in the brain (repo-owned after init)
    "CONVENTIONS.template.md": "CONVENTIONS.md",
    "CLAUDE.template.md": "CLAUDE.md",
    "schema.local.template.yaml": "schema.local.yaml",
    "_index.inbox.template.md": "inbox/_index.md",
    "pre-commit-config.template.yaml": ".pre-commit-config.yaml",
}
TEAM = {
    "team/CONVENTIONS.team.template.md": "CONVENTIONS.md",
    "team/CLAUDE.team.template.md": "CLAUDE.md",
    "team/README.team.template.md": "README.md",
    "team/schema.local.team.template.yaml": "schema.local.yaml",
    "team/_index.root.template.md": "_index.md",
    "team/gitignore.template": ".gitignore",
    "team/ci.yml": ".github/workflows/ci.yml",
    "team/staleness.yml": ".github/workflows/staleness.yml",
    "team/main-guard.yml": ".github/workflows/main-guard.yml",
    "team/approve-fork-ci.yml": ".github/workflows/approve-fork-ci.yml",
    "team/review-request-guide.yml": ".github/workflows/review-request-guide.yml",
    "team/automerge.yml": ".github/workflows/automerge.yml",
    "team/signoff.yml": ".github/workflows/signoff.yml",
    "team/signoff-review.yml": ".github/workflows/signoff-review.yml",
    "team/dashboard.yml": ".github/workflows/dashboard.yml",
    "team/dependabot.yml": ".github/dependabot.yml",
    "team/bump-mounted-pins.yml": ".github/workflows/bump-mounted-pins.yml",
    "team/bump-mounted-pins.py": ".github/scripts/bump-mounted-pins.py",
    "pre-commit-config.template.yaml": ".pre-commit-config.yaml",
}
PLACEHOLDERS = ("<BRAIN>", "<TEAM>", "<MAINTAINER>", "<profile>", "<date>", "<FOLDER_ROWS>",
                "<PLACEMENT_RULES>", "<folder>", "<purpose>", "<KM_SHA>", "<KM_VERSION>", runner.PLACEHOLDER)
RUNNER_LINE = "# runner: my-runner\n"   # the team schema template's commented setting, which --runner sets


def pin_values(version: str, commit: str | None = None) -> dict[str, str]:
    """The placeholders for the km release a brain pins: its version and the commit it tags, or COMMIT
    (an unreleased km commit, see pins.pin_target)."""
    sha = commit or resolve(version)
    if not sha:
        sys.exit(f"km {version} has no release commit to pin (not released yet, or the km repository cannot "
                 f"be reached): pass --pin <released version>")
    return {"<KM_SHA>": sha, "<KM_VERSION>": version}


def template(name: str, values: dict[str, str]) -> str:
    """A template from km's templates/ with `values` filled in."""
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace(k, v)
    return text


def _load(config: str) -> dict | None:
    """A pre-commit config as a dict with a `repos:` list, or None when it does not parse as one."""
    try:
        d = yaml.safe_load(config)
    except yaml.YAMLError:
        return None
    return d if isinstance(d, dict) and isinstance(d.get("repos", []), list) else None


def _hooks(d: dict):
    """Every hook dict of a parsed pre-commit config."""
    for r in d.get("repos") or []:
        for h in (r.get("hooks") or []) if isinstance(r, dict) else []:
            if isinstance(h, dict):
                yield h


def guards_main(d: dict) -> bool:
    """Whether a parsed pre-commit config has a no-commit-to-branch hook that covers main (with no
    branch argument the hook guards main and master)."""
    for h in _hooks(d):
        if h.get("id") != "no-commit-to-branch":
            continue
        args, branches = [str(a) for a in h.get("args") or []], []
        for i, a in enumerate(args):
            if a in ("--branch", "-b") and i + 1 < len(args):
                branches.append(args[i + 1])
            elif a.startswith("--branch="):
                branches.append(a.split("=", 1)[1])
        if not branches or "main" in branches:
            return True
    return False


# The hooks a team brain's pre-commit config carries: template, whether a config has it, what it does.
TEAM_HOOKS = (
    ("team/no-commit-hook.yaml", guards_main, "the hook that refuses a commit on main"),
    ("team/no-push-hook.yaml", lambda d: any(h.get("id") == "no-push-to-main" for h in _hooks(d)),
     "the hook that refuses a push to main"),
)
INSTALL_TYPES = "default_install_hook_types: [pre-commit, pre-push]\n"   # so `pre-commit install` writes the pre-push hook too
DEFAULT_STAGES = "default_stages: [pre-commit]\n"    # a hook without `stages:` runs at commit only, not at every push as well
HOOKS_KEY = re.compile(r"^\s*hooks:\s*(#.*)?$")      # a block-style `hooks:` list in a repo entry


def with_team_hooks(config: str) -> tuple[str, list[str]] | None:
    """The pre-commit config with the team hooks it lacks added at the end of its `repos:` list, at
    the list's own indent; `default_install_hook_types` with pre-push (added, or pre-push appended to
    a one-line list) so `pre-commit install` writes the pre-push hook; and, whenever anything is
    added, `default_stages` where the config sets none, so the hooks without `stages:` keep running
    at commit only. Returns the config
    and what was added, in the words of TEAM_HOOKS; None when the edit cannot be made safely (a
    config that does not parse, a block-style install types list, or a layout this edit does not
    handle): the result must parse to the same config with exactly those additions."""
    d = _load(config)
    if d is None:
        return None
    rest = {k: v for k, v in d.items() if k != "repos"}
    missing = [(tpl, what) for tpl, present, what in TEAM_HOOKS if not present(d)]
    types = rest.get("default_install_hook_types")
    push_type = types is None or "pre-push" not in types
    if not missing and not push_type:
        return config, []
    stages = "default_stages" not in rest       # the hooks without `stages:` must not start running at push
    lines = config.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    if types is not None and push_type:                    # append to the one-line list, or give up
        i = next((i for i, ln in enumerate(lines) if ln.startswith("default_install_hook_types:")), None)
        if i is None or "]" not in lines[i]:
            return None
        lines[i] = lines[i].replace("]", ", pre-push]", 1)
    top = next((i for i, ln in enumerate(lines) if ln.startswith("repos:")), None)
    if top is None:
        lines, top = [*lines, "repos:\n"], len(lines)
    end, pad = len(lines), None          # the repos block ends at the next top-level key
    for i in range(top + 1, len(lines)):
        ln = lines[i]
        if pad is None and (m := ITEM.match(ln)):
            pad = m.group(1)
        if ln.strip() and not ln[0].isspace() and not ln.startswith(("#", "-")):
            end = i
            break
    while end > top + 1 and not lines[end - 1].strip():
        end -= 1                         # keep blank lines before the next key after the block
    added = [template(tpl, {}) for tpl, _ in missing]
    block = "".join((pad if pad is not None else "  ") + ln if ln.strip() else ln
                    for h in added for ln in h.splitlines(keepends=True))
    head = (INSTALL_TYPES if types is None else "") + (DEFAULT_STAGES if stages else "")
    out = "".join(lines[:top]) + head + "".join(lines[top:end]) + block + "".join(lines[end:])
    want = {**rest, **(yaml.safe_load(INSTALL_TYPES) if types is None else {}), **(yaml.safe_load(DEFAULT_STAGES) if stages else {})}
    if types is not None and push_type:
        want["default_install_hook_types"] = [*types, "pre-push"]
    after = _load(out)
    if after is None or after.get("repos") != [*(d.get("repos") or []), *(h for a in added for h in yaml.safe_load(a))] \
            or {k: v for k, v in after.items() if k != "repos"} != want:
        return None
    return out, [what for _, what in missing] + (["pre-push in default_install_hook_types"] if push_type else []) \
        + (["default_stages"] if stages else [])


GEN_INDEX = "km-gen-index"   # km's hook that rewrites the `_index.md` lists, so a stale one fails the commit, not CI
GEN_INDEX_AFTER = (1, 10, 1)  # the last km release without that hook
SAFE_PATH_SINCE = (1, 11, 0)  # from this km on, Python runs with the brain's checkout off sys.path
AFC = TEAM["team/approve-fork-ci.yml"]
# approve-fork-ci approves a fork's ci run for any file but control files, a script in a doc folder too:
# safe only where km keeps the checkout off sys.path, so never beside an older km
AFC_PROMISE = f"CI starts by itself when the PR touches no control file, see `{AFC}`"
AFC_TOO_OLD = ("runs Python with the checkout on sys.path, so a file the workflow lets through could stand "
               "in for a module km imports")


def safe_path(version: str) -> bool:
    return (version_key(version) or ()) >= SAFE_PATH_SINCE


def gen_index_hook(version: str) -> bool:
    """Whether a brain pinned to km `version` may name the km-gen-index hook: every release after
    GEN_INDEX_AFTER has it, an older pin would make pre-commit fail on an unknown hook id."""
    return (version_key(version) or ()) > GEN_INDEX_AFTER


def with_gen_index(config: str) -> str | None:
    """The pre-commit config with the km-gen-index hook appended to the hooks of its km repo entry, at
    their indent, so there is no second km pin (unchanged when it has the hook). None when the edit
    cannot be made safely (no km entry, a flow-style hooks list, or a layout this edit does not
    handle): the result must parse to the same config with exactly that hook added."""
    d = _load(config)
    if d is None:
        return None
    if any(h.get("id") == GEN_INDEX for h in _hooks(d)):
        return config
    lines = config.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    entry = next(iter(km_entries(lines)), None)              # the first km entry, as km's pins find it
    key = entry and next((i for i in range(*entry) if HOOKS_KEY.match(lines[i])), None)
    if key is None:
        return None
    depth = len(lines[key]) - len(lines[key].lstrip())
    end, pad = key + 1, None             # the list ends at a line left of `hooks:`, or a key beside it
    for i in range(key + 1, entry[1]):
        ln = lines[i]
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if (n := len(ln) - len(ln.lstrip())) < depth or n == depth and not ln.lstrip().startswith("-"):
            break
        if pad is None and (m := ITEM.match(ln)):
            pad = m.group(1)
        end = i + 1
    if pad is None:
        return None
    out = "".join(lines[:end]) + f"{pad}- id: {GEN_INDEX}\n" + "".join(lines[end:])
    repos = list(d.get("repos") or [])
    j = next((j for j, r in enumerate(repos) if isinstance(r, dict) and KM_REPO_LINE.match(f"repo: {r.get('repo')}")), None)
    if j is None or not isinstance(repos[j].get("hooks"), list):
        return None
    repos[j] = {**repos[j], "hooks": [*repos[j]["hooks"], {"id": GEN_INDEX}]}
    return out if _load(out) == {**d, "repos": repos} else None


def ensure_lf(repo: Path) -> str | None:
    """Have git keep the brain's text files LF on every platform: km's .gitattributes where there is
    none. One the brain has stays as it is; when git says it sets no line ending, a note says so.
    Returns that note, or None."""
    path = repo / ".gitattributes"
    if not path.exists():
        write_text(path, template("gitattributes.template", {}))
        return ("added .gitattributes: text files in LF on every platform "
                "(`git add --renormalize .` if the repo already holds CRLF files)")
    if sets_no_eol(repo):
        return "kept .gitattributes, which sets no line ending: add `* text=auto eol=lf` for LF on every platform"
    return None


def _plain(label: str, value: str) -> str:
    """A value that lands inside a double-quoted YAML string or a table cell must stay one clean line."""
    value = value.strip()
    if not value or re.search(r'["\\|\n]', value):
        sys.exit(f"{label} {value!r}: must be non-empty, one line, without \" \\ or |")
    return value


def _folders(specs: list[str]) -> list[tuple[str, str]]:
    folders = []
    for spec in specs:
        name, sep, purpose = spec.partition("=")
        name = name.strip().strip("/")
        if not sep or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            sys.exit(f"--folder {spec!r}: expected DIR=PURPOSE with DIR a top-level kebab-case folder name")
        folders.append((name, _plain("--folder purpose", purpose)))
    return folders


def render(a: argparse.Namespace) -> dict[str, str]:
    """Every file init writes, keyed by its path in the brain."""
    folders = _folders(a.folder or [])
    values = {"<MAINTAINER>": _plain("--initials", a.initials), "<date>": datetime.date.today().isoformat(),
              "<FOLDER_ROWS>": "\n".join(f"| `{n}/` | {p} |" for n, p in folders), **pin_values(a.pin, a.commit)}
    if not a.team:
        if a.runner:
            sys.exit("km init --runner: only a team brain has workflows to run")
        return {dst: template(tpl, values) for tpl, dst in PERSONAL.items()}
    if not (a.name and a.desc and folders):
        sys.exit("km init --team needs --name, --desc and at least one --folder")
    rules = a.rule or [f"{p}: `{n}/`" for n, p in folders]
    values |= {
        "<BRAIN>": _plain("--name", a.name), "<TEAM>": _plain("--desc", a.desc),
        "<profile>": a.profile or a.name.lower(),
        "<PLACEMENT_RULES>": "\n".join(f"- {r}" for r in rules),
        runner.PLACEHOLDER: a.runner or runner.DEFAULT,
    }
    try:
        a.runner and runner.check(a.runner, yaml.safe_load)
    except ValueError as e:
        sys.exit(f"km init --{e}")
    out = {dst: template(tpl, values) for tpl, dst in TEAM.items()}
    if a.runner:
        schema = out["schema.local.yaml"].replace(RUNNER_LINE, f"runner: {a.runner}\n", 1)
        assert schema != out["schema.local.yaml"], "km's team schema template has the runner setting"
        out["schema.local.yaml"] = schema
    if not safe_path(a.pin):                      # no approve-fork-ci, and CLAUDE.md does not promise it
        del out[AFC]
        claude = out["CLAUDE.md"].replace(AFC_PROMISE, "a maintainer approves its CI run")
        assert claude != out["CLAUDE.md"], "km's team CLAUDE.md template names approve-fork-ci"
        out["CLAUDE.md"] = claude
    hooked = with_team_hooks(out[".pre-commit-config.yaml"])
    assert hooked, "km's own pre-commit template takes the team hooks"
    out[".pre-commit-config.yaml"] = hooked[0]
    if gen_index_hook(a.pin):                     # a stale index fails the commit, as it fails CI
        gen = with_gen_index(hooked[0])
        assert gen, "km's own pre-commit template takes the km-gen-index hook"
        out[".pre-commit-config.yaml"] = gen
    for n, p in folders:
        out[f"{n}/_index.md"] = template("team/_index.folder.template.md", {**values, "<folder>": n, "<purpose>": p})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(prog="km init", description="Create a brain from km's templates.")
    ap.add_argument("repo")
    ap.add_argument("--team", action="store_true", help="a shared team brain (CI, served bundle, one merger)")
    ap.add_argument("--initials", required=True, help="the owner's or maintainer's initials")
    ap.add_argument("--folder", action="append", metavar="DIR=PURPOSE")
    ap.add_argument("--name", help="team brain: its name, e.g. QA-Brain")
    ap.add_argument("--desc", help="team brain: one line on whose brain it is, e.g. 'the QA team'")
    ap.add_argument("--rule", action="append", metavar="TEXT", help="team brain: a placement rule")
    ap.add_argument("--profile", help="team brain: meta.profile slug (default: the lowercased name)")
    ap.add_argument("--runner", metavar="LABEL", help="team brain: the runner label its workflows run on (default: ubuntu-latest)")
    ap.add_argument("--pin", metavar="VERSION", default=KM_REF, help="the km release, or a km commit sha, to pin (default: this km, %(default)s)")
    a = ap.parse_args()
    a.pin, a.commit = pin_target(a.pin)
    repo = Path(a.repo)
    rendered = render(a)
    if not a.team and (repo / "CLAUDE.md").exists():
        del rendered["CLAUDE.md"]                 # a personal brain keeps a CLAUDE.md it already has
    existing = [p for p in rendered if (repo / p).exists()]
    if existing:
        sys.exit(f"{repo} already has {', '.join(existing)}: refusing to overwrite (start from an empty repo)")
    left = sorted({f"{dst}: {ph}" for dst, text in rendered.items() for ph in PLACEHOLDERS if ph in text})
    if left:                              # check everything before writing anything
        sys.exit(f"placeholder(s) left after rendering: {', '.join(left)}")
    for dst, text in rendered.items():
        (repo / dst).parent.mkdir(parents=True, exist_ok=True)
        write_text(repo / dst, text)
    print(f"km init: {'team' if a.team else 'personal'} brain in {repo}, pinned to km {a.pin}")
    if a.team and not safe_path(a.pin):
        print(f"km init: no {AFC}: km {a.pin} {AFC_TOO_OLD}; a fork's ci run waits for a person (km 1.11.0 or later has it)")
    if note := ensure_lf(repo):
        print(f"km init: {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
