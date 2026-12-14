# Setting up the suite in AAP

All objects are created in the AAP GUI. Names follow `VSP | <Area> | <Action>`; add the label **`vspone-block-aap-suite`** to every job template so you can filter on it.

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
- Name: `VSP | vspone-block-aap-suite`
- Image: the image you pushed

## 2. Project

**Automation Execution → Projects → Create**
- Name: `VSP | vspone-block-aap-suite`
- Execution environment: `VSP | vspone-block-aap-suite`
- Source control type: Git, URL: this repository, branch `main`

## 3. Credential types (once per AAP)

**Automation Execution → Infrastructure → Credential Types → Create**, twice:

| Name | Input configuration | Injector configuration |
|---|---|---|
| `VSP \| Array Primary` | `credential_types/vsp_one_block_primary.inputs.yml` | `credential_types/vsp_one_block_primary.injectors.yml` |
| `VSP \| Array Secondary` | `credential_types/vsp_one_block_secondary.inputs.yml` | `credential_types/vsp_one_block_secondary.injectors.yml` |

## 4. Credentials

- **One `VSP | Array Primary` credential per array**, named after the array (for example `VSP | 5600-DC1`). Fill in address, serial, username, password, and optionally a CA certificate.
- **One `Red Hat Ansible Automation Platform` credential** for the server templates, named `VSP | AAP API`:
  - Host: your AAP URL (for example `https://aap.example.com`)
  - A dedicated user (for example `svc-vsp-suite`) with only the **Admin** role on the `VSP | Servers` inventory. A token can be used instead of a password.
  - Tick *Verify SSL* unless it is a lab with a self-signed certificate.

## 5. Server inventory

**Automation Execution → Infrastructure → Inventories → Create inventory**
- Name: `VSP | Servers` (exactly; or set `vsp_server_inventory_id` as an extra variable on the templates)
- Do **not** add an inventory source. The templates write hosts and groups through the API, and a source sync would overwrite them.

## 6. Job templates

For each row: **Templates → Create job template**, then **Survey → Create** and add the questions from the survey file (field names, types and choices are listed there), then enable the survey.

| Name | Playbook | Inventory | Credentials | Survey |
|---|---|---|---|---|
| `VSP \| Admin \| Validate Array Credentials` | `playbooks/admin_validate_credentials.yml` | `VSP \| Servers` | one `VSP \| Array Primary` (+ optional `Secondary`); tick *Prompt on launch* to pick the array at launch | none |
| `VSP \| Servers \| Register` | `playbooks/servers_register.yml` | `VSP \| Servers` | `VSP \| AAP API` | `surveys/servers_register.json` |
| `VSP \| Servers \| Import` | `playbooks/servers_import.yml` | `VSP \| Servers` | `VSP \| AAP API` | `surveys/servers_import.json` |

Optionally, load a survey through the API instead of typing it:

```bash
curl -u <user> -H 'Content-Type: application/json' -X POST \
  https://<aap>/api/controller/v2/job_templates/<id>/survey_spec/ -d @surveys/servers_register.json
```

## 7. First run

1. Run `VSP | Admin | Validate Array Credentials` and check the serial and model it reports.
2. Run `VSP | Servers | Import` with your VSP360 server export pasted in, **Dry run** first, then **Apply**.
3. Look at `VSP | Servers` → Hosts and Groups.
