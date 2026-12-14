#!/usr/bin/env bash
# Copyright 2026 Hitachi Vantara
# SPDX-License-Identifier: Apache-2.0
# End-to-end test of the server templates against the mock AAP API.
# Run from the repository root: tests/integration/run.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PORT="${MOCK_PORT:-8765}"
WORK="$(mktemp -d)"
python3 "$ROOT/tests/integration/mock_aap.py" "$PORT" &
MOCK_PID=$!
trap 'kill $MOCK_PID 2>/dev/null; rm -rf "$WORK"' EXIT
sleep 1

export CONTROLLER_HOST="http://127.0.0.1:$PORT" CONTROLLER_USERNAME=ci CONTROLLER_PASSWORD=ci CONTROLLER_VERIFY_SSL=false
cd "$ROOT/playbooks"

vars_for() {  # $1 example file, $2 run mode, $3 on_existing -> extra-vars file
  python3 - "$1" "$2" "$3" "$WORK/vars.yml" <<'EOF'
import sys, yaml
src, mode, existing, out = sys.argv[1:]
yaml.safe_dump({"srv_import_data": open(src).read(), "srv_run_mode": mode, "srv_on_existing": existing}, open(out, "w"))
EOF
  echo "$WORK/vars.yml"
}

expect() {  # $1 description, $2 expected text, rest: ansible-playbook args
  local name="$1" want="$2"; shift 2
  local out
  out="$(ansible-playbook "$@" 2>&1 || true)"
  if grep -qF -- "$want" <<<"$out"; then
    echo "PASS  $name"
  else
    echo "FAIL  $name (expected: $want)"; echo "$out" | tail -25; exit 1
  fi
}

CSV="$ROOT/docs/examples/servers_vsp360.csv"
EXT="$ROOT/docs/examples/servers_extended.csv"

expect "dry run changes nothing"   "DRY RUN: 3 create"       servers_import.yml -e @"$(vars_for "$CSV" "Dry run" "Skip existing servers")"
expect "apply VSP360 export"       "APPLY: 3 create"         servers_import.yml -e @"$(vars_for "$CSV" "Apply" "Skip existing servers")"
expect "re-import skips"           "3 skipped"               servers_import.yml -e @"$(vars_for "$CSV" "Apply" "Skip existing servers")"
expect "fail-if-exists stops"      "already exists"          servers_import.yml -e @"$(vars_for "$CSV" "Apply" "Fail if any exist")"
expect "extended import + groups"  "+Prod-ESXi"              servers_import.yml -e @"$(vars_for "$EXT" "Apply" "Skip existing servers")"

cat > "$WORK/reg.json" <<'EOF'
{"srv_name": "app-linux-01", "srv_os_type": "LINUX",
 "srv_fc_wwns": "20:00:00:00:aa:bb:a1:01,app-linux-01-HBA1\n20:00:00:00:aa:bb:a1:02,app-linux-01-HBA2",
 "srv_host_nqn": "nqn.2014-08.org.nvmexpress:uuid:app-linux-01", "srv_ip_address": "192.0.2.40",
 "srv_on_existing": "Update if it exists", "srv_run_mode": "Apply"}
EOF
expect "register updates server"   "+proto_nvme_fc +vsp_reachable" servers_register.yml -e @"$WORK/reg.json"
expect "register is idempotent"    "1 unchanged"             servers_register.yml -e @"$WORK/reg.json"
expect "duplicate WWN is refused"  "already registered to app-linux-01" \
  servers_register.yml -e srv_name=dup-01 -e srv_os_type=LINUX -e srv_fc_wwns=20000000aabba101 -e srv_run_mode=Apply
expect "bad input is refused"      "unknown osType"          servers_register.yml -e srv_name=x1 -e srv_os_type=BEOS -e srv_fc_wwns=2000000000000001
echo "All integration tests passed."
