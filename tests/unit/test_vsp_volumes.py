# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for playbooks/filter_plugins/vsp_volumes.py."""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("vsp_volumes", ROOT / "playbooks" / "filter_plugins" / "vsp_volumes.py")
vv = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vv)

POOLS = [
    {"pool_id": 1, "pool_name": "DP-Pool", "pool_type": "HDP", "available_volume_capacity_mb": 10 * 1024 * 1024,
     "total_pool_capacity_mb": 20 * 1024 * 1024, "pool_status": "NORMAL"},
    {"pool_id": 2, "pool_name": "Tiered", "pool_type": "HDT", "available_volume_capacity_mb": 1024 * 1024,
     "total_pool_capacity_mb": 2 * 1024 * 1024, "pool_status": "NORMAL"},
    {"pool_id": 9, "pool_name": "snap", "pool_type": "HTI", "available_volume_capacity_mb": 1, "total_pool_capacity_mb": 1},
]
PORTS = [
    {"port_id": "CL1-A", "port_type": "FIBRE", "port_mode": "FCP-SCSI", "port_attributes": ["TAR"]},
    {"port_id": "CL2-A", "port_type": "FIBRE", "port_mode": "FCP-SCSI", "port_attributes": ["TAR"]},
    {"port_id": "CL3-B", "port_type": "FIBRE", "port_mode": "FC-NVMe", "port_attributes": ["TAR"]},
    {"port_id": "CL5-A", "port_type": "ISCSI", "port_mode": "", "port_attributes": ["TAR"]},
]
CORK = {"name": "Cork", "os_type": "LINUX", "host_mode_options": [],
        "wwns": [{"wwn": "20:00:00:00:aa:dd:ca:01", "nickname": "Cork-HBA1"},
                 {"wwn": "20:00:00:00:aa:dd:ca:02", "nickname": "Cork-HBA2"}]}
DUBLIN = {"name": "Dublin", "os_type": "LINUX", "host_mode_options": [54],
          "wwns": [{"wwn": "20:00:00:00:aa:dd:c9:01", "nickname": "Dublin-HBA1"},
                   {"wwn": "20:00:00:00:aa:dd:c9:02", "nickname": "Dublin-HBA2"}]}
HGS = [
    {"port_id": "CL1-A", "host_group_name": "Cork-1A", "host_group_id": 5,
     "wwns": [{"id": "20000000AADDCA01"}], "lun_paths": [{"ldev_id": 100, "lun": 0}, {"ldev_id": 101, "lun": 1}]},
    {"port_id": "CL2-A", "host_group_name": "Cork-2A", "host_group_id": 5,
     "wwns": [{"id": "20000000AADDCA02"}], "lun_paths": [{"ldev_id": 100, "lun": 0}, {"ldev_id": 101, "lun": 2}]},
    {"port_id": "CL1-A", "host_group_name": "Other", "host_group_id": 6, "wwns": [{"id": "1111111111111111"}], "lun_paths": []},
]


def answers(**kw):
    base = {"name": "app", "first_number": 1, "count": 2, "size": 100, "unit": "GiB", "pool_id": 1,
            "capacity_saving": "Disabled", "data_reduction_share": "No", "tiering_policy": "Default",
            "lun_alignment": "Yes", "ports": [vv.PORT_EXISTING]}
    base.update(kw)
    return base


def test_survey_lists_servers_pools_and_fc_ports():
    survey = vv.attach_survey({"serial": "810045", "model": "VSP One B28"}, POOLS, PORTS, HGS, [CORK, DUBLIN],
                              {"Prod": ["Cork", "Dublin"]}, "Storage Toolkit | Volumes | Create and Attach | X", "now")
    q = {s["variable"]: s for s in survey["spec"]}
    assert q["vol_servers"]["choices"][0] == "Group: Prod  (2 servers)"
    assert "Cork  (CL1-A, CL2-A · 2 LUNs)" in q["vol_servers"]["choices"]
    assert "Dublin  (no allocation on this array)" in q["vol_servers"]["choices"]
    assert [c.split(":")[0] for c in q["vol_pool"]["choices"]] == ["1", "2"]  # HTI excluded
    assert q["vol_ports"]["choices"] == [vv.PORT_EXISTING, "CL1-A  (2 host groups)", "CL2-A  (1 host groups)"]
    assert vv.label_value(q["vol_pool"]["choices"][0]) == "1: DP-Pool"
    assert all(s["type"] in ("text", "integer", "multiplechoice", "multiselect") for s in survey["spec"])


def test_existing_host_groups_with_aligned_luns():
    plan = vv.attach_plan(answers(), [CORK], POOLS, HGS, [4660, 4661, 4662])
    assert plan["errors"] == []
    assert [v["ldev_hex"] for v in plan["volumes"]] == ["00:12:34", "00:12:35"]
    assert [v["name"] for v in plan["volumes"]] == ["app01", "app02"]
    assert plan["host_groups_create"] == []
    # CL1-A uses 0,1; CL2-A uses 0,2 -> first common free LUNs are 3 and 4
    for m in plan["mappings"]:
        assert [p["lun"] for p in m["lun_paths"]] == [3, 4]


def test_unaligned_luns_fill_each_host_group():
    plan = vv.attach_plan(answers(lun_alignment="No"), [CORK], POOLS, HGS, [10, 11])
    luns = {m["port"]: [p["lun"] for p in m["lun_paths"]] for m in plan["mappings"]}
    assert luns == {"CL1-A": [2, 3], "CL2-A": [1, 3]}


DUBLIN_FAB = dict(DUBLIN, wwns=[dict(DUBLIN["wwns"][0], allowed_ports=["CL1-A"]),
                                 dict(DUBLIN["wwns"][1], allowed_ports=["CL2-A"])])
LAYOUT = {"serial": "810045"}


def test_new_host_groups_place_wwns_by_allowed_ports():
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A"]), [DUBLIN_FAB], POOLS, HGS, [20, 21], PORTS, LAYOUT)
    assert plan["errors"] == []
    created = {h["port"]: h for h in plan["host_groups_create"]}
    assert created["CL1-A"]["wwns"] == [{"wwn": "20000000AADDC901", "nickname": "Dublin-HBA1"}]
    assert created["CL2-A"]["wwns"] == [{"wwn": "20000000AADDC902", "nickname": "Dublin-HBA2"}]
    assert created["CL1-A"]["host_mode"] == "LINUX" and created["CL1-A"]["host_mode_options"] == [54]
    assert all(m["new"] and [p["lun"] for p in m["lun_paths"]] == [0, 1] for m in plan["mappings"])


def test_fallback_puts_every_wwn_on_every_chosen_port():
    plan = vv.attach_plan(answers(ports=["CL1-A"], fallback=True), [DUBLIN], POOLS, HGS, [20, 21])
    assert len(plan["host_groups_create"][0]["wwns"]) == 2


def test_group_alignment_across_servers():
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A"], count=1), [CORK, DUBLIN_FAB], POOLS, HGS, [30], PORTS, LAYOUT)
    luns = {(m["server"], m["port"]): m["lun_paths"][0]["lun"] for m in plan["mappings"]}
    assert set(luns.values()) == {3}  # Cork reuses its HGs (0,1 / 0,2 used); Dublin's new HGs follow


@pytest.mark.parametrize("kw, message", [
    ({"ports": [vv.PORT_EXISTING]}, "has no host groups on this array"),
    ({"pool_id": 7}, "pool 7 not found"),
    ({"size": 20, "unit": "TiB", "count": 1}, "has 10.0 TiB free"),
    ({"tiering_policy": "Level 1"}, "needs an HDT pool"),
    ({"data_reduction_share": "Yes"}, "needs capacity saving"),
    ({"name": "bad name"}, "may contain only"),
    ({"name": "x" * 31}, "exceed 32 characters"),
])
def test_plan_errors(kw, message):
    plan = vv.attach_plan(answers(**kw), [DUBLIN], POOLS, HGS, [40, 41])
    assert any(message in e for e in plan["errors"]), plan["errors"]


def test_capacity_saving_downgrades_capacity_error_to_warning():
    plan = vv.attach_plan(answers(size=20, unit="TiB", count=1, capacity_saving="Compression"), [CORK], POOLS, HGS, [1])
    assert plan["errors"] == [] and "capacity saving may reduce this" in plan["warnings"][0]


def test_not_enough_free_ldev_ids():
    plan = vv.attach_plan(answers(count=3), [CORK], POOLS, HGS, [1, 2])
    assert any("only 2 free LDEV IDs" in e for e in plan["errors"])


def test_host_group_name_clash():
    other = dict(DUBLIN, name="Other")
    plan = vv.attach_plan(answers(ports=["CL1-A"], fallback=True), [other], POOLS, HGS, [1, 2])
    assert any("already exists on CL1-A" in e for e in plan["errors"])


@pytest.mark.parametrize("value, expected", [("4660", 4660), ("0x1234", 4660), ("00:12:34", 4660), ("", None)])
def test_parse_ldev_id(value, expected):
    assert vv.parse_ldev_id(value) == expected


def test_parse_ldev_id_rejects_garbage():
    with pytest.raises(ValueError):
        vv.parse_ldev_id("12:zz:00")


def test_survey_defaults_dedupe_and_drs_on_vsp_one():
    spec = vv.attach_survey({"serial": "810045", "model": "VSP One B28"}, POOLS, PORTS, HGS, [], {},
                                     "t", "now")["spec"]
    by_var = {q["variable"]: q for q in spec}
    assert by_var["vol_capacity_saving"]["default"] == "Deduplication and Compression"
    assert by_var["vol_data_reduction_share"]["default"] == "Yes"
    other = vv.attach_survey({"serial": "1", "model": "VSP E1090"}, POOLS, PORTS, HGS, [], {}, "t", "now")
    assert {q["variable"]: q for q in other["spec"]}["vol_data_reduction_share"]["default"] == "No"


def test_plan_rejects_port_switched_to_nvme_since_refresh():
    nvme = [{"port_id": "CL1-A", "port_type": "FIBRE", "port_mode": "FC-NVMe", "port_attributes": ["TAR"]}]
    plan = vv.attach_plan(answers(ports=["CL1-A"]), [DUBLIN], POOLS, HGS, [20, 21], nvme)
    assert any("CL1-A is no longer an FC SCSI target" in e for e in plan["errors"])
    ok = vv.attach_plan(answers(ports=["CL1-A"], fallback=True), [DUBLIN], POOLS, HGS, [20, 21], PORTS)
    assert ok["errors"] == []


@pytest.mark.parametrize("text,want", [("19:95", 0x1995), ("00:19:95", 0x1995), ("0x1995", 0x1995), ("6549", 6549), ("", None)])
def test_parse_ldev_id_forms(text, want):
    assert vv.parse_ldev_id(text) == want


def test_names_have_no_delimiter_and_plan_shows_settings_and_wwns():
    plan = vv.attach_plan(answers(name="Glasgow-App-", ports=["CL1-A", "CL2-A"], capacity_saving="Deduplication and Compression",
                                  data_reduction_share="Yes", alua="Yes"), [DUBLIN_FAB], POOLS, HGS, [20, 21], PORTS, LAYOUT)
    assert [v["name"] for v in plan["volumes"]] == ["Glasgow-App-01", "Glasgow-App-02"]
    assert "capacity saving Deduplication and Compression, data reduction share Yes, tiering Default, ALUA Yes" in plan["summary"]
    assert "  Dublin on CL1-A: host mode LINUX, options 54, WWNs 20000000AADDC901 (Dublin-HBA1)" in plan["summary"]


# ---- WWN placement rules ----
NS_PORTS = [dict(p, wwn=w) for p, w in zip(PORTS, ["50060e8000000001", "50060e8000000002", "50060e8000000003", ""])]
NS = {"serial": "810045", "nameserver": {"50:06:0e:80:00:00:00:01": "FabA", "50060e8000000002": "FabB",
                                         "20:00:00:00:aa:dd:c9:01": "FabA", "20:00:00:00:aa:dd:c9:02": "FabB"}}


def _ports(plan):
    return {p["wwn"][-2:]: (p["ports"], p["rule"]) for p in plan["placements"]}


def test_no_rule_and_no_fallback_stops():
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A"]), [DUBLIN], POOLS, HGS, [20, 21], PORTS)
    assert sum("can't work out which ports it reaches" in e for e in plan["errors"]) == 2
    assert plan["host_groups_create"] == []


def test_allowed_ports_scoped_to_array_serial():
    dublin = dict(DUBLIN, wwns=[dict(DUBLIN["wwns"][0], allowed_ports=["CL1-A", "999:CL2-A"]),
                                dict(DUBLIN["wwns"][1], allowed_ports=["810045:CL2-A"])])
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A"]), [dublin], POOLS, HGS, [20, 21], PORTS, {"serial": "810045"})
    assert plan["errors"] == []
    assert _ports(plan) == {"01": (["CL1-A"], "allowed ports"), "02": (["CL2-A"], "allowed ports")}
    other = vv.attach_plan(answers(ports=["CL2-A"]), [dublin], POOLS, HGS, [20, 21], PORTS, {"serial": "810045"})
    assert any("is only allowed on CL1-A; none of those was chosen" in e for e in other["errors"])


def test_allowed_ports_never_apply_without_chosen_ports():
    dublin = dict(DUBLIN, wwns=[dict(w, allowed_ports=[p]) for w, p in zip(DUBLIN["wwns"], ["CL1-A", "CL2-A"])])
    plan = vv.attach_plan(answers(), [dublin], POOLS, HGS, [20, 21], PORTS)
    assert plan["errors"] == ["Dublin has no host groups on this array: choose ports for new host groups"]


def test_chosen_port_no_wwn_may_use_is_a_warning():
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A", "CL4-A"]), [DUBLIN_FAB], POOLS, HGS, [20, 21], None, LAYOUT)
    assert plan["errors"] == []
    assert plan["warnings"] == ["port CL4-A was chosen but no WWN may use it, so it is not used"]


def test_index_and_placement_check_without_array_calls():
    index = vv.hg_index(HGS)
    assert index["20000000AADDCA01"] == [["CL1-A", 5, "Cork-1A"]]
    ok = vv.placement_check(answers(), [CORK], index, "810045")
    assert ok["errors"] == [] and {(e["port"], e["name"]) for e in ok["existing"]} == {("CL1-A", "Cork-1A"), ("CL2-A", "Cork-2A")}
    stop = vv.placement_check(answers(ports=["CL1-A"]), [DUBLIN], index, "810045")
    assert len(stop["errors"]) == 2 and stop["existing"] == []
    assert vv.index_stale(ok["existing"], HGS) == []
    changed = [dict(HGS[0], wwns=[])] + HGS[1:]
    assert "Cork-1A on CL1-A has changed since the last refresh" in vv.index_stale(ok["existing"], changed)[0]


def test_waves_never_put_two_operations_on_one_port():
    two = [dict(DUBLIN_FAB, name="Dublin"), dict(DUBLIN_FAB, name="Derry")]
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A"]), two, POOLS, HGS, [20, 21], PORTS, LAYOUT)
    assert plan["errors"] == []
    assert [sorted(i["port"] for i in wave) for wave in plan["waves"]] == [["CL1-A", "CL2-A"], ["CL1-A", "CL2-A"]]
    first = plan["waves"][0][0]
    assert first["new"] and first["wwns"] and first["host_mode"] == "LINUX" and first["lun_paths"]


def test_nameserver_places_each_wwn_in_its_fabric():
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A"]), [DUBLIN], POOLS, HGS, [20, 21], NS_PORTS, NS)
    assert plan["errors"] == []
    assert _ports(plan) == {"01": (["CL1-A"], "fabric FabA, nameserver"), "02": (["CL2-A"], "fabric FabB, nameserver")}


def test_allowed_port_outside_nameserver_fabric_stops():
    dublin = dict(DUBLIN, wwns=[dict(DUBLIN["wwns"][0], allowed_ports=["CL2-A"]), DUBLIN["wwns"][1]])
    plan = vv.attach_plan(answers(ports=["CL1-A", "CL2-A"]), [dublin], POOLS, HGS, [20, 21], NS_PORTS, NS)
    assert any("allowed on CL2-A, which the nameserver shows outside its fabric FabA" in e for e in plan["errors"])


def test_existing_host_group_missing_a_wwn_is_refused():
    plan = vv.attach_plan(answers(ports=["CL1-A"], fallback=True), [CORK], POOLS, HGS, [20, 21])
    assert any("does not contain 20000000AADDCA02" in e for e in plan["errors"])


def test_existing_host_group_wins_over_other_rules():
    cork = dict(CORK, wwns=[dict(w, allowed_ports=["CL3-B"]) for w in CORK["wwns"]])
    plan = vv.attach_plan(answers(), [cork], POOLS, HGS, [20, 21], PORTS, LAYOUT)
    assert plan["errors"] == []
    assert _ports(plan) == {"01": (["CL1-A"], "existing host group"), "02": (["CL2-A"], "existing host group")}


def test_no_placement_data_stops_with_a_hint():
    plan = vv.attach_plan(answers(ports=["CL1-A"]), [DUBLIN], POOLS, HGS, [20, 21], PORTS, LAYOUT)
    assert any("Give it allowed ports on the server record, or tick 'Put it on every chosen port'" in e
               for e in plan["errors"])


def test_async_jobs_skips_tasks_that_did_not_start():
    jobs = vv.async_jobs({"system": {"ansible_job_id": "1"}, "ports": {"skipped": True}},
                         {"results": [{"ansible_job_id": "2"}, {"skipped": True}]}, "details")
    assert [(j["key"], j["job"]["ansible_job_id"]) for j in jobs] == [("system", "1"), ("details", "2")]


def test_unique_host_groups_prefers_first():
    detailed = dict(HGS[0], wwns=[{"id": "X"}])
    assert vv.unique_host_groups([detailed, dict(HGS[0], wwns=[]), HGS[1]]) == [detailed, HGS[1]]


def test_collection_report():
    listing = {"/usr/share/ansible/collections/ansible_collections": {"hitachivantara.vspone_block": {"version": "4.9.2"}},
               "/runner/requirements_collections/ansible_collections": {"hitachivantara.vspone_block": {"version": "4.8.0"}}}
    installed = vv.collection_versions(listing)
    lines = vv.collection_report([{"name": "hitachivantara.vspone_block", "tested": "4.9.2", "for": "x"},
                                  {"name": "brocade.fos", "tested": "3.0.0", "for": "y"}], installed)
    assert lines[0].startswith("OK      hitachivantara.vspone_block 4.9.2") and "also found: 4.8.0" in lines[0]
    assert lines[1].startswith("MISSING  brocade.fos")


def test_async_job_labels_name_the_host_group():
    jobs = vv.async_jobs({}, {"results": [{"ansible_job_id": "1", "vol_item": {"port": "CL1-B", "name": "Glasgow"}}]}, "details")
    assert jobs[0]["label"] == "Glasgow on CL1-B"


def test_nameserver_map_from_both_fabrics():
    ns = vv.nameserver_map({"CoE_FabA": [{"port_name": "20:00:00:00:aa:dd:c9:01"}, {"port_name": "50:06:0e:80:00:00:00:01"},
                                         {"port_name": "10:00:00:00:00:00:00:99"}],
                            "CoE_FabB": [{"port-name": "20:00:00:00:aa:dd:c9:02"}, {"port_name": "10:00:00:00:00:00:00:99"}]})
    assert ns == {"20000000AADDC901": "CoE_FabA", "50060E8000000001": "CoE_FabA", "20000000AADDC902": "CoE_FabB"}


def test_early_check_defers_to_the_nameserver_when_fabrics_exist():
    index = vv.hg_index(HGS)
    stop = vv.placement_check(answers(ports=["CL1-A"]), [DUBLIN], index, "810045")
    assert len(stop["errors"]) == 2
    wait = vv.placement_check(answers(ports=["CL1-A"]), [DUBLIN], index, "810045", fabrics=True)
    assert wait["errors"] == []


def test_unseen_wwn_is_explained():
    placement = {"serial": "810045", "nameserver": {"50060e8000000001": "FabA"}}
    plan = vv.attach_plan(answers(ports=["CL1-A"]), [DUBLIN], POOLS, HGS, [20, 21], NS_PORTS, placement)
    assert any("not logged in to any onboarded fabric" in e for e in plan["errors"])
