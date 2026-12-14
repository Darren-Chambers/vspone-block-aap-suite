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

## Validation

Every row is checked before anything is written: names, OS types, WWN/IQN/NQN formats, nickname counts, duplicates within the import, and identifiers already registered to another server. All errors are listed together with their row numbers.
