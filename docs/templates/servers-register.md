# Storage Toolkit | Servers | Register

Registers one server in the `Storage Toolkit | Servers` inventory, or updates it.

- **Playbook:** `playbooks/servers_register.yml`
- **Credentials:** `Red Hat Ansible Automation Platform` (writes the inventory)
- **Survey:** `surveys/servers_register.json`
- **Changes:** AAP inventory only. Nothing is changed on any array.

## Inputs

| Survey question | Variable | Notes |
|---|---|---|
| Server name | `srv_name` | Required. Becomes the inventory host name. |
| Description | `srv_description` | |
| OS type | `srv_os_type` | Required. VSP360 values; sets the host mode. |
| FC WWNs | `srv_fc_wwns` | One per line, optional `,nickname` |
| iSCSI name | `srv_iscsi_name` | |
| Host NQN / nickname | `srv_host_nqn`, `srv_host_nqn_nickname` | FC-NVMe |
| IP address or host name | `srv_ip_address` | Optional; enables Discover and path checks later |
| Server groups | `srv_server_groups` | Comma-separated; created if missing |
| Host mode options | `srv_host_mode_options` | Comma-separated numbers |
| If the server already exists | `srv_on_existing` | Fail (default) or Update |
| Run mode | `srv_run_mode` | Dry run (default) or Apply |

At least one of FC WWNs, iSCSI name or host NQN is required.

## Output

The job prints a plan such as:

```
APPLY: 0 create, 1 update, 0 unchanged, 0 skipped
update esx01 (VMWARE EX, FC x2 + FC-NVMe) +proto_nvme_fc +Prod-ESXi
```

## Undo

Delete the host in the inventory, or run again with *Update* and the previous values.
