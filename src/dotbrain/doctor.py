"""Read-only health checks with shared project selection and bounded probes."""
from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from dotbrain import adopter_repos, assets, beads, brainspaces, claude_plugins, config, cursor, home_sync, opencode, paths, profile_migration, projects, resource_loader, run_cache, runtimes, skills, subagents
from dotbrain.results import CommandResult, TargetResult
from dotbrain import __version__

Runner = Callable[..., subprocess.CompletedProcess[str]]
PROBE_TIMEOUT = 15
DIAGNOSIS_ERRORS = (ValueError, TypeError, AttributeError, RuntimeError, OSError, UnicodeError, yaml.YAMLError, subprocess.SubprocessError)


def _default_run(argv, *, cwd=None, check=True, timeout=PROBE_TIMEOUT, env=None):
    return subprocess.run(list(argv), cwd=cwd, check=check, timeout=timeout, env=env,
                          capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL)


@dataclass
class Finding:
    status: str
    message: str
    suggestion: str = ""


@dataclass
class DoctorReport:
    machine: list[Finding] = field(default_factory=list)
    projects: dict[str, list[Finding]] = field(default_factory=dict)
    checkouts: dict[str, str | None] = field(default_factory=dict)


def _check_binary(name: str) -> Finding:
    return (Finding("ok", f"{name} available") if shutil.which(name) else
            Finding("error", f"{name} not found on PATH", f"install {name} or add it to PATH"))


def _check_dotbrain_config(root: Path) -> Finding:
    try:
        config.load_config(root)
        return Finding("ok", "config.yaml readable (defaults apply when absent)")
    except DIAGNOSIS_ERRORS as exc:
        return Finding("error", f"config.yaml unreadable: {exc}", "check config.yaml syntax")


def _check_templates(root: Path) -> Finding:
    return (Finding("ok", "package templates/brain present") if resource_loader.resource("templates/brain/DOTBRAIN.md").is_file()
            else Finding("error", "package templates/brain missing", "reinstall dotbrain"))


def _agent_source(root: Path, name: str, runtime: str) -> tuple[Path, str]:
    """Expected link and content of a custom subagent."""
    paths.validate_project_name(name)
    directory, suffix = subagents.runtime_spec()[runtime]
    source = paths.confined_path(subagents.sources_root(root), f"{directory}/{name}{suffix}")
    if source.is_file():
        return source, source.read_text(encoding="utf-8")
    raise ValueError(f"subagent '{name}' has no definition for runtime '{runtime}'")


def _check_assets(root: Path, receiver: Path, selected: tuple[str, ...], kind: str, runtime: str) -> list[Finding]:
    if not selected:
        return [Finding("ok", f"{runtime}: no {kind} selected in this scope")]
    if receiver.is_symlink() or (receiver.exists() and not receiver.is_dir()):
        return [Finding("error", f"{receiver}: foreign asset directory", "preserve it and resolve the conflict before refresh")]
    findings = []
    for name in selected:
        try:
            if kind == "skills":
                source = skills._resolve_skill_source(root, name)
                dest = receiver / Path(name).name
                healthy = source is not None and dest.is_symlink() and dest.resolve() == source.resolve() and dest.is_dir()
            else:
                source, body = _agent_source(root, name, runtime)
                dest = receiver / f"{name}{subagents.runtime_spec()[runtime][1]}"
                if runtime == "codex":
                    desired = subagents.GENERATED_NOTICE + "\n" + subagents.MANAGED_MARKER + "\n\n" + body
                    healthy = subagents.is_managed_copy(dest) and dest.read_text(encoding="utf-8") == desired
                else:
                    healthy = dest.is_symlink() and dest.resolve() == source.resolve() and dest.is_file() and dest.read_text(encoding="utf-8") == body
            if not healthy:
                findings.append(Finding("error", f"{dest}: selected {kind} delivery is missing, stale, or points to the wrong source", f"run dotbrain {'subagents' if kind == 'agents' else kind} link in this scope"))
        except DIAGNOSIS_ERRORS as exc:
            findings.append(Finding("error", str(exc), "correct the selected asset source"))
    if not findings:
        findings.append(Finding("ok", f"{receiver}: {len(selected)} selected {kind} healthy"))
    return findings


def _check_plugin(home: Path, runtime: str, *, runtime_home: Path | None = None) -> list[Finding]:
    runtime_home = runtime_home or home / runtimes.find(runtime).workspace
    label = f"{runtime} ({runtime_home})"
    registry = runtime_home / "plugins/installed_plugins.json"
    if not registry.is_file():
        return [Finding("info", f"{label}: plugin installation is not locally verified", "inspect the runtime plugin manager; current session consumption is unknown")]
    try:
        for entry in claude_plugins.installed(runtime_home).get("dotbrain@dotbrain", []):
            location = entry["installPath"]
            hook_file = Path(location).expanduser() / "hooks/hooks.json"
            if not hook_file.is_file():
                continue
            hooks = json.loads(hook_file.read_text(encoding="utf-8"))
            if isinstance(hooks, dict) and (hooks.get("hooks") or {}).get("SessionStart"):
                findings = [Finding("ok", f"{label}: registered dotbrain plugin has SessionStart hook files"),
                            Finding("info", f"{label}: hook trust, activation, and current session consumption are not verified", "inspect runtime hooks and start a new session after enabling them")]
                return findings
        return [Finding("warn", f"{label}: registered dotbrain SessionStart hook files not found", "repair the dotbrain plugin installation")]
    except DIAGNOSIS_ERRORS as exc:
        return [Finding("warn", f"{label}: plugin installation check unavailable: {exc}", "inspect the runtime plugin manager")]


def _check_machine(root: Path, home: Path) -> list[Finding]:
    findings = [_check_binary("git"), _check_dotbrain_config(root), _check_templates(root)]
    claude_profiles = []
    if not root.is_dir():
        findings.append(Finding("error", "private data root does not exist", "run dotbrain bootstrap"))
    leftover = paths.legacy_global_settings(root)
    if leftover:
        try:
            profile_migration.plan(root, home)
            findings.append(Finding("warn", f"legacy global settings remain: {', '.join(leftover)}",
                                    "run dotbrain bootstrap to migrate them into config.yaml; the originals are backed up"))
        except DIAGNOSIS_ERRORS as exc:
            findings.append(Finding("error", f"legacy global settings remain: {exc}",
                                    "correct the file, then run dotbrain bootstrap"))
    for kind in () if leftover else ("skills", "agents"):  # delivery waits for the migration
        try:
            cfg = skills.load_global_config(root)
            selected = skills.resolve_selection(root, cfg.global_extra) if kind == "skills" else subagents.load_global_config(root).global_names
            errors = []
            targets = assets.global_targets(runtimes.RUNTIMES.values(), kind, home, explicit=False,
                                            profiles=cfg.profiles, errors=errors, dotbrain_home=root)
            findings.extend(Finding("error", error, f"correct the global {kind} destination") for error in errors)
            for runtime, destination in ((key, folder) for key, folders in targets.items() for folder in folders):
                recognized = runtimes.find(runtime)
                if recognized is None or recognized.key != runtime or (kind == "agents" and not recognized.subagents):
                    # A newer dotbrain sharing this home may know it; delivery skips it.
                    findings.append(Finding("warn", f"unsupported global {kind} runtime skipped: {runtime}",
                                            "correct global asset targets or upgrade dotbrain"))
                    continue
                receiver = destination
                if kind == "skills" and runtime == "claude-code":
                    findings.extend(_check_plugin(home, runtime, runtime_home=receiver.parent))
                    claude_profiles.append(receiver.parent)
                if runtime == "cursor" and kind == "skills":
                    selection = () if runtime in cfg.excluded_runtimes else cfg.global_extra
                    findings.extend(_check_cursor_skills(root, selection, (home,)))
                elif kind == "skills" and runtime in cfg.excluded_runtimes:
                    findings.append(Finding("ok", f"{runtime}: global skills disabled in config.yaml"))
                else:
                    findings.extend(_check_assets(root, receiver, selected, kind, runtime))
                    if kind == "agents":
                        findings.extend(Finding("warn", f"{entry}: retired packaged agent remains", "run dotbrain subagents link --scope global; modified or ambiguous files are preserved")
                                        for entry in receiver.glob(f"{subagents.PACKAGED_PREFIX}*"))
        except DIAGNOSIS_ERRORS as exc:
            findings.append(Finding("error", f"global {kind}: {exc}", "correct the global selection and run dotbrain bootstrap"))
    for profile in dict.fromkeys(claude_profiles or [home / ".claude"]):
        findings.extend(_check_plugin_version(profile))
    for rt in runtimes.RUNTIMES.values():
        if rt.name in assets.HOME_DELIVERY and runtimes.installed(rt):
            owned = (cursor.global_delivery(root) if rt.name == "cursor" else
                     assets.HOME_DELIVERY[rt.name].owned(runtimes.user_dir(rt, home)))
            if not owned:
                findings.append(Finding("info", f"{rt.label} is installed; run `dotbrain bootstrap --runtime {rt.name}` to deliver dotbrain to it"))
        if rt.name == "codex":
            findings.extend(_check_plugin(home, rt.key))
        if rt.name in assets.HOME_PLUGINS:
            directory = runtimes.user_dir(rt, home)
            adapter = assets.HOME_PLUGINS[rt.name]
            if adapter.owned(directory):
                findings.extend(_check_opencode_plugin(directory, home) if rt.name == "opencode"
                                else _check_home_plugin(rt, directory))
            elif rt.name == "antigravity":
                target = adapter.plugin_dir(directory)
                if target.exists() or target.is_symlink():
                    findings.extend(_check_home_plugin(rt, directory))
    if cursor.global_delivery(root):
        findings.extend(_check_home_plugin(runtimes.find("cursor"), root))
        findings.extend(_check_cursor_hooks(home))
    return findings


def _check_plugin_version(profile: Path) -> list[Finding]:
    """Compare the CLI with the plugin registered in a Claude Code profile directory."""
    try:
        entries = claude_plugins.installed(profile).get("dotbrain@dotbrain", [])
        if not entries:
            return [Finding("info", "CLI/plugin version check skipped: Claude Code plugin registry or dotbrain entry unavailable")]
        findings = []
        for entry in entries:
            version = entry.get("version")
            if not isinstance(version, str) or not version:
                findings.append(Finding("info", "CLI/plugin version check skipped: registered plugin version unavailable"))
            elif version != __version__:
                findings.append(Finding("warn", f"CLI {__version__} differs from registered Claude Code plugin {version}",
                                        "upgrade both the dotbrain CLI and Claude Code plugin to matching versions"))
        return findings or [Finding("ok", "CLI and registered Claude Code plugin versions match")]
    except DIAGNOSIS_ERRORS as exc:
        return [Finding("info", f"CLI/plugin version check skipped: plugin registry unavailable: {exc}")]


def _check_convention(brainspace: Path) -> list[Finding]:
    try:
        convention = brainspace / ".brain/DOTBRAIN.md"
        if not convention.is_file():
            return [Finding("info", "Brain convention check skipped: DOTBRAIN.md unavailable", "run dotbrain refresh")]
        packaged = resource_loader.resource("templates/brain/DOTBRAIN.md").read_text(encoding="utf-8")
        if convention.read_text(encoding="utf-8") != packaged:
            return [Finding("warn", "Brain DOTBRAIN.md differs from the installed CLI's packaged convention", "run dotbrain refresh")]
        return [Finding("ok", "Brain DOTBRAIN.md matches the installed convention")]
    except DIAGNOSIS_ERRORS as exc:
        return [Finding("info", f"Brain convention check skipped: input unavailable: {exc}")]


def _field(source: str, name: str) -> str | None:
    match = re.match(r"---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", source, re.S)
    if not match:
        return None
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return None
    value = data.get(name) if isinstance(data, dict) else None
    return str(value).strip() if value is not None else None


def _check_design_lifecycle(brainspace: Path, mode: str, run: Runner) -> list[Finding]:
    try:
        directory = brainspace / ".brain/designs"
        if not directory.is_dir():
            return [Finding("info", "design lifecycle check skipped: designs directory unavailable")]
        active = [path for path in sorted(directory.glob("*.md"))
                  if _field(path.read_text(encoding="utf-8"), "lifecycle") == "active"]
        if not active:
            return [Finding("info", "design lifecycle check: no active designs")]
        if mode == "none" or not (brainspace / ".beads/metadata.json").is_file():
            return [Finding("info", "design lifecycle check skipped: tracker disabled or not initialized")]
        response = run(["bd", "--readonly", "list", "--all", "--type", "epic", "--limit", "0", "--json"],
                       cwd=brainspace, check=False, timeout=PROBE_TIMEOUT, env=beads._beads_env(brainspace))
        if response.returncode:
            return [Finding("info", "design lifecycle check skipped: tracker unavailable")]
        epics = json.loads(response.stdout)
        if not isinstance(epics, list) or any(not isinstance(epic, dict) for epic in epics):
            raise ValueError("expected a list of epics")
        statuses = {}
        for epic in epics:
            statuses.setdefault(epic.get("spec_id"), set()).add(epic.get("status"))
        # A design with an open follow-up epic is still active.
        findings = [Finding("warn", f"design {path.name} is active while every spec-linked epic is closed",
                            "use maintain-brain to reconcile lifecycle with outcome evidence under the applicable authority; closed tasks alone do not establish shipment")
                    for path in active if statuses.get(f"design:{path.stem}") == {"closed"}]
        return findings or [Finding("ok", "active designs have no closed spec-linked epics")]
    except DIAGNOSIS_ERRORS as exc:
        return [Finding("info", f"design lifecycle check skipped: input or tracker unavailable: {exc}")]


def _check_cursor_hooks(home: Path) -> list[Finding]:
    state = cursor.hook_state(home)
    if state != "current":
        return [Finding("warn", f"cursor: Dotbrain hook entries are {state}",
                        "run dotbrain skills link --scope global --runtime cursor")]
    return [Finding("info", "cursor: hook entries are current; native consumption is not verified")]


def _check_cursor_skills(root: Path, selection, scopes: tuple[Path, ...], *, selected_only: bool = False) -> list[Finding]:
    """Delivery of dotbrain's skills to Cursor; ``selected_only`` leaves packaged-skill duplicates to the machine check."""
    visible = cursor.discovered(*scopes)
    findings = []
    current = claude_plugins.enabled_installs(scopes, include_stale=False)
    for identifier, installation in claude_plugins.enabled_installs(scopes):
        if identifier == "dotbrain@dotbrain" and (identifier, installation) not in current:
            findings.append(Finding("warn", f"cursor: imported dotbrain plugin is stale at {installation}",
                                    "update the Claude plugin and run dotbrain skills link --runtime cursor"))
    wanted = cursor.sources(root, selection, scopes=scopes)
    packaged = set(cursor.sources(root, (), scopes=scopes))
    reported = set(wanted) - packaged if selected_only else set(wanted)
    for name, source in wanted.items():
        seen = visible.get(name, set())
        if not seen:
            findings.append(Finding("error", f"cursor: skill {name} delivery is missing", "run dotbrain skills link --runtime cursor in this scope"))
        elif source.resolve() not in seen:
            findings.append(Finding("warn", f"cursor: foreign skill {name} shadows delivery", "inspect Cursor skill discovery roots"))
    # Only dotbrain's skills, and only with --verbose: a duplicate is harmless unless the copies differ.
    for name, seen in visible.items():
        if name in reported and len(seen) > 1:
            findings.append(Finding("info", f"cursor: duplicate skill {name}: {', '.join(map(str, sorted(seen)))}",
                                    "remove the copies dotbrain did not deliver" + ("" if name in packaged else f", or drop {name} from the dotbrain skill selection")))
    return findings


def _check_opencode_plugin(config_dir: Path, home: Path) -> list[Finding]:
    """Presence and freshness of dotbrain's own delivery in the OpenCode config, and skill copies
    OpenCode would also find in directories the user keeps."""
    try:
        state = opencode.state(config_dir)
        if state in ("missing", "foreign"):
            return _opencode_absent(config_dir, state)
        target = opencode.plugin_file(config_dir)
        findings = [Finding("ok", f"opencode: dotbrain plugin, with its session hooks, and skills current at {target}") if state == "current"
                    else Finding("warn", f"opencode: dotbrain delivery is stale at {config_dir}",
                                 "run dotbrain bootstrap --runtime opencode")]
        # Harmless unless the copies differ; shown with --verbose for when a skill misbehaves.
        findings.extend(Finding("info", f"opencode: skill {name} is also at {other}; OpenCode loads one of the two at random",
                                f"remove {name} from your claude.ai account so Claude Code stops syncing it"
                                if other.is_relative_to(home / ".claude/skills/synced") else
                                f"remove {other}, or move it out of OpenCode's skill directories")
                        for name, other in opencode.duplicate_skills(config_dir, home))
        return findings
    except DIAGNOSIS_ERRORS as exc:
        return [Finding("warn", f"opencode: plugin check unavailable: {exc}", "inspect the OpenCode config directory")]


def _opencode_absent(config_dir: Path, state: str) -> list[Finding]:
    if state == "missing":
        return [Finding("warn", "opencode: dotbrain plugin is not delivered", "run dotbrain bootstrap --runtime opencode")]
    if state == "foreign":
        return [Finding("warn", f"opencode: {opencode.foreign_entry(config_dir)} is not dotbrain's",
                        "move it aside, then run dotbrain bootstrap --runtime opencode")]
    return []


def _check_home_plugin(rt: runtimes.Runtime, directory: Path) -> list[Finding]:
    """Presence, freshness, and activation of dotbrain's own copy in a runtime's home."""
    adapter = assets.HOME_DELIVERY[rt.name]
    target = adapter.plugin_dir(directory)
    try:
        state = adapter.state(directory)
        if state in ("missing", "foreign"):
            return _plugin_absent(rt, directory, state)
        hooks = ", with its session hooks," if rt.hooks and rt.name != "cursor" else ""
        findings = [Finding("ok", f"{rt.name}: dotbrain {adapter.KIND} copy{hooks} current at {target}") if state == "current"
                    else Finding("warn", f"{rt.name}: dotbrain {adapter.KIND} copy is stale at {target}", "run dotbrain bootstrap")]
        if hasattr(adapter, "activation") and (activation := adapter.activation(directory)) != "enabled":
            findings.append(Finding("warn", f"{rt.name}: dotbrain plugin is {activation}",
                                    f"run {adapter.ENABLE}, then start a new session"))
        return findings
    except DIAGNOSIS_ERRORS as exc:
        return [Finding("warn", f"{rt.name}: {adapter.KIND} check unavailable: {exc}", f"inspect {directory}")]


def _plugin_absent(rt: runtimes.Runtime, directory: Path, state: str) -> list[Finding]:
    adapter = assets.HOME_DELIVERY[rt.name]
    if state == "missing":
        return [Finding("warn", f"{rt.name}: dotbrain {adapter.KIND} is not delivered", f"run dotbrain bootstrap --runtime {rt.name}")]
    if state == "foreign":
        return [Finding("warn", f"{rt.name}: {adapter.plugin_dir(directory)} is not dotbrain's {adapter.KIND} copy",
                        f"move it aside, then run dotbrain bootstrap --runtime {rt.name}")]
    return []


def _check_home_project(rt: runtimes.Runtime, directory: Path, repo: Path | None, selected: tuple[str, ...]) -> list[Finding]:
    """Home delivery a project declaring the runtime relies on; freshness is a machine check."""
    adapter = assets.HOME_DELIVERY[rt.name]
    findings = []
    try:
        findings.extend(_plugin_absent(rt, directory, adapter.state(directory)))
        if (hasattr(adapter, "trusted") and repo is not None and repo.is_dir()
                and selected and not adapter.trusted(directory, repo)):
            findings.append(Finding("warn", f"{rt.name}: project skills load only from a trusted checkout",
                                    adapter.trust_hint(repo)))
    except DIAGNOSIS_ERRORS as exc:
        findings.append(Finding("warn", f"{rt.name}: delivery check unavailable: {exc}", f"inspect {directory}"))
    return findings


def _check_home_sync(root: Path, run: Runner) -> list[Finding]:
    """Home sync state from local Git metadata only: no fetch, no writes."""
    try:
        settings = config.load_config(root).sync
        if not settings.enabled:
            return [Finding("info", "home sync disabled (sync.enabled: false)")]
        if not (root / ".git").exists():
            return [Finding("info", "home sync inactive: the dotbrain home is not a Git repository",
                            "initialize Git in the dotbrain home to sync it")]
        # Only reads go through here, so the bounded doctor runner fits home sync's Git calls.
        git = lambda argv, *, cwd=None, env=None, **_: run(
            argv, cwd=cwd, check=False, timeout=PROBE_TIMEOUT,
            env={**os.environ, **(env or {}), "GIT_OPTIONAL_LOCKS": "0"})
        state = home_sync._state(git, root)
        blockers = home_sync._blockers(home_sync._git_dir(root, git), state)
        findings = [Finding("error", f"home sync blocked: {blocker} in the dotbrain home",
                            "finish or abort it with git in the dotbrain home, then run dotbrain sync")
                    for blocker in blockers]
        if not state.detached:  # a detached HEAD has no upstream to compare
            ahead = state.ahead
            if state.upstream is None:
                findings.append(Finding("info", "home sync: no remote configured; sync commits stay local",
                                        "set an upstream for the dotbrain home's branch to share it"))
            elif ahead:
                findings.append(Finding("info", f"home sync: {ahead} local commit{'' if ahead == 1 else 's'} waiting "
                                        f"to be pushed to {state.upstream}", "run dotbrain sync"))
            else:
                findings.append(Finding("ok", f"home sync: nothing waiting for {state.upstream} (as last fetched)"))
        ignore = root / ".gitignore"
        rules = ignore.read_text(encoding="utf-8", errors="replace").splitlines() if ignore.is_file() else []
        if paths.BRAIN_SCRATCH_IGNORE not in rules:
            findings.append(Finding("warn", f"home .gitignore lacks {paths.BRAIN_SCRATCH_IGNORE}; home sync skips "
                                    "scratch, but other Git commands in the home would commit it",
                                    f"add the line {paths.BRAIN_SCRATCH_IGNORE} to {ignore}"))
        tracked = home_sync._git(git, root, "ls-files", "-z", "--cached").stdout
        findings.extend(Finding("warn", f"home sync: {path} is tracked run output that sync no longer updates",
                                "in the dotbrain home, run git rm -r --cached on it and commit at once, "
                                "before the next sync restores it")
                        for path in sorted(set(tracked.split("\0"))) if path and paths.is_brain_scratch(path))
        listed = home_sync._git(git, root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout
        findings.extend(Finding("warn", f"home sync: open conflict copy {path}",
                                "reconcile it with the original file, then delete the copy")
                        for path in sorted(set(listed.split("\0")))
                        if ".sync-conflict-" in Path(path).name and (root / path).exists())
        findings.extend(Finding("warn", f"home sync: {path} is over the size limit and stays uncommitted",
                                "commit it yourself, ignore it, or raise sync.max-file-size")
                        for path in state.changed
                        if not paths.is_brain_scratch(path) and not home_sync._is_nested_repo(root, path)
                        and home_sync._too_large(root, path, settings.max_file_size))
        findings.extend(Finding("warn", f"home sync: submodule {path} is not cloned on this machine",
                                "run dotbrain sync")
                        for path in home_sync.uninitialized_submodules(root))
        for path, (flags, _) in sorted(state.submodules.items()):
            if flags[2] == "M":
                findings.append(Finding("warn", f"home sync: submodule {path} has uncommitted changes, so sync neither "
                                        "records nor updates it", "commit and push them in the submodule, or discard them"))
            elif flags[1] == "C":
                findings.append(Finding("info", f"home sync: submodule {path} is not at its recorded commit",
                                        "run dotbrain sync; it records a newer commit its remote holds, otherwise it "
                                        "returns to the recorded one, and reports unpushed commits"))
        return findings
    except DIAGNOSIS_ERRORS as exc:
        return [Finding("warn", f"home sync check unavailable: {exc}", "check Git in the dotbrain home")]


def _check_brainspace_links(repo: Path, brainspace: Path) -> list[Finding]:
    root = brainspace.parents[1]
    beads = config.load_project_config(root, brainspace.name)
    findings = []
    for name in (".brain", *((".beads",) if beads.mode != "none" else ())):
        expected = paths.confined_path(brainspace, name)
        link = repo / name
        if not link.is_symlink() or link.resolve() != expected.resolve() or not expected.is_dir():
            findings.append(Finding("error", f"{link}: missing, broken, or points to the wrong Brainspace", "run dotbrain refresh for this checkout"))
    for workspace in assets.project_workspaces(root, projects.ProjectTarget(brainspace.name, brainspace, repo), "all"):
        if workspace == runtimes.SHARED_SKILLS_WORKSPACE:
            continue
        directory = repo / workspace
        if directory.is_symlink() or not directory.is_dir():
            findings.append(Finding("error", f"{directory}: workspace is not a checkout-local directory", "run dotbrain refresh"))
    return findings


def _check_repo_excludes(repo: Path, entries: tuple[str, ...] = paths.EXCLUDE_ENTRIES, *, run: Runner = _default_run) -> list[Finding]:
    exclude = adopter_repos.git_exclude_file(repo, lambda argv, **kwargs: run(argv, timeout=PROBE_TIMEOUT, **kwargs))
    if exclude is None:
        return [Finding("error", f"{repo}: Git shared exclusion file could not be resolved", "check Git metadata")]
    present = set(exclude.read_text(encoding="utf-8").splitlines()) if exclude.is_file() else set()
    return [Finding("error", f"{exclude}: missing {entry}", "run dotbrain refresh") for entry in entries if entry not in present]


def _probe(argv: list[str], brainspace: Path, run: Runner, label: str) -> Finding:
    try:
        response = run(argv, cwd=brainspace, check=False, timeout=PROBE_TIMEOUT, env=beads._beads_env(brainspace))
        if response.returncode:
            lines = (response.stderr or response.stdout or "probe failed").strip().splitlines()
            return Finding("error", f"{label}: {lines[-1] if lines else 'probe failed'}", "check tracker configuration and connectivity")
        return Finding("ok", f"{label} responds in read-only mode")
    except subprocess.TimeoutExpired:
        return Finding("error", f"{label} timed out after {PROBE_TIMEOUT}s", "check tracker connectivity")
    except (OSError, subprocess.SubprocessError) as exc:
        return Finding("error", f"{label} unavailable: {exc}", "install bd and check tracker configuration")


# The bd release dotbrain's tracker calls and closure rules were last qualified on.
QUALIFIED_BD = (1, 3, 1)


def _check_bd_version(brainspace: Path, run: Runner) -> Finding:
    # One bd binary serves every project, so a run asks it once.
    return run_cache.get(("bd-version", run), lambda: _bd_version(brainspace, run))


def _bd_version(brainspace: Path, run: Runner) -> Finding:
    qualified = ".".join(map(str, QUALIFIED_BD))
    try:
        response = run(["bd", "--readonly", "version"], cwd=brainspace, check=False, timeout=PROBE_TIMEOUT,
                       env=beads._beads_env(brainspace))
    except (OSError, subprocess.SubprocessError) as exc:
        return Finding("error", f"bd version unavailable: {exc}", "install bd")
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", response.stdout or "")
    if not match:
        return Finding("info", f"bd version unrecognized; dotbrain is qualified on bd {qualified}")
    found = tuple(int(part) for part in match.groups())
    if found < QUALIFIED_BD:
        return Finding("warn", f"bd {match.group(0)} is older than {qualified}, the version dotbrain is qualified on",
                       f"upgrade bd to {qualified} or later")
    return Finding("ok", f"bd {match.group(0)} (qualified on {qualified})")


def _check_beads_state(brainspace: Path, name: str, dotbrain_home: Path, *, run: Runner = _default_run) -> list[Finding]:
    declaration = config.load_project_config(dotbrain_home, name)
    if declaration.mode == "none":
        return [Finding("ok", "beads disabled (mode: none)")]
    if declaration.mode not in {"embedded", "server"}:
        return [Finding("error", f"unsupported beads mode: {declaration.mode}", "correct project.yaml")]
    beads = paths.confined_path(brainspace, ".beads")
    if not (beads / "metadata.json").is_file():
        return [Finding("error", ".beads not initialized", "run dotbrain beads sync for this project")]
    findings = [_check_bd_version(brainspace, run)]
    if declaration.mode == "server":
        findings.append(_probe(["bd", "--readonly", "dolt", "test"], brainspace, run, "beads server"))
    findings.append(_probe(["bd", "--readonly", "-C", str(brainspace), "ready"], brainspace, run, "bd ready"))
    return findings


def _check_project(target: projects.ProjectTarget, root: Path, run: Runner, *, skip_absent: bool = False,
                   home: Path | None = None) -> list[Finding]:
    findings = []
    beads = config.load_project_config(root, target.project)
    workspaces = assets.project_workspaces(root, target, "all")
    for rt in runtimes.recognized(config.load_project_agents(root, target.project)):
        setup = (cursor.global_delivery(root) if rt.name == "cursor" else
                 assets.HOME_DELIVERY[rt.name].owned(runtimes.user_dir(rt, home or Path.home()))
                 if rt.name in assets.HOME_DELIVERY else runtimes.installed(rt))
        if not setup:
            findings.append(Finding("info", f"{rt.label} is declared but not set up on this machine; "
                                    f"run `dotbrain bootstrap --runtime {rt.name}` to set it up."))
    findings.extend(Finding("warn", message, "correct project.yaml agents or upgrade dotbrain")
                    for message in brainspaces.unknown_agent_warnings(target.brainspace, root))
    selected = skills.resolve_selection(root, config.load_project_skills(root, target.project))
    agents = config.load_project_subagents(root, target.project)
    if not (target.brainspace / ".brain").is_dir():
        findings.append(Finding("error", "Brain directory missing", "run dotbrain refresh"))
    findings.extend(_check_convention(target.brainspace))
    findings.extend(_check_design_lifecycle(target.brainspace, beads.mode, run))
    repo = target.checkout
    if repo is None:
        findings.append(Finding("warn", paths.NO_CHECKOUT,
                                f"run dotbrain wire --project {target.project} from its repository, or archive the Brainspace"))
    elif not repo.is_dir() and skip_absent and not (target.brainspace / ".repo.local").is_file():
        # A shared .repo may name a checkout that lives only on another machine.
        findings.append(Finding("skip", "checkout not on this machine; checkout checks skipped",
                                "add .repo.local to check a checkout here"))
    elif not repo.is_dir():
        findings.append(Finding("error", f"registered checkout missing: {repo}", "correct .repo.local or .repo"))
    else:
        findings.extend(_check_brainspace_links(repo, target.brainspace))
        findings.extend(Finding("warn", message, "review the breaking-upgrade guidance")
                        for message in config.obsolete_project_settings(root, target.project))
        findings.extend(Finding("error", f"custom subagent '{name}' uses the reserved {subagents.PACKAGED_PREFIX} prefix",
                                "rename the custom subagent") for name in agents if name.startswith(subagents.PACKAGED_PREFIX))
        entries = ["/.brain"] + (["/.beads"] if beads.mode != "none" else [])
        checked_skills = set()
        for workspace in workspaces:
            directory = repo / workspace
            rt = runtimes.for_workspace(workspace)
            runtime = rt.key
            local_workspace = directory.is_dir() and not directory.is_symlink()
            if (local_workspace or rt.skill_path == runtimes.SHARED_PROJECT_SKILLS) and rt.skill_path not in checked_skills:
                checked_skills.add(rt.skill_path)
                conflict = skills.project_directory_conflict(repo, rt.skill_path)
                if conflict:
                    findings.append(Finding("error", conflict, "move the conflicting entry aside, then run dotbrain refresh"))
                elif runtime != "cursor":
                    findings.extend(_check_assets(root, repo / rt.skill_path, selected, "skills", runtime))
                    entries.extend(f"/{rt.skill_path}/{Path(name).name}" for name in selected)
            if not local_workspace or workspace == runtimes.SHARED_SKILLS_WORKSPACE:
                continue
            if runtime == "codex":
                legacy, warnings = skills.codex_legacy_entries(root, repo)
                findings.extend(Finding("warn", warning, "inspect preserved legacy skills") for warning in warnings)
                findings.extend(Finding("warn", f"{entry}: legacy managed skill remains", "run dotbrain refresh to migrate to .agents/skills")
                                for entry in legacy)
            if runtime == "cursor":
                findings.extend(_check_cursor_skills(root, selected, (repo, home or Path.home()), selected_only=True))
                sources = (root / "skills",) + ((cursor.plugin_dir(root),) if cursor.owned(root) else ())
                entries.extend(f"/{workspace}/skills/{entry.name}" for entry in (directory / "skills").glob("*")
                               if entry.is_symlink() and any(skills._points_into(entry, source) for source in sources))
            if rt.subagents is None:
                continue
            findings.extend(_check_assets(root, directory / "agents", agents, "agents", runtime))
            findings.extend(Finding("warn", f"{entry}: retired packaged agent remains", "run dotbrain refresh; modified or ambiguous files are preserved")
                            for entry in (directory / "agents").glob(f"{subagents.PACKAGED_PREFIX}*"))
            entries.extend(f"/{workspace}/agents/{name}{rt.subagents[1]}" for name in agents)
        try:
            findings.extend(_check_repo_excludes(repo, tuple(entries), run=run))
        except DIAGNOSIS_ERRORS as exc:
            findings.append(Finding("error", f"Git exclusions unavailable: {exc}", "check Git metadata"))
        for workspace in workspaces:
            rt = runtimes.for_workspace(workspace)
            directory = runtimes.user_dir(rt, home or Path.home())
            if rt.name in assets.HOME_PLUGINS and not assets.HOME_PLUGINS[rt.name].owned(directory):
                if rt.name == "antigravity":
                    findings.append(Finding("info", "antigravity: dotbrain plugin setup is available",
                                            "run dotbrain skills link --scope global --runtime antigravity"))
                continue
            if rt.name == "opencode":
                try:
                    findings.extend(_opencode_absent(directory, opencode.state(directory)))
                except DIAGNOSIS_ERRORS as exc:
                    findings.append(Finding("warn", f"opencode: delivery check unavailable: {exc}", "inspect the OpenCode config directory"))
            elif rt.name in assets.HOME_PLUGINS:
                findings.extend(_check_home_project(rt, directory, repo, selected))
            if rt.name == "cursor" and cursor.global_delivery(root):
                findings.extend(_check_home_plugin(rt, root))
                findings.extend(_check_cursor_hooks(home or Path.home()))
    findings.extend(_check_beads_state(target.brainspace, target.project, root, run=run))
    return findings


def run_doctor(dotbrain_home: Path, home: Path | None = None, *, project: str | None = None,
               all_projects: bool = False, cwd: Path | None = None, run: Runner = _default_run,
               progress: Callable[[str, int, int], None] | None = None) -> DoctorReport:
    with run_cache.scope():
        return _run_doctor(dotbrain_home, home, project=project, all_projects=all_projects, cwd=cwd, run=run,
                           progress=progress)


def _run_doctor(dotbrain_home, home, *, project, all_projects, cwd, run, progress) -> DoctorReport:
    root = Path(dotbrain_home).resolve()
    if all_projects and project is not None:
        raise ValueError("--all cannot be combined with --project")
    targets = []
    errors = {}
    bounded = lambda argv, **kwargs: run(argv, timeout=PROBE_TIMEOUT, **kwargs)
    if all_projects:
        for brainspace in paths.brainspaces(root):
            try:
                targets.extend(projects.select_projects(root, project=brainspace.name, run=bounded))
            except DIAGNOSIS_ERRORS as exc:
                errors[brainspace.name] = [Finding("error", f"project selection failed: {exc}", "correct project registration")]
    else:
        targets = projects.select_projects(root, project=project, cwd=cwd, run=bounded)
    finished = itertools.count(1)  # next() is atomic, so each project gets its own number

    def check(target):
        try:
            findings = _check_project(target, root, run, skip_absent=all_projects, home=home)
        except DIAGNOSIS_ERRORS as exc:
            findings = [Finding("error", f"project diagnosis failed: {exc}", "correct the declaration or inaccessible paths")]
        index = next(finished)
        if progress:
            progress(target.project, index, len(targets))
        return findings

    # Checks only read, and most of their time is waiting on bd and git, so the machine and
    # projects run side by side; the report keeps their serial order.
    with ThreadPoolExecutor(max_workers=min(len(targets) + 1, 16)) as pool:
        machine = pool.submit(lambda: _check_machine(root, home or Path.home()) + _check_home_sync(root, run))
        results = list(pool.map(check, targets))
        report = DoctorReport(machine=machine.result(), projects=errors)
    if all_projects and not targets and not errors:
        report.machine.append(Finding("warn", "no registered projects", "create a project with dotbrain wire"))
    for target, findings in zip(targets, results):
        report.checkouts[target.project] = str(target.checkout) if target.checkout else None
        report.projects[target.project] = findings
    return report


def as_result(report: DoctorReport) -> CommandResult:
    result = CommandResult("doctor")
    groups = [(None, "machine", report.machine)] + [(name, "project", findings) for name, findings in report.projects.items()]
    for name, scope, findings in groups:
        item = TargetResult(project=name, checkout=report.checkouts.get(name), scope=scope)
        for finding in findings:
            message = finding.message + (f"; {finding.suggestion}" if finding.suggestion else "")
            item.findings.append({"severity": {"ok": "info", "info": "info", "skip": "info", "warn": "warning", "error": "error"}[finding.status], "message": message})
        if any(f.status == "error" for f in findings):
            item.status = "failure"
        elif any(f.status == "skip" for f in findings):
            item.status = "skipped"
        result.targets.append(item)
    failures = sum(item.status == "failure" for item in result.targets)
    if failures:
        result.status = "failure" if failures == len(result.targets) else "partial"
    return result
