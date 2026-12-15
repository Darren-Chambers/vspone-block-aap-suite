# Storage Toolkit | Arrays | Fabric Layout

Records which SAN fabric each FC target port of one array is cabled to. Create and Attach uses it to put each server WWN only on ports in the WWN's own fabric (`fabricNames` on the server record). The same questions are on **Arrays | Onboard** for new arrays; this template sets or changes them for an onboarded array without re-entering its login.

**Credentials:** Red Hat AAP, plus the array's `Storage Toolkit | Array Primary` credential picked at launch. **Changes nothing on the array.**

| Survey question | Example | Notes |
|---|---|---|
| Port fabric layout | *Odd clusters to fabric 1, even clusters to fabric 2* | or *Not set* (no fabric placement on this array) |
| Fabric 1 name | `FabA` | odd clusters: CL1, CL3, CL5, ... |
| Fabric 2 name | `FabB` | even clusters: CL2, CL4, CL6, ... |
| Port exceptions | `CL5-A=FabB CL6-A=FabA` | only ports cabled differently |
| Run mode | Dry run | the dry run lists every FC target port under its fabric |

```
DRY RUN: VSP One B28 serial 810045
Port fabric layout: odd clusters FabA, even clusters FabB
  FabA: CL1-A CL1-B CL3-A CL3-B
  FabB: CL2-A CL2-B CL4-A CL4-B CL5-A (exception)
```

The layout is stored (no login, nothing secret) as host `<serial>` in the inventory **Storage Toolkit | Arrays**. Fabric names must match the names used on servers exactly (case-sensitive).

When switches are onboarded (planned), the nameserver will show each port's real fabric and the job will stop if it disagrees with this layout.
