# Security

## Reporting a vulnerability

Please use GitHub's **private vulnerability reporting** (Security tab → *Report a vulnerability*) rather than a public issue.

## How the suite handles secrets

- Array, fabric and AAP passwords are stored only in AAP credentials. No vault files and no populated variable files are used or committed.
- `.gitignore` blocks vault files, keys and certificates, and CI runs gitleaks on every push.
- Tasks that handle secrets either rely on the collection's `no_log` parameters or run with `no_log: true` and report errors separately, so secrets do not reach job output.
- The AAP API credential needs only **Admin** on the `Storage Toolkit | Servers` inventory. Do not give it organisation or system administrator rights.
