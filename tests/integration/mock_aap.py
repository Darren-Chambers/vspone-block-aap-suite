# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
"""Minimal in-memory mock of the AAP controller API endpoints used by the
server inventory role. For local/CI testing only.

Usage: python3 tests/integration/mock_aap.py [port]   (default 8765)
Then run a playbook with CONTROLLER_HOST=http://127.0.0.1:8765 and any
CONTROLLER_USERNAME / CONTROLLER_PASSWORD.
"""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PREFIX = "/api/controller/v2"
STATE = {
    "inventories": {1: {"id": 1, "name": "Storage Toolkit | Servers"}},
    "hosts": {},
    "groups": {},
    "group_hosts": {},     # group id -> set(host id)
    "group_children": {},  # group id -> set(group id)
    "next": 100,
}


def _new_id():
    STATE["next"] += 1
    return STATE["next"]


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

    def _auth_ok(self):
        return bool(self.headers.get("Authorization"))

    def do_GET(self):
        if not self._auth_ok():
            return self._send(401, {"detail": "Authentication credentials were not provided."})
        url = urlparse(self.path)
        query = parse_qs(url.query)
        path = url.path[len(PREFIX):] if url.path.startswith(PREFIX) else None
        if path == "/inventories/":
            name = query.get("name", [None])[0]
            items = [i for i in STATE["inventories"].values() if name is None or i["name"] == name]
            return self._send(200, self._page(items, query))
        match = re.fullmatch(r"/inventories/(\d+)/(hosts|groups)/", path or "")
        if match:
            inv, kind = int(match.group(1)), match.group(2)
            items = sorted((x for x in STATE[kind].values() if x["inventory"] == inv), key=lambda x: x["id"])
            return self._send(200, self._page(items, query))
        match = re.fullmatch(r"/groups/(\d+)/(hosts|children)/", path or "")
        if match:
            gid, kind = int(match.group(1)), match.group(2)
            if kind == "hosts":
                items = [STATE["hosts"][i] for i in sorted(STATE["group_hosts"].get(gid, set()))]
            else:
                items = [STATE["groups"][i] for i in sorted(STATE["group_children"].get(gid, set()))]
            return self._send(200, self._page(items, query))
        return self._send(404, {"detail": "Not found."})

    def do_POST(self):
        if not self._auth_ok():
            return self._send(401, {"detail": "no auth"})
        path = urlparse(self.path).path[len(PREFIX):]
        body = self._body()
        if path in ("/groups/", "/hosts/"):
            kind = path.strip("/")
            if any(x["name"] == body["name"] and x["inventory"] == body["inventory"] for x in STATE[kind].values()):
                return self._send(400, {"__all__": ["%s with this Name and Inventory already exists." % kind]})
            other = "hosts" if kind == "groups" else "groups"
            if any(x["name"] == body["name"] and x["inventory"] == body["inventory"] for x in STATE[other].values()):
                return self._send(400, {"name": ["A %s with that name already exists." % other[:-1]]})
            obj = dict(body, id=_new_id())
            obj.setdefault("description", "")
            obj.setdefault("variables", "")
            STATE[kind][obj["id"]] = obj
            return self._send(201, obj)
        match = re.fullmatch(r"/groups/(\d+)/(hosts|children)/", path)
        if match:
            gid, kind = int(match.group(1)), match.group(2)
            store = STATE["group_hosts" if kind == "hosts" else "group_children"].setdefault(gid, set())
            if body.get("disassociate"):
                store.discard(int(body["id"]))
            else:
                store.add(int(body["id"]))
            return self._send(204)
        return self._send(404, {"detail": "Not found."})

    def do_PATCH(self):
        path = urlparse(self.path).path[len(PREFIX):]
        match = re.fullmatch(r"/hosts/(\d+)/", path)
        if not match or int(match.group(1)) not in STATE["hosts"]:
            return self._send(404, {"detail": "Not found."})
        STATE["hosts"][int(match.group(1))].update(self._body())
        return self._send(200, STATE["hosts"][int(match.group(1))])


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
