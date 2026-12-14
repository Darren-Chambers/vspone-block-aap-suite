# Setting up the suite in AAP

All objects are created in the AAP GUI. Names follow `Storage Toolkit | <Area> | <Action>`; add the label **`vspone-block-aap-suite`** to every job template so you can filter on it.

## 1. Execution environment

The suite needs an EE containing `hitachivantara.vspone_block` 4.9.2.

```bash
podman login registry.redhat.io
pip install ansible-builder
cd execution-environment
ansible-builder build -t <your-registry>/vsp-aap-suite-ee:0.1.0
podman push <your-registry>/vsp-aap-suite-ee:0.1.0
```

In AAP: **Automation Execution → Infrastructure → Execution Environments → Create**
- Name: `Storage Toolkit | vspone-block-aap-suite`
- Image: the image you pushed

## 2. Project

**Automation Execution → Projects → Create**
- Name: `Storage Toolkit | vspone-block-aap-suite`
- Execution environment: `Storage Toolkit | vspone-block-aap-suite`
- Source control type: Git, URL: this repository, branch `main`

## 3. Credential types (once per AAP)

**Automation Execution → Infrastructure → Credential Types → Create**, twice:

| Name | Input configuration | Injector configuration |
|---|---|---|
| `Storage Toolkit \| Array Primary` | `credential_types/vsp_one_block_primary.inputs.yml` | `credential_types/vsp_one_block_primary.injectors.yml` |
| `Storage Toolkit \| Array Secondary` | `credential_types/vsp_one_block_secondary.inputs.yml` | `credential_types/vsp_one_block_secondary.injectors.yml` |

## 4. Credentials

- **One `Storage Toolkit | Array Primary` credential per array**, named after the array (for example `Storage Toolkit | 5600-DC1`). Fill in address, serial, username, password, and optionally a CA certificate.
- **One `Red Hat Ansible Automation Platform` credential** for the server templates, named `Storage Toolkit | AAP access`:
  - Host: your AAP URL (for example `https://aap.example.com`)
  - A dedicated user (for example `svc-vsp-suite`) with only the **Admin** role on the `Storage Toolkit | Servers` inventory. A token can be used instead of a password.
  - Tick *Verify SSL* unless it is a lab with a self-signed certificate.

## 5. Server inventory

**Automation Execution → Infrastructure → Inventories → Create inventory**
- Name: `Storage Toolkit | Servers` (exactly; or set `vsp_server_inventory_id` as an extra variable on the templates)
- Do **not** add an inventory source. The templates write hosts and groups through the API, and a source sync would overwrite them.

## 6. Job templates

For each row: **Templates → Create job template**, then **Survey → Create** and add the questions from the survey file (field names, types and choices are listed there), then enable the survey.

| Name | Playbook | Inventory | Credentials | Survey |
|---|---|---|---|---|
| `Storage Toolkit \| Admin \| Validate Array Credentials` | `playbooks/admin_validate_credentials.yml` | `Storage Toolkit \| Servers` | one `Storage Toolkit \| Array Primary` (+ optional `Secondary`); tick *Prompt on launch* to pick the array at launch | none |
| `Storage Toolkit \| Servers \| Register` | `playbooks/servers_register.yml` | `Storage Toolkit \| Servers` | `Storage Toolkit \| AAP access` | `surveys/servers_register.json` |
| `Storage Toolkit \| Servers \| Import` | `playbooks/servers_import.yml` | `Storage Toolkit \| Servers` | `Storage Toolkit \| AAP access` | `surveys/servers_import.json` |

Optionally, load a survey through the API instead of typing it:

```bash
curl -u <user> -H 'Content-Type: application/json' -X POST \
  https://<aap>/api/controller/v2/job_templates/<id>/survey_spec/ -d @surveys/servers_register.json
```

## 7. First run

1. Run `Storage Toolkit | Admin | Validate Array Credentials` and check the serial and model it reports.
2. Run `Storage Toolkit | Servers | Import` with your VSP360 server export pasted in, **Dry run** first, then **Apply**.
3. Look at `Storage Toolkit | Servers` → Hosts and Groups.
