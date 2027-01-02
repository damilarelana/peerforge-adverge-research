# Secrets Management (`adverge/security/secrets_template.py`)

Absolute path: `adverge/security/secrets_template.py`. No real secret is ever
stored in repo, config, logs, or templates. Templates contain only
`${VAR}` references resolved from process environment at render time.

- `render(template_path, out_path, strict=True)`: strict mode fails closed
  naming the missing variable; writes are atomic (tmp plus rename); no
  partial output is left behind on failure.
- `scan_for_secrets(text)`: refuses PEM blocks, common token prefixes, and
  high-entropy long tokens. Findings are redacted; values are never echoed.
- Audit log JSONL records variable names only, never values.
- Edge cases: malformed `${` syntax is an explicit error; empty template
  renders empty output; unreadable files are explicit errors.
- Honest boundary: this module manages *references* to secrets, not a vault.
  A vault integration (HSM/KMS) is out of scope and not claimed.
