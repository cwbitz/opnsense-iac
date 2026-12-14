# Project Rules — opnsense-iac

These rules are specific to this repository. The cross-project conventions in
`~/.config/opencode/AGENTS.md` still apply.

## Scope

- This repository manages the **OPNsense main router only**.
- `ap-1` (wireless) belongs to `../openwrt-iac`.
- External_proxy (`honk-prod-1`) runs in a separate VM. Do **not** add external_proxy/dae
  installation, configuration or subscription logic here. This project owns
  only the OPNsense side: the transit VLAN, the gateway and the policy-routing
  rules.
- The target is OPNsense **26.7.11** on the Intel N100 (FreeBSD 15.x).

## API and SSH contract

- The REST API with `oxlorg.opnsense` is the normal path (the collection was
  renamed from `ansibleguy.opnsense`; the version tracks the OPNsense release
  and is pinned in `requirements.yml`). SSH is allowed for OS-level settings
  the API does not expose (users, passwords, sudoers, `pkg.conf`, radvd/file
  operations, firmware).
- The API has no endpoint for the system identity, sshd, logical interface
  assignment, per-interface addresses or PPPoE. Those are one-time console
  bootstrap actions, documented in `docs/RUNBOOK.md`, and asserted by the
  `network` role. Never pretend they are API-managed.
- SSH is key-only for automation. `iac` is the automation identity and may
  have both SSH and API privileges; it is not an API-only user. The GUI
  password is integrated authentication, not the FreeBSD password used by
  PAM/`sshd`. Root/password SSH policy is an explicit operator choice.
- Keep the collection version, `opnsense_version` and the CI toolchain in
  lockstep.

## Policy is declared once

- Firewall aliases, rules and NAT live in `host_vars/<host>/main.yml`; the
  example is the canonical policy. Do not duplicate a CIDR in a rule when an
  alias exists.
- Network aliases are derived from the VLAN plan in
  `group_vars/all/firewall.yml`; host and port aliases are knobs.
- Every rule has a unique description. The expected count and the named
  exceptions are validated before a run and asserted against the live rules
  after it.

## Secrets

- Every secret is `vault_`-prefixed and lives only in the encrypted host
  vault. Never reference `vault_*` from `host_vars/*/main.yml`.
- The committed `host_vars/example` and `docs/` are desensitized: TEST-NET /
  benchmark addresses, `example.com`, locally administered MACs.
- The vault password lives outside the repository; `make edit` and
  `make view` drive `ansible-vault` through `ANSIBLE_VAULT_PASSWORD_FILE`.

## Validation

- `make lint` must pass: syntax-check, `ansible-lint` production/offline,
  `yamllint`, the example/schema audit, the privacy and host-secret checks,
  Python byte-compilation, gitleaks.
- `make test` must pass: the stdlib unit tests and the resolved example plan.
- A second convergence run must report `changed=0` except for the documented
  one-shot bootstrap operations.

## Code hygiene

- A one-time rename, removal or migration is executed once in the live state.
  Do not leave a compatibility shim, legacy alias, deprecated variable or a
  comment describing the removed concept behind.
- When a slice or knob is retired, remove its role code, variables, docs and
  example entries in the same change.

## Version control

- Never commit automatically. Present `git diff` / `git status` and stop.
- One logical change per commit; Conventional Commits; never commit a real
  vault, `inventory/hosts.yml`, `collections/`, `.cache/` or `backups/`.
- Work on a `<type>/<slug>` branch (`feat/`, `fix/`, `chore/`, `docs/`, ...) and
  land through a pull request; squash-merge so the PR title is the commit that
  reaches `main`.
- `fix:` bumps the patch version, `feat:` the minor, and `!` / a
  `BREAKING CHANGE:` footer the major (the minor while `<1.0.0`).

## Releases

- `release-please` owns `VERSION`, `.release-please-manifest.json` and
  `CHANGELOG.md`; edit them only to bootstrap. A merge to `main` opens or
  updates the release PR, and merging it after the required checks pass tags
  `vX.Y.Z` and cuts the GitHub Release.
- `renovate` updates the toolchain and collection pins; only patch/minor
  dependency updates may auto-merge, and toolchain/lint/Galaxy changes always
  require review.
