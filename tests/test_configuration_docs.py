import re
from pathlib import Path

import yaml
import pytest

from dotbrain import config, skills


def _extract_yaml_block(doc: str, heading: str) -> str:
    pattern = rf"## `{re.escape(heading)}`\n.*?```yaml\n(.*?)\n```"
    match = re.search(pattern, doc, re.DOTALL)
    assert match, f"missing YAML example for {heading}"
    return match.group(1)


@pytest.mark.parametrize("page", ["docs/configuration.md", "docs/zh/configuration.md"])
def test_configuration_doc_examples_match_runtime_config(tmp_path: Path, page: str):
    doc = Path(page).read_text(encoding="utf-8")
    dotbrain_home = tmp_path / "dotbrain"
    project_root = dotbrain_home / "brainspaces" / "demo" / ".brain"
    project_root.mkdir(parents=True)

    config_yaml = _extract_yaml_block(doc, "config.yaml")
    project_yaml = _extract_yaml_block(doc, "project.yaml")

    (dotbrain_home / "config.yaml").write_text(config_yaml + "\n", encoding="utf-8")
    (project_root / "project.yaml").write_text(project_yaml + "\n", encoding="utf-8")

    global_doc = yaml.safe_load(config_yaml)
    project_doc = yaml.safe_load(project_yaml)

    loaded_global = config.load_config(dotbrain_home)
    assert loaded_global.version == global_doc["version"]
    assert loaded_global.beads_server.host == global_doc["beads"]["server"]["host"]
    assert loaded_global.beads_server.port == global_doc["beads"]["server"]["port"]
    assert loaded_global.beads_server.user == global_doc["beads"]["server"]["user"]
    assert loaded_global.beads_server.ssh_host == global_doc["beads"]["server"]["ssh_host"]

    loaded_project = config.load_project_config(dotbrain_home, "demo")
    assert loaded_project.mode == project_doc["beads"]["mode"]
    assert loaded_project.remote == project_doc["beads"]["remote"]
    assert loaded_project.database == project_doc["beads"]["database"]

    assert config.load_project_agents(dotbrain_home, "demo") == tuple(project_doc["agents"])
    assert config.load_project_skills(dotbrain_home, "demo") == tuple(project_doc["skills"])
    assert config.load_project_subagents(dotbrain_home, "demo") == tuple(project_doc["subagents"])

    assert loaded_global.profiles == global_doc["profiles"]
    assert loaded_global.runtimes["hermes"].global_skills is False
    assert loaded_global.skills == tuple(global_doc["skills"])
    assert loaded_global.subagents == tuple(global_doc["subagents"])
    loaded_skills = skills.load_global_config(dotbrain_home)
    assert loaded_skills.global_extra == tuple(global_doc["skills"])
    assert loaded_skills.excluded_runtimes == frozenset({"hermes"})
