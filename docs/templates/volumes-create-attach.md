# Storage Toolkit | Arrays | Refresh and Volumes | Create and Attach

## Refresh

`Storage Toolkit | Arrays | Refresh` reads **one array** (pick its credential at launch) and creates or updates that array's template, **`Storage Toolkit | Volumes | Create and Attach | <array>`**. Its survey lists the array's pools with free capacity, its FC target ports, and every FC server and server group from the `Storage Toolkit | Servers` inventory, showing where each server already has storage on this array. Refresh changes nothing on the array.

It also attaches the onboarded SAN fabric credentials (one Fabric A, one Fabric B) to the template, so nameserver placement needs no extra choice at launch. It runs by itself, as a separate background job, after Bootstrap, Onboard, Register, Import and every Create and Attach *Apply*. Run it by hand only after changes made outside the toolkit (VSP360, Storage Navigator). It also stores a WWN → host group index in the template's extra variables, which Create and Attach uses to check placement before calling the array.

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
2. **Allowed ports**: `wwnsAllowedPorts` on the server record (only those that apply to this array). They only filter the ports you chose: with no ports chosen they are not used.
3. **Nameserver**: when SAN fabrics are onboarded, the chosen ports in the same fabric as the WWN. Both fabrics' nameservers are read at run time (in parallel with the array), and array ports are matched to fabrics by their WWNs, so no layout has to be maintained. A fabric that cannot be read is reported and its WWNs are placed by the other rules.
4. **Fallback**: every chosen port, only if *Put it on every chosen port* is ticked. Otherwise the job stops and names the WWN.

Rules whose data is missing are skipped. When switches are onboarded, allowed ports must also be in the WWN's fabric, or the job stops. The dry run shows each WWN, its ports and the rule that placed it:

```
  Dublin-HBA1 20000000AADDC901 -> CL1-A (allowed ports)
  Dublin-HBA2 20000000AADDC902 -> CL2-A (allowed ports)
```

Adding a WWN to an existing host group is not supported yet: the job stops if a placement needs it.

A chosen port that no WWN may use is reported as a warning.

### What happens

1. **Placement check, no array calls**: from the server records and the template's host group index. Most mistakes stop here in seconds.
2. **Array reads, in parallel**: serial (must match the credential), pools, free LDEV IDs, the chosen ports and their host group names, and in detail only the servers' own host groups. If one of those changed since the last refresh, the job stops and asks for a Refresh.
3. **Plan and checks**: pool capacity and type, name length, free IDs, host groups (reused when the server already has one on the port, created otherwise, never another server's), and LUNs. Any problem stops the job before a change.
4. **With Apply**: volumes are created in parallel with the planned IDs (ALUA set in the same call); each new host group is created with its WWNs (and nicknames), host mode, options and LUNs in one call, different ports in parallel (never two operations on one port at once); existing host groups get the new LUNs; the result is read back and checked LUN by LUN.
5. **Refresh is launched** as a separate job; this job does not wait for it.

If a step fails part-way, the job lists the planned volume IDs so you can check them; it never deletes anything.

### Example dry run

```
DRY RUN: Cork, Dublin
2 volume(s) of 100 GiB in pool 1: 00:12:34 app01, 00:12:35 app02
capacity saving Deduplication and Compression, data reduction share Yes, tiering Default, ALUA No
  Cork-HBA1 20000000AADDCA01 -> CL1-A (existing host group)
  Cork-HBA2 20000000AADDCA02 -> CL2-A (existing host group)
  Dublin-HBA1 20000000AADDC901 -> CL1-A (allowed ports)
  Dublin-HBA2 20000000AADDC902 -> CL2-A (allowed ports)
use host group Cork-1A on CL1-A (Cork): LUN 2, 3
use host group Cork-2A on CL2-A (Cork): LUN 2, 3
create host group Dublin on CL1-A: LUN 2, 3
create host group Dublin on CL2-A: LUN 2, 3
```

### Not in this version

FC-NVMe and iSCSI (next), zoning, VSM / virtual LDEV IDs, and the VSP360 options the collection does not expose (T10PI, command device, user authentication, device groups).
