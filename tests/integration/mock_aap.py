# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Minimal in-memory mock of the AAP controller API endpoints the suite uses.
For local/CI testing only.

Usage: python3 tests/integration/mock_aap.py [port]   (default 8765)
Then run a playbook with CONTROLLER_HOST=http://127.0.0.1:<port> and any
CONTROLLER_USERNAME / CONTROLLER_PASSWORD.

Seeded objects: organization 1; project 10 "Storage Toolkit"; AAP credential 20
"Storage Toolkit | AAP access"; job 500 (a bootstrap run with project 10 and
credential 20); inventory 1 "Storage Toolkit | Servers".
"""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PREFIX = "/api/controller/v2"
COLLECTIONS = ("inventories", "hosts", "groups", "projects", "credentials", "credential_types",
               "execution_environments", "labels", "job_templates", "jobs")
STATE = {name: {} for name in COLLECTIONS}
STATE.update({"assoc": {}, "surveys": {}, "next": 1000})
STATE["projects"][10] = {"id": 10, "name": "Storage Toolkit", "organization": 1}
STATE["credentials"][20] = {"id": 20, "name": "Storage Toolkit | AAP access", "kind": "controller", "organization": 1}
STATE["inventories"][1] = {"id": 1, "name": "Storage Toolkit | Servers", "organization": 1, "description": ""}
STATE["credentials"][30] = {"id": 30, "name": "Storage Toolkit | Test array", "kind": "cloud", "organization": 1}
STATE["jobs"][501] = {"id": 501, "project": 10, "summary_fields": {"credentials": [
    {"id": 20, "name": "Storage Toolkit | AAP access", "kind": "controller"},
    {"id": 30, "name": "Storage Toolkit | Test array", "kind": "cloud"}]}}
STATE["jobs"][500] = {"id": 500, "project": 10, "summary_fields": {"credentials": [
    {"id": 20, "name": "Storage Toolkit | AAP access", "kind": "controller"}]}}

UNIQUE_IN = {"hosts": "inventory", "groups": "inventory", "inventories": "organization", "labels": "organization"}
DEFAULTS = {
    "hosts": {"description": "", "variables": ""},
    "groups": {"description": "", "variables": ""},
    "job_templates": {"description": "", "survey_enabled": False, "ask_credential_on_launch": False,
                      "execution_environment": None},
    "credential_types": {"description": ""},
}


def _new_id():
    STATE["next"] += 1
    return STATE["next"]


def _assoc(kind, parent_id):
    return STATE["assoc"].setdefault((kind, parent_id), set())


def _masked(kind, obj):
    """Like AAP, never return secret credential inputs: they come back as $encrypted$."""
    if kind != "credentials" or not obj.get("inputs"):
        return obj
    ctype = STATE["credential_types"].get(obj.get("credential_type"), {})
    secret = {f["id"] for f in (ctype.get("inputs") or {}).get("fields", []) if f.get("secret")} | {"password"}
    return dict(obj, inputs={k: ("$encrypted$" if k in secret else v) for k, v in obj["inputs"].items()})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # keep test output quiet
        pass

    def _send(self, code, body=None):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _page(self, items, query):
        size = int(query.get("page_size", ["25"])[0])
        page = int(query.get("page", ["1"])[0])
        start = (page - 1) * size
        return {"count": len(items), "results": items[start:start + size]}

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}")

    def _route(self):
        url = urlparse(self.path)
        path = url.path[len(PREFIX):] if url.path.startswith(PREFIX) else None
        return path, parse_qs(url.query)

    def do_GET(self):
        if not self.headers.get("Authorization"):
            return self._send(401, {"detail": "Authentication credentials were not provided."})
        path, query = self._route()
        match = re.fullmatch(r"/(\w+)/", path or "")
        if match and match.group(1) in COLLECTIONS:
            items = sorted(STATE[match.group(1)].values(), key=lambda x: x["id"])
            for key, values in query.items():
                if key not in ("page", "page_size", "order_by"):
                    if key.endswith("__in"):
                        items = [i for i in items if str(i.get(key[:-4])) in values[0].split(",")]
                    else:
                        items = [i for i in items if str(i.get(key)) == values[0]]
            return self._send(200, self._page([_masked(match.group(1), i) for i in items], query))
        match = re.fullmatch(r"/(\w+)/(\d+)/", path or "")
        if match and match.group(1) in COLLECTIONS:
            obj = STATE[match.group(1)].get(int(match.group(2)))
            return self._send(200, _masked(match.group(1), obj)) if obj else self._send(404, {"detail": "Not found."})
        match = re.fullmatch(r"/inventories/(\d+)/(hosts|groups)/", path or "")
        if match:
            inv, kind = int(match.group(1)), match.group(2)
            items = sorted((x for x in STATE[kind].values() if x["inventory"] == inv), key=lambda x: x["id"])
            for key, values in query.items():
                if key not in ("page", "page_size", "order_by"):
                    items = [i for i in items if str(i.get(key)) == values[0]]
            return self._send(200, self._page(items, query))
        match = re.fullmatch(r"/(groups|job_templates)/(\d+)/(hosts|children|credentials|labels)/", path or "")
        if match:
            parent, pid, kind = match.group(1), int(match.group(2)), match.group(3)
            store = {"children": "groups"}.get(kind, kind)
            items = [STATE[store][i] for i in sorted(_assoc((parent, kind), pid))]
            return self._send(200, self._page(items, query))
        match = re.fullmatch(r"/job_templates/(\d+)/survey_spec/", path or "")
        if match:
            return self._send(200, STATE["surveys"].get(int(match.group(1)), {}))
        return self._send(404, {"detail": "Not found."})

    def _bad_ints(self, body):
        """Like AAP, reject ids sent as strings (e.g. "5" instead of 5)."""
        return [k for k in ("id", "inventory", "organization", "project", "credential_type", "execution_environment")
                if k in body and body[k] is not None and not isinstance(body[k], int)]

    def do_POST(self):
        if not self.headers.get("Authorization"):
            return self._send(401, {"detail": "no auth"})
        path, _query = self._route()
        body = self._body()
        bad = self._bad_ints(body)
        if bad:
            return self._send(400, {"msg": '"%s" field must be an integer.' % bad[0]})
        match = re.fullmatch(r"/(\w+)/", path or "")
        if match and match.group(1) in COLLECTIONS:
            kind = match.group(1)
            scope = UNIQUE_IN.get(kind)
            if any(x["name"] == body.get("name") and (scope is None or x.get(scope) == body.get(scope))
                   for x in STATE[kind].values()):
                return self._send(400, {"__all__": ["%s with this name already exists." % kind]})
            if kind in ("hosts", "groups"):
                other = "groups" if kind == "hosts" else "hosts"
                if any(x["name"] == body["name"] and x["inventory"] == body["inventory"] for x in STATE[other].values()):
                    return self._send(400, {"name": ["A %s with that name already exists." % other[:-1]]})
            if kind == "job_templates":
                if not body.get("inventory") or body.get("project") not in STATE["projects"]:
                    return self._send(400, {"inventory": ["required"], "project": ["required"]})
            obj = dict(DEFAULTS.get(kind, {}), **body)
            obj["id"] = _new_id()
            STATE[kind][obj["id"]] = obj
            return self._send(201, _masked(kind, obj))
        match = re.fullmatch(r"/(groups|job_templates)/(\d+)/(hosts|children|credentials|labels)/", path or "")
        if match:
            store = _assoc((match.group(1), match.group(3)), int(match.group(2)))
            if body.get("disassociate"):
                store.discard(int(body["id"]))
            else:
                store.add(int(body["id"]))
            return self._send(204)
        match = re.fullmatch(r"/job_templates/(\d+)/launch/", path or "")
        if match:
            jt = STATE["job_templates"].get(int(match.group(1)))
            creds = body.get("credentials", [])
            if jt is None:
                return self._send(404, {"detail": "Not found."})
            if creds and not jt.get("ask_credential_on_launch"):
                return self._send(400, {"credentials": ["Field is not configured to prompt on launch."]})
            if not all(isinstance(c, int) for c in creds):
                return self._send(400, {"credentials": ["Incorrect type. Expected pk value."]})
            job_id = _new_id()
            STATE["jobs"][job_id] = {"id": job_id, "job_template": jt["id"], "status": "pending",
                                     "summary_fields": {"credentials": [{"id": c} for c in creds]}}
            return self._send(201, {"job": job_id, "id": job_id})
        match = re.fullmatch(r"/job_templates/(\d+)/survey_spec/", path or "")
        if match:
            spec = body.get("spec")
            if not isinstance(spec, list) or not all(isinstance(q.get("choices", []), (list, str)) for q in spec):
                return self._send(400, {"error": "invalid survey spec"})
            STATE["surveys"][int(match.group(1))] = body
            return self._send(200, {})
        return self._send(404, {"detail": "Not found."})

    def do_PATCH(self):
        path, _query = self._route()
        match = re.fullmatch(r"/(\w+)/(\d+)/", path or "")
        if not match or match.group(1) not in COLLECTIONS or int(match.group(2)) not in STATE[match.group(1)]:
            return self._send(404, {"detail": "Not found."})
        kind, oid = match.group(1), int(match.group(2))
        body = self._body()
        bad = self._bad_ints(body)
        if bad:
            return self._send(400, {"msg": '"%s" field must be an integer.' % bad[0]})
        if kind == "credential_types" and ("inputs" in body or "injectors" in body) and \
                any(c.get("credential_type") == oid for c in STATE["credentials"].values()):
            return self._send(400, {"inputs": ["Modifications to inputs are not allowed for credential types that are in use."]})
        STATE[kind][oid].update(body)
        return self._send(200, _masked(kind, STATE[kind][oid]))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
