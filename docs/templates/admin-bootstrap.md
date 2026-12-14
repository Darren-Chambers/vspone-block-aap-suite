# Storage Toolkit | Admin | Bootstrap

Creates or updates every Storage Toolkit object in AAP from `config/aap_objects.yml`.

- **Playbook:** `playbooks/admin_bootstrap.yml`
- **Credentials:** `Red Hat Ansible Automation Platform` (system administrator; needed to create credential types)
- **Survey:** `surveys/admin_bootstrap.json` (*Dry run* / *Apply*)
- **Changes:** AAP configuration only. Never changes arrays, never deletes anything, never creates credentials that hold secrets.

## What it does

1. Works out its context. Inside AAP it reads its own job to find the project and the AAP credential; on the command line you name them with `bootstrap_project` and `bootstrap_aap_credential`.
2. Ensures the label, credential types, inventory and job templates exist and match the definitions, matched by name.
3. Writes each survey and enables it, attaches the AAP credential to templates that need one (unless one is already attached), and adds the label.

## Output

```
APPLY: 2 to create or update, 5 unchanged
Project "Storage Toolkit" (id 10, organization 1), AAP credential "Storage Toolkit | AAP access", execution environment inherited from the project
unchanged credential type Storage Toolkit | Array Primary
...
update job template Storage Toolkit | Servers | Register (description, survey)
create job template Storage Toolkit | Servers | Import
```

## Variables

| Variable | Default | Purpose |
|---|---|---|
| `bootstrap_run_mode` | `Dry run` | `Apply` to make changes |
| `bootstrap_project` | from the job | Project name, needed on the command line |
| `bootstrap_aap_credential` | from the job | AAP credential name, needed on the command line |
| `bootstrap_execution_environment` | none | Pin templates to an EE by name; empty = inherit from the project |
| `aap_api_prefix` | `/api/controller/v2` | `/api/v2` for AAP 2.4 |
