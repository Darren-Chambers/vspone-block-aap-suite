# Storage Toolkit | Arrays | Onboard

Stores an array's login as a Storage Toolkit array credential, after checking it works.

- **Playbook:** `playbooks/arrays_onboard.yml`
- **Credentials:** `Red Hat Ansible Automation Platform` (creates credentials in the organization)
- **Survey:** `surveys/arrays_onboard.json`. The password question is of type *Password*: AAP stores the answer encrypted and shows it as `$encrypted$`.
- **Changes:** one AAP credential. Nothing is changed on the array.

## What it does

1. Logs in to the array and reads its model, serial and microcode. If the login fails, the job stops and nothing is stored.
2. Looks for an existing credential of the same type with the same serial. *Fail if it exists* (default) stops; *Update if it exists* replaces its address, username, password and TLS settings.
3. Creates the credential `Storage Toolkit | <model> <serial>` (or the name you give) of type `Storage Toolkit | Array Primary` or `… Secondary`.

## Output

```
APPLY: create Storage Toolkit | VSP One B28 810045 (Storage Toolkit | Array Primary)
Array: VSP One B28 serial 810045, microcode A3-05-42-40/00, login OK
Stored in AAP; the password is encrypted in the credential.
```
