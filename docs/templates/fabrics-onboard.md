# Storage Toolkit | Fabrics | Onboard

Logs in to a switch of one SAN fabric over the Brocade FOS REST API (collection `brocade.fos`), reads the fabric and stores it as a **Storage Toolkit | Fabric A** or **Fabric B** credential. Nothing is changed on the switch.

Two credential types exist only so that one template can hold both fabrics; Fabric A is zoned first, Fabric B after the configured delay.

| Survey question | Default | Notes |
|---|---|---|
| Switch address, username, password | | Read access is enough for nameserver placement; zoning needs a zoning admin role |
| Connection | HTTPS without certificate check | or HTTPS with certificate check, or HTTP |
| Virtual Fabric ID | empty | empty = Virtual Fabrics not used; otherwise the FID of this fabric's logical switch |
| Fabric slot | Fabric A | |
| Zoning config | empty | config that changes go into and that is enabled; empty = the effective config |
| Zoning mode | Peer | Peer: one peer zone per storage port (storage port principal, host aliases as members). Standard: one zone per host HBA and storage port |
| Host alias name | `{server}_{hba}` | tokens `{server}` `{hba}` `{wwn}` `{fabric}` |
| Storage alias name | `{model}_{serial}_{port}` | tokens `{model}` (B28) `{serial}` `{port}` (CL7D) `{port_dash}` (CL7-D) `{fabric}` |
| Zone name (Standard) | `{host_alias}__{storage_alias}` | |
| Zone name (Peer) | `PZ_{storage_alias}` | |
| Credential name | `Storage Toolkit | Fabric <fabric name>` | |
| If the fabric is already onboarded | Fail | or Update (matched by the principal switch WWN) |
| Run mode | Dry run | |

`{hba}` is the server's Linux FC host name (`host2`) once a host check has recorded it; until then it is the WWN nickname without the server name (`Glasgow-HBA1` gives `HBA1`).

Names are checked before anything is stored: only known tokens, and the result must be a name Brocade accepts (starts with a letter; letters, digits, `_ - $ ^`; at most 64 characters).

The fabric name is the fabric's own name if one is set (`fabricname`), otherwise the effective zoning config name.

```
DRY RUN: create Storage Toolkit | Fabric CoE_FabA (Storage Toolkit | Fabric A)
Fabric CoE_FabA: principal switch sw-a1 (10:00:…), 2 switch(es), login OK
Zoning: effective config CoE_FabA, changes go into CoE_FabA, mode Peer
Nameserver: 12 device(s) logged in (4 targets, 8 initiators)
Example host alias:    RHEL1_host2
Example storage alias: B28_810045_CL7D
Example zone (Standard): RHEL1_host2__B28_810045_CL7D
Example zone (Peer): PZ_B28_810045_CL7D
```

To change the zoning mode or names later, run Onboard again with *Update if it exists*.
