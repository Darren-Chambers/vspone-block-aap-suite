# Storage Toolkit | Arrays | Refresh and Volumes | Create and Attach

## Refresh

`Storage Toolkit | Arrays | Refresh` reads **one array** (pick its credential at launch) and creates or updates that array's template, **`Storage Toolkit | Volumes | Create and Attach | <array>`**. Its survey lists the array's pools with free capacity, its FC target ports, and every FC server and server group from the `Storage Toolkit | Servers` inventory, showing where each server already has storage on this array. Refresh changes nothing on the array.

Run it the first time you use an array and whenever its pools, ports or your servers change. Create and Attach refreshes its own array after every Apply, and you can add an AAP schedule to Refresh to keep lists current.

## Create and Attach (FC)

| Survey question | Notes |
|---|---|
| Servers | Servers and server groups (`Group: …`). Labels show existing ports and LUN counts on this array. |
| Volume name, first volume number | Volumes are named `<name>01`, `<name>02`, … (max 32 characters) |
| Number of volumes, size, unit | Up to 64 volumes; GiB or TiB |
| Pool | Free capacity at the last refresh; checked again at run time |
| Capacity saving, data reduction share | Data reduction share needs capacity saving |
| Tiering policy | HDT pools only |
| ALUA | Enables ALUA on the new volumes |
| Volume ID range (optional) | Empty: the first free IDs. Otherwise IDs are taken only from free IDs in the range |
| Ports | *Use the server's existing host groups*, or ports. Each WWN goes only on the chosen ports it reaches (see WWN placement) |
| If a WWN can't be placed | Tick *Put it on every chosen port* to allow the fallback; unticked, the job stops |
| Mandate LUN ID alignment | Yes: each volume gets the same LUN on every path and every server |
| Run mode | Dry run (default) shows the exact plan |

### WWN placement

Nothing is guessed. For each WWN the first rule that gives an answer wins:

1. **Existing host group**: the WWN is already in a host group of this server on the port.
2. **Allowed ports**: `wwnsAllowedPorts` on the server record (only those that apply to this array).
3. **Nameserver**: the WWN's fabric as seen by an onboarded switch (coming with switch onboarding).
4. **Declared fabric**: the WWN's `fabricNames` entry matched against the array's port fabric layout.
5. **Fallback**: every chosen port, only if *Put it on every chosen port* is ticked. Otherwise the job stops and names the WWN.

Rules whose data is missing are skipped. Where an observed answer (nameserver) and a declared one both exist they must agree, or the job stops. The dry run shows each WWN, its ports and the rule that placed it:

```
  Dublin-HBA1 20000000AADDC901 -> CL1-A (fabric FabA, declared)
  Dublin-HBA2 20000000AADDC902 -> CL2-A (fabric FabB, declared)
```

Adding a WWN to an existing host group is not supported yet: the job stops if a placement needs it.

### What happens

1. The array is read live: serial (must match the credential), pools, host groups and **free LDEV IDs**.
2. The plan is built and checked: pool capacity and type, name length, free IDs, host groups (reused when the server already has one on the port, created otherwise, never another server's), and LUNs. Any problem stops the job before a change.
3. With Apply: volumes are created with the planned IDs, new host groups are created with WWN nicknames, host mode and host mode options from the server record, volumes are presented at the planned LUNs, and the result is read back and checked LUN by LUN.
4. The array's template is refreshed.

If a step fails part-way, the job lists the planned volume IDs so you can check them; it never deletes anything.

### Example dry run

```
DRY RUN: Cork, Dublin
2 volume(s) of 100 GiB in pool 1: 00:12:34 app01, 00:12:35 app02
capacity saving Deduplication and Compression, data reduction share Yes, tiering Default, ALUA No
  Cork-HBA1 20000000AADDCA01 -> CL1-A (existing host group)
  Cork-HBA2 20000000AADDCA02 -> CL2-A (existing host group)
  Dublin-HBA1 20000000AADDC901 -> CL1-A (fabric FabA, declared)
  Dublin-HBA2 20000000AADDC902 -> CL2-A (fabric FabB, declared)
use host group Cork-1A on CL1-A (Cork): LUN 2, 3
use host group Cork-2A on CL2-A (Cork): LUN 2, 3
create host group Dublin on CL1-A: LUN 2, 3
create host group Dublin on CL2-A: LUN 2, 3
```

### Not in this version

FC-NVMe and iSCSI (next), zoning, VSM / virtual LDEV IDs, and the VSP360 options the collection does not expose (T10PI, command device, user authentication, device groups).
