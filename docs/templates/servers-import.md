# Storage Toolkit | Servers | Import

Bulk-registers servers from pasted CSV or JSON. A **VSP360 server export imports unchanged**.

- **Playbook:** `playbooks/servers_import.yml`
- **Credentials:** `Red Hat Ansible Automation Platform`
- **Survey:** `surveys/servers_import.json`
- **Changes:** AAP inventory only.

## Inputs

| Survey question | Variable | Notes |
|---|---|---|
| Servers (paste CSV or JSON) | `srv_import_data` | Up to 65,535 characters; split larger imports |
| If a server already exists | `srv_on_existing` | Skip (default), Update, or Fail |
| Run mode | `srv_run_mode` | Dry run (default) or Apply |

AAP surveys cannot upload files: open the CSV, copy everything, and paste it into the box.

## Format

See [design/servers.md](../design/servers.md#import-format) and the files in [examples](../examples/).

```csv
name,description,osType,wwns,wwnsUserDefinedNames,hostNqn,ipAddress,serverGroups
db01,FC and NVMe,LINUX,"10:00:00:00:c9:00:00:01,10:00:00:00:c9:00:00:02","db01-HBA1,db01-HBA2",nqn.2014-08.org.nvmexpress:uuid:1234,192.0.2.21,DB-Cluster
```

### Port placement columns (optional)

Two columns tell Create and Attach which array ports each WWN may use. Both are per WWN: commas separate the WWNs (in the order of `wwns`), and an empty position means "nothing for this WWN".

| Column | Example | Meaning |
|---|---|---|
| `wwnsAllowedPorts` | `"CL1-A CL3-A,CL2-A CL4-A"` | HBA1 only on CL1-A/CL3-A, HBA2 only on CL2-A/CL4-A, on every array. Spaces separate ports; `810045:CL1-A` limits an entry to one array serial |
| `fabricNames` | `"FabA,FabB"` | The SAN fabric each WWN is cabled to. Matched against the array's port fabric layout ([Arrays \| Fabric Layout](arrays-fabric-layout.md)) |

```csv
name,description,osType,wwns,wwnsUserDefinedNames,wwnsAllowedPorts,fabricNames
app01,,LINUX,"10:00:00:00:c9:00:00:11,10:00:00:00:c9:00:00:12","app01-HBA1,app01-HBA2",,"FabA,FabB"
app02,,LINUX,"10:00:00:00:c9:00:00:21,10:00:00:00:c9:00:00:22",,"CL1-A,CL2-A",
```

In Register, the same goes on each WWN line: `WWN, nickname, allowed ports, fabric`.

## Validation

Every row is checked before anything is written: names, OS types, WWN/IQN/NQN formats, nickname counts, duplicates within the import, and identifiers already registered to another server. All errors are listed together with their row numbers.
