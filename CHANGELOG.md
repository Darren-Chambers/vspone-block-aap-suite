# Changelog

All notable changes to this project are recorded here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - Unreleased

### Fixed
- AAP API request bodies now send ids as integers on ansible-core 2.16 (AAP 2.5 execution environments); CI tests on 2.16 and latest.

### Added
- `Storage Toolkit | Arrays | Onboard`: logs in to an array, reads its serial and model, and creates or updates its array credential through the AAP API; password asked in an encrypted survey field; dry run by default; created by the bootstrap.
- `Storage Toolkit | Admin | Bootstrap`: creates and updates credential types, the server inventory, job templates, surveys and labels from `config/aap_objects.yml`; finds its project and AAP credential from its own job; dry run by default.
- `aap_api` module (playbooks/library) for AAP REST API calls: one task per call, pagination built in.
- Custom credential types `Storage Toolkit | Array Primary` and `Storage Toolkit | Array Secondary`.
- `Storage Toolkit | Admin | Validate Array Credentials`: read-only serial check of each attached array.
- Server inventory model (`Storage Toolkit | Servers`), schema version 1: FC, iSCSI and FC-NVMe identifiers on one server, protocol groups, server groups.
- `Storage Toolkit | Servers | Register` and `Storage Toolkit | Servers | Import` (VSP360 CSV/JSON export plus extended columns), with dry run, conflict checks and idempotent updates.
- CI: yamllint, ansible-lint (production profile), unit tests, mock-API integration tests, gitleaks.
