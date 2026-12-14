# Design: servers

A **server** is anything that consumes storage: a physical host, an ESXi host, a VM with RDM, and so on. The suite stores each server as **one host in the AAP inventory `Storage Toolkit | Servers`**, which gives RBAC, a UI, audit history and, later, host logins without anything new to run.

## Server record (schema 1)

Host variables written by the suite (other variables on the host are never touched):

```yaml
vsp_server_schema: 1
vsp_description: "PROD ESXi host"
vsp_os_type: VMWARE_EX            # canonical form of the VSP360 OS type
vsp_host_mode_options: []         # optional override; empty = none
vsp_connectivity:
  fc:
    wwns:
      - { wwn: "10:00:00:00:c9:12:34:56", nickname: esx01-HBA1 }
      - { wwn: "10:00:00:00:c9:12:34:57", nickname: esx01-HBA2 }
  iscsi:
    iqn: iqn.1998-01.com.vmware:esx01
  nvme_fc:
    host_nqn: nqn.2014-08.com.vmware:nvme:esx01
    nickname: esx01-nvme
ansible_host: 192.0.2.10          # optional: only needed for Discover and path checks
```

One server can have any combination of FC, iSCSI and FC-NVMe. VSP360 needs a separate server object per protocol; the suite does not.

### Layers

| Layer | Fields | Needed for |
|---|---|---|
| 1. Minimum | name, OS type, at least one identifier | every storage template |
| 2. Reachable | `ansible_host` | Discover Server, Verify Host Paths |
| 3. Discovered | `vsp_discovered` (written by Discover, planned) | reporting and cross-checks |

## Groups

| Group | Members |
|---|---|
| `vsp_servers` | every registered server |
| `proto_fc`, `proto_iscsi`, `proto_nvme_fc` | servers with that protocol (maintained automatically) |
| `vsp_reachable` | servers with `ansible_host` |
| `vsp_server_groups` | parent of all **server groups** |
| `<server group>` | e.g. `Prod-ESXi`, a child of `vsp_server_groups`; servers can be in several |

Server groups are equivalent to VSP360 server groups: attaching storage to a group presents it to every member (with LUN ID alignment, planned).

## OS types and host modes

The survey and imports use VSP360's spellings. Underscore forms (`VMWARE_EX`) are also accepted.

| VSP360 OS type | `host_mode` sent to `hv_hg` / `hv_iscsi_target` |
|---|---|
| HP UX | HP |
| SOLARIS | SOLARIS |
| AIX | AIX |
| WINDOWS | WINDOWS |
| LINUX | LINUX |
| TRU64 | TRU64 |
| OVMS | OPEN_VMS |
| NETWARE | NETWARE |
| VMWARE | VMWARE |
| VMWARE EX | VMWARE_EXTENSION |
| WINDOWS EX | WINDOWS_EXTENSION |

NVM subsystems take the array's native mode names; that mapping is added with the NVMe templates.

## Identifiers

- WWNs are accepted with or without separators (`:`, `-`, `.`) in any case, and stored as lower-case colon pairs, as VSP360 exports them.
- iSCSI names must start `iqn.`, `eui.` or `naa.`. Host NQNs must start `nqn.` (max 223 characters).
- Every WWN, IQN and NQN can belong to **one server only**, checked across the import and the whole inventory.

## Import format

VSP360 server exports import unchanged:

```
name,description,osType,wwns,wwnsUserDefinedNames
```

Optional extra columns (any order, header names are case-insensitive):

```
iscsiName,hostNqn,hostNqnUserDefinedName,ipAddress,serverGroups,hostModeOptions
```

Multiple values in one cell are separated by commas (quoted) or semicolons. JSON input uses the same field names, as a list or as `{"servers": [...]}`. Examples are in `docs/examples/`.

## Behaviour rules

- **All-or-nothing validation:** every row is checked, all errors are reported together, and nothing is written if any check fails.
- **Dry run by default.**
- **Existing servers:** *Fail*, *Skip* (import default) or *Update*. Update replaces the suite's own variables, keeps everything else (`ansible_host` is replaced only when a new address is given), recalculates protocol groups and adds server groups. Server groups are never removed by Register or Import.
- **Idempotent:** running the same input twice reports `unchanged` and makes no API calls that change anything.

## Where WWNs come from

| Source | Sees | Needs | Status |
|---|---|---|---|
| Manual entry / import | anything | nothing | done |
| Array port logins | zoned, logged-in HBAs | array credential | next (survey refresh) |
| SAN name server | every HBA logged in to the fabric | Brocade credential | planned |
| Host login (Discover) | the host's own HBAs, IQN, NQN | Machine or vCenter credential | planned |
