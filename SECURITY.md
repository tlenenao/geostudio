# Security Policy

## Supported versions

GeoStudio is pre-1.0 (`v0.2.x`). Only the **latest tagged release** receives security fixes;
fixes land on `dev`, then `main`, and ship in the next tag. There is **no support commitment
and no backporting** to older tags (project decision D11, 2026-12-06). Upgrading is supported
from `v0.2.0` onwards ([upgrade runbook](docs/runbooks/2026-10-17-montee-de-version.md)).
See also [SUPPORT.md](SUPPORT.md).

## Scope

This covers the code in this repository: the `core/` (Python/FastAPI) and
`shell/` (React/TypeScript) applications, their Dockerfiles, and the
`docker-compose*.yml` deployment files. It does not cover third-party
services referenced by the stack (Keycloak, MinIO, Traefik, PostGIS, etc.)
— report issues in those upstream.

## Modèle de déploiement et posture de sécurité

- **Une instance dédiée par organisation.** GeoStudio 1.0 ne promet pas d'isolation entre
  organisations hébergées sur la même instance : les tables de plateforme n'ont pas de sécurité
  au niveau ligne (RLS). Un hébergement mutualisé est hors du périmètre 1.0.
- **Sécurité auto-évaluée** (pas d'audit externe) : modèle de menace
  (`docs/securite/modele-de-menace.md`), DAST bloquant en CI (`scripts/ci/dast.sh`), matrice OWASP
  ASVS niveau 2 (`docs/securite/asvs-l2.md`). Les notes de version reprennent cette mention.
- Matrice ASVS 5.0.0 niveau 2 (253 exigences, 2026-12-07) : 108 conformes, 92 partielles,
  21 non conformes, 32 non applicables ; chaque écart est suivi au backlog (REV-418 à REV-453).
- En base, le cœur tourne sous un rôle sans superutilisateur ni contournement de RLS ; Keycloak a
  sa propre base ; le realm livré impose TLS hors réseau local, une politique de mot de passe et
  l'OTP pour les administrateurs ; un compte désactivé dans Keycloak perd en une minute ses clés
  d'API, liens de partage, jetons et webhooks.

## Reporting a vulnerability

**Do not open a public GitHub issue for a security vulnerability.**

Report it privately, by email to **lenenaon.tanguy@gmail.com**, or through GitHub's private
vulnerability reporting once enabled (**Security -> Report a vulnerability**, or
<https://github.com/tlenenao/geostudio/security/advisories/new>). A machine-readable contact is
published by every instance at `/.well-known/security.txt` (RFC 9116).

Include the affected component and version, steps to reproduce and the potential impact.

This is a single-maintainer project: there is no SLA and no bug bounty. Expect a best-effort
acknowledgment and, for a confirmed report, a fix in the next release with a coordinated
disclosure date agreed with you.

## Exposed test `age` key (SEC-01)

A throwaway `age` key pair was generated on 2026-07-24 for a one-off backup/restore exercise.
Its **private** key was committed by mistake (commits `0b4733a1` and `b4402f6c`) and remains
readable in the public git history: the 2026-09-06 history purge did not cover the second
commit. By decision (2026-12-06), the history is **not** rewritten again (forks, tags and signed
release digests would all change); the key is **revoked** instead:

- `deploy/backup/backup.sh` refuses to encrypt for its recipient
  `age17n65zwd5drve2uahu22lcsd9s83x820mrhmdzyd9mku7rtm0wptsvgndy6`;
- no shipped configuration uses it (`core/tests/test_deployability.py` enforces this);
- the restore drill generates a fresh throwaway key on every run and never stores it.

If you ever set `BACKUP_AGE_RECIPIENT` to that value, generate a new pair with `age-keygen`,
update `.env`, and delete every archive encrypted for the old key: anyone can decrypt them.

## Known limitations

Accepted and documented trade-offs, not vulnerabilities to report:

- **Extension `script-src` is instance-wide (ADR 0013, accepted with a known
  limit).** The CSP is a single Traefik configuration, so `script-src` is
  `'self'` plus the origins of the enabled extensions of **all** tenants.
  Per-tenant isolation is not implemented because the widget SDK is not open
  to third parties. Do not delegate `admin.extensions.manage` to a tenant you
  do not control. The allowlist protects against an undeclared origin, not
  against a file swapped on a declared one.
- **GDPR erasure tombstone is conditional (ADR 0015).** An erased account keeps
  an `erased:` + SHA-256 pseudonym of its OIDC `sub` (unsalted, deterministic).
  No tombstone change ships without a written opinion of the DPO; the full
  `purge_tenant` erasure (irreversible, whole tenant) is the only delivered
  route.
- **SMTP egress guard does not pin the IP (REV-338).** The alert e-mail guard
  validates the resolved address, but `smtplib` resolves the host itself when
  connecting: a DNS-rebinding window remains on that one path (the other
  egress paths are IP-pinned).
- **Blob secrets (Azure/GCS) stored before the stricter format must be
  recreated (REV-341).** They become unreadable instead of being migrated.
- **Offline field collection stores entries unencrypted on the device (ADR
  0029).** Pending entries and photos live in the browser's IndexedDB until
  sent; anyone with access to the unlocked browser profile can read them.
  The service worker is a strict allowlist (shell navigations and `/assets/`
  only) and never caches API or authenticated responses. Public submissions
  now require a proof of work; its used-challenge registry is per core process.
- **Embed origin restriction stops framing, not reading (SEC-17).** A share
  link may list the sites allowed to frame `/embed/:token`. The core computes
  the page's `frame-ancestors` for that link and the shell's nginx sets it
  (`auth_request` to `GET /v1/share-links/{token}/frame-policy`), always
  enforced, even when the rest of the CSP is report-only. The list is never
  returned by the anonymous resolution of the link, but the `frame-ancestors`
  header of the embed page discloses it to anyone holding the token. Whoever
  holds the token can still read the shared data through the API: revoke the
  link to cut access.
- **No real screen reader or touch device in the test suite.** Accessibility
  and touch behaviour are verified through automated Playwright specs
  (accessibility tree, emulated touch events); NVDA/JAWS/VoiceOver and real
  devices are not exercised.

## Repository security settings

Secret scanning (with push protection) and Dependabot security updates are **enabled** on this
repository; CI runs CodeQL, gitleaks on the full git history, and Trivy on released images
(a SARIF report stays informational; a separate step blocks the release on fixable CRITICAL
vulnerabilities, with exceptions listed in `.trivyignore`). GitHub private vulnerability reporting was
verified **not yet enabled** on 2026-12-06; it is a prerequisite of the `v0.2.1` tag.
