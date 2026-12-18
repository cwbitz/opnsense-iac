SHELL := /bin/bash
.DEFAULT_GOAL := help

TAGS ?=
TAGS_ARG = $(if $(TAGS),--tags $(TAGS),)
ANS_PLAY := ansible-playbook
INV      := inventory/hosts.yml
HOST     ?=
IP       ?=
CONFIRM  ?=

VAULT_HOSTS := $(filter-out example,$(notdir $(wildcard inventory/host_vars/*)))
VAULT_HOST  = $(if $(HOST),$(HOST),$(if $(filter 1,$(words $(VAULT_HOSTS))),$(VAULT_HOSTS),))

export ANSIBLE_VAULT_PASSWORD_FILE := $(HOME)/.config/projects/opnsense-iac/ansible_vault_password
export ANSIBLE_CONFIG := ansible.cfg

DEPLOY_GROUP := opnsense
DEPLOY_HOSTS = $(if $(HOST),$(HOST),$(shell python3 scripts/deploy_hosts.py $(INV) 2>/dev/null))
DEPLOY_ARG   = $(if $(DEPLOY_HOSTS),--limit '$(DEPLOY_HOSTS)',)

HELP_TARGETS := install prep edit view interfaces deploy dry-run preflight backup print help

.PHONY: help install vault-init prep edit view interfaces lint test \
        validate-knobs deploy dry-run preflight backup print rollback \
        ensure-collections

help: ## Show this help
	@printf '\nUsage: make <target> [VAR=value ...]\n\n'
	@awk -v order="$(HELP_TARGETS)" 'BEGIN { FS = ":.*?## "; n=split(order, a, " "); for (i=1;i<=n;i++) rank[a[i]]=i } \
		/^[a-zA-Z0-9_-]+:.*?## / { if ($$1 in rank) desc[$$1]=$$2 } \
		END { for (i=1;i<=n;i++) { t=a[i]; if (t in desc) printf "  \033[36m%-18s\033[0m %s\n", t, desc[t] } }' \
		$(MAKEFILE_LIST)
	@printf '\n'

install: ## Install the pinned toolchain and Ansible collections
	@if command -v mise >/dev/null 2>&1; then \
		echo "installing pinned toolchain with mise..."; mise install; \
	elif command -v asdf >/dev/null 2>&1; then \
		echo "installing pinned toolchain with asdf..."; asdf install; \
	else \
		echo "ERROR: neither mise nor asdf found on the control node."; exit 1; \
	fi
	@$(MAKE) --no-print-directory ensure-collections
	@command -v ansible-playbook >/dev/null || { echo "ERROR: ansible-playbook missing after install."; exit 1; }
	@echo "install complete"

ensure-collections:
	@ansible-galaxy collection install -r requirements.yml -p ./collections

vault-init:
	@mkdir -p $(dir $(ANSIBLE_VAULT_PASSWORD_FILE))
	@if [ ! -s $(ANSIBLE_VAULT_PASSWORD_FILE) ]; then \
		openssl rand -base64 32 > $(ANSIBLE_VAULT_PASSWORD_FILE); \
		chmod 600 $(ANSIBLE_VAULT_PASSWORD_FILE); \
		echo "vault password generated: $(ANSIBLE_VAULT_PASSWORD_FILE) (BACK IT UP)"; \
	fi
	@test "$$(wc -c < $(ANSIBLE_VAULT_PASSWORD_FILE))" -ge 44 || { echo "ERROR: vault password too weak"; exit 1; }

prep: vault-init ## Scaffold a host: HOST=<name> IP=<address>
	@test -n "$(HOST)" || { echo "ERROR: pass HOST=<name>."; exit 2; }
	@test -n "$(IP)" || { echo "ERROR: pass IP=<management address>."; exit 2; }
	python3 scripts/prep.py --host "$(HOST)" --address "$(IP)"

edit: vault-init ## Edit a host vault: HOST=<name> (single host is implicit)
	@test -n "$(VAULT_HOST)" || { echo "ERROR: pass HOST=<name>."; exit 2; }
	@f="inventory/host_vars/$(VAULT_HOST)/vault.yml"; \
	if [ ! -f "$$f" ]; then echo "ERROR: no vault for $(VAULT_HOST)"; exit 2; fi; \
	if grep -q 'ANSIBLE_VAULT' "$$f"; then :; else \
		echo "Encrypting plaintext $$f before editing..." >&2; \
		ansible-vault encrypt "$$f" >/dev/null; \
	fi; \
	python3 $(CURDIR)/scripts/edit_vault.py "$$f"

view: vault-init ## Print a host vault: HOST=<name> (single host is implicit)
	@test -n "$(VAULT_HOST)" || { echo "ERROR: pass HOST=<name>."; exit 2; }
	@f="inventory/host_vars/$(VAULT_HOST)/vault.yml"; \
	if [ ! -f "$$f" ]; then echo "ERROR: no vault for $(VAULT_HOST)"; exit 2; fi; \
	printf '\n\033[1m== %s ==\033[0m\n' "$$f"; \
	if grep -q 'ANSIBLE_VAULT' "$$f"; then \
		ansible-vault view "$$f" 2>/dev/null; \
	else cat "$$f"; fi

interfaces: vault-init ## Show NIC devices, MACs, assignments and addresses; HOST=<hosts>
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/interfaces.yml $(DEPLOY_ARG)

preflight: vault-init ## Run the read-only API preflight; HOST=<hosts>
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/preflight.yml $(DEPLOY_ARG)

validate-knobs: vault-init
	@if [ -f $(INV) ]; then $(ANS_PLAY) -i $(INV) playbooks/validate_knobs.yml $(DEPLOY_ARG); else echo "validate-knobs: $(INV) missing, skipped"; fi

dry-run: vault-init validate-knobs ## Preview the deploy with --check --diff; HOST=<hosts>, TAGS=<tags>
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	@test -n "$(DEPLOY_HOSTS)" || { echo "ERROR: every host is is_test_host: true; pass HOST=<name> deliberately."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/site.yml $(DEPLOY_ARG) $(TAGS_ARG) --check --diff

deploy: vault-init validate-knobs ## Configure the live router; HOST=<hosts>, TAGS=<tags>, CONFIRM=1
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	@test "$(CONFIRM)" = "1" || { \
		echo "ERROR: deploy changes the live router."; \
		echo "Review 'make dry-run' first, confirm console access and a rollback plan,"; \
		echo "then re-run with CONFIRM=1."; exit 2; }
	@test -n "$(DEPLOY_HOSTS)" || { echo "ERROR: every host is is_test_host: true; pass HOST=<name> deliberately."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/site.yml $(DEPLOY_ARG) $(TAGS_ARG)

backup: vault-init ## Export the current configuration to backups/
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/backup.yml $(DEPLOY_ARG)

print: vault-init ## Print a host's resolved variables; HOST=<name> (single host is implicit)
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	@test -n "$(VAULT_HOST)" || { echo "ERROR: pass HOST=<name>."; exit 2; }
	ansible-inventory -i $(INV) --host "$(VAULT_HOST)" --yaml | sed -E 's/^(vault_[A-Za-z0-9_]+):.*/\1: "<redacted>"/'

rollback: ## Print the console rollback procedure
	@printf '%s\n' \
		"Rollback is a console operation; it is never automated here." \
		"1. Attach the console (serial or keyboard) to router-1." \
		"2. System -> Configuration -> Backups -> revert the last good backup." \
		"3. If the management VLAN is unreachable, restore the OpenWrt router" \
		"   and reconnect the switch trunk to it (docs/migration.md)." \
		"4. Verify PPPoE, DHCP, DNS and the firewall before another deploy."

lint: vault-init validate-knobs
	@tmp=$$(mktemp --suffix=.yml); cp inventory/hosts.yml.example $$tmp; \
	trap 'rm -f $$tmp' EXIT; \
	for p in playbooks/*.yml; do \
		$(ANS_PLAY) --syntax-check -i $$tmp "$$p" || exit 1; \
	done
	@if command -v ansible-lint >/dev/null 2>&1; then \
		ANSIBLE_LINT_NODEPS=1 ansible-lint -c .ansible-lint .; \
	else \
		echo "WARN: ansible-lint not installed, skipped"; \
	fi
	@if command -v yamllint >/dev/null 2>&1; then yamllint -c .yamllint .; else echo "WARN: yamllint not installed, skipped"; fi
	python3 scripts/audit_example_knobs.py
	python3 scripts/check_host_keys.py
	python3 scripts/check_repo_privacy.py
	python3 scripts/check_script_modes.py
	@tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	PYTHONPYCACHEPREFIX="$$tmp" python3 -m py_compile filter_plugins/*.py scripts/*.py tests/*.py
	@if command -v gitleaks >/dev/null 2>&1; then \
		gitleaks dir . --config .gitleaks.toml --no-banner --redact; \
	else \
		echo "WARN: gitleaks not installed, skipped"; \
	fi

test: ## Run the unit and plan tests
	python3 -m unittest discover -s tests -v
