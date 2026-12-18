# Changelog

All notable changes to this project are recorded here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - Unreleased

### Fixed
- Fabrics | Onboard: the report showed slot Fabric A whatever was chosen; a slot already used by another fabric now stops the job; the slot question has no default.
- Allowed ports no longer choose ports by themselves when no ports are chosen; a chosen port that no WWN may use is reported.
- Create and Attach no longer pairs WWNs with ports by order.
- AAP API request bodies now send ids as integers on ansible-core 2.16 (AAP 2.5 execution environments); CI tests on 2.16 and latest.

### Added
- Nameserver placement: with SAN fabrics onboarded, Create and Attach reads both nameservers (in parallel, read-only) and puts each WWN only on chosen ports in its own fabric; allowed ports are cross-checked. Refresh attaches the fabric credentials to every Create and Attach template, and Fabrics | Onboard triggers that refresh.
- Generated templates drop credentials they no longer need (for example a replaced fabric) before attaching new ones.
- `Storage Toolkit | Fabrics | Onboard` and the credential types `Storage Toolkit | Fabric A/B`: SAN fabric login (FOS REST, optional Virtual Fabric ID), zoning mode (Peer/Standard) and zone/alias name templates; read-only on the switch.
- `brocade.fos` 3.0.0 added to `collections/requirements.yml` for the coming SAN switch templates.
- `Storage Toolkit | Admin | Check Environment`: shows the Ansible, Python and collection versions (Hitachi, Brocade) the toolkit's jobs run with.
- Background jobs are waited for quietly (one line per job instead of "FAILED - RETRYING" polling lines); read-only steps no longer show as changed; host group steps are named after their ports.
- Refreshes of different arrays run at the same time, and an array that already has a refresh waiting or running is not refreshed twice.
- Create and Attach is much faster: placement is checked before any array call (from a WWN → host group index that Refresh stores on the template), array reads run in parallel and read only the servers' own host groups in detail, volumes are created in parallel with ALUA in the same call, and each host group is created with its WWNs and LUNs in one call, ports in parallel.
- Refresh runs as a separate background job after Bootstrap, Onboard, Register, Import and Create and Attach Apply; generated templates say when their lists were refreshed.
- Import and Register update lines say what changed (for example `allowed ports`).
- `docs/user-guide.md`.
- WWN placement in Create and Attach: each WWN goes only on chosen ports it reaches, by existing host group or allowed ports (nameserver fabric to follow with switch onboarding); an opt-in fallback puts it on every chosen port; otherwise the job stops. The plan shows the rule used for each WWN.
- Server record: optional `wwnsAllowedPorts` import column (and the same per WWN line in Register).
- `Storage Toolkit | Arrays | Refresh`: reads one array and creates or updates its `Storage Toolkit | Volumes | Create and Attach | <array>` template, survey listing pools, FC ports, servers (with their current ports and LUN counts) and server groups.
- `Storage Toolkit | Volumes | Create and Attach` (FC): creates volumes from free LDEV IDs with capacity saving, data reduction share, tiering policy and ALUA; reuses or creates host groups; presents with LUN ID alignment; verifies every path; refreshes its own survey. Dry run by default.
- `Storage Toolkit | Arrays | Onboard`: logs in to an array, reads its serial and model, and creates or updates its array credential through the AAP API; password asked in an encrypted survey field; dry run by default; created by the bootstrap.
- `Storage Toolkit | Admin | Bootstrap`: creates and updates credential types, the server inventory, job templates, surveys and labels from `config/aap_objects.yml`; finds its project and AAP credential from its own job; dry run by default.
- `aap_api` module (playbooks/library) for AAP REST API calls: one task per call, pagination built in.
- Custom credential types `Storage Toolkit | Array Primary` and `Storage Toolkit | Array Secondary`.
- `Storage Toolkit | Admin | Validate Array Credentials`: read-only serial check of each attached array.
- Server inventory model (`Storage Toolkit | Servers`), schema version 1: FC, iSCSI and FC-NVMe identifiers on one server, protocol groups, server groups.
- `Storage Toolkit | Servers | Register` and `Storage Toolkit | Servers | Import` (VSP360 CSV/JSON export plus extended columns), with dry run, conflict checks and idempotent updates.
- CI: yamllint, ansible-lint (production profile), unit tests, mock-API integration tests, gitleaks.
