SHELL := /bin/bash

SUPPORTED_MAKE_VARS := ANSIBLE_PYTHON ANSIBLE_VAULT_PASSWORD_FILE ANS_PLAY CURDIR DEPLOY_ARG DEPLOY_GROUP DEPLOY_HOSTS DEPLOY_LIST FORCE FORCE_PRUNE HELP_TARGETS HOME HOST HOST_RETURNED_VAULT_KEYS INV IP MAKE MAKECMDGOALS MAKEFILE_LIST ROTATE_POSITIONAL ROTATE_SECRETS SECRET SHELL TAGS TAGS_ARG VAULT_HOST VAULT_HOSTS comma key mktemp secret
UNKNOWN_MAKE_VARS := $(filter-out $(SUPPORTED_MAKE_VARS),$(foreach v,$(.VARIABLES),$(if $(filter command line,$(origin $(v))),$(v))))
ifneq ($(UNKNOWN_MAKE_VARS),)
$(error unsupported variable(s): $(UNKNOWN_MAKE_VARS))
endif

.DEFAULT_GOAL := help

TAGS ?=
TAGS_ARG = $(if $(TAGS),--tags $(TAGS),)
ANS_PLAY := ansible-playbook
ANSIBLE_PYTHON = $(shell p=$$(command -v $(ANS_PLAY) 2>/dev/null); if command -v mise >/dev/null 2>&1; then m=$$(mise which $(ANS_PLAY) 2>/dev/null); [ -n "$$m" ] && p=$$m; fi; if [ -n "$$p" ]; then python3 -c 'import os,sys; f=os.path.realpath(sys.argv[1]); line=open(f,"rb").readline().decode("utf-8","ignore").strip(); print(line[2:].strip().split()[0] if line.startswith(chr(35)+"!") else "")' "$$p"; fi)
INV      := inventory/hosts.yml
HOST     ?=
IP       ?=
FORCE ?=
HOST_RETURNED_VAULT_KEYS := vault_api_key vault_api_secret
FORCE_PRUNE := $(if $(filter dry-run,$(MAKECMDGOALS)),0,1)
SECRET ?=
comma := ,
ROTATE_POSITIONAL := $(filter-out rotate,$(MAKECMDGOALS))
ROTATE_SECRETS := $(strip $(subst $(comma), ,$(SECRET)) $(ROTATE_POSITIONAL))
ifneq ($(filter rotate,$(MAKECMDGOALS)),)
$(foreach secret,$(ROTATE_POSITIONAL),$(eval $(secret):; @:))
endif

VAULT_HOSTS := $(filter-out example,$(notdir $(wildcard inventory/host_vars/*)))
VAULT_HOST  = $(if $(HOST),$(HOST),$(if $(filter 1,$(words $(VAULT_HOSTS))),$(VAULT_HOSTS),))

export ANSIBLE_VAULT_PASSWORD_FILE := $(HOME)/.config/projects/opnsense-iac/ansible_vault_password
export ANSIBLE_CONFIG := ansible.cfg

DEPLOY_GROUP := opnsense
DEPLOY_HOSTS = $(if $(HOST),$(HOST),$(shell python3 scripts/deploy_hosts.py $(INV) 2>/dev/null))
DEPLOY_ARG   = $(if $(DEPLOY_HOSTS),--limit '$(DEPLOY_HOSTS)',)
DEPLOY_LIST  = $(strip $(subst $(comma), ,$(DEPLOY_HOSTS)))

HELP_TARGETS := install prep edit view rotate set interfaces deploy dry-run backup print help

.PHONY: help install vault-init prep edit view rotate interfaces lint test \
        validate-knobs deploy dry-run backup print \
        ensure-collections ensure-httpx rebuild-reset hostkeys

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
	@$(MAKE) --no-print-directory ensure-httpx
	@command -v ansible-playbook >/dev/null || { echo "ERROR: ansible-playbook missing after install."; exit 1; }
	@echo "install complete"

ensure-collections:
	@ansible-galaxy collection install -r requirements.yml -p ./collections

ensure-httpx:
	@set -e; \
	py="$(ANSIBLE_PYTHON)"; \
	test -n "$$py" || { echo "ERROR: could not resolve ansible-playbook Python interpreter." >&2; exit 1; }; \
	if "$$py" -c 'import httpx' >/dev/null 2>&1; then \
		exit 0; \
	fi; \
	echo "installing httpx[http2] into $$py (required by oxlorg.opnsense)..."; \
	"$$py" -m pip install --quiet 'httpx[http2]'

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

.PHONY: rebuild-reset
rebuild-reset: vault-init
	@set -e; if [ -n "$(FORCE)" ]; then \
		echo "FORCE=1: a changed host key will be accepted, cached facts and generated state are dropped"; \
		rm -rf .cache/facts; \
		if [ "$(FORCE_PRUNE)" != "1" ]; then \
			echo "           leaving host-returned vault secrets untouched"; \
		else \
			hosts="$(DEPLOY_LIST)"; \
			set -- $$hosts; \
			if [ "$$#" -ne 1 ]; then \
				if [ "$$#" -eq 0 ]; then \
					echo "ERROR: FORCE=1 could not resolve a deployable host from $(INV) (every host is is_test_host: true or the inventory is empty); pass HOST=<name>." >&2; \
				else \
					echo "ERROR: FORCE=1 requires a single HOST=<name> to prune host-returned vault secrets (the selection has $$# hosts)." >&2; \
				fi; \
				exit 1; \
			fi; \
			host="$$1"; \
			if ! ansible-inventory -i $(INV) --list 2>/dev/null | H="$$host" python3 -c 'import json,os,sys; h=json.load(sys.stdin).get("_meta",{}).get("hostvars",{}); sys.exit(0 if os.environ["H"] in h else 1)'; then \
				echo "ERROR: FORCE=1 HOST=$$host is not in $(INV)." >&2; exit 1; \
			fi; \
			vault="inventory/host_vars/$$host/vault.yml"; \
			if [ -f "$$vault" ]; then \
				python3 scripts/prune_rebuild_secrets.py "$$vault" \
					--backup-dir "backup/vaults/$$host" \
					$(foreach key,$(HOST_RETURNED_VAULT_KEYS),--key $(key)); \
			else \
				echo "           no vault at $$vault; nothing to prune"; \
			fi; \
		fi; \
	fi

.PHONY: hostkeys
hostkeys: vault-init
	@set -e; \
	test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep." >&2; exit 1; }; \
	nh="$(HOME)/.ssh/known_hosts"; mkdir -p "$$(dirname "$$nh")"; tmp=$$(mktemp); targets=$$(mktemp); tsv=$$(mktemp); pub=$$(mktemp); failures=0; \
	trap 'rm -f "$$tmp" "$$targets" "$$tsv" "$$pub"' EXIT; \
	if [ -f "$$nh" ]; then cp "$$nh" "$$tmp"; else : > "$$tmp"; fi; \
	$(ANS_PLAY) -i $(INV) playbooks/host_keys.yml -e host_keys_out="$$targets" -e host_keys_hosts='$(DEPLOY_HOSTS)' >/dev/null; \
	python3 -c 'import json,sys; [print("{}\t{}\t{}".format(t["name"],t["host"],t["port"])) for t in json.load(open(sys.argv[1]))]' "$$targets" > "$$tsv"; \
	mv "$$tsv" "$$targets"; \
	test -s "$$targets" || { echo "ERROR: no hosts resolved from the inventory." >&2; exit 1; }; \
	while IFS=$$'\t' read -r name host port; do \
		[ -n "$$name" ] || continue; \
		echo "host key: $$name ($$host:$$port)"; \
		keys=""; \
		for attempt in 1 2 3 4 5; do \
			keys="$$(ssh-keyscan -T 5 -p "$$port" "$$host" 2>/dev/null | awk '$$2 ~ /^(ssh|ecdsa)-/')" || true; \
			[ -n "$$keys" ] && break; \
			[ "$$attempt" -eq 5 ] || sleep 2; \
		done; \
		if [ -z "$$keys" ]; then \
			echo "ERROR: ssh-keyscan returned no host key for $$host:$$port; entry left unchanged" >&2; failures=1; continue; \
		fi; \
		if [ "$$port" = "22" ]; then key="$$host"; else key="[$$host]:$$port"; fi; \
		old=$$(ssh-keygen -F "$$key" -f "$$tmp" 2>/dev/null | tr -d '\r' | awk '!/^#/ && NF {print $$2" "$$3}' | sort -u); \
		new=$$(printf '%s\n' "$$keys" | tr -d '\r' | awk '{print $$2" "$$3}' | sort -u); \
		printf '%s\n' "$$keys" | awk '{print $$2" "$$3}' > "$$pub"; \
		ssh-keygen -lf "$$pub" 2>/dev/null | sed 's/^/  fingerprint: /' >&2 || true; \
		if [ -n "$$old" ] && [ -n "$$(comm -23 <(printf '%s\n' "$$old") <(printf '%s\n' "$$new"))" ]; then \
			if [ "$(FORCE)" != "1" ]; then \
				echo "ERROR: host key changed for $$key; verify the fingerprint, then re-run with FORCE=1" >&2; failures=1; continue; \
			fi; \
			echo "  changed: replacing the recorded key" >&2; \
		fi; \
		ssh-keygen -R "$$key" -f "$$tmp" >/dev/null 2>&1 || true; \
		printf '%s\n' "$$keys" >> "$$tmp"; \
	done < "$$targets"; \
	chmod 600 "$$tmp"; mv "$$tmp" "$$nh"; \
	[ "$$failures" -eq 0 ] || { echo "some host keys were not refreshed; known_hosts updated for the rest" >&2; exit 1; }; \
	echo "host keys refreshed in $$nh"

POLICY := rotate_policy.yml

.PHONY: rotate
rotate: vault-init ## Rotate eligible vault secrets per rotate_policy.yml; make rotate <SECRET>... HOST=<host> (default: all eligible)
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	@test -n "$(DEPLOY_HOSTS)" || { echo "ERROR: every host is is_test_host: true; pass HOST=<name> deliberately."; exit 2; }
	@set -e; hosts="$(strip $(subst $(comma), ,$(DEPLOY_HOSTS)))"; set -- $$hosts; if [ "$$#" -ne 1 ]; then echo "ERROR: rotate needs exactly one HOST; pass HOST=<host>." >&2; exit 2; fi; host="$$1"; \
	python3 $(CURDIR)/scripts/rotate_vault.py "inventory/host_vars/$$host/vault.yml" \
		--policy "$(POLICY)" \
		--backup-dir "backup/vaults/$$host" \
		--host "$$host" \
		--inventory "$(INV)" \
		$(if $(ROTATE_SECRETS),--keys "$(ROTATE_SECRETS)")

SET_APPLY := deploy
SET_POSITIONAL := $(if $(filter set,$(MAKECMDGOALS)),$(filter-out set,$(MAKECMDGOALS)),)
SET_SECRETS := $(strip $(subst $(comma), ,$(SECRET)) $(SET_POSITIONAL))
ifneq ($(filter set,$(MAKECMDGOALS)),)
$(foreach secret,$(SET_POSITIONAL),$(eval $(secret):; @:))
endif

.PHONY: set
set: vault-init ## Set vault secrets from hidden input, then apply; make set <VAULT>... HOST=<host>
	@set -e; hosts="$(strip $(subst $(comma), ,$(DEPLOY_HOSTS)))"; set -- $$hosts; if [ "$$#" -ne 1 ]; then echo "ERROR: set needs exactly one HOST; pass HOST=<host>." >&2; exit 2; fi; host="$$1"; \
	python3 $(CURDIR)/scripts/set_vault_secret.py "inventory/host_vars/$$host/vault.yml" \
		--policy "$(POLICY)" \
		--backup-dir "backup/vaults/$$host" \
		--host "$$host" \
		--inventory "$(INV)" \
		--keys "$(SET_SECRETS)" \
		--apply "$(MAKE) --no-print-directory $(SET_APPLY) HOST=$$host"

interfaces: vault-init ## Show NIC devices, MACs, assignments and addresses; HOST=<hosts>
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/interfaces.yml $(DEPLOY_ARG)

validate-knobs: vault-init
	@if [ -f $(INV) ]; then $(ANS_PLAY) -i $(INV) playbooks/validate_knobs.yml $(DEPLOY_ARG); else echo "validate-knobs: $(INV) missing, skipped"; fi

dry-run: vault-init rebuild-reset hostkeys validate-knobs ## Preview the deploy with --check --diff; HOST=<hosts>, TAGS=<tags>, FORCE=1 after a rebuild
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	@test -n "$(DEPLOY_HOSTS)" || { echo "ERROR: every host is is_test_host: true; pass HOST=<name> deliberately."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/site.yml $(DEPLOY_ARG) $(TAGS_ARG) --check --diff

deploy: vault-init rebuild-reset hostkeys validate-knobs ## Configure the live router; HOST=<hosts>, TAGS=<tags>, FORCE=1 after a rebuild
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	@test -n "$(DEPLOY_HOSTS)" || { echo "ERROR: every host is is_test_host: true; pass HOST=<name> deliberately."; exit 2; }
	@set -e; \
	for host in $(DEPLOY_LIST); do \
		vault="inventory/host_vars/$$host/vault.yml"; \
		if [ -f "$$vault" ] && ! python3 scripts/vault_has_keys.py "$$vault" vault_api_key vault_api_secret; then \
			echo "==> Bootstrapping the iac account and API key for $$host over root SSH..."; \
			$(ANS_PLAY) -i $(INV) playbooks/bootstrap.yml --limit "$$host"; \
		fi; \
	done
	$(ANS_PLAY) -i $(INV) playbooks/site.yml $(DEPLOY_ARG) $(TAGS_ARG)

backup: vault-init ## Export the current configuration to backups/
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	$(ANS_PLAY) -i $(INV) playbooks/backup.yml $(DEPLOY_ARG)

print: vault-init ## Print a host's resolved variables; HOST=<name> (single host is implicit)
	@test -f $(INV) || { echo "ERROR: $(INV) missing; run make prep."; exit 2; }
	@test -n "$(VAULT_HOST)" || { echo "ERROR: pass HOST=<name>."; exit 2; }
	ansible-inventory -i $(INV) --host "$(VAULT_HOST)" --yaml | sed -E 's/^(vault_[A-Za-z0-9_]+):.*/\1: "<redacted>"/'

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
	python3 scripts/rotate_vault.py --check-policy rotate_policy.yml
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
