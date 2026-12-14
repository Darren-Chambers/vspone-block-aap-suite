#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: aap_api
short_description: Call the AAP controller REST API (one call, or every page of a list)
description:
  - Used by the Storage Toolkit roles. Authenticates with a token or user/password,
    reads every page of a list when C(all_pages) is true, and fails with the API's
    own error text.
options:
  base_url: {type: str, required: true, description: "e.g. https://aap.example.com/api/controller/v2"}
  path: {type: str, required: true, description: "API path starting with /, may include a query string"}
  method: {type: str, default: GET, choices: [GET, POST, PATCH, DELETE]}
  body: {type: raw, description: JSON body for POST/PATCH}
  all_pages: {type: bool, default: false, description: Follow pagination and return every item in C(items)}
  page_size: {type: int, default: 200}
  username: {type: str}
  password: {type: str, no_log: true}
  token: {type: str, no_log: true}
  validate_certs: {type: bool, default: true}
  allow_failure: {type: bool, default: false, description: Return the status instead of failing on an error}
  timeout: {type: int, default: 60}
author: Hitachi Vantara
"""

RETURN = r"""
status: {description: HTTP status, or -1 if no response, type: int}
json: {description: Parsed response body (first page for lists), type: raw}
items: {description: Every item of a list, when all_pages is true, type: list}
"""

import base64
import json

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.six.moves.urllib.error import HTTPError, URLError
from ansible.module_utils.urls import open_url


def _request(module, url, method, body):
    params = module.params
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if params["token"]:
        headers["Authorization"] = "Bearer " + params["token"]
    elif params["username"]:
        raw = "%s:%s" % (params["username"], params["password"] or "")
        headers["Authorization"] = "Basic " + base64.b64encode(raw.encode("utf-8")).decode("ascii")
    data = None if body is None else json.dumps(body)
    try:
        resp = open_url(url, method=method, data=data, headers=headers,
                        validate_certs=params["validate_certs"], timeout=params["timeout"])
        status, text = resp.getcode(), resp.read()
    except HTTPError as err:
        status, text = err.code, err.read()
    except (URLError, OSError) as err:
        return -1, {"error": str(err)}
    try:
        parsed = json.loads(text) if text else {}
    except ValueError:
        parsed = {"raw": text.decode("utf-8", "replace") if isinstance(text, bytes) else text}
    return status, parsed


def main():
    module = AnsibleModule(
        argument_spec=dict(
            base_url=dict(type="str", required=True),
            path=dict(type="str", required=True),
            method=dict(type="str", default="GET", choices=["GET", "POST", "PATCH", "DELETE"]),
            body=dict(type="raw"),
            all_pages=dict(type="bool", default=False),
            page_size=dict(type="int", default=200),
            username=dict(type="str"),
            password=dict(type="str", no_log=True),
            token=dict(type="str", no_log=True),
            validate_certs=dict(type="bool", default=True),
            allow_failure=dict(type="bool", default=False),
            timeout=dict(type="int", default=60),
        ),
        supports_check_mode=False,
    )
    p = module.params
    base = p["base_url"].rstrip("/")
    path = p["path"]
    changed = p["method"] != "GET"

    if p["all_pages"]:
        sep = "&" if "?" in path else "?"
        items, page, first = [], 1, None
        while True:
            status, data = _request(module, "%s%s%spage_size=%d&page=%d" % (base, path, sep, p["page_size"], page), "GET", None)
            if status != 200:
                break
            first = first if first is not None else data
            items.extend(data.get("results", []))
            if not data.get("next") and len(items) >= int(data.get("count", 0)):
                break
            page += 1
        if status == 200:
            module.exit_json(changed=False, status=200, json=first, items=items)
    else:
        status, data = _request(module, base + path, p["method"], p["body"])
        if status in (200, 201, 202, 204):
            module.exit_json(changed=changed, status=status, json=data, items=[])

    result = dict(changed=False, status=status, json=data, items=[])
    if p["allow_failure"]:
        module.exit_json(**result)
    module.fail_json(msg="AAP API %s %s returned HTTP %s: %s" % (
        "GET" if p["all_pages"] else p["method"], path, status, data.get("error", data) if isinstance(data, dict) else data), **result)


if __name__ == "__main__":
    main()
