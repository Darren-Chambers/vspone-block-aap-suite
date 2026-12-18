"""Unit tests for playbooks/filter_plugins/vsp_fabrics.py."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("vsp_fabrics", ROOT / "playbooks" / "filter_plugins" / "vsp_fabrics.py")
vf = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vf)


def test_identity_from_facts():
    switches = [{"name": "10:00:c4:f5:7c:00:00:01", "switch_user_friendly_name": "sw-a2", "principal": "false"},
                {"name": "10:00:C4:F5:7C:00:00:02", "switch-user-friendly-name": "sw-a1", "principal": "true"}]
    zoning = {"effective-configuration": {"cfg_name": "FabA_cfg"}}
    ns = [{"port_name": "1", "fc4_features": "FCP-Target"}, {"port_name": "2", "fc4_features": "FCP-Initiator"},
          {"port_name": "3", "fc4_features": "FCP-Initiator"}]
    ident = vf.fabric_identity(switches, zoning, ns)
    assert ident == {"fabric_name": "FabA_cfg", "fabric_wwn": "10:00:c4:f5:7c:00:00:02", "principal_switch": "sw-a1",
                     "switches": 2, "effective_config": "FabA_cfg", "devices": 3, "targets": 1, "initiators": 2}
    named = vf.fabric_identity([dict(switches[1], fabric_user_friendly_name="FabricA")], zoning, [])
    assert named["fabric_name"] == "FabricA"


def test_tokens():
    assert vf.port_token("CL7-D") == "CL7D"
    assert vf.model_token("VSP One B28") == "B28"
    assert vf.hba_token("Glasgow-HBA1", "Glasgow") == "HBA1"
    assert vf.hba_token("RHEL1_host2", "rhel1") == "host2"
    assert vf.hba_token("other-name", "Glasgow") == "other-name"
    assert vf.hba_token("Glasgow-HBA1", "Glasgow", "host5") == "host5"
    assert vf.fos_vfid("") == -1 and vf.fos_vfid("128") == 128


def test_default_names_match_the_agreed_scheme():
    names = vf.sample_names({})
    assert names == {"host_alias": "RHEL1_host2", "storage_alias": "B28_810045_CL7D",
                     "zone_standard": "RHEL1_host2__B28_810045_CL7D", "zone_peer": "PZ_B28_810045_CL7D"}
    assert vf.template_errors({}) == []


def test_template_errors():
    assert "unknown token(s) {host}" in vf.template_errors({"host_alias": "{host}_{hba}"})[0]
    assert "does not accept" in vf.template_errors({"zone_peer": "1_{storage_alias}"})[0]
    assert "does not accept" in vf.template_errors({"host_alias": "{server}.{hba}"})[0]
    long_name = "x" * 40 + "_{server}_{hba}_{wwn}"
    assert "at most 64 characters" in vf.template_errors({"host_alias": long_name})[0]


def test_slot_owner_compares_ids_as_text():
    creds = [{"name": "Storage Toolkit | Fabric CoE_FabA", "credential_type": 41, "inputs": {"fabric_wwn": "10:00:aa"}},
             {"name": "Storage Toolkit | Fabric CoE_FabB", "credential_type": "42", "inputs": {"fabric_wwn": "10:00:bb"}}]
    assert vf.slot_owner(creds, "41", "10:00:BB") == "Storage Toolkit | Fabric CoE_FabA"
    assert vf.slot_owner(creds, 41, "10:00:aa") == ""
    assert vf.slot_owner(creds, 42, "10:00:cc") == "Storage Toolkit | Fabric CoE_FabB"
    assert vf.slot_owner([], 41, "x") == ""
