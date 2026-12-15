# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for playbooks/filter_plugins/vsp_servers.py (run: pytest tests/unit)."""

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("vsp_servers", ROOT / "playbooks" / "filter_plugins" / "vsp_servers.py")
vs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vs)

VSP360_CSV = (
    "name,description,osType,wwns,wwnsUserDefinedNames\n"
    'alpha,Demo server,LINUX,"20:00:00:00:aa:cc:a1:01,20:00:00:00:aa:cc:a1:02","alpha-HBA1,alpha-HBA2"\n'
    'bravo,Demo server,VMWARE EX,"20000000AACCA201,20-00-00-00-aa-cc-a2-02",\n'
)


def test_vsp360_csv_imports_unchanged():
    result = vs.parse_servers(VSP360_CSV)
    assert result["errors"] == []
    alpha, bravo = result["servers"]
    assert alpha["os_type"] == "LINUX"
    assert alpha["connectivity"]["fc"]["wwns"][1] == {"wwn": "20:00:00:00:aa:cc:a1:02", "nickname": "alpha-HBA2"}
    assert bravo["os_type"] == "VMWARE_EX"
    assert [w["wwn"] for w in bravo["connectivity"]["fc"]["wwns"]] == [
        "20:00:00:00:aa:cc:a2:01", "20:00:00:00:aa:cc:a2:02"]


def test_extended_columns_multi_protocol_one_server():
    text = (
        "name,osType,wwns,hostNqn,hostNqnUserDefinedName,iscsiName,ipAddress,serverGroups,hostModeOptions\n"
        'charlie,linux,10:00:00:00:c9:00:00:01,nqn.2014-08.org.nvmexpress:uuid:1234,charlie-nvme,'
        'iqn.1994-05.com.redhat:charlie,192.0.2.10,"ClusterA;ClusterB","63,54"\n'
    )
    result = vs.parse_servers(text)
    assert result["errors"] == []
    server = result["servers"][0]
    assert set(server["connectivity"]) == {"fc", "nvme_fc", "iscsi"}
    assert server["connectivity"]["nvme_fc"]["nickname"] == "charlie-nvme"
    assert server["server_groups"] == ["ClusterA", "ClusterB"]
    assert server["host_mode_options"] == [54, 63]
    assert server["ip_address"] == "192.0.2.10"


def test_json_import_accepts_lists_and_wrapper():
    data = {"servers": [{"name": "delta", "osType": "WINDOWS EX",
                         "wwns": ["5000000000000001"], "wwnsUserDefinedNames": ["delta-1"]}]}
    result = vs.parse_servers(json.dumps(data))
    assert result["errors"] == []
    assert result["servers"][0]["os_type"] == "WINDOWS_EX"


@pytest.mark.parametrize("row, message", [
    ({"name": "", "osType": "LINUX", "wwns": "5000000000000001"}, "server name is required"),
    ({"name": "bad name", "osType": "LINUX", "wwns": "5000000000000001"}, "invalid server name"),
    ({"name": "vsp_servers", "osType": "LINUX", "wwns": "5000000000000001"}, "reserved"),
    ({"name": "e1", "osType": "BEOS", "wwns": "5000000000000001"}, "unknown osType"),
    ({"name": "e2", "osType": "LINUX", "wwns": "50000000000001"}, "invalid WWN"),
    ({"name": "e3", "osType": "LINUX"}, "at least one of"),
    ({"name": "e4", "osType": "LINUX", "iscsiName": "notaniqn"}, "invalid iSCSI name"),
    ({"name": "e5", "osType": "LINUX", "hostNqn": "nqn-bad"}, "invalid host NQN"),
    ({"name": "e6", "osType": "LINUX", "wwns": "5000000000000001,5000000000000002",
      "wwnsUserDefinedNames": "only-one"}, "has 1 entries but wwns has 2"),
    ({"name": "e7", "osType": "LINUX", "wwns": "5000000000000001", "hostModeOptions": "999"}, "host mode option"),
    ({"name": "e8", "osType": "LINUX", "wwns": "5000000000000001", "serverGroups": "proto_fc"}, "reserved"),
    ({"name": "e9", "osType": "LINUX", "wwns": "5000000000000001", "ipAddress": "bad host!"}, "invalid ipAddress"),
    ({"name": "e10", "osType": "LINUX", "wwns": "5000000000000001", "colour": "blue"}, "unknown field"),
])
def test_row_validation(row, message):
    result = vs.normalise_servers([row])
    assert result["servers"] == []
    assert any(message in e for e in result["errors"]), result["errors"]


def test_duplicates_within_import():
    rows = [
        {"name": "echo", "osType": "LINUX", "wwns": "5000000000000001"},
        {"name": "ECHO", "osType": "LINUX", "wwns": "5000000000000002"},
        {"name": "foxtrot", "osType": "LINUX", "wwns": "50:00:00:00:00:00:00:01"},
    ]
    errors = vs.normalise_servers(rows)["errors"]
    assert any("also used in row" in e for e in errors)
    assert any("WWN 50:00:00:00:00:00:00:01 is also used by echo" in e for e in errors)


def test_unknown_csv_column_and_missing_required():
    result = vs.parse_servers("name,wwnz\nx,1\n")
    assert any("unknown column 'wwnz'" in e for e in result["errors"])
    assert any("'osType' is missing" in e for e in result["errors"])


def test_survey_wwn_lines_with_nicknames_and_pick_list_labels():
    row = {"name": "golf", "osType": "VMWARE EX",
           "wwnLines": "10:00:00:00:c9:00:4c:db, golf-HBA1\n10:00:00:00:c9:00:4c:dc  (Fabric B sw2/12)\n"}
    result = vs.normalise_servers([row])
    assert result["errors"] == []
    wwns = result["servers"][0]["connectivity"]["fc"]["wwns"]
    assert wwns == [{"wwn": "10:00:00:00:c9:00:4c:db", "nickname": "golf-HBA1"},
                    {"wwn": "10:00:00:00:c9:00:4c:dc"}]


@pytest.mark.parametrize("os_type, mode", [
    ("LINUX", "LINUX"), ("VMWARE EX", "VMWARE_EXTENSION"), ("WINDOWS EX", "WINDOWS_EXTENSION"),
    ("HP UX", "HP"), ("OVMS", "OPEN_VMS"), ("vmware_ex", "VMWARE_EXTENSION"),
])
def test_host_mode_mapping(os_type, mode):
    assert vs.host_mode(os_type) == mode


def test_every_vsp360_os_type_is_accepted():
    for value in ("HP UX", "SOLARIS", "AIX", "WINDOWS", "LINUX", "TRU64", "OVMS",
                  "NETWARE", "VMWARE", "VMWARE EX", "WINDOWS EX"):
        assert vs.canonical_os_type(value) is not None, value


def _record(name="hotel", wwn="5000000000000001", **extra):
    row = {"name": name, "osType": "LINUX", "wwns": wwn}
    row.update(extra)
    result = vs.normalise_servers([row])
    assert result["errors"] == []
    return result["servers"][0]


def test_plan_create_and_groups():
    rec = _record(serverGroups="ClusterA", ipAddress="host.example.com")
    plan = vs.server_plan([rec], [], [], {}, "fail")
    assert plan["errors"] == []
    item = plan["items"][0]
    assert item["action"] == "create"
    assert item["groups_add"] == ["vsp_servers", "proto_fc", "vsp_reachable", "ClusterA"]
    assert "ClusterA" in plan["groups_to_create"] and "vsp_server_groups" in plan["groups_to_create"]
    assert item["variables"]["ansible_host"] == "host.example.com"


def test_plan_existing_fails_unless_update_and_is_idempotent():
    rec = _record()
    existing_vars = vs.server_host_vars(rec, {"vsp_discovered": {"os": "RHEL 9"}})
    hosts = [{"id": 7, "name": "hotel", "description": "", "variables": existing_vars}]
    membership = {"vsp_servers": ["hotel"], "proto_fc": ["hotel"], "proto_iscsi": ["hotel"]}
    assert "already exists" in vs.server_plan([rec], hosts, list(membership), membership, "fail")["errors"][0]
    plan = vs.server_plan([rec], hosts, list(membership), membership, "update")
    item = plan["items"][0]
    assert item["action"] == "update" and item["groups_remove"] == ["proto_iscsi"]
    assert item["variables"]["vsp_discovered"] == {"os": "RHEL 9"}
    membership["proto_iscsi"] = []
    plan = vs.server_plan([rec], hosts, list(membership), membership, "update")
    assert plan["items"][0]["action"] == "unchanged"


def test_plan_skip_existing():
    rec = _record()
    hosts = [{"id": 7, "name": "hotel", "description": "", "variables": {}}]
    plan = vs.server_plan([rec, _record(name="kilo", wwn="5000000000000009")], hosts, [], {}, "skip")
    assert plan["errors"] == []
    assert plan["counts"]["skip"] == 1 and plan["counts"]["create"] == 1


def test_api_hosts_parses_yaml_and_json_variables():
    hosts = vs.api_hosts([
        {"id": 1, "name": "a", "variables": "---\nvsp_os_type: LINUX\n"},
        {"id": 2, "name": "b", "variables": '{"vsp_os_type": "AIX"}', "description": "x"},
        {"id": 3, "name": "c", "variables": ""},
    ])
    assert [h["variables"].get("vsp_os_type") for h in hosts] == ["LINUX", "AIX", None]


def test_plan_rejects_identifier_owned_by_other_server():
    other = _record(name="india")
    hosts = [{"id": 1, "name": "india", "description": "", "variables": vs.server_host_vars(other)}]
    plan = vs.server_plan([_record(name="juliet")], hosts, [], {}, "fail")
    assert "already registered to india" in plan["errors"][0]


def test_plan_rejects_name_clash_with_group():
    plan = vs.server_plan([_record(name="ClusterA")], [], ["ClusterA"], {}, "fail")
    assert "inventory group already has this name" in plan["errors"][0]


def test_example_files_parse_cleanly():
    for name in ("servers_vsp360.csv", "servers_extended.csv", "servers.json"):
        result = vs.parse_servers((ROOT / "docs" / "examples" / name).read_text())
        assert result["errors"] == [], (name, result["errors"])
        assert result["servers"], name


def test_allowed_ports_column():
    result = vs.parse_servers(
        "name,osType,wwns,wwnsUserDefinedNames,wwnsAllowedPorts\n"
        'Zurich,LINUX,"20:00:00:00:aa:bb:b1:01,20:00:00:00:aa:bb:b1:02","Z-HBA1,Z-HBA2",'
        '"CL1-A cl3-a,810045:CL2-A"\n'
        'Geneva,LINUX,"20:00:00:00:aa:bb:b2:01,20:00:00:00:aa:bb:b2:02",,",CL2-B"\n')
    servers, errors = result["servers"], result["errors"]
    assert errors == []
    zurich = servers[0]["connectivity"]["fc"]["wwns"]
    assert zurich[0] == {"wwn": "20:00:00:00:aa:bb:b1:01", "nickname": "Z-HBA1", "allowed_ports": ["CL1-A", "CL3-A"]}
    assert zurich[1]["allowed_ports"] == ["810045:CL2-A"]
    geneva = servers[1]["connectivity"]["fc"]["wwns"]
    assert "allowed_ports" not in geneva[0] and geneva[1]["allowed_ports"] == ["CL2-B"]


def test_allowed_ports_errors_and_register_lines():
    errors = vs.parse_servers('name,osType,wwns,wwnsAllowedPorts\nX,LINUX,20:00:00:00:aa:bb:b3:01,"port1,CL1-A"\n')["errors"]
    assert any("invalid allowed port 'port1'" in e for e in errors)
    assert any("wwnsAllowedPorts has 2 entries but wwns has 1" in e for e in errors)
    result = vs.normalise_servers([{"name": "Y", "osType": "LINUX",
                                   "wwnLines": "20:00:00:00:aa:bb:b4:01, Y-HBA1, CL1-A CL3-A\n20:00:00:00:aa:bb:b4:02"}])
    servers, errors = result["servers"], result["errors"]
    assert errors == []
    assert servers[0]["connectivity"]["fc"]["wwns"] == [
        {"wwn": "20:00:00:00:aa:bb:b4:01", "nickname": "Y-HBA1", "allowed_ports": ["CL1-A", "CL3-A"]},
        {"wwn": "20:00:00:00:aa:bb:b4:02"}]


def test_update_line_says_what_changed():
    old = vs.parse_servers('name,osType,wwns\nG,LINUX,"20:00:00:00:aa:bb:c1:01,20:00:00:00:aa:bb:c1:02"\n')["servers"][0]
    new = vs.parse_servers('name,osType,wwns,wwnsAllowedPorts\nG,LINUX,"20:00:00:00:aa:bb:c1:01,20:00:00:00:aa:bb:c1:02","CL1-B,CL2-B"\n')["servers"][0]
    hosts = [{"id": 1, "name": "G", "description": "", "variables": vs.server_host_vars(old)}]
    plan = vs.server_plan([new], hosts, [], {}, "update")
    assert plan["items"][0]["summary"].startswith("update G (LINUX, FC x2): allowed ports")
