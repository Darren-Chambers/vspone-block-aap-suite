# -*- coding: utf-8 -*-
# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Helpers for the Storage Toolkit bootstrap: compare desired AAP objects with
what the API returns, and pick the AAP credential from a job's credentials."""

from __future__ import absolute_import, division, print_function

import json

__metaclass__ = type

AAP_CREDENTIAL_KINDS = ("controller", "tower", "aap")


def _canon(value):
    """Stable form for comparing JSON-like values (dict key order ignored)."""
    return json.dumps(value, sort_keys=True, default=str)


def tb_changed(existing, desired):
    """Names of the keys in desired whose value differs from existing."""
    existing = existing or {}
    return sorted(k for k, v in (desired or {}).items() if _canon(existing.get(k)) != _canon(v))


def _choices(value):
    if isinstance(value, str):
        return [c for c in value.split("\n") if c != ""]
    return list(value or [])


def tb_survey_differs(existing, desired):
    """True if the survey stored in AAP differs from the desired spec.
    Only the fields set in the desired spec are compared; choices may come back
    from the API as a list or as a newline-separated string."""
    existing = existing or {}
    old = existing.get("spec") or []
    new = desired.get("spec") or []
    if existing.get("name", "") != desired.get("name", "") or \
            existing.get("description", "") != desired.get("description", "") or len(old) != len(new):
        return True
    for have, want in zip(old, new):
        for key, value in want.items():
            if key == "choices":
                if _choices(have.get(key)) != _choices(value):
                    return True
            elif _canon(have.get(key)) != _canon(value):
                return True
    return False


def tb_pick_aap_credential(job_credentials, name=""):
    """Pick the AAP API credential from a job's summary_fields.credentials.
    Prefers an exact name, then the AAP credential kind, then the only credential."""
    creds = job_credentials or []
    if name:
        named = [c for c in creds if c.get("name") == name]
        return named[0] if named else None
    kind = [c for c in creds if str(c.get("kind", "")).lower() in AAP_CREDENTIAL_KINDS]
    if len(kind) == 1:
        return kind[0]
    if len(creds) == 1:
        return creds[0]
    return None


def tb_has_aap_credential(attached, aap_credential_id):
    """True if a job template already has an AAP API credential attached: the
    bootstrap's own, or another one a customer chose (e.g. a least-privilege one).
    AAP allows only one credential of each type per job template."""
    for cred in attached or []:
        if cred.get("id") == aap_credential_id or str(cred.get("kind", "")).lower() in AAP_CREDENTIAL_KINDS:
            return True
    return False


class FilterModule(object):
    """Storage Toolkit bootstrap filters."""

    def filters(self):
        return {
            "tb_changed": tb_changed,
            "tb_survey_differs": tb_survey_differs,
            "tb_pick_aap_credential": tb_pick_aap_credential,
            "tb_has_aap_credential": tb_has_aap_credential,
        }
