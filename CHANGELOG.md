# Changelog

All notable changes to this project are recorded here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - Unreleased

### Fixed
- AAP API request bodies now send ids as integers on ansible-core 2.16 (AAP 2.5 execution environments); CI tests on 2.16 and latest.

### Added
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
