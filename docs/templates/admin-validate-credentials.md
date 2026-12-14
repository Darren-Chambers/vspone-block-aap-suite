# Storage Toolkit | Admin | Validate Array Credentials

Read-only check that each attached array credential works and points at the array it claims to.

- **Playbook:** `playbooks/admin_validate_credentials.yml`
- **Credentials:** `Storage Toolkit | Array Primary` (required), `Storage Toolkit | Array Secondary` (optional)
- **Survey:** none. Tick *Prompt on launch* for credentials to choose the array when launching.
- **Changes:** none.

The job connects to each array, compares the serial number it reports with the serial in the credential, and prints model, serial and microcode. A mismatch fails the job: it usually means the credential's address points at a different array.
