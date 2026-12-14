# Changelog

All notable changes to this project are recorded here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - Unreleased

### Added
- Custom credential types `Storage Toolkit | Array Primary` and `Storage Toolkit | Array Secondary`.
- `Storage Toolkit | Admin | Validate Array Credentials`: read-only serial check of each attached array.
- Server inventory model (`Storage Toolkit | Servers`), schema version 1: FC, iSCSI and FC-NVMe identifiers on one server, protocol groups, server groups.
- `Storage Toolkit | Servers | Register` and `Storage Toolkit | Servers | Import` (VSP360 CSV/JSON export plus extended columns), with dry run, conflict checks and idempotent updates.
- CI: yamllint, ansible-lint (production profile), unit tests, mock-API integration tests, gitleaks.
