# -*- coding: utf-8 -*-
# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Survey building and planning for "Storage Toolkit | Volumes | Create and Attach" (FC).

vsp_attach_survey builds the per-array survey from live array facts and the server
inventory. vsp_attach_plan turns the survey answers into an exact plan: which LDEVs to
create (IDs chosen from the array's free IDs), which host groups to reuse or create on
which ports, and which LUN each volume gets. All checks happen here, before any change.
"""

from __future__ import absolute_import, division, print_function

import re

__metaclass__ = type

PORT_EXISTING = "Use the server's existing host groups"
FALLBACK_CHOICE = "Put it on every chosen port"
GROUP_PREFIX = "Group: "
LABEL_SEP = "  ("
MAX_LUN = 2047
MAX_LDEV_NAME = 32
MAX_HG_NAME = 64

CAPACITY_SAVING = {
    "Disabled": "disabled",
    "Compression": "compression",
    "Deduplication and Compression": "compression_deduplication",
}
# Models where data reduction shared volumes are the norm, so the survey defaults to them.
DRS_DEFAULT_MODELS = ("VSP ONE B",)
TIERING = {"Default": None, "Level 1": 1, "Level 2": 2, "Level 3": 3, "Level 4": 4, "Level 5": 5}

OS_HOST_MODE = {
    "HP_UX": "HP", "SOLARIS": "SOLARIS", "AIX": "AIX", "WINDOWS": "WINDOWS", "LINUX": "LINUX",
    "TRU64": "TRU64", "OVMS": "OPEN_VMS", "NETWARE": "NETWARE", "VMWARE": "VMWARE",
    "VMWARE_EX": "VMWARE_EXTENSION", "WINDOWS_EX": "WINDOWS_EXTENSION",
}


def _hex16(wwn):
    return re.sub(r"[^0-9a-fA-F]", "", str(wwn or "")).lower()


def ldev_hex(ldev_id):
    """4660 -> '00:12:34'."""
    i = int(ldev_id)
    return "%02X:%02X:%02X" % ((i >> 16) & 255, (i >> 8) & 255, i & 255)


def parse_ldev_id(value):
    """Accept 4660, '0x1234', '12:34' (CU:LDEV) or '00:12:34' (LDKC:CU:LDEV). Returns int or None for empty."""
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    if ":" in text:
        parts = text.split(":")
        if len(parts) == 2:
            parts = ["0"] + parts
        if len(parts) != 3 or not all(re.fullmatch(r"[0-9A-Fa-f]{1,2}", p) for p in parts):
            raise ValueError("invalid LDEV ID %r: use 4660, 0x1234, 12:34 or 00:12:34" % text)
        return (int(parts[0], 16) << 16) + (int(parts[1], 16) << 8) + int(parts[2], 16)
    if text.lower().startswith("0x"):
        return int(text, 16)
    if text.isdigit():
        return int(text)
    raise ValueError("invalid LDEV ID %r: use 4660, 0x1234, 12:34 or 00:12:34" % text)


def _tib(mb):
    return "%.1f TiB" % (float(mb or 0) / 1024 / 1024)


def label_value(label):
    """Strip the descriptive part of a survey choice: 'Cork  (CL1-A …)' -> 'Cork'."""
    return str(label).split(LABEL_SEP, 1)[0].strip()


def _server_hgs(server, host_groups):
    """Host groups containing any of the server's WWNs (WWNs given as strings or {wwn, nickname})."""
    wwns = {_hex16(w.get("wwn") if isinstance(w, dict) else w) for w in server.get("wwns", [])}
    return [hg for hg in host_groups or []
            if wwns & {_hex16(w.get("id")) for w in hg.get("wwns") or []}]


def _allowed_ports(item, serial):
    """Allowed ports of a WWN record that apply to this array ('CL1-A' = any array, '810045:CL1-A' = that one)."""
    ports = []
    for entry in item.get("allowed_ports") or []:
        prefix, sep, port = str(entry).upper().rpartition(":")
        if not sep or prefix == str(serial):
            ports.append(port)
    return ports


def _usable_pool(pool):
    return "HTI" not in str(pool.get("pool_type", "")).upper() and not pool.get("is_mainframe")


def _fc_target_port(port):
    return (str(port.get("port_type", "")).upper() == "FIBRE"
            and str(port.get("port_mode", "FCP-SCSI")).upper() in ("FCP-SCSI", "")
            and "TAR" in [str(a).upper() for a in port.get("port_attributes") or ["TAR"]])


def attach_survey(array, pools, ports, host_groups, servers, server_groups, template_name, refreshed):
    """Build the survey spec for one array's Create and Attach template.

    array: {serial, model}; servers: [{name, wwns:[...]}] FC servers from the inventory;
    server_groups: {group name: [server names]}.
    """
    server_choices = []
    for name in sorted(server_groups or {}):
        members = server_groups[name]
        server_choices.append("%s%s%s%d servers)" % (GROUP_PREFIX, name, LABEL_SEP, len(members)))
    for server in sorted(servers or [], key=lambda s: s["name"].lower()):
        hgs = _server_hgs(server, host_groups)
        if hgs:
            luns = {p.get("ldev_id") for hg in hgs for p in hg.get("lun_paths") or []}
            ports_used = sorted({hg.get("port_id") for hg in hgs})
            info = "%s · %d LUNs" % (", ".join(ports_used), len(luns))
        else:
            info = "no allocation on this array"
        server_choices.append("%s%s%s)" % (server["name"], LABEL_SEP, info))

    pool_choices = []
    for pool in sorted([p for p in pools or [] if _usable_pool(p)], key=lambda p: int(p["pool_id"])):
        status = "" if str(pool.get("pool_status", "NORMAL")).upper() in ("NORMAL", "POLN") else ", " + pool["pool_status"]
        pool_choices.append("%s: %s%s%s, %s free of %s%s)" % (
            pool["pool_id"], pool.get("pool_name") or "pool", LABEL_SEP, pool.get("pool_type", "?"),
            _tib(pool.get("available_volume_capacity_mb")), _tib(pool.get("total_pool_capacity_mb")), status))

    hg_count = {}
    for hg in host_groups or []:
        hg_count[hg.get("port_id")] = hg_count.get(hg.get("port_id"), 0) + 1
    port_choices = [PORT_EXISTING] + [
        "%s%s%d host groups)" % (p["port_id"], LABEL_SEP, hg_count.get(p["port_id"], 0))
        for p in sorted([p for p in ports or [] if _fc_target_port(p)], key=lambda p: p["port_id"])]

    def choice(q, var, choices, default, desc="", required=True):
        return {"question_name": q, "question_description": desc, "variable": var, "type": "multiplechoice",
                "required": required, "choices": choices, "default": default}

    spec = [
        {"question_name": "Servers", "variable": "vol_servers", "type": "multiselect", "required": True,
         "question_description": "One or more servers or server groups. Ports and LUN counts shown are on this array.",
         "choices": server_choices or ["(no FC servers registered: run Servers | Import first)"], "default": ""},
        {"question_name": "Volume name", "variable": "vol_name", "type": "text", "required": True, "min": 1,
         "max": MAX_LDEV_NAME - 2, "default": "",
         "question_description": "The number is appended as typed: app- gives app-01, app-02, ... (numbering starts at the next question)."},
        {"question_name": "First volume number", "variable": "vol_first_number", "type": "integer", "required": True,
         "min": 0, "max": 9999, "default": 1, "question_description": "Number used for the first volume's name suffix."},
        {"question_name": "Number of volumes", "variable": "vol_count", "type": "integer", "required": True,
         "min": 1, "max": 64, "default": 1, "question_description": ""},
        {"question_name": "Size", "variable": "vol_size", "type": "integer", "required": True, "min": 1,
         "max": 262144, "default": 100, "question_description": "Size of each volume."},
        choice("Unit", "vol_unit", ["GiB", "TiB"], "GiB"),
        choice("Pool", "vol_pool", pool_choices or ["(no usable pools found)"], pool_choices[0] if pool_choices else "",
               "Free capacity as reported by the array at the last refresh."),
        choice("Capacity saving", "vol_capacity_saving", list(CAPACITY_SAVING), "Deduplication and Compression"),
        choice("Data reduction share", "vol_data_reduction_share", ["No", "Yes"],
               "Yes" if str(array.get("model", "")).upper().startswith(DRS_DEFAULT_MODELS) else "No",
               "Yes creates data reduction shared volumes (needs capacity saving)."),
        choice("Tiering policy", "vol_tiering_policy", list(TIERING), "Default", "HDT pools only."),
        choice("ALUA", "vol_alua", ["No", "Yes"], "No", "Enable ALUA on the new volumes."),
        {"question_name": "Volume ID range start (optional)", "variable": "vol_ldev_start", "type": "text",
         "required": False, "min": 0, "max": 16, "default": "",
         "question_description": "Empty = first free IDs. Decimal, 0x hex, 01:2C or 00:01:2C."},
        {"question_name": "Volume ID range end (optional)", "variable": "vol_ldev_end", "type": "text",
         "required": False, "min": 0, "max": 16, "default": "", "question_description": ""},
        {"question_name": "Ports", "variable": "vol_ports", "type": "multiselect", "required": True,
         "question_description": "Either the servers' existing host groups, or ports (then the first option is "
                                 "ignored). Each WWN goes only on the chosen ports it reaches: its existing host group, "
                                 "its allowed ports, or (with switches) its fabric.",
         "choices": port_choices, "default": PORT_EXISTING},
        {"question_name": "If a WWN can't be placed", "variable": "vol_fallback", "type": "multiselect",
         "required": False, "choices": [FALLBACK_CHOICE], "default": "",
         "question_description": "Unticked: the job stops and names the WWNs it couldn't place."},
        choice("Mandate LUN ID alignment", "vol_lun_alignment", ["Yes", "No"], "Yes",
               "Yes gives each volume the same LUN on every server and path."),
        choice("Run mode", "vol_run_mode", ["Dry run", "Apply"], "Dry run",
               "Dry run shows the exact plan and changes nothing."),
    ]
    return {
        "name": template_name,
        "description": "%s serial %s, refreshed %s. Run 'Storage Toolkit | Arrays | Refresh' to update the lists."
                       % (array.get("model", "array"), array.get("serial", "?"), refreshed),
        "spec": spec,
    }


def _place(servers, host_groups, ports, use_existing, fallback, placement=None, ports_now=None):
    """Decide which host groups each server WWN goes in. Returns (targets, placed, errors, warnings).

    For each WWN the first rule with an answer wins:
      existing host group > allowed ports > nameserver fabric > fallback (opt-in) > stop.
    With no ports chosen (use_existing) only existing host groups are used.
    """
    errors, warnings = [], []
    placement = placement or {}
    serial = str(placement.get("serial") or "")
    nameserver = {_hex16(k): v for k, v in (placement.get("nameserver") or {}).items() if v}
    observed = {}
    for port in ports_now or []:
        fabric = nameserver.get(_hex16(port.get("wwn")))
        if fabric:
            observed[port.get("port_id")] = fabric

    targets = []  # {server, port, name, existing: hg or None, wwns, host_mode, host_mode_options}
    placed = []   # {server, label, wwn, ports, rule}
    by_port_name = {(hg.get("port_id"), hg.get("host_group_name")): hg for hg in host_groups or []}
    for server in servers or []:
        wwns = server.get("wwns") or []
        if not wwns:
            errors.append("%s has no FC WWNs" % server["name"])
            continue
        mode = OS_HOST_MODE.get(str(server.get("os_type", "")).upper().replace(" ", "_"))
        if mode is None:
            errors.append("%s has unknown OS type %r" % (server["name"], server.get("os_type")))
            continue
        existing = _server_hgs({"wwns": wwns}, host_groups)
        per_port = {}
        for item in wwns:
            item = item if isinstance(item, dict) else {"wwn": item}
            hexw = _hex16(item.get("wwn"))
            label = "%s %s" % (item.get("nickname") or server["name"], hexw.upper())
            in_hgs = [hg for hg in existing if hexw in {_hex16(w.get("id")) for w in hg.get("wwns") or []}]
            allowed = _allowed_ports(item, serial)
            ns_fabric = nameserver.get(hexw)
            if ns_fabric:
                wrong = [p for p in allowed if observed.get(p) and observed[p] != ns_fabric]
                if wrong:
                    errors.append("%s (%s) is allowed on %s, which the nameserver shows outside its fabric %s"
                                  % (label, server["name"], ", ".join(wrong), ns_fabric))
                    continue
            confirmed = " (confirmed by nameserver)" if ns_fabric else ""
            result, rule = [], None
            if use_existing:
                if in_hgs:
                    result, rule = [hg["port_id"] for hg in in_hgs], "existing host group"
                else:
                    message = ("%s has no host groups on this array: choose ports for new host groups" % server["name"]
                               if not existing else
                               "%s (%s) is in no host group on this array: choose ports" % (label, server["name"]))
                    if message not in errors:
                        errors.append(message)
                    continue
            else:
                on_chosen = [hg["port_id"] for hg in in_hgs if hg.get("port_id") in ports]
                if on_chosen:
                    result, rule = on_chosen, "existing host group"
                elif allowed:
                    result = [p for p in ports if p in allowed]
                    rule = "allowed ports" + confirmed
                    if not result:
                        errors.append("%s (%s) is only allowed on %s; none of those was chosen"
                                      % (label, server["name"], ", ".join(allowed)))
                        continue
                elif ns_fabric:
                    result = [p for p in ports if observed.get(p) == ns_fabric]
                    rule = "fabric %s, nameserver" % ns_fabric
                    if not result:
                        errors.append("%s (%s) is in fabric %s; no chosen port is in that fabric"
                                      % (label, server["name"], ns_fabric))
                        continue
                elif fallback:
                    result, rule = list(ports), "fallback: every chosen port"
                elif placement.get("defer_unplaced"):
                    continue  # the early check: the nameserver, read later, may still place it
                else:
                    unseen = (" It is not logged in to any onboarded fabric (check its cabling and that its port "
                              "is online), so the nameserver cannot place it." if nameserver else "")
                    errors.append("%s (%s): can't work out which ports it reaches.%s Give it allowed ports on the "
                                  "server record, or tick 'Put it on every chosen port'" % (label, server["name"], unseen))
                    continue
            placed.append({"server": server["name"], "label": label, "wwn": hexw.upper(), "ports": result,
                           "rule": rule})
            for port in result:
                per_port.setdefault(port, []).append(item)

        for port, items in per_port.items():
            on_port = [hg for hg in existing if hg.get("port_id") == port]
            if on_port:
                hg = on_port[0]
                have = {_hex16(w.get("id")) for w in hg.get("wwns") or []}
                missing = [_hex16(i.get("wwn")).upper() for i in items if _hex16(i.get("wwn")) not in have]
                if missing:
                    errors.append("host group %s on %s does not contain %s; adding WWNs to an existing host group "
                                  "is not supported yet" % (hg["host_group_name"], port, ", ".join(missing)))
                    continue
                targets.append({"server": server["name"], "port": port, "name": hg["host_group_name"], "existing": hg})
                continue
            hg_name = server["name"][:MAX_HG_NAME]
            if (port, hg_name) in by_port_name:
                errors.append("host group %s already exists on %s with other WWNs" % (hg_name, port))
                continue
            targets.append({"server": server["name"], "port": port, "name": hg_name, "existing": None,
                            "wwns": items, "host_mode": mode,
                            "host_mode_options": server.get("host_mode_options") or []})
    used = {port for t in targets for port in [t["port"]]}
    for port in ports:
        if port not in used:
            warnings.append("port %s was chosen but no WWN may use it, so it is not used" % port)
    return targets, placed, errors, warnings


def attach_plan(answers, servers, pools, host_groups, free_ldev_ids, ports_now=None, placement=None):
    """Plan a Create and Attach run.

    answers: survey answers with pool_id / ports already reduced to values (see playbook);
    servers: [{name, wwns:[{wwn, nickname}], os_type, host_mode_options}] selected servers;
    host_groups: hv_hg_facts hostGroups (query wwns, ldevs) for the whole array;
    free_ldev_ids: free LDEV IDs from hv_ldev_facts (in range when one was given);
    ports_now: hv_storage_port_facts port_data read at run time; chosen ports must still be FC SCSI targets;
    placement: {serial, nameserver: {wwn: fabric} from onboarded switches};
    answers['fallback']: put WWNs that no rule places on every chosen port.
    """
    errors, warnings = [], []
    count = int(answers.get("count", 1))
    size = int(answers.get("size", 0))
    unit = answers.get("unit", "GiB")
    size_mb = size * (1024 * 1024 if unit == "TiB" else 1024)
    name = str(answers.get("name", "")).strip()
    first = int(answers.get("first_number", 1))
    saving = CAPACITY_SAVING.get(answers.get("capacity_saving", "Disabled"))
    drs = answers.get("data_reduction_share") == "Yes"
    tier = TIERING.get(answers.get("tiering_policy", "Default"))
    align = answers.get("lun_alignment", "Yes") == "Yes"
    ports = [p for p in answers.get("ports") or [] if p != PORT_EXISTING]
    use_existing = not ports
    if ports_now is not None:
        usable = {p.get("port_id") for p in ports_now if _fc_target_port(p)}
        for port in ports:
            if port not in usable:
                errors.append("port %s is no longer an FC SCSI target port (changed since the last refresh?): "
                              "run Arrays | Refresh" % port)

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name or "-"):
        errors.append("volume name %r may contain only letters, digits, '.', '_' and '-'" % name)
    if len("%s%02d" % (name, first + count - 1)) > MAX_LDEV_NAME:
        errors.append("volume names would exceed %d characters" % MAX_LDEV_NAME)
    if not servers:
        errors.append("no servers selected")

    pool = next((p for p in pools or [] if str(p.get("pool_id")) == str(answers.get("pool_id"))), None)
    if pool is None:
        errors.append("pool %s not found on the array (refresh the array)" % answers.get("pool_id"))
    else:
        needed = count * size_mb
        free = int(pool.get("available_volume_capacity_mb") or 0)
        if needed > free:
            msg = "pool %s has %s free; %d x %d %s needs %s" % (pool["pool_id"], _tib(free), count, size, unit, _tib(needed))
            (warnings if saving != "disabled" else errors).append(msg + (" (capacity saving may reduce this)" if saving != "disabled" else ""))
        if tier is not None and str(pool.get("pool_type", "")).upper() != "HDT":
            errors.append("tiering policy needs an HDT pool; pool %s is %s" % (pool["pool_id"], pool.get("pool_type")))
    if drs and saving == "disabled":
        errors.append("data reduction share needs capacity saving (compression, or deduplication and compression)")

    ldev_ids = sorted(int(i) for i in free_ldev_ids or [])[:count]
    if len(ldev_ids) < count:
        errors.append("only %d free LDEV IDs available in the requested range; %d needed" % (len(ldev_ids), count))

    targets, placed, place_errors, place_warnings = _place(
        servers, host_groups, ports, use_existing, bool(answers.get("fallback")), placement, ports_now)
    errors.extend(place_errors)
    warnings.extend(place_warnings)

    # LUNs
    used = {(t["port"], t["name"]): {int(p.get("lun")) for p in (t["existing"] or {}).get("lun_paths") or []}
            for t in targets}
    luns = {}
    if align and targets:
        taken = set().union(*used.values()) if used else set()
        candidate = 0
        for ldev in ldev_ids:
            while candidate in taken:
                candidate += 1
            luns.update({(t["port"], t["name"], ldev): candidate for t in targets})
            taken.add(candidate)
        if candidate > MAX_LUN:
            errors.append("no common free LUN ID at or below %d across the selected host groups" % MAX_LUN)
    else:
        for t in targets:
            taken = set(used[(t["port"], t["name"])])
            candidate = 0
            for ldev in ldev_ids:
                while candidate in taken:
                    candidate += 1
                luns[(t["port"], t["name"], ldev)] = candidate
                taken.add(candidate)
            if candidate > MAX_LUN:
                errors.append("no free LUN ID at or below %d in %s on %s" % (MAX_LUN, t["name"], t["port"]))

    volumes = [{
        "ldev_id": ldev,
        "ldev_hex": ldev_hex(ldev),
        "name": "%s%02d" % (name, first + i),
        "size": "%d%s" % (size, "TB" if unit == "TiB" else "GB"),
        "pool_id": int(pool["pool_id"]) if pool else None,
        "capacity_saving": saving,
        "data_reduction_share": drs,
        "tier_level": tier,
    } for i, ldev in enumerate(ldev_ids)]

    seen = set()
    hg_create, mappings = [], []
    for t in targets:
        key = (t["port"], t["name"])
        if key in seen:
            continue
        seen.add(key)
        paths = [{"ldev": ldev, "lun": luns[(t["port"], t["name"], ldev)]} for ldev in ldev_ids]
        if t["existing"] is None:
            hg_create.append({"port": t["port"], "name": t["name"], "host_mode": t["host_mode"],
                              "host_mode_options": t["host_mode_options"],
                              "wwns": [{"wwn": _hex16(w["wwn"]).upper(), "nickname": w.get("nickname") or ""}
                                       for w in t["wwns"]]})
        mappings.append({"server": t["server"], "port": t["port"], "name": t["name"], "lun_paths": paths,
                         "new": t["existing"] is None})

    summary = []
    if volumes:
        summary.append("%d volume(s) of %d %s in pool %s: %s" % (
            len(volumes), size, unit, answers.get("pool_id"),
            ", ".join("%s %s" % (v["ldev_hex"], v["name"]) for v in volumes)))
        summary.append("capacity saving %s, data reduction share %s, tiering %s, ALUA %s" % (
            answers.get("capacity_saving", "Disabled"), "Yes" if drs else "No",
            answers.get("tiering_policy", "Default"), answers.get("alua", "No")))
    for p in placed:
        summary.append("  %s -> %s (%s)" % (p["label"], ", ".join(p["ports"]), p["rule"]))
    for m in mappings:
        summary.append("%s %s on %s%s: LUN %s" % (
            "create host group" if m["new"] else "use host group", m["name"], m["port"],
            "" if m["name"] == m["server"] else " (%s)" % m["server"],
            ", ".join(str(p["lun"]) for p in m["lun_paths"])))
    for h in hg_create:
        summary.append("  %s on %s: host mode %s, options %s, WWNs %s" % (
            h["name"], h["port"], h["host_mode"], ",".join(str(o) for o in h["host_mode_options"]) or "none",
            ", ".join("%s%s" % (w["wwn"], " (%s)" % w["nickname"] if w["nickname"] else "") for w in h["wwns"])))
    return {"errors": errors, "warnings": warnings, "volumes": volumes, "host_groups_create": hg_create,
            "mappings": mappings, "placements": placed, "summary": summary,
            "waves": _waves(mappings, hg_create)}


def _waves(mappings, hg_create):
    """Host group operations grouped so no two in a wave touch the same port (the collection picks
    the next free host group number itself, so creates on one port must not overlap).
    Each item: {port, name, new, lun_paths[, wwns, host_mode, host_mode_options]}."""
    creates = {(h["port"], h["name"]): h for h in hg_create}
    by_port = {}
    for m in mappings:
        item = {"port": m["port"], "name": m["name"], "new": m["new"], "lun_paths": m["lun_paths"]}
        if m["new"]:
            h = creates[(m["port"], m["name"])]
            item.update({"wwns": h["wwns"], "host_mode": h["host_mode"], "host_mode_options": h["host_mode_options"]})
        by_port.setdefault(m["port"], []).append(item)
    waves = []
    while any(by_port.values()):
        waves.append([items.pop(0) for items in by_port.values() if items])
    return waves


def hg_index(host_groups):
    """WWN -> host groups it is in, from hv_hg_facts (query wwns). Stored on each array's Create and
    Attach template by Refresh so the job can check placement before reading the array.
    Returns {WWN (16 hex, upper): [[port, host group number, host group name], ...]}."""
    index = {}
    for hg in host_groups or []:
        for w in hg.get("wwns") or []:
            index.setdefault(_hex16(w.get("id")).upper(), []).append(
                [hg.get("port_id"), hg.get("host_group_id"), hg.get("host_group_name")])
    return index


def _index_host_groups(index, servers):
    """Host group stubs (no LUNs) for the selected servers' WWNs, rebuilt from the index."""
    stubs = {}
    for server in servers or []:
        for item in server.get("wwns") or []:
            hexw = _hex16(item.get("wwn") if isinstance(item, dict) else item).upper()
            for port, number, name in (index or {}).get(hexw, []):
                stub = stubs.setdefault((port, name), {"port_id": port, "host_group_id": number,
                                                       "host_group_name": name, "wwns": [], "lun_paths": []})
                stub["wwns"].append({"id": hexw})
    return list(stubs.values())


def placement_check(answers, servers, index, serial="", fabrics=False):
    """Placement only, from the server records and the Refresh index: no array calls.
    Returns {errors, warnings, existing: [{port, name, wwns}]} where existing lists the host groups the
    job must read in detail. With fabrics onboarded, WWNs no rule places yet are left for the
    nameserver (read later) instead of stopping the job here."""
    ports = [p for p in answers.get("ports") or [] if p != PORT_EXISTING]
    targets, _placed, errors, warnings = _place(
        servers, _index_host_groups(index, servers), ports, not ports, bool(answers.get("fallback")),
        {"serial": serial, "defer_unplaced": bool(fabrics)})
    existing = [{"port": t["port"], "name": t["name"], "wwns": [w["id"] for w in t["existing"]["wwns"]]}
                for t in targets if t["existing"]]
    return {"errors": errors, "warnings": warnings, "existing": existing}


def async_jobs(named, looped=None, looped_key="loop"):
    """Started async jobs to wait for: {'key': name, 'job': registered result}, skipping tasks that did
    not start (when: false). named: {name: registered result}; looped: a registered loop result."""
    jobs = [{"key": k, "job": v} for k, v in (named or {}).items()]
    for r in (looped or {}).get("results", []):
        item = r.get("vol_item") if isinstance(r, dict) else None
        label = ("%s on %s" % (item.get("name"), item.get("port"))) if isinstance(item, dict) and item.get("port") else looped_key
        jobs.append({"key": looped_key, "label": label, "job": r})
    return [j for j in jobs if isinstance(j["job"], dict) and j["job"].get("ansible_job_id")]


def collection_versions(listing):
    """ansible-galaxy collection list --format json -> {name: [versions...]} (every path searched)."""
    found = {}
    for _path, collections in (listing or {}).items():
        for name, info in (collections or {}).items():
            found.setdefault(name, []).append(str((info or {}).get("version", "?")))
    return found


def _version_key(text):
    return [int(p) if p.isdigit() else 0 for p in re.split(r"[.+-]", str(text))[:3]]


def collection_report(needed, installed):
    """One line per needed collection: version found (first on the search path wins) vs tested."""
    lines = []
    for need in needed or []:
        versions = (installed or {}).get(need["name"]) or []
        if not versions:
            lines.append("MISSING  %s (needed for %s; tested with %s)" % (need["name"], need["for"], need["tested"]))
            continue
        used = versions[0]
        state = "OK     " if _version_key(used) >= _version_key(need["tested"]) else "OLDER  "
        extra = " (also found: %s)" % ", ".join(versions[1:]) if len(versions) > 1 else ""
        lines.append("%s %s %s (tested with %s, used for %s)%s" % (state, need["name"], used, need["tested"], need["for"], extra))
    return lines


def nameserver_map(fabric_ns):
    """{fabric name: brocade name server entries} -> {WWN (16 hex): fabric name}. Holds host HBAs and
    array ports alike; a WWN seen in two fabrics (a miscabled port) is dropped from both."""
    seen, result = {}, {}
    for fabric, entries in (fabric_ns or {}).items():
        for e in entries or []:
            wwn = _hex16(e.get("port_name") or e.get("port-name") or "")
            if len(wwn) == 16:
                seen.setdefault(wwn, set()).add(fabric)
    for wwn, fabrics in seen.items():
        if len(fabrics) == 1:
            result[wwn.upper()] = next(iter(fabrics))
    return result


def unique_host_groups(host_groups):
    """One entry per (port, name); the first wins, so put detailed reads before name-only ones."""
    seen, result = set(), []
    for hg in host_groups or []:
        key = (hg.get("port_id"), hg.get("host_group_name"))
        if key not in seen:
            seen.add(key)
            result.append(hg)
    return result


def index_stale(expected, host_groups):
    """Errors when host groups the index pointed to have changed since the last Refresh."""
    errors = []
    for e in expected or []:
        hg = next((h for h in host_groups or [] if h.get("port_id") == e["port"]
                   and h.get("host_group_name") == e["name"]), None)
        have = {_hex16(w.get("id")).upper() for w in (hg or {}).get("wwns") or []}
        if hg is None or not set(e["wwns"]) <= have:
            errors.append("host group %s on %s has changed since the last refresh: run "
                          "'Storage Toolkit | Arrays | Refresh' for this array" % (e["name"], e["port"]))
    return errors


NON_SERVER_GROUPS = {"all", "ungrouped", "vsp_servers", "vsp_reachable", "vsp_server_groups"}


def _server_from_vars(hv):
    conn = hv.get("vsp_connectivity") or {}
    return {
        "name": hv.get("inventory_hostname"),
        "wwns": list((conn.get("fc") or {}).get("wwns") or []),
        "os_type": hv.get("vsp_os_type"),
        "host_mode_options": list(hv.get("vsp_host_mode_options") or []),
    }


def inventory_servers(host_vars, groups):
    """From the server inventory: (FC servers, {server group: [members]}).
    host_vars: list of hostvars entries for groups['vsp_servers']; groups: the 'groups' magic variable."""
    servers = [_server_from_vars(hv) for hv in host_vars or []]
    fc = [s for s in servers if s["wwns"]]
    fc_names = {s["name"] for s in fc}
    server_groups = {}
    for name, members in (groups or {}).items():
        if name in NON_SERVER_GROUPS or name.startswith("proto_"):
            continue
        members = [m for m in members if m in fc_names]
        if members:
            server_groups[name] = members
    return {"servers": fc, "server_groups": server_groups}


def selected_servers(selection, host_vars, groups):
    """Survey choices (servers and 'Group: X' entries) -> {servers: [...], errors: [...]}."""
    if isinstance(selection, str):
        selection = [s for s in selection.splitlines() if s.strip()]
    by_name = {hv.get("inventory_hostname"): hv for hv in host_vars or []}
    names, errors = [], []
    for label in selection or []:
        value = label_value(label)
        if value.startswith(GROUP_PREFIX):
            group = value[len(GROUP_PREFIX):]
            members = (groups or {}).get(group)
            if not members:
                errors.append("server group %s no longer exists (refresh the array)" % group)
            names.extend(members or [])
        else:
            names.append(value)
    servers = []
    for name in dict.fromkeys(names):
        if name not in by_name:
            errors.append("server %s is not in the server inventory (refresh the array)" % name)
        else:
            servers.append(_server_from_vars(by_name[name]))
    return {"servers": servers, "errors": errors}


class FilterModule(object):
    """Create and Attach filters."""

    def filters(self):
        return {
            "vsp_attach_survey": attach_survey,
            "vsp_attach_plan": attach_plan,
            "vsp_label_value": label_value,
            "vsp_ldev_hex": ldev_hex,
            "vsp_parse_ldev_id": parse_ldev_id,
            "vsp_inventory_servers": inventory_servers,
            "vsp_selected_servers": selected_servers,
            "vsp_hg_index": hg_index,
            "vsp_placement_check": placement_check,
            "vsp_index_stale": index_stale,
            "vsp_async_jobs": async_jobs,
            "vsp_unique_host_groups": unique_host_groups,
            "vsp_nameserver_map": nameserver_map,
            "vsp_collection_versions": collection_versions,
            "vsp_collection_report": collection_report,
        }
