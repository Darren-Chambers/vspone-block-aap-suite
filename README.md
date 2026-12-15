# vspone-block-aap-suite

Ready-made **Red Hat Ansible Automation Platform (AAP)** job templates for **Hitachi VSP One Block** storage, built to production standard and laid out to feel familiar to VSP360 users.

> **Not a supported Hitachi Vantara product.** This is free, open-source software provided "as is", without warranty of any kind, under the [Apache License 2.0](LICENSE). It is not covered by your storage support contract. Test it in a non-production environment first.

**New here, or back after a break? Start with the [user guide](docs/user-guide.md).**

## What it does

| Template | What it does | Credentials |
|---|---|---|
| `Storage Toolkit \| Admin \| Bootstrap` | Creates and updates all the toolkit's credential types, inventory, templates and surveys in AAP | Red Hat Ansible Automation Platform |
| `Storage Toolkit \| Admin \| Validate Array Credentials` | Connects to each array and checks its serial matches the credential (read-only) | Storage Toolkit \| Array Primary (+ Secondary) |
| `Storage Toolkit \| Admin \| Check Environment` | Read-only: Ansible, Python and collection versions in the execution environment the toolkit runs in | none |
| `Storage Toolkit \| Arrays \| Onboard` | Logs in to an array, reads its serial and model, and stores it as an array credential (password encrypted) | Red Hat Ansible Automation Platform |
| `Storage Toolkit \| Fabrics \| Onboard` | Logs in to a SAN fabric (Brocade FOS), reads it and stores it as a Fabric A/B credential with zoning mode and name templates | Red Hat Ansible Automation Platform |
| `Storage Toolkit \| Arrays \| Refresh` | Updates one array's Create and Attach template (servers, pools, ports). Runs by itself after Apply, Import, Register and Onboard | Red Hat AAP + the array (picked at launch) |
| `Storage Toolkit \| Volumes \| Create and Attach \| <array>` | Creates volumes and presents them over FC to servers or server groups, with LUN ID alignment; one per array, made by Refresh | the array + Red Hat AAP |
| `Storage Toolkit \| Servers \| Register` | Registers or updates one server (FC, iSCSI and FC-NVMe on one record) | Red Hat Ansible Automation Platform |
| `Storage Toolkit \| Servers \| Import` | Bulk import from a **VSP360 server export** (CSV/JSON), unchanged, or the extended format | Red Hat Ansible Automation Platform |

Coming next: FC-NVMe and iSCSI for Create and Attach, per-server templates (allocate, expand GAD, migrate), SAN fabric (Brocade) onboarding, and host discovery and path checks.

## Dependencies

| Collection | Version | Used for | Licence |
|---|---|---|---|
| `hitachivantara.vspone_block` | 4.9.2 | every array template | GPL-3.0 (Hitachi Vantara) |
| `brocade.fos` | 3.0.0 | SAN switch templates | not stated in its `galaxy.yml`; its predecessor `brocade/ansible` was GPL-3.0 (Broadcom) |

Both are dependencies, installed by AAP from `collections/requirements.yml` when the project syncs; neither is shipped in this repository.

## Design in one minute

- **Credentials unlock capabilities.** Every template works with only an array credential. Fabric (Brocade) and host (Machine/vCenter) credentials add optional steps, which are skipped cleanly when absent.
- **Servers live in an AAP inventory** (`Storage Toolkit | Servers`), one host per server, so AAP RBAC, the inventory UI and later host logins all come for free.
- **No secrets in git, no vault files.** Array passwords live in AAP custom credentials (`credential_types/`).
- **Dry run first.** Every template that changes something shows its plan and changes nothing unless you choose *Apply*.
- **Separation of duties.** Storage, SAN and server teams each run their own templates with their own credentials; workflows join them with approval steps.

See [docs/design/servers.md](docs/design/servers.md) for the server model.

## Requirements

- AAP 2.5 (2.4 works with `aap_api_prefix: /api/v2`)
- Collection `hitachivantara.vspone_block` 4.9.2 (pinned in `collections/requirements.yml`)
- VSP One Block, VSP 5000, VSP E series or VSP F/G series with the microcode the collection supports

## Usage data collected by the Hitachi collection

The `hitachivantara.vspone_block` collection, which this suite depends on, **collects usage data by default**: storage model, storage serial number, operation name, status and duration. Hitachi Vantara states it is used only for product improvement and is not shared with third parties. This behaviour belongs to the collection, not to this suite.

The collection records your choice in a consent file under `~/ansible/hitachivantara/vspone_block/user_consent/` and offers `playbooks/accept_user_consent.yml` (in the collection) to opt out.

**In AAP this needs extra care:** every job runs in a fresh execution environment container, so a consent file written by one job is gone in the next, and each job starts again with the default (collection enabled). To opt out in AAP, the consent file must exist inside the execution environment, for example by adding it to your EE image. If your AAP has no internet access, the data cannot be sent.

## Get started

Three manual steps, then the toolkit configures itself ([docs/setup.md](docs/setup.md)):

1. Create a **project** in AAP pointing at this repository.
2. Create a **Red Hat Ansible Automation Platform** credential, `Storage Toolkit | AAP access`.
3. Create one template, `Storage Toolkit | Admin | Bootstrap` (playbook `playbooks/admin_bootstrap.yml`), and launch it with `bootstrap_run_mode: Apply`.

The bootstrap creates the credential types, the server inventory and every job template with its survey. Then onboard your arrays with `Storage Toolkit | Arrays | Onboard` and go.

## Repository layout

```
config/            the AAP objects the bootstrap creates (aap_objects.yml)
credential_types/   AAP custom credential types
playbooks/          one playbook per job template, plus roles, filter plugins and the aap_api module (library/)
surveys/            survey specs for each job template
execution-environment/  ansible-builder definition
docs/               setup, design notes, one page per template, example imports
tests/              unit tests (filters) and integration tests (mock AAP API)
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues as described in [SECURITY.md](SECURITY.md).

## Licence

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
The `hitachivantara.vspone_block` collection is a separate project under its own licence (GPL-3.0) and is not included in this repository.
