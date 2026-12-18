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

export CONTROLLER_HOST="http://127.0.0.1:$PORT" CONTROLLER_USERNAME=ci CONTROLLER_PASSWORD=Mock-AAP-pw-0451 CONTROLLER_VERIFY_SSL=false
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

# ---------- Bootstrap ----------
CLI=(-e "bootstrap_project='Storage Toolkit'" -e "bootstrap_aap_credential='Storage Toolkit | AAP access'")
API="$CONTROLLER_HOST/api/controller/v2"
expect "bootstrap dry run plans everything" "create job template Storage Toolkit | Servers | Register" admin_bootstrap.yml "${CLI[@]}"
expect "bootstrap apply (command line)"     "APPLY: 13 to create or update"  admin_bootstrap.yml "${CLI[@]}" -e bootstrap_run_mode=Apply
expect "bootstrap in AAP is idempotent"     "0 to create or update, 13 unchanged" admin_bootstrap.yml -e awx_job_id=500 -e bootstrap_run_mode=Apply

python3 - "$API" <<'PYEOF'
import json, sys, urllib.request, base64
api = sys.argv[1]
auth = {"Authorization": "Basic " + base64.b64encode(b"ci:Mock-AAP-pw-0451").decode()}
def get(path):
    return json.load(urllib.request.urlopen(urllib.request.Request(api + path, headers=auth)))
jts = {j["name"]: j for j in get("/job_templates/?page_size=50")["results"]}
reg = jts["Storage Toolkit | Servers | Register"]
assert reg["survey_enabled"] and reg["inventory"] == 1 and reg["project"] == 10, reg
assert len(get("/job_templates/%d/survey_spec/" % reg["id"])["spec"]) == 12
assert [c["id"] for c in get("/job_templates/%d/credentials/" % reg["id"])["results"]] == [20]
assert len(get("/job_templates/%d/labels/" % reg["id"])["results"]) == 1
val = jts["Storage Toolkit | Admin | Validate Array Credentials"]
assert val["ask_credential_on_launch"] and not val["survey_enabled"]
assert get("/job_templates/%d/credentials/" % val["id"])["count"] == 0
print("PASS  bootstrap created templates, surveys, credentials and labels")
PYEOF

REG_ID=$(python3 -c "import json,urllib.request,base64,sys;h={'Authorization':'Basic '+base64.b64encode(b'ci:Mock-AAP-pw-0451').decode()};r=json.load(urllib.request.urlopen(urllib.request.Request('$API/job_templates/?name=Storage%20Toolkit%20%7C%20Servers%20%7C%20Register',headers=h)));print(r['results'][0]['id'])")
python3 -c "import urllib.request,base64,json;urllib.request.urlopen(urllib.request.Request('$API/job_templates/$REG_ID/',data=json.dumps({'description':'edited by hand','playbook':'wrong.yml'}).encode(),method='PATCH',headers={'Authorization':'Basic '+base64.b64encode(b'ci:Mock-AAP-pw-0451').decode(),'Content-Type':'application/json'}))"
expect "bootstrap repairs drift"            "update job template Storage Toolkit | Servers | Register (description, playbook)" \
  admin_bootstrap.yml -e awx_job_id=500 -e bootstrap_run_mode=Apply

# A credential type that is in use cannot have its inputs changed: expect a warning, not a failure.
CT_ID=$(python3 -c "import json,urllib.request,base64;h={'Authorization':'Basic '+base64.b64encode(b'ci:Mock-AAP-pw-0451').decode()};r=json.load(urllib.request.urlopen(urllib.request.Request('$API/credential_types/?name=Storage%20Toolkit%20%7C%20Array%20Primary',headers=h)));print(r['results'][0]['id'])")
python3 -c "import urllib.request,base64,json;urllib.request.urlopen(urllib.request.Request('$API/credentials/',data=json.dumps({'name':'array1','credential_type':$CT_ID,'organization':1}).encode(),method='POST',headers={'Authorization':'Basic '+base64.b64encode(b'ci:Mock-AAP-pw-0451').decode(),'Content-Type':'application/json'}))"
cp -r "$ROOT" "$WORK/repo"
sed -i 's/label: Array address/label: Array management address/' "$WORK/repo/credential_types/vsp_one_block_primary.inputs.yml"
expect "in-use credential type only warns"  "WARNING credential type Storage Toolkit | Array Primary differs (inputs)" \
  admin_bootstrap.yml -e awx_job_id=500 -e bootstrap_run_mode=Apply -e toolkit_bootstrap_root="$WORK/repo"

# ---------- Arrays | Onboard (array login skipped: identity supplied as if read from the array) ----------
ARR=(--skip-tags array_check -e awx_job_id=500 -e arr_address=192.0.2.60 -e arr_username=svc-toolkit -e arr_password=Secret-123
     -e '{"arr_identity": {"serial": "810045", "model": "VSP One B28", "microcode": "A3-05-42-40/00"}}')
expect "onboard dry run"                    'DRY RUN: create Storage Toolkit | VSP One B28 810045 (Storage Toolkit | Array Primary)' arrays_onboard.yml "${ARR[@]}"
expect "onboard apply creates credential"   'APPLY: create Storage Toolkit | VSP One B28 810045'   arrays_onboard.yml "${ARR[@]}" -e arr_run_mode=Apply
python3 - "$API" <<'PYEOF'
import json, sys, urllib.request, base64
api = sys.argv[1]
auth = {"Authorization": "Basic " + base64.b64encode(b"ci:Mock-AAP-pw-0451").decode()}
creds = json.load(urllib.request.urlopen(urllib.request.Request(api + "/credentials/?name=Storage%20Toolkit%20%7C%20VSP%20One%20B28%20810045", headers=auth)))["results"]
assert len(creds) == 1, creds
c = creds[0]
assert c["inputs"] == {"address": "192.0.2.60", "serial": "810045", "username": "svc-toolkit", "password": "$encrypted$", "validate_cert": False}, c["inputs"]
assert isinstance(c["credential_type"], int) and c["organization"] == 1
print("PASS  onboard stored the credential with the array's serial")
PYEOF
expect "onboard refuses a duplicate array"  "already has the credential"  arrays_onboard.yml "${ARR[@]}" -e arr_run_mode=Apply
expect "onboard updates on request"         'APPLY: update Storage Toolkit | VSP One B28 810045' \
  arrays_onboard.yml "${ARR[@]}" -e arr_run_mode=Apply -e "arr_on_existing='Update if it exists'"
expect "onboard refuses a taken name"       "is already named" arrays_onboard.yml --skip-tags array_check -e awx_job_id=500 \
  -e arr_address=192.0.2.61 -e arr_username=u -e arr_password=p -e "arr_credential_name='Storage Toolkit | VSP One B28 810045'" \
  -e '{"arr_identity": {"serial": "810046", "model": "VSP One B28", "microcode": "x"}}' -e arr_run_mode=Apply
expect "onboard needs a password"           "Array address, username and password are required" \
  arrays_onboard.yml --skip-tags array_check -e awx_job_id=500 -e arr_address=192.0.2.62 -e arr_username=u
out="$(ansible-playbook -v arrays_onboard.yml "${ARR[@]}" -e arr_run_mode=Apply -e "arr_on_existing='Update if it exists'" 2>&1 || true)"
grep -q "APPLY: update" <<<"$out" || { echo "FAIL  leak check run did not reach the API"; exit 1; }
if grep -q "Secret-123" <<<"$out"; then echo "FAIL  password leaked into job output"; exit 1; fi
echo "PASS  password never appears in job output"

expect "bootstrap refreshes every array"     "Refresh templates: " admin_bootstrap.yml -e awx_job_id=500 -e bootstrap_run_mode=Apply
expect "no duplicate refreshes"             "already on the way)" admin_bootstrap.yml -e awx_job_id=500 -e bootstrap_run_mode=Apply

# ---------- Fabrics | Onboard (switch reads skipped: identity supplied) ----------
FAB=(fabrics_onboard.yml --skip-tags fabric_check -e awx_job_id=500 -e "fab_slot='Fabric A'" -e fab_address=192.0.2.70 -e fab_username=u
     -e fab_password=SECRET-fab-pw -e '{"fab_identity": {"fabric_name": "CoE_FabX", "fabric_wwn": "10:00:00:00:00:00:00:a1",
     "principal_switch": "sw-x1", "switches": 2, "effective_config": "CoE_FabX", "devices": 12, "targets": 4, "initiators": 8}}')
expect "fabric onboard dry run"             "DRY RUN: create Storage Toolkit | Fabric CoE_FabX (Storage Toolkit | Fabric A)" "${FAB[@]}"
expect "fabric onboard shows example names" "Example zone (Peer): PZ_B28_810045_CL7D" "${FAB[@]}"
expect "fabric onboard checks templates"    "unknown token(s) {host}" "${FAB[@]}" -e 'fab_host_alias={host}_{hba}'
expect "fabric onboard apply"               "APPLY: create Storage Toolkit | Fabric CoE_FabX" "${FAB[@]}" -e fab_run_mode=Apply
expect "fabric onboard refuses a duplicate" "already has the credential" "${FAB[@]}" -e fab_run_mode=Apply
expect "report shows the chosen slot"      "APPLY: create Storage Toolkit | Fabric CoE_FabZ (Storage Toolkit | Fabric B)" "${FAB[@]}" -e fab_run_mode=Apply -e "fab_slot='Fabric B'" \
  -e '{"fab_identity": {"fabric_name": "CoE_FabZ", "fabric_wwn": "10:00:00:00:00:00:00:c3", "principal_switch": "sw-z1", "switches": 1, "effective_config": "CoE_FabZ", "devices": 0, "targets": 0, "initiators": 0}}'
expect "fabric keeps its slot"              "This fabric is onboarded as" "${FAB[@]}" -e fab_run_mode=Apply -e "fab_on_existing='Update if it exists'" -e "fab_slot='Fabric B'"
expect "fabric onboard updates on request"  "APPLY: update Storage Toolkit | Fabric CoE_FabX" "${FAB[@]}" -e fab_run_mode=Apply -e "fab_on_existing='Update if it exists'"
expect "a taken slot is refused" "Storage Toolkit | Fabric A is already taken by" "${FAB[@]}" -e fab_run_mode=Apply \
  -e '{"fab_identity": {"fabric_name": "CoE_FabY", "fabric_wwn": "10:00:00:00:00:00:00:b2", "principal_switch": "sw-y1", "switches": 1, "effective_config": "CoE_FabY", "devices": 0, "targets": 0, "initiators": 0}}'
expect "the slot must be chosen" "fabric slot are required" fabrics_onboard.yml --skip-tags fabric_check -e awx_job_id=500 -e fab_address=192.0.2.70 -e fab_username=u -e fab_password=p
out="$(ansible-playbook "${FAB[@]}" -e fab_run_mode=Apply -e "fab_on_existing='Update if it exists'" -vvv 2>&1 || true)"
if grep -q "SECRET-fab-pw" <<<"$out"; then echo "FAIL  fabric password appears in job output"; exit 1; fi
echo "PASS  fabric password never appears in job output"

# ---------- Arrays | Refresh and Volumes | Create and Attach (array reads skipped: facts supplied) ----------
INV=(-i "$ROOT/tests/integration/inventory.yml")
ARRAY=(--skip-tags array_check -e awx_job_id=501 -e vsp_primary_address=192.0.2.60 -e vsp_primary_serial=810045
       -e vsp_primary_username=u -e vsp_primary_password=p)
FACTS="$(cat "$ROOT/tests/integration/array_facts.json")"
VOLFACTS="$(python3 -c '
import json,sys
d=json.load(open(sys.argv[1]))
index={}
for hg in d["host_groups"]:
    for w in hg.get("wwns") or []:
        index.setdefault(w["id"].upper(),[]).append([hg["port_id"],hg["host_group_id"],hg["host_group_name"]])
print(json.dumps({"vol_facts":{"pools":d["pools"],"ports":d["ports"],"host_groups":d["host_groups"],
                               "free_ldev_ids":[4660,4661,4662]},"vol_hg_index":index}))' "$ROOT/tests/integration/array_facts.json")"
expect "refresh builds the array's template" "Refreshed Storage Toolkit | Volumes | Create and Attach | Test array" \
  arrays_refresh.yml "${INV[@]}" "${ARRAY[@]}" -e "{\"vsp_array_refresh_facts\": $FACTS}"
expect "refresh attaches the onboarded fabrics" "SAN fabrics: CoE_FabX, CoE_FabZ (nameserver placement on)" \
  arrays_refresh.yml "${INV[@]}" "${ARRAY[@]}" -e "{\"vsp_array_refresh_facts\": $FACTS}"
expect "refresh needs an array credential"   "Pick one 'Storage Toolkit | Array Primary' credential" arrays_refresh.yml -e awx_job_id=501
CA=(volumes_create_attach.yml "${INV[@]}" "${ARRAY[@]}" -e "$VOLFACTS" -e vol_name=app -e vol_count=2 -e vol_size=100
    -e "vol_pool='1: DP-Pool  (HDP, 10.0 TiB free of 20.0 TiB)'")
expect "attach to existing host groups, aligned LUNs" "use host group Cork-2A on CL2-A (Cork): LUN 2, 3" \
  "${CA[@]}" -e '{"vol_servers": ["Cork  (CL1-A, CL2-A · 2 LUNs)"], "vol_ports": ["Use the server'"'"'s existing host groups"]}'
GROUP='{"vol_servers": ["Group: Prod-Cluster  (2 servers)"], "vol_ports": ["CL1-A  (1 host groups)", "CL2-A  (1 host groups)"]}'
expect "no placement data is refused" "can't work out which ports it reaches" \
  "${CA[@]}" -e '{"vol_servers": ["Cork  (CL1-A, CL2-A · 2 LUNs)"], "vol_ports": ["CL1-A  (1 host groups)"], "vol_count": 1}'
expect "fallback puts every WWN on every chosen port" "Leeds-HBA2 20000000AADDC802 -> CL1-A, CL2-A (fallback: every chosen port)" \
  "${CA[@]}" -e '{"vol_servers": ["Leeds  (no allocation on this array)"], "vol_ports": ["CL1-A  (1 host groups)", "CL2-A  (1 host groups)"], "vol_fallback": ["Put it on every chosen port"]}'
expect "allowed ports place each WWN" "Dublin-HBA2 20000000AADDC902 -> CL2-A (allowed ports)" "${CA[@]}" -e "$GROUP"
expect "server group gets new host groups at the same LUNs" "create host group Dublin on CL2-A: LUN 2, 3" "${CA[@]}" -e "$GROUP"
expect "no host groups and no ports is refused" "Leeds has no host groups on this array" \
  "${CA[@]}" -e '{"vol_servers": ["Leeds  (no allocation on this array)"], "vol_ports": ["Use the server'"'"'s existing host groups"]}'

expect "allowed ports never apply without chosen ports" "Dublin has no host groups on this array" \
  "${CA[@]}" -e '{"vol_servers": ["Dublin  (no allocation on this array)"], "vol_ports": ["Use the server'"'"'s existing host groups"]}'

expect "template without the index is refused" "host group index that" \
  volumes_create_attach.yml "${INV[@]}" "${ARRAY[@]}" -e vol_name=app -e '{"vol_servers": ["Cork"]}'
expect "placement is checked before any array read" "Leeds-HBA1 20000000AADDC801 (Leeds): can't work out" \
  "${CA[@]}" -e '{"vol_servers": ["Leeds"], "vol_ports": ["CL1-A"]}'

FABRICS=(-e vsp_fabric_a_address=192.0.2.71 -e vsp_fabric_a_username=u -e vsp_fabric_a_password=p -e vsp_fabric_a_name=FabA
         -e vsp_fabric_b_address=192.0.2.72 -e vsp_fabric_b_username=u -e vsp_fabric_b_password=p -e vsp_fabric_b_name=FabB
         --skip-tags fabric_check
         -e '{"vol_fabric_ns": {"FabA": [{"port_name": "20:00:00:00:aa:dd:c8:01"}, {"port_name": "50:06:0e:80:00:00:00:a1"}],
                                "FabB": [{"port_name": "20:00:00:00:aa:dd:c8:02"}, {"port_name": "50:06:0e:80:00:00:00:a2"}]}}')
LEEDS_PORTS='{"vol_servers": ["Leeds"], "vol_ports": ["CL1-A  (1 host groups)", "CL2-A  (1 host groups)"]}'
expect "nameserver places each WWN in its fabric" "Leeds-HBA2 20000000AADDC802 -> CL2-A (fabric FabB, nameserver)" \
  "${CA[@]}" "${FABRICS[@]}" -e "$LEEDS_PORTS"
expect "plan lists the fabrics read"           "Fabrics: FabA, FabB" "${CA[@]}" "${FABRICS[@]}" -e "$LEEDS_PORTS"
expect "a fabric that could not be read is said" "FabB (could not be read: placed by the other rules)" \
  "${CA[@]}" "${FABRICS[@]}" -e "$LEEDS_PORTS" -e '{"vol_fabric_ns": {"FabA": [{"port_name": "20:00:00:00:aa:dd:c8:01"}, {"port_name": "50:06:0e:80:00:00:00:a1"}]}, "vol_fabric_unread": ["FabB"]}' -e '{"vol_fallback": ["Put it on every chosen port"]}'

# ---------- Servers ----------
CSV="$ROOT/docs/examples/servers_vsp360.csv"
EXT="$ROOT/docs/examples/servers_extended.csv"

expect "dry run changes nothing"   "DRY RUN: 3 create"       servers_import.yml -e @"$(vars_for "$CSV" "Dry run" "Skip existing servers")"
expect "apply VSP360 export"       "APPLY: 3 create"         servers_import.yml -e @"$(vars_for "$CSV" "Apply" "Skip existing servers")"
expect "re-import skips"           "3 skipped"               servers_import.yml -e @"$(vars_for "$CSV" "Apply" "Skip existing servers")"
expect "fail-if-exists stops"      "already exists"          servers_import.yml -e @"$(vars_for "$CSV" "Apply" "Fail if any exist")"
expect "extended import + groups"  "+Prod-ESXi"              servers_import.yml -e @"$(vars_for "$EXT" "Apply" "Skip existing servers")"
expect "import refreshes arrays in the background" "Refresh templates:" \
  servers_import.yml -e awx_job_id=500 -e @"$(vars_for "$CSV" "Apply" "Update if it exists")" -e '{"srv_import_data": "name,osType,wwns\nbravo-09,LINUX,20:00:00:00:aa:cc:b9:01"}'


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
