# Changelog

## [0.6.0](https://github.com/cwbitz/opnsense-iac/compare/v0.5.1...v0.6.0) (2026-12-30)


### Features

* **firewall:** add NETBIRD_net alias and netbird interface support ([#21](https://github.com/cwbitz/opnsense-iac/issues/21)) ([45d4afa](https://github.com/cwbitz/opnsense-iac/commit/45d4afa32fcafc87e75ed048707dfc6902b7c5d2))


### Bug Fixes

* **captiveportal:** use China-reachable fallback landing URLs ([#22](https://github.com/cwbitz/opnsense-iac/issues/22)) ([f5c9e83](https://github.com/cwbitz/opnsense-iac/commit/f5c9e832a908f924e800dd748f1aed38fdb2523a))
* **firewall:** replace LuCI rules with LAN-Allow-OPNsense-HTTPS ([#23](https://github.com/cwbitz/opnsense-iac/issues/23)) ([4305e19](https://github.com/cwbitz/opnsense-iac/commit/4305e1964a51971095a26a563e06e872c121cd53))

## [0.5.1](https://github.com/cwbitz/opnsense-iac/compare/v0.5.0...v0.5.1) (2026-12-26)


### Bug Fixes

* **vault:** accept the admin key as an independent PAM bootstrap fallback ([#19](https://github.com/cwbitz/opnsense-iac/issues/19)) ([cb685b5](https://github.com/cwbitz/opnsense-iac/commit/cb685b5824dd55a22b916790a1052e4bbe97dad2))

## [0.5.0](https://github.com/cwbitz/opnsense-iac/compare/v0.4.1...v0.5.0) (2026-12-25)


### Features

* add vault policy tooling, PAM convergence, and resolver convergence ([#17](https://github.com/cwbitz/opnsense-iac/issues/17)) ([29bc522](https://github.com/cwbitz/opnsense-iac/commit/29bc522b3bf5f83b16b61474f93d51b39e0488f0))

## [0.4.1](https://github.com/cwbitz/opnsense-iac/compare/v0.4.0...v0.4.1) (2026-12-24)


### Bug Fixes

* **tooling:** configure Pyright import paths for tests ([#15](https://github.com/cwbitz/opnsense-iac/issues/15)) ([aa4d5cd](https://github.com/cwbitz/opnsense-iac/commit/aa4d5cd69fe71999aefedfb4093da1e7ffd13cc3))

## [0.4.0](https://github.com/cwbitz/opnsense-iac/compare/v0.3.1...v0.4.0) (2026-12-24)


### ⚠ BREAKING CHANGES

* **config:** organize host configuration by OPNsense GUI domains ([#13](https://github.com/cwbitz/opnsense-iac/issues/13))

### Code Refactoring

* **config:** organize host configuration by OPNsense GUI domains ([#13](https://github.com/cwbitz/opnsense-iac/issues/13)) ([3d0370f](https://github.com/cwbitz/opnsense-iac/commit/3d0370f0844272bb70f0d3658efd0e9e319408e6))

## [0.3.1](https://github.com/cwbitz/opnsense-iac/compare/v0.3.0...v0.3.1) (2026-12-23)


### Bug Fixes

* **enable:** read renamed enable fields in acme and captiveportal ([#10](https://github.com/cwbitz/opnsense-iac/issues/10)) ([d5f6c13](https://github.com/cwbitz/opnsense-iac/commit/d5f6c13cd4625e8679c20026115fabdf97521f50))
* **ntopng:** make check-mode probes and assertions accurate ([#11](https://github.com/cwbitz/opnsense-iac/issues/11)) ([75eff08](https://github.com/cwbitz/opnsense-iac/commit/75eff087ff91526515f5f567dcccbc7a7329bd1c))

## [0.3.0](https://github.com/cwbitz/opnsense-iac/compare/v0.2.1...v0.3.0) (2026-12-23)


### ⚠ BREAKING CHANGES

* **users:** migrate admin account schema and make bootstrap idempotent
* **config:** standardize project enable switches to enable

### Features

* **users:** migrate admin account schema and make bootstrap idempotent ([a54a4e1](https://github.com/cwbitz/opnsense-iac/commit/a54a4e11eedba12e9537c65d72df4fa1d16f4cdc))


### Bug Fixes

* **ntopng:** open external links directly and restart after patch ([374ccbb](https://github.com/cwbitz/opnsense-iac/commit/374ccbba332040e1a8c9ec31025811ed61b64c3a))


### Code Refactoring

* **config:** standardize project enable switches to enable ([99a4301](https://github.com/cwbitz/opnsense-iac/commit/99a430197348f18c12a11562cc7652731ccf940d))

## [0.2.1](https://github.com/cwbitz/opnsense-iac/compare/v0.2.0...v0.2.1) (2026-12-23)


### Miscellaneous Chores

* **ci:** publish documentation sync as 0.2.1 ([7eb7546](https://github.com/cwbitz/opnsense-iac/commit/7eb7546d188da0840a2ac433278579c903d841f5))

## [0.2.0](https://github.com/cwbitz/opnsense-iac/compare/v0.1.0...v0.2.0) (2026-12-23)


### ⚠ BREAKING CHANGES

* migrate OPNsense router IaC to 26.7.11 ([#1](https://github.com/cwbitz/opnsense-iac/issues/1))
* **network:** `network.honk` is now `network.external_proxy`, the gateway is `external_proxy`, and the firewall aliases are `EXTERNAL_PROXY`, `EXTERNAL_PROXY_HOST`, `EXTERNAL_PROXY_SRC_nets` and `EXTERNAL_PROXY_EXCLUDE_nets`. Existing host_vars must be renamed; there is no compatibility alias.

### Features

* bootstrap OPNsense main-router IaC ([22227b2](https://github.com/cwbitz/opnsense-iac/commit/22227b24e6f1d57bede49c6c9256f649ef9ca581))
* **external_proxy:** carry IPv6 through the transit gateway ([929cc5f](https://github.com/cwbitz/opnsense-iac/commit/929cc5f8b7771a4a929492045529747bccdfaf9c))
* **firewall:** allow LAN-to-VLANs ICMPv6 ([82628f1](https://github.com/cwbitz/opnsense-iac/commit/82628f1c0b4973dfdd2d0dda351690847aa5f8f8))
* migrate OPNsense router IaC to 26.7.11 ([#1](https://github.com/cwbitz/opnsense-iac/issues/1)) ([7d06dd4](https://github.com/cwbitz/opnsense-iac/commit/7d06dd4b6ee7edf17cadb870f1ba012c55552e6e))


### Bug Fixes

* **external_proxy:** match the IPv6 policy rule by interface ([65c607f](https://github.com/cwbitz/opnsense-iac/commit/65c607f0afeaf8c6c273bc19fbb8471f69478114))


### Code Refactoring

* **network:** rename the honk transit slice to external_proxy ([3f460e8](https://github.com/cwbitz/opnsense-iac/commit/3f460e89bcd1fd2dd5870099fefac974b2c6e6d0))
