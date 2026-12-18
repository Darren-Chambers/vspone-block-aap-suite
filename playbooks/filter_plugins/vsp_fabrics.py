# Copyright 2026 Hitachi Vantara
# Licensed under the Apache License, Version 2.0 (see LICENSE)
"""SAN fabric helpers for the Storage Toolkit: fabric identity from brocade.fos facts, and the
zone/alias name templates ({token} style, set per fabric on its credential)."""

from __future__ import absolute_import, division, print_function

import re

__metaclass__ = type

TOKENS = {
    "host_alias": {"server", "hba", "wwn", "fabric"},
    "storage_alias": {"model", "serial", "port", "port_dash", "fabric"},
    "zone_standard": {"host_alias", "storage_alias", "server", "hba", "model", "serial", "port", "port_dash", "fabric"},
    "zone_peer": {"storage_alias", "model", "serial", "port", "port_dash", "fabric"},
}
DEFAULT_TEMPLATES = {
    "host_alias": "{server}_{hba}",
    "storage_alias": "{model}_{serial}_{port}",
    "zone_standard": "{host_alias}__{storage_alias}",
    "zone_peer": "PZ_{storage_alias}",
}
SAMPLE = {"server": "RHEL1", "hba": "host2", "wwn": "100000109b1c2d3e", "fabric": "FabA", "model": "B28",
          "serial": "810045", "port": "CL7D", "port_dash": "CL7-D"}
# Brocade zoning object names: start with a letter; letters, digits, _ - $ ^ ; at most 64 characters.
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_$^-]{0,63}$")
TOKEN_RE = re.compile(r"\{([a-z_]+)\}")


def _first(*values):
    for v in values:
        if v not in (None, "", []):
            return v
    return ""


def _get(entry, *keys):
    """Value of the first key present, accepting yang (hyphen) or human (underscore) names."""
    for key in keys:
        for k in (key, key.replace("_", "-"), key.replace("-", "_")):
            if isinstance(entry, dict) and entry.get(k) not in (None, ""):
                return entry.get(k)
    return None


def fabric_identity(switches, zoning, name_server):
    """Fabric facts for Onboard. switches: brocade_fabric / fabric_switch list; zoning: brocade_facts
    brocade_zoning dict; name_server: brocade_name_server / fibrechannel_name_server list."""
    switches = switches or []
    principal = next((s for s in switches if str(_get(s, "principal")).lower() in ("true", "1", "yes")),
                     switches[0] if switches else {})
    effective = _get(zoning or {}, "effective_configuration") or {}
    cfg = _get(effective, "cfg_name") or ""
    devices = name_server or []

    def role(d):
        text = " ".join(str(_get(d, k) or "") for k in ("fc4_features", "port_properties", "port_symbolic_name")).lower()
        return "target" if "target" in text else "initiator" if "initiator" in text else "other"

    roles = [role(d) for d in devices]
    return {
        "fabric_name": str(_first(_get(principal, "fabric_user_friendly_name"), cfg)),
        "fabric_wwn": str(_get(principal, "name") or "").lower(),
        "principal_switch": str(_first(_get(principal, "switch_user_friendly_name"), _get(principal, "name"))),
        "switches": len(switches),
        "effective_config": str(cfg),
        "devices": len(devices),
        "targets": roles.count("target"),
        "initiators": roles.count("initiator"),
    }


def port_token(port_id):
    """CL7-D -> CL7D."""
    return str(port_id or "").replace("-", "").upper()


def model_token(model):
    """'VSP One B28' -> 'B28'; 'VSP E1090' -> 'E1090'."""
    words = str(model or "").split()
    return words[-1] if words else ""


def hba_token(nickname, server, fc_host=None):
    """The Linux FC host name when known, else the WWN nickname without the server name
    ('Glasgow-HBA1' -> 'HBA1'), else the whole nickname."""
    if fc_host:
        return str(fc_host)
    nick = str(nickname or "")
    for sep in ("-", "_", "."):
        prefix = "%s%s" % (server, sep)
        if nick.lower().startswith(prefix.lower()) and len(nick) > len(prefix):
            return nick[len(prefix):]
    return nick


def render_name(template, values):
    """Fill a {token} template. Unknown tokens stay as they are (template_errors reports them)."""
    return TOKEN_RE.sub(lambda m: str(values.get(m.group(1), m.group(0))), str(template or ""))


def template_errors(templates):
    """Check the four name templates: known tokens only, and a sample name Brocade accepts."""
    errors = []
    templates = dict(DEFAULT_TEMPLATES, **{k: v for k, v in (templates or {}).items() if v})
    for kind, template in templates.items():
        unknown = sorted(set(TOKEN_RE.findall(template)) - TOKENS[kind])
        if unknown:
            errors.append("%s name %r: unknown token(s) %s (allowed: %s)" % (
                kind.replace("_", " "), template, ", ".join("{%s}" % u for u in unknown),
                ", ".join("{%s}" % t for t in sorted(TOKENS[kind]))))
            continue
    if errors:
        return errors
    sample = sample_names(templates)
    for kind, name in sample.items():
        if not NAME_RE.match(name):
            errors.append("%s name %r gives %r, which Brocade does not accept (start with a letter; letters, digits, "
                          "_ - $ ^; at most 64 characters)" % (kind.replace("_", " "), templates[kind], name))
    return errors


def sample_names(templates):
    """Example names from the templates, shown in the Onboard dry run."""
    templates = dict(DEFAULT_TEMPLATES, **{k: v for k, v in (templates or {}).items() if v})
    values = dict(SAMPLE)
    values["host_alias"] = render_name(templates["host_alias"], values)
    values["storage_alias"] = render_name(templates["storage_alias"], values)
    return {
        "host_alias": values["host_alias"],
        "storage_alias": values["storage_alias"],
        "zone_standard": render_name(templates["zone_standard"], values),
        "zone_peer": render_name(templates["zone_peer"], values),
    }


def fos_vfid(value):
    """Credential VF ID ('' = no Virtual Fabrics) -> brocade.fos vfid (-1 = none)."""
    text = str(value if value is not None else "").strip()
    return int(text) if text.isdigit() else -1


def slot_owner(credentials, type_id, fabric_wwn):
    """Name of another fabric's credential already using this slot (credential type), or ''.
    Ids are compared as text, so it works whether the API returns them as numbers or strings."""
    for cred in credentials or []:
        same_type = str(cred.get("credential_type")) == str(type_id)
        other_fabric = str((cred.get("inputs") or {}).get("fabric_wwn", "")).lower() != str(fabric_wwn or "").lower()
        if same_type and other_fabric:
            return str(cred.get("name", ""))
    return ""


class FilterModule(object):
    def filters(self):
        return {
            "vsp_fabric_identity": fabric_identity,
            "vsp_fabric_template_errors": template_errors,
            "vsp_fabric_sample_names": sample_names,
            "vsp_fabric_render_name": render_name,
            "vsp_fabric_port_token": port_token,
            "vsp_fabric_model_token": model_token,
            "vsp_fabric_hba_token": hba_token,
            "vsp_fos_vfid": fos_vfid,
            "vsp_fabric_slot_owner": slot_owner,
        }
