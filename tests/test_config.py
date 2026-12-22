"""Tests for config.yaml + project.yaml config store."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from dotbrain import config


def test_project_config_symlink_escape_rejects_reads_and_writes(tmp_path: Path):
    home = tmp_path / "home"
    brainspace = home / "brainspaces" / "example"
    brainspace.mkdir(parents=True)
    external = tmp_path / "external"
    external.mkdir()
    declaration = external / "project.yaml"
    declaration.write_text("beads:\n  mode: none\n", encoding="utf-8")
    (brainspace / ".brain").symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError, match="escapes"):
        config.load_project_config(home, "example")
    with pytest.raises(ValueError, match="escapes"):
        config.write_project_config(home, "example", config.ProjectBeads(mode="server"))
    assert declaration.read_text(encoding="utf-8") == "beads:\n  mode: none\n"


# --------------------------------------------------------------------------- load_config (config.yaml)


@pytest.mark.parametrize("filename", ["config.yaml", "dotbrain.yaml"])
@pytest.mark.parametrize("declaration", ["[]", "beads: server", "beads: {server: []}"])
def test_global_config_rejects_invalid_mapping_shapes(tmp_path, filename, declaration):
    (tmp_path / filename).write_text(declaration, encoding="utf-8")
    with pytest.raises(ValueError, match="expected a YAML mapping"):
        config.load_config(tmp_path)


@pytest.mark.parametrize("value", ["null", "[]"])
def test_global_config_rejects_invalid_version(tmp_path, value):
    (tmp_path / "config.yaml").write_text(f"version: {value}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="version must be an integer"):
        config.load_config(tmp_path)


@pytest.mark.parametrize("declaration", ["[]", "beads: server", "beads: []"])
def test_project_config_rejects_invalid_mapping_shapes(tmp_path, declaration):
    brain = tmp_path / "brainspaces/example/.brain"
    brain.mkdir(parents=True)
    (brain / "project.yaml").write_text(declaration, encoding="utf-8")
    with pytest.raises(ValueError, match="expected a YAML mapping"):
        config.load_project_config(tmp_path, "example")


def test_load_config_returns_defaults_when_file_absent(tmp_path: Path):
    cfg = config.load_config(tmp_path)
    assert cfg.beads_server.host == ""
    assert cfg.beads_server.port == "3307"
    assert cfg.beads_server.user == "beads"
    assert cfg.beads_server.ssh_host == ""


def test_load_config_parses_beads_server(tmp_path: Path):
    (tmp_path / "config.yaml").write_text(textwrap.dedent("""\
        version: 3
        beads:
          server:
            host: 10.0.0.1
            port: 3308
            user: myuser
            ssh_host: ssh-hop
    """))
    cfg = config.load_config(tmp_path)
    assert cfg.beads_server.host == "10.0.0.1"
    assert cfg.beads_server.port == "3308"
    assert cfg.beads_server.user == "myuser"
    assert cfg.beads_server.ssh_host == "ssh-hop"


def test_load_config_partial_server_block_uses_defaults(tmp_path: Path):
    (tmp_path / "config.yaml").write_text(
        "version: 3\nbeads:\n  server:\n    host: 10.0.0.2\n"
    )
    cfg = config.load_config(tmp_path)
    assert cfg.beads_server.host == "10.0.0.2"
    assert cfg.beads_server.port == "3307"  # default
    assert cfg.beads_server.user == "beads"  # default


def test_load_config_empty_file_returns_defaults(tmp_path: Path):
    (tmp_path / "config.yaml").write_text("")
    cfg = config.load_config(tmp_path)
    assert cfg.beads_server.host == ""
    assert cfg.runtimes == {}


def test_load_config_parses_runtimes_and_normalizes_keys(tmp_path: Path):
    (tmp_path / "config.yaml").write_text(textwrap.dedent("""\
        version: 4
        runtimes:
          hermes:
            global-skills: false
          claude:
            global-skills: true
    """))
    cfg = config.load_config(tmp_path)
    assert cfg.runtimes == {
        "hermes": config.RuntimeConfig(global_skills=False),
        "claude-code": config.RuntimeConfig(global_skills=True),
    }


@pytest.mark.parametrize("body,match", [
    ("runtimes: []\n", "expected a YAML mapping"),
    ("runtimes:\n  bogus: {}\n", "unknown runtime"),
    ("runtimes:\n  claude: {}\n  claude-code: {}\n", "duplicate entry"),
    ("runtimes:\n  hermes: []\n", "expected a YAML mapping"),
    ("runtimes:\n  hermes:\n    unknown-key: true\n", "unknown option"),
    ("runtimes:\n  hermes:\n    global-skills: 'no'\n", "must be true or false"),
])
def test_load_config_rejects_invalid_runtimes(tmp_path: Path, body: str, match: str):
    (tmp_path / "config.yaml").write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        config.load_config(tmp_path)


def test_load_config_falls_back_to_old_format(tmp_path: Path):
    (tmp_path / "dotbrain.yaml").write_text(textwrap.dedent("""\
        version: 2
        beads:
          server:
            host: 10.0.0.5
            port: 3309
            user: olduser
    """))
    cfg = config.load_config(tmp_path)
    assert cfg.beads_server.host == "10.0.0.5"
    assert cfg.beads_server.user == "olduser"


# --------------------------------------------------------------------------- load_project_config


def test_load_project_config_defaults(tmp_path: Path):
    beads = config.load_project_config(tmp_path, "acme")
    assert beads.mode == "embedded"
    assert beads.database == "acme"
    assert beads.remote == ""


def test_load_project_config_reads_project_yaml(tmp_path: Path):
    project_dir = tmp_path / "brainspaces" / "fork" / ".brain"
    project_dir.mkdir(parents=True)
    (project_dir / "project.yaml").write_text(textwrap.dedent("""\
        beads:
          mode: embedded
          remote: https://example.com/fork
    """))
    beads = config.load_project_config(tmp_path, "fork")
    assert beads.mode == "embedded"
    assert beads.remote == "https://example.com/fork"
    assert beads.database == "fork"  # default


def test_load_project_agents_uses_supplied_machine_defaults(tmp_path: Path):
    assert config.load_project_agents(tmp_path, "acme") == ()
    assert config.load_project_agents(tmp_path, "acme", defaults=("opencode",)) == ("opencode",)


def test_load_project_agents_reads_project_yaml(tmp_path: Path):
    project_dir = tmp_path / "brainspaces" / "acme" / ".brain"
    project_dir.mkdir(parents=True)
    (project_dir / "project.yaml").write_text(textwrap.dedent("""\
        agents:
          - claude
          - CODex
          - claude
          - custom
    """))

    assert config.load_project_agents(tmp_path, "acme") == ("claude", "codex", "custom")


def test_load_project_config_custom_database(tmp_path: Path):
    project_dir = tmp_path / "brainspaces" / "renamed" / ".brain"
    project_dir.mkdir(parents=True)
    (project_dir / "project.yaml").write_text(textwrap.dedent("""\
        beads:
          database: legacy_name
    """))
    beads = config.load_project_config(tmp_path, "renamed")
    assert beads.mode == "embedded"
    assert beads.database == "legacy_name"


def test_load_project_config_falls_back_to_old_format(tmp_path: Path):
    (tmp_path / "dotbrain.yaml").write_text(textwrap.dedent("""\
        version: 2
        projects:
          acme:
            beads:
              mode: none
          fork:
            beads:
              mode: embedded
              remote: https://example.com/fork
          renamed:
            beads:
              database: legacy_name
    """))
    assert config.load_project_config(tmp_path, "acme").mode == "none"
    assert config.load_project_config(tmp_path, "fork").mode == "embedded"
    assert config.load_project_config(tmp_path, "fork").remote == "https://example.com/fork"
    assert config.load_project_config(tmp_path, "renamed").database == "legacy_name"


# --------------------------------------------------------------------------- config-driven default mode


def _config_yaml(tmp_path: Path, host: str) -> None:
    (tmp_path / "config.yaml").write_text(f"version: 3\nbeads:\n  server:\n    host: {host}\n")


def test_default_beads_mode_is_embedded_without_server(tmp_path: Path):
    assert config.default_beads_mode(tmp_path) == "embedded"


def test_default_beads_mode_follows_configured_server(tmp_path: Path):
    _config_yaml(tmp_path, "10.0.0.1")
    assert config.default_beads_mode(tmp_path) == "server"


def test_project_inherits_server_default_when_configured(tmp_path: Path):
    _config_yaml(tmp_path, "10.0.0.1")
    # No project.yaml -> the project inherits the configured shared server.
    assert config.load_project_config(tmp_path, "acme").mode == "server"


def test_project_can_pin_embedded_against_server_default(tmp_path: Path):
    _config_yaml(tmp_path, "10.0.0.1")
    _project_yaml(tmp_path, "acme", "beads:\n  mode: embedded\n")
    assert config.load_project_config(tmp_path, "acme").mode == "embedded"


def test_record_skips_when_mode_matches_server_default(tmp_path: Path):
    _config_yaml(tmp_path, "10.0.0.1")
    # server is the default here, so recording server is not a deviation -> no file.
    assert config.record_project_beads(tmp_path, "acme", config.ProjectBeads(mode="server")) is None
    assert not (tmp_path / "brainspaces" / "acme" / "project.yaml").exists()


def test_record_writes_embedded_optout_against_server_default(tmp_path: Path):
    _config_yaml(tmp_path, "10.0.0.1")
    log = config.record_project_beads(tmp_path, "acme", config.ProjectBeads(mode="embedded"))
    assert log is not None
    assert config.load_project_config(tmp_path, "acme").mode == "embedded"


# --------------------------------------------------------------------------- write_project_config


def test_write_project_config_creates_file(tmp_path: Path):
    log = config.write_project_config(
        tmp_path, "fork",
        config.ProjectBeads(mode="embedded", remote="https://example.com/fork"),
    )
    assert log is not None
    path = tmp_path / "brainspaces" / "fork" / ".brain" / "project.yaml"
    assert path.is_file()
    text = path.read_text()
    assert "mode: embedded" in text
    assert "remote: https://example.com/fork" in text
    assert b"\r\n" not in path.read_bytes()


def test_write_project_config_idempotent(tmp_path: Path):
    log1 = config.write_project_config(
        tmp_path, "fork",
        config.ProjectBeads(mode="embedded", remote="https://example.com/fork"),
    )
    assert log1 is not None
    log2 = config.write_project_config(
        tmp_path, "fork",
        config.ProjectBeads(mode="embedded", remote="https://example.com/fork"),
    )
    assert log2 is None


def test_write_project_config_skips_defaults(tmp_path: Path):
    log = config.write_project_config(tmp_path, "plain", config.ProjectBeads())
    assert log is None


# --------------------------------------------------------------------------- record_project_beads


def test_record_project_beads_delegates_to_project_yaml(tmp_path: Path):
    log = config.record_project_beads(
        tmp_path, "fork",
        config.ProjectBeads(mode="embedded", remote="https://example.com/fork"),
    )
    assert log is not None
    assert (tmp_path / "brainspaces" / "fork" / ".brain" / "project.yaml").is_file()


def test_record_project_beads_skips_non_deviations(tmp_path: Path):
    assert config.record_project_beads(tmp_path, "plain", config.ProjectBeads()) is None
    assert config.record_project_beads(
        tmp_path, "plain", config.ProjectBeads(database="plain")
    ) is None
    assert not (tmp_path / "brainspaces" / "plain" / "project.yaml").exists()


def test_record_project_beads_does_not_retract_manual_declaration(tmp_path: Path):
    # If the project already has a manual mode declaration (e.g. mode: none),
    # a "default" wire call must not overwrite it.
    config.write_project_config(
        tmp_path, "brain-only", config.ProjectBeads(mode="none"),
    )
    config.record_project_beads(tmp_path, "brain-only", config.ProjectBeads())
    assert config.load_project_config(tmp_path, "brain-only").mode == "none"


# --------------------------------------------------------------------------- per-project skills


def _project_yaml(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / "brainspaces" / name / ".brain" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return path


def test_load_project_skills_missing_file_is_empty(tmp_path: Path):
    assert config.load_project_skills(tmp_path, "ghost") == ()


def test_load_project_skills_reads_list(tmp_path: Path):
    _project_yaml(tmp_path, "p", "skills:\n  - misc/x\n  - misc/y\n")
    assert config.load_project_skills(tmp_path, "p") == ("misc/x", "misc/y")


def test_load_project_skills_preserves_operator_selection(tmp_path: Path):
    _project_yaml(tmp_path, "p", "skills:\n  - brain/operate-execution\n  - misc/x\n")
    assert config.load_project_skills(tmp_path, "p") == ("brain/operate-execution", "misc/x")


def test_load_project_subagents_missing_file_is_empty(tmp_path: Path):
    assert config.load_project_subagents(tmp_path, "ghost") == ()


def test_load_project_subagents_reads_list(tmp_path: Path):
    _project_yaml(
        tmp_path,
        "p",
        "subagents:\n  - reviewer\n  - reviewer\n  - helper\n",
    )
    assert config.load_project_subagents(tmp_path, "p") == ("reviewer", "helper")


def test_write_project_config_preserves_skills(tmp_path: Path):
    _project_yaml(tmp_path, "p", "skills:\n  - misc/keep\n")
    config.write_project_config(tmp_path, "p", config.ProjectBeads(mode="embedded"))
    assert config.load_project_skills(tmp_path, "p") == ("misc/keep",)
    assert config.load_project_config(tmp_path, "p").mode == "embedded"


def test_write_project_config_preserves_subagents(tmp_path: Path):
    _project_yaml(tmp_path, "p", "subagents:\n  - reviewer\n")
    config.write_project_config(tmp_path, "p", config.ProjectBeads(mode="embedded"))
    assert config.load_project_subagents(tmp_path, "p") == ("reviewer",)
    assert config.load_project_config(tmp_path, "p").mode == "embedded"


# --------------------------------------------------------------------------- sync section


def test_sync_defaults_when_section_absent(tmp_path):
    (tmp_path / "config.yaml").write_text("version: 3\n", encoding="utf-8")
    assert config.load_config(tmp_path).sync == config.SyncConfig(enabled=True, max_file_size=1024 ** 2)
    assert config.load_config(tmp_path / "missing").sync.enabled is True


@pytest.mark.parametrize(("value", "expected"), [
    ("2048", 2048), ("500KB", 500 * 1024), ("1MB", 1024 ** 2), ("2 gb", 2 * 1024 ** 3), ("10B", 10)])
def test_sync_max_file_size_accepts_bytes_and_units(tmp_path, value, expected):
    (tmp_path / "config.yaml").write_text(f"sync:\n  enabled: false\n  max-file-size: {value}\n", encoding="utf-8")
    loaded = config.load_config(tmp_path).sync
    assert loaded.enabled is False and loaded.max_file_size == expected


@pytest.mark.parametrize("declaration", [
    "sync: []", "sync: {enabled: maybe}", "sync: {max-file-size: big}", "sync: {max-file-size: -1}",
    "sync: {max-file-size: 5K}"])
def test_sync_rejects_invalid_values(tmp_path, declaration):
    (tmp_path / "config.yaml").write_text(declaration, encoding="utf-8")
    with pytest.raises(ValueError, match="sync"):
        config.load_config(tmp_path)


@pytest.mark.parametrize("text", ["version: 2\npackaged-subagents: [worker]\nretro: {}\n", "beads: {mode: none}\n", "# empty\n"])
def test_obsolete_project_settings_preserve_declaration(tmp_path, text):
    declaration = tmp_path / "brainspaces/example/.brain/project.yaml"
    declaration.parent.mkdir(parents=True)
    declaration.write_bytes(text.encode())
    findings = config.obsolete_project_settings(tmp_path, "example")
    assert len(findings) == (2 if "packaged-subagents" in text else 0)
    assert all("obsolete and ignored" in finding for finding in findings)
    assert declaration.read_bytes() == text.encode()


def test_obsolete_settings_reject_nonmapping(tmp_path):
    declaration = tmp_path / "brainspaces/example/.brain/project.yaml"
    declaration.parent.mkdir(parents=True)
    declaration.write_text("[not, a, mapping]\n")
    with pytest.raises(ValueError, match="expected a YAML mapping"):
        config.obsolete_project_settings(tmp_path, "example")
