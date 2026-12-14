# Setting up the Storage Toolkit in AAP

You create **three things by hand**; the bootstrap creates everything else (credential types, the server inventory, every job template with its survey, and labels) and keeps them up to date after each release.

## 1. Project

**Automation Execution → Projects → Create project**
- Name: anything you like, for example `Storage Toolkit`
- Execution environment: one that contains `hitachivantara.vspone_block` 4.x (see [Execution environment](#execution-environment) if you need to build one)
- Source control type: Git; URL: this repository; branch: `main`
- Options: tick **Clean** and **Update revision on launch**

## 2. AAP API credential

**Automation Execution → Infrastructure → Credentials → Create credential**
- Name: `Storage Toolkit | AAP access`
- Credential type: `Red Hat Ansible Automation Platform`
- Host: your AAP URL, for example `https://aap.example.com`
- Username and password (or token) of an AAP **system administrator**: creating credential types needs that role. See [Least privilege](#least-privilege) to restrict the server templates afterwards.
- Tick *Verify SSL* unless AAP uses a self-signed certificate.

## 3. Bootstrap template

**Automation Execution → Templates → Create template → Create job template**
- Name: `Storage Toolkit | Admin | Bootstrap`
- Inventory: any (for example `Demo Inventory`); the job runs on localhost
- Project: the project from step 1
- Playbook: `playbooks/admin_bootstrap.yml`
- Credentials: `Storage Toolkit | AAP access`
- Extra variables: `bootstrap_run_mode: Apply`

Save and **Launch**. The job reports each object as `create`, `update` or `unchanged`. The bootstrap takes over this template too: from now on it has a survey with *Dry run* / *Apply* (Dry run is the default), and its extra variables can be cleared.

Run the bootstrap again after every project update to pick up new templates and survey changes. It only touches objects listed in `config/aap_objects.yml`, matched by name, and never deletes anything.

### Alternative: from the command line

Creates the bootstrap template as well, so only steps 1 and 2 are manual:

```bash
git clone https://github.com/Darren-Chambers/vspone-block-aap-suite.git
cd vspone-block-aap-suite
CONTROLLER_HOST=https://aap.example.com CONTROLLER_USERNAME=admin CONTROLLER_PASSWORD='…' \
  ansible-playbook playbooks/admin_bootstrap.yml \
  -e "bootstrap_project='Storage Toolkit'" \
  -e "bootstrap_aap_credential='Storage Toolkit | AAP access'" \
  -e bootstrap_run_mode=Apply
```

Add `CONTROLLER_VERIFY_SSL=false` for a self-signed certificate, and `-e aap_api_prefix=/api/v2` for AAP 2.4.

## 4. Onboard your arrays

Run `Storage Toolkit | Arrays | Onboard` once per array: enter the address, username and password (the password question is encrypted by AAP). The job logs in, reads the array's model and serial, and stores a `Storage Toolkit | Array Primary` credential named `Storage Toolkit | <model> <serial>`. Nothing is stored if the login fails. Run it as a dry run first to test the login.

You can still create array credentials by hand (**Credentials → Create credential**, type `Storage Toolkit | Array Primary`) if you prefer.

## 5. Refresh each array

Run `Storage Toolkit | Arrays | Refresh` and pick an array credential at launch. It creates `Storage Toolkit | Volumes | Create and Attach | <array>` with that array's pools, ports and your servers in its survey. Do this for each array, and again after adding servers.

## 6. First run

1. `Storage Toolkit | Admin | Validate Array Credentials` (optional after Onboard, which already checks the login): pick an array credential at launch.
2. `Storage Toolkit | Servers | Import`: paste a VSP360 server export, **Dry run** first, then **Apply**.
3. Look at the `Storage Toolkit | Servers` inventory → Hosts and Groups.

## What the bootstrap manages

| Object | Name |
|---|---|
| Credential types | `Storage Toolkit \| Array Primary`, `Storage Toolkit \| Array Secondary` |
| Inventory | `Storage Toolkit \| Servers` (do not add inventory sources to it) |
| Job templates | everything in `config/aap_objects.yml`, each with its survey and the label `vspone-block-aap-suite` |

If a credential type has changed in a release but credentials of that type already exist, AAP refuses the update; the bootstrap reports a warning instead of failing, and the change can be made in the GUI.

## Least privilege

The server templates only need the **Admin** role on the `Storage Toolkit | Servers` inventory. After bootstrapping, you can create a second `Red Hat Ansible Automation Platform` credential for a restricted user and swap it onto the Register and Import templates. The bootstrap keeps whichever AAP credential a template already has.

## Execution environment

If no existing EE contains the collection, build one from `execution-environment/`:

```bash
podman login registry.redhat.io
pip install ansible-builder
cd execution-environment
ansible-builder build -t registry.example.com/storage-toolkit-ee:0.1.0
podman push registry.example.com/storage-toolkit-ee:0.1.0
```

Add it in AAP under **Infrastructure → Execution Environments** and select it on the project.
