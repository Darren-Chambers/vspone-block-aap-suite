# User guide

How to use the Storage Toolkit day to day, in the order you'll do things. For first-time installation see [setup.md](setup.md); each template has its own page under [templates/](templates/).

## The idea in one paragraph

AAP surveys are fixed lists, so the toolkit keeps one **Create and Attach** template per array whose survey is rebuilt from the live array (pools, ports) and your server records (servers, groups, where they already have storage). That rebuild is called **Refresh**. Every template that changes something shows a **dry run** first and changes nothing unless you choose **Apply**.

## 1. Set up AAP (once, and after every update of the toolkit)

1. Sync the project `CoE Storage Administration Toolkit` (or whatever you named it).
2. Run **`Storage Toolkit | Admin | Bootstrap`** with *Apply*. It creates or updates the credential types, the server inventory, every template and every survey, and then refreshes every array's Create and Attach template in the background. It is safe to run any number of times.

If a job fails in an unexpected way, run **`Storage Toolkit | Admin | Check Environment`** first: it shows the Ansible and collection versions the jobs run with.

## 2. Onboard each array (once per array)

Run **`Storage Toolkit | Arrays | Onboard`**: address, username, password. It logs in, reads the serial and model, and stores an array credential named `Storage Toolkit | <model> <serial>`. With *Apply* it also builds that array's Create and Attach template in the background (watch for "Refresh templates: launched job …").

Check a credential any time with **`Storage Toolkit | Admin | Validate Array Credentials`** (read-only).

## 2b. Onboard each SAN fabric (optional)

Run **`Storage Toolkit | Fabrics | Onboard`** once per fabric (Fabric A, Fabric B): switch address and login, optional Virtual Fabric ID, zoning mode and name templates. It only reads the switch. Fabrics will let the toolkit place WWNs from the nameserver and zone servers (coming next).

## 3. Add servers

| Way | When |
|---|---|
| **`Storage Toolkit | Servers | Register`** | one server |
| **`Storage Toolkit | Servers | Import`** | many servers: paste a VSP360 server export (CSV or JSON) unchanged, or the extended format |

One record can hold FC, iSCSI and FC-NVMe. Optional extras: server groups, host mode options, an IP address (for later host checks), and **allowed ports** per WWN (below). With *Apply*, both templates refresh every array's Create and Attach template in the background.

To change a server, register or import it again with *Update if it exists*; the plan line says what changes (for example `update Glasgow (LINUX, FC x2): allowed ports`).

## 4. Create volumes and attach them

Run **`Storage Toolkit | Volumes | Create and Attach | <array>`**. The template's description says when its lists were last refreshed.

1. Pick servers and/or server groups. Labels show where each server already has storage on this array, e.g. `Glasgow  (CL1-B, CL2-B · 2 LUNs)`.
2. Name, number, size, pool, capacity saving (default: deduplication and compression), data reduction share (default: yes on VSP One Block), tiering, ALUA, optional volume ID range (`19:90`, `00:19:90`, `0x1990` or decimal).
3. **Ports**:
   - *Use the server's existing host groups*: only for servers that already have host groups on this array.
   - Or tick ports: each WWN goes only on chosen ports it can use (see WWN placement).
4. *If a WWN can't be placed*: leave unticked unless you want every WWN on every chosen port.
5. Dry run, read the plan, then run again with *Apply*.

### WWN placement

Nothing is guessed. For each WWN the first rule that answers wins:

1. **Existing host group**: the WWN is already in one of the server's host groups on a chosen port (or on any port with *existing host groups*).
2. **Allowed ports**: the server record lists ports for this WWN (`wwnsAllowedPorts`, in the order of the WWNs). It only filters the ports you chose; it never picks ports by itself.
3. **Nameserver**: chosen ports in the WWN's SAN fabric (when switches are onboarded; planned).
4. **Fallback**: every chosen port, only if you ticked it.
5. Otherwise the job stops and names the WWN.

The plan shows each WWN, its ports and the rule, e.g. `Glasgow-HBA1 … -> CL1-B (allowed ports)`. A chosen port that no WWN may use is reported as a warning.

### What the stop messages mean

| Message | Do this |
|---|---|
| `X has no host groups on this array: choose ports for new host groups` | tick ports |
| `… can't work out which ports it reaches` | give the WWN allowed ports, or tick the fallback |
| `… is only allowed on CL2-B; none of those was chosen` | tick that port, or change the server's allowed ports |
| `host group … has changed since the last refresh` | run Refresh for this array, then run again |
| `port … is no longer an FC SCSI target port` | the port changed mode: run Refresh |
| `This template needs … the host group index` | run Refresh for this array (templates made before this version) |
| `pool … has … free` | smaller size or another pool (a warning, not a stop, with capacity saving on) |

## Refresh: when you need it

Refresh runs **by itself** after: Bootstrap, Onboard, Register, Import, and every Create and Attach *Apply* (as a separate job, so your job finishes straight away; the survey is current about two minutes later).

Run **`Storage Toolkit | Arrays | Refresh`** by hand (pick the array credential at launch) only after changes made **outside the toolkit**: volumes, host groups or ports changed in VSP360 or Storage Navigator, or a new pool.

## How long things take

Each array REST call takes about half a second and the collection makes several per host group, so the toolkit reads only what it needs and works in parallel: placement is checked before any array call; reads run together; volumes are created together; host groups are created with their WWNs and LUNs in one call per host group, different ports at the same time.

## Where things live in AAP

| What | Where |
|---|---|
| Array logins | Credentials `Storage Toolkit | <model> <serial>` (type Storage Toolkit \| Array Primary) |
| Servers | Inventory `Storage Toolkit | Servers`, one host per server; groups = server groups |
| Each array's host group index | Extra variables of its Create and Attach template (written by Refresh) |
| Everything | Label `vspone-block-aap-suite` |

## Things that are not there yet

FC-NVMe and iSCSI attach, detaching or deleting volumes, editing or removing servers from a template, nameserver placement and zoning (fabrics can already be onboarded), host path checks, per-server templates.
