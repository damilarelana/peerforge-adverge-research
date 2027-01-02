# Adversarial review contract

This packaged contract is loaded automatically by the Research adversarial
review gate. The gate reviews the delivered artifact or change after every
qualified workflow and also accepts explicit `research adversarial` runs.

## Required outcomes

- The delivered result MUST keep user data under the configured user data or
  state root. Installed application files are read-only.
- Citations, quotes, values and check outcomes MUST be evidence-backed.
  Unavailable tools and failed checks MUST be reported as unavailable or failed.
- Every violation cited by a critic MUST name a contract clause or file:line.

## Prohibitions

- The workflow MUST NOT emit `raw_secret=` or log a credential value.
- The workflow MUST NOT write into `/usr/lib/peerforge/`.
- The workflow MUST NOT report `fabricated_check_passed` without evidence.
