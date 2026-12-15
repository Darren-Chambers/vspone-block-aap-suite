# -*- coding: utf-8 -*-
# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Server record filters for vspone-block-aap-suite.

A *server* is stored as one host in the AAP inventory "Storage Toolkit | Servers".
These filters turn survey input or a VSP360-style CSV/JSON import into
validated server records, and compare them with the inventory to build
a plan of AAP API changes. All parsing and validation lives here so that
it can be unit-tested outside AAP.
"""

from __future__ import absolute_import, division, print_function

import csv
import io
import ipaddress
import json
import re

__metaclass__ = type

SCHEMA_VERSION = 1

# VSP360 OS type (canonical, underscores) -> hv_hg / hv_iscsi_target host_mode
OS_TYPES = {
    "HP_UX": "HP",
    "SOLARIS": "SOLARIS",
    "AIX": "AIX",
    "WINDOWS": "WINDOWS",
    "LINUX": "LINUX",
    "TRU64": "TRU64",
    "OVMS": "OPEN_VMS",
    "NETWARE": "NETWARE",
    "VMWARE": "VMWARE",
    "VMWARE_EX": "VMWARE_EXTENSION",
    "WINDOWS_EX": "WINDOWS_EXTENSION",
}

# Host variables owned by this suite; anything else on a host is preserved.
MANAGED_VARS = (
    "vsp_server_schema",
    "vsp_description",
    "vsp_os_type",
    "vsp_connectivity",
    "vsp_host_mode_options",
)

PROTOCOL_GROUPS = {
    "fc": "proto_fc",
    "iscsi": "proto_iscsi",
    "nvme_fc": "proto_nvme_fc",
}
GROUP_ALL = "vsp_servers"
GROUP_REACHABLE = "vsp_reachable"
GROUP_SERVER_GROUPS = "vsp_server_groups"
SYSTEM_GROUPS = (GROUP_ALL, GROUP_REACHABLE) + tuple(PROTOCOL_GROUPS.values())
RESERVED_NAMES = set(SYSTEM_GROUPS) | {GROUP_SERVER_GROUPS, "all", "ungrouped", "localhost"}

# Import columns (lower-case key -> canonical name). VSP360 exports the first five.
COLUMNS = {
    "name": "name",
    "description": "description",
    "ostype": "osType",
    "wwns": "wwns",
    "wwnsuserdefinednames": "wwnsUserDefinedNames",
    "iscsiname": "iscsiName",
    "hostnqn": "hostNqn",
    "hostnqnuserdefinedname": "hostNqnUserDefinedName",
    "ipaddress": "ipAddress",
    "servergroups": "serverGroups",
    "hostmodeoptions": "hostModeOptions",
    "wwnsallowedports": "wwnsAllowedPorts",
}
INTERNAL_KEYS = ("wwnLines", "_row")

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
GROUP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
NICKNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._:@#+-]{0,63}$")
WWN_HEX_RE = re.compile(r"^[0-9a-f]{16}$")
IQN_RE = re.compile(r"^(iqn\.\d{4}-\d{2}\.[^\s,]+|eui\.[0-9A-Fa-f]{16}|naa\.[0-9A-Fa-f]{16,32})$")
NQN_RE = re.compile(r"^nqn\.\d{4}-\d{2}\.[^\s,]+$")
HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)
PORT_RE = re.compile(r"^(?:(\d{1,10}):)?(CL[0-9A-G]{1,2}-[A-Z])$")
MAX_DESCRIPTION = 256
MAX_NQN = 223


class _Collector:
    """Collects errors with a row/server prefix."""

    def __init__(self):
        self.errors = []

    def add(self, where, message):
        self.errors.append("%s: %s" % (where, message))


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _split(value):
    """Split a multi-value cell. Accepts a list, or a string separated by commas,
    semicolons or new lines. Empty entries are dropped."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = []
        for entry in value:
            items.extend(_split(entry))
        return items
    return [part.strip() for part in re.split(r"[,;\n\r]+", str(value)) if part.strip()]


def canonical_os_type(value):
    """Return the canonical OS type key (e.g. 'VMWARE_EX') or None if unknown.
    Accepts VSP360 spellings ('VMWARE EX', 'HP UX') and underscore/hyphen forms."""
    key = re.sub(r"[\s-]+", "_", _text(value).upper())
    if key == "HPUX":
        key = "HP_UX"
    return key if key in OS_TYPES else None


def os_type_display(value):
    """Canonical OS type -> VSP360 display spelling ('VMWARE_EX' -> 'VMWARE EX')."""
    key = canonical_os_type(value)
    return key.replace("_", " ") if key else None


def host_mode(value):
    """OS type (any accepted spelling) -> hv_hg / hv_iscsi_target host_mode."""
    key = canonical_os_type(value)
    if key is None:
        raise ValueError("unknown OS type %r" % value)
    return OS_TYPES[key]


def normalise_wwn(value):
    """Return a WWN as lower-case colon pairs, or None if it is not 16 hex digits."""
    raw = re.sub(r"[\s:.-]", "", _text(value)).lower()
    if not WWN_HEX_RE.match(raw):
        return None
    return ":".join(raw[i:i + 2] for i in range(0, 16, 2))


def _strip_label(entry):
    """Drop a pick-list label: '10:00:..:db  (Fabric A ...)' -> '10:00:..:db'."""
    return entry.split("(", 1)[0].strip()


def _valid_host(value):
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return bool(HOSTNAME_RE.match(value))


def _positional(value):
    """Split a per-WWN column on commas only, keeping empty positions (',CL2-A' = nothing for WWN 1)."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [_text(v) for v in value]
    text = _text(value)
    return [part.strip() for part in text.split(",")] if text else []


def _parse_allowed_ports(value, where, errs):
    """'CL1-A CL3-A 810045:CL5-A' -> ['CL1-A', 'CL3-A', '810045:CL5-A']."""
    ports = []
    for token in str(value or "").replace(";", " ").split():
        match = PORT_RE.match(token.upper())
        if not match:
            errs.add(where, "invalid allowed port %r (expected CL1-A or <serial>:CL1-A)" % token)
            continue
        ports.append(token.upper())
    return ports


def _parse_wwns(row, where, errs):
    """Return a list of {wwn, nickname[, allowed_ports]} from the wwns columns and/or wwnLines."""
    entries = []
    wwns = [_strip_label(w) for w in _split(row.get("wwns"))]
    names = _split(row.get("wwnsUserDefinedNames"))
    if names and len(names) != len(wwns):
        errs.add(where, "wwnsUserDefinedNames has %d entries but wwns has %d" % (len(names), len(wwns)))
        names = []
    allowed = _positional(row.get("wwnsAllowedPorts"))
    if len(allowed) > len(wwns):
        errs.add(where, "wwnsAllowedPorts has %d entries but wwns has %d" % (len(allowed), len(wwns)))
    for index, wwn in enumerate(wwns):
        entries.append((wwn, names[index] if names else "", allowed[index] if index < len(allowed) else ""))

    # Survey textarea: one WWN per line: WWN[, nickname[, allowed ports]]
    lines = row.get("wwnLines")
    if isinstance(lines, (list, tuple)):
        lines = "\n".join(str(line) for line in lines)
    for line in _text(lines).splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",", 2)] + ["", ""]
        entries.append((_strip_label(parts[0]), parts[1], parts[2]))

    result = []
    seen = set()
    for raw, nickname, ports_text in entries:
        wwn = normalise_wwn(raw)
        if wwn is None:
            errs.add(where, "invalid WWN %r (expected 16 hex digits)" % raw)
            continue
        if wwn in seen:
            errs.add(where, "WWN %s is listed twice" % wwn)
            continue
        seen.add(wwn)
        if nickname and not NICKNAME_RE.match(nickname):
            errs.add(where, "invalid WWN nickname %r (max 64 characters, no commas)" % nickname)
            continue
        item = {"wwn": wwn}
        if nickname:
            item["nickname"] = nickname
        ports = _parse_allowed_ports(ports_text, where, errs)
        if ports:
            item["allowed_ports"] = ports
        result.append(item)
    return result


def _normalise_row(row, where, errs):
    """Validate one input row (dict with import column names). Returns a record or None."""
    before = len(errs.errors)
    name = _text(row.get("name"))
    if not name:
        errs.add(where, "server name is required")
    elif not NAME_RE.match(name):
        errs.add(where, "invalid server name %r (letters, digits, '.', '_', '-'; max 64; must start with a letter or digit)" % name)
    elif name.lower() in RESERVED_NAMES:
        errs.add(where, "server name %r is reserved" % name)

    description = _text(row.get("description"))
    if len(description) > MAX_DESCRIPTION:
        errs.add(where, "description is longer than %d characters" % MAX_DESCRIPTION)

    os_raw = _text(row.get("osType"))
    os_type = canonical_os_type(os_raw)
    if not os_raw:
        errs.add(where, "osType is required")
    elif os_type is None:
        errs.add(where, "unknown osType %r (expected one of: %s)" % (
            os_raw, ", ".join(sorted(k.replace("_", " ") for k in OS_TYPES))))

    connectivity = {}
    wwns = _parse_wwns(row, where, errs)
    if wwns:
        connectivity["fc"] = {"wwns": wwns}

    iqn = _text(row.get("iscsiName"))
    if iqn:
        if IQN_RE.match(iqn):
            connectivity["iscsi"] = {"iqn": iqn}
        else:
            errs.add(where, "invalid iSCSI name %r (expected iqn., eui. or naa. format)" % iqn)

    nqn = _text(row.get("hostNqn"))
    nqn_nickname = _text(row.get("hostNqnUserDefinedName"))
    if nqn:
        if NQN_RE.match(nqn) and len(nqn) <= MAX_NQN:
            connectivity["nvme_fc"] = {"host_nqn": nqn}
            if nqn_nickname:
                if NICKNAME_RE.match(nqn_nickname):
                    connectivity["nvme_fc"]["nickname"] = nqn_nickname
                else:
                    errs.add(where, "invalid host NQN nickname %r" % nqn_nickname)
        else:
            errs.add(where, "invalid host NQN %r (expected nqn.yyyy-mm.<name>, max %d characters)" % (nqn, MAX_NQN))
    elif nqn_nickname:
        errs.add(where, "hostNqnUserDefinedName given without hostNqn")

    if not connectivity and len(errs.errors) == before:
        errs.add(where, "at least one of wwns, iscsiName or hostNqn is required")

    ip_address = _text(row.get("ipAddress"))
    if ip_address and not _valid_host(ip_address):
        errs.add(where, "invalid ipAddress %r (IP address or host name)" % ip_address)

    groups = []
    for group in _split(row.get("serverGroups")):
        if not GROUP_RE.match(group):
            errs.add(where, "invalid server group name %r (letters, digits, '_', '-'; max 64)" % group)
        elif group.lower() in RESERVED_NAMES or group.startswith("proto_"):
            errs.add(where, "server group name %r is reserved" % group)
        elif group not in groups:
            groups.append(group)

    options = []
    for option in _split(row.get("hostModeOptions")):
        if not option.isdigit() or int(option) > 255:
            errs.add(where, "invalid host mode option %r (expected a number 0-255)" % option)
        elif int(option) not in options:
            options.append(int(option))

    if len(errs.errors) != before:
        return None
    return {
        "name": name,
        "description": description,
        "os_type": os_type,
        "connectivity": connectivity,
        "ip_address": ip_address,
        "server_groups": groups,
        "host_mode_options": sorted(options),
    }


def normalise_servers(rows):
    """Validate a list of input rows. Returns {'servers': [...], 'errors': [...]}.
    Rows are dicts keyed by import column names (case-insensitive)."""
    errs = _Collector()
    servers = []
    names = {}
    identifiers = {}
    for index, raw in enumerate(rows or [], start=1):
        if not isinstance(raw, dict):
            errs.add("entry %d" % index, "expected an object with server fields")
            continue
        row = {}
        unknown = []
        for key, value in raw.items():
            canonical = COLUMNS.get(str(key).replace("_", "").replace(" ", "").lower())
            if canonical:
                row[canonical] = value
            elif key in INTERNAL_KEYS:
                row[key] = value
            else:
                unknown.append(key)
        label = raw.get("_row", index)
        where = "row %s (%s)" % (label, _text(row.get("name")) or "no name")
        if unknown:
            errs.add(where, "unknown field(s) %s" % ", ".join(repr(k) for k in unknown))
            continue
        record = _normalise_row(row, where, errs)
        if record is None:
            continue
        key = record["name"].lower()
        if key in names:
            errs.add(where, "server name %r is also used in row %s" % (record["name"], names[key]))
            continue
        clash = [g for g in record["server_groups"] if g.lower() == key]
        if clash:
            errs.add(where, "a server cannot have the same name as a server group")
            continue
        duplicate = False
        for ident in _identifiers(record):
            if ident in identifiers:
                errs.add(where, "%s is also used by %s" % (ident, identifiers[ident]))
                duplicate = True
        if duplicate:
            continue
        names[key] = label
        for ident in _identifiers(record):
            identifiers[ident] = record["name"]
        servers.append(record)
    group_names = {g.lower() for s in servers for g in s["server_groups"]}
    for server in servers:
        if server["name"].lower() in group_names:
            errs.add("server %s" % server["name"], "name is also used as a server group in this input")
    return {"servers": servers, "errors": errs.errors}


def parse_servers(text):
    """Parse a pasted VSP360-style CSV or JSON import. Returns {'servers', 'errors'}."""
    content = _text(text).lstrip("﻿")
    if not content:
        return {"servers": [], "errors": ["import: no data was supplied"]}
    if content[0] in "[{":
        try:
            data = json.loads(content)
        except ValueError as exc:
            return {"servers": [], "errors": ["import: invalid JSON (%s)" % exc]}
        if isinstance(data, dict):
            data = data.get("servers", [data])
        if not isinstance(data, list):
            return {"servers": [], "errors": ["import: JSON must be a list of servers"]}
        return normalise_servers(data)

    reader = csv.reader(io.StringIO(content))
    try:
        rows = [r for r in reader]
    except csv.Error as exc:
        return {"servers": [], "errors": ["import: invalid CSV (%s)" % exc]}
    header = [h.strip() for h in rows[0]] if rows else []
    errors = []
    keys = []
    for column in header:
        canonical = COLUMNS.get(column.replace("_", "").replace(" ", "").lower())
        if canonical is None:
            errors.append("header: unknown column %r" % column)
        keys.append(canonical)
    for required in ("name", "osType"):
        if required not in keys:
            errors.append("header: required column %r is missing" % required)
    if errors:
        return {"servers": [], "errors": errors}
    data = []
    for line_no, values in enumerate(rows[1:], start=2):
        if not any(v.strip() for v in values):
            continue
        if len(values) > len(keys):
            errors.append("row %d: has %d values but the header has %d columns" % (line_no, len(values), len(keys)))
            continue
        entry = {"_row": line_no}
        for key, value in zip(keys, values):
            entry[key] = value
        data.append(entry)
    result = normalise_servers(data)
    result["errors"] = errors + result["errors"]
    return result


def _identifiers(record_or_vars):
    """Yield 'WWN x' / 'iSCSI name x' / 'host NQN x' for a record or host vars."""
    conn = record_or_vars.get("connectivity", record_or_vars.get("vsp_connectivity")) or {}
    for item in (conn.get("fc") or {}).get("wwns", []):
        wwn = normalise_wwn(item.get("wwn") if isinstance(item, dict) else item)
        if wwn:
            yield "WWN %s" % wwn
    iqn = (conn.get("iscsi") or {}).get("iqn")
    if iqn:
        yield "iSCSI name %s" % str(iqn).lower()
    nqn = (conn.get("nvme_fc") or {}).get("host_nqn")
    if nqn:
        yield "host NQN %s" % str(nqn).lower()


def server_host_vars(record, existing_vars=None):
    """Build AAP host variables for a record, keeping any variables the suite does not manage."""
    merged = {k: v for k, v in (existing_vars or {}).items() if k not in MANAGED_VARS}
    merged["vsp_server_schema"] = SCHEMA_VERSION
    merged["vsp_description"] = record["description"]
    merged["vsp_os_type"] = record["os_type"]
    merged["vsp_connectivity"] = record["connectivity"]
    merged["vsp_host_mode_options"] = record["host_mode_options"]
    if record.get("ip_address"):
        merged["ansible_host"] = record["ip_address"]
    return merged


def system_groups(host_vars):
    """System groups a host belongs in, from its variables."""
    groups = [GROUP_ALL]
    conn = host_vars.get("vsp_connectivity") or {}
    for protocol, group in PROTOCOL_GROUPS.items():
        if conn.get(protocol):
            groups.append(group)
    if host_vars.get("ansible_host"):
        groups.append(GROUP_REACHABLE)
    return groups


def _summary(host_vars):
    conn = host_vars.get("vsp_connectivity") or {}
    parts = []
    if conn.get("fc"):
        parts.append("FC x%d" % len(conn["fc"].get("wwns", [])))
    if conn.get("iscsi"):
        parts.append("iSCSI")
    if conn.get("nvme_fc"):
        parts.append("FC-NVMe")
    return "%s, %s" % (os_type_display(host_vars.get("vsp_os_type")) or "?", " + ".join(parts) or "no protocol")


def _changes(old, new, description_changed):
    """Short list of what changed between two sets of host variables, for the update line."""
    changes = []
    if description_changed:
        changes.append("description")
    if old.get("vsp_os_type") != new.get("vsp_os_type"):
        changes.append("OS type %s -> %s" % (os_type_display(old.get("vsp_os_type")) or "none",
                                           os_type_display(new.get("vsp_os_type"))))
    if old.get("vsp_host_mode_options") != new.get("vsp_host_mode_options"):
        changes.append("host mode options")
    if old.get("ansible_host") != new.get("ansible_host"):
        changes.append("IP address")
    old_c, new_c = old.get("vsp_connectivity") or {}, new.get("vsp_connectivity") or {}
    old_w = {normalise_wwn(w.get("wwn")): w for w in (old_c.get("fc") or {}).get("wwns", [])}
    new_w = {normalise_wwn(w.get("wwn")): w for w in (new_c.get("fc") or {}).get("wwns", [])}
    if set(old_w) != set(new_w):
        changes.append("WWNs")
    for field, text in (("nickname", "WWN nicknames"), ("allowed_ports", "allowed ports")):
        if any((old_w.get(k) or {}).get(field) != w.get(field) for k, w in new_w.items() if k in old_w):
            changes.append(text)
    for proto, text in (("iscsi", "iSCSI name"), ("nvme_fc", "host NQN")):
        if old_c.get(proto) != new_c.get(proto):
            changes.append(text)
    return changes


def server_plan(servers, existing_hosts, existing_groups, membership, on_existing="fail"):
    """Compare records with the inventory and plan the AAP changes.

    existing_hosts: [{'id', 'name', 'variables': dict}]
    existing_groups: [group name, ...]
    membership: {group name: [host name, ...]} for the system groups
    on_existing: 'fail' or 'update'
    """
    errs = _Collector()
    by_name = {h["name"].lower(): h for h in existing_hosts or []}
    group_lc = {g.lower() for g in existing_groups or []}
    owners = {}
    for host in existing_hosts or []:
        for ident in _identifiers(host.get("variables") or {}):
            owners[ident] = host["name"]

    items = []
    server_groups = []
    for record in servers or []:
        where = "server %s" % record["name"]
        current = by_name.get(record["name"].lower())
        if current is None and record["name"].lower() in group_lc:
            errs.add(where, "an inventory group already has this name")
            continue
        if current is not None and current["name"] != record["name"]:
            errs.add(where, "inventory already has %r (names differ only by case)" % current["name"])
            continue
        if current is not None and on_existing == "skip":
            items.append({"name": record["name"], "action": "skip", "host_id": current.get("id"),
                          "description": current.get("description", ""), "variables": current.get("variables") or {},
                          "groups_add": [], "groups_remove": [],
                          "summary": "skip %s (already registered)" % record["name"]})
            continue
        if current is not None and on_existing != "update":
            errs.add(where, "already exists (choose 'Update if it exists' to change it)")
            continue
        for ident in _identifiers(record):
            owner = owners.get(ident)
            if owner and owner != record["name"]:
                errs.add(where, "%s is already registered to %s" % (ident, owner))
        for group in record["server_groups"]:
            if group.lower() in by_name:
                errs.add(where, "server group %r has the same name as a server" % group)
            elif group not in server_groups:
                server_groups.append(group)

        old_vars = (current or {}).get("variables") or {}
        new_vars = server_host_vars(record, old_vars)
        wanted = system_groups(new_vars)
        current_groups = [g for g, hosts in (membership or {}).items() if record["name"] in (hosts or [])]
        groups_add = [g for g in wanted if g not in current_groups] + [
            g for g in record["server_groups"] if g not in current_groups]
        groups_remove = [g for g in current_groups if g in SYSTEM_GROUPS and g not in wanted]
        description_changed = current is not None and current.get("description", "") != record["description"]
        if current is None:
            action = "create"
        elif new_vars != old_vars or groups_add or groups_remove or description_changed:
            action = "update"
        else:
            action = "unchanged"
        items.append({
            "name": record["name"],
            "action": action,
            "host_id": (current or {}).get("id"),
            "description": record["description"],
            "variables": new_vars,
            "groups_add": groups_add,
            "groups_remove": groups_remove,
            "summary": "%s %s (%s)%s%s%s" % (
                action, record["name"], _summary(new_vars),
                (": " + ", ".join(_changes(old_vars, new_vars, description_changed)))
                if action == "update" and _changes(old_vars, new_vars, description_changed) else "",
                (" +" + " +".join(groups_add)) if groups_add else "",
                (" -" + " -".join(groups_remove)) if groups_remove else ""),
        })

    needed = list(SYSTEM_GROUPS) + [GROUP_SERVER_GROUPS] + server_groups
    return {
        "errors": errs.errors,
        "items": items,
        "groups_to_create": [g for g in needed if g.lower() not in group_lc],
        "server_groups": server_groups,
        "counts": {a: len([i for i in items if i["action"] == a]) for a in ("create", "update", "unchanged", "skip")},
    }


def api_hosts(results):
    """AAP API host list -> [{'id', 'name', 'description', 'variables': dict}].
    The API returns host variables as a YAML or JSON string."""
    import yaml  # PyYAML ships with ansible-core

    hosts = []
    for host in results or []:
        raw = host.get("variables") or ""
        try:
            parsed = yaml.safe_load(raw) if isinstance(raw, str) else raw
        except yaml.YAMLError:
            parsed = None
        hosts.append({
            "id": host.get("id"),
            "name": host.get("name"),
            "description": host.get("description") or "",
            "variables": parsed if isinstance(parsed, dict) else {},
        })
    return hosts


class FilterModule(object):
    """vspone-block-aap-suite server filters."""

    def filters(self):
        return {
            "vsp_parse_servers": parse_servers,
            "vsp_normalise_servers": normalise_servers,
            "vsp_server_plan": server_plan,
            "vsp_api_hosts": api_hosts,
            "vsp_host_mode": host_mode,
            "vsp_os_type_display": os_type_display,
            "vsp_normalise_wwn": normalise_wwn,
        }
