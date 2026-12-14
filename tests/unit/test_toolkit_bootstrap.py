# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for playbooks/filter_plugins/toolkit_bootstrap.py."""

import importlib.util
import json
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("toolkit_bootstrap", ROOT / "playbooks" / "filter_plugins" / "toolkit_bootstrap.py")
tb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tb)


def test_changed_ignores_extra_api_fields_and_key_order():
    existing = {"id": 5, "name": "x", "inputs": {"b": 1, "a": 2}, "modified": "today"}
    assert tb.tb_changed(existing, {"name": "x", "inputs": {"a": 2, "b": 1}}) == []
    assert tb.tb_changed(existing, {"name": "y", "description": ""}) == ["description", "name"]


def test_survey_choices_as_string_or_list():
    desired = {"name": "s", "description": "", "spec": [{"variable": "v", "choices": ["Dry run", "Apply"]}]}
    stored = {"name": "s", "description": "", "spec": [{"variable": "v", "choices": "Dry run\nApply", "new_question": False}]}
    assert not tb.tb_survey_differs(stored, desired)
    stored["spec"][0]["choices"] = "Apply"
    assert tb.tb_survey_differs(stored, desired)
    assert tb.tb_survey_differs({}, desired)


def test_pick_aap_credential():
    creds = [{"id": 1, "name": "machine", "kind": "ssh"}, {"id": 2, "name": "aap", "kind": "controller"}]
    assert tb.tb_pick_aap_credential(creds)["id"] == 2
    assert tb.tb_pick_aap_credential(creds, "machine")["id"] == 1
    assert tb.tb_pick_aap_credential([{"id": 3, "name": "only", "kind": "cloud"}])["id"] == 3
    assert tb.tb_pick_aap_credential([{"id": 1, "kind": "ssh"}, {"id": 2, "kind": "vault"}]) is None


def test_has_aap_credential_keeps_customer_choice():
    assert tb.tb_has_aap_credential([{"id": 20, "kind": "controller"}], 20)
    assert tb.tb_has_aap_credential([{"id": 99, "kind": "controller"}], 20)  # least-privilege swap kept
    assert not tb.tb_has_aap_credential([{"id": 5, "kind": "ssh"}], 20)
    assert not tb.tb_has_aap_credential([], 20)


def test_config_references_existing_files():
    config = yaml.safe_load((ROOT / "config" / "aap_objects.yml").read_text())
    for ct in config["credential_types"]:
        assert yaml.safe_load((ROOT / ct["inputs"]).read_text())["fields"]
        assert yaml.safe_load((ROOT / ct["injectors"]).read_text())["extra_vars"]
    names = set()
    for jt in config["job_templates"]:
        assert jt["name"].startswith("Storage Toolkit | ") and jt["name"] not in names
        names.add(jt["name"])
        assert (ROOT / jt["playbook"]).is_file(), jt["playbook"]
        if "survey" in jt:
            survey = json.loads((ROOT / jt["survey"]).read_text())
            assert survey["name"] == jt["name"], (survey["name"], jt["name"])
            assert len({q["variable"] for q in survey["spec"]}) == len(survey["spec"])


def test_every_playbook_has_a_job_template():
    config = yaml.safe_load((ROOT / "config" / "aap_objects.yml").read_text())
    listed = {jt["playbook"] for jt in config["job_templates"]} | set(config.get("generated_playbooks", []))
    for playbook in (ROOT / "playbooks").glob("*.yml"):
        assert "playbooks/" + playbook.name in listed, playbook.name
