# Contributing

## Before you open a pull request

Run the same checks as CI from the repository root:

```bash
pip install "ansible-core>=2.16" ansible-lint yamllint pytest
ansible-galaxy collection install -r collections/requirements.yml
yamllint .
ansible-lint
pytest -q tests/unit
tests/integration/run.sh
```

## Rules

- **No credentials, serials, IP addresses or site names from a real environment** in any file, example or test. Use documentation ranges (`192.0.2.0/24`) and obviously fake WWNs.
- **Every template that changes something has a dry run** and defaults to it.
- **Validate before change.** Collect all input errors and report them together; never change anything when any check fails.
- **Naming:** AAP objects are named `Storage Toolkit | <Area> | <Action>` (for example `Storage Toolkit | Servers | Register`) and carry the label `vspone-block-aap-suite`. Playbooks are named `<area>_<action>.yml`.
- **Parsing and validation logic goes in Python filter plugins** with unit tests, not in long Jinja expressions.
- Keep the server record backward compatible; bump `vsp_server_schema` for incompatible changes and document the migration.
