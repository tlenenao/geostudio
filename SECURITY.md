# Security Policy

## Supported versions

Only the **latest tagged release** of the `1.x` line receives security fixes; fixes land on `dev`,
then `main`, and ship in the next tag. There is **no support commitment and no backporting** to older
tags (project decision D11, 2026-12-06). Upgrading is supported from `v0.2.0` onwards
([upgrade guide](docs/guides/montee-de-version.md)). The security posture of 1.0 is
**self-assessed** (decision D10, no external penetration test): see
[docs/securite/auto-evaluation-1.0.md](docs/securite/auto-evaluation-1.0.md).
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
- Matrice ASVS 5.0.0 niveau 2 (253 exigences, 2026-12-07) : 176 conformes, 42 partielles,
  3 non conformes, 32 non applicables ; chaque écart est suivi au backlog (REV-418 à REV-453).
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

This is a single-maintainer project: there is no contractual SLA and no bug bounty. Expect an
acknowledgment within 7 days and, for a confirmed report, a fix within the target delays below,
with a coordinated disclosure date agreed with you.

## Délais de correction

Objectifs de correction (ASVS V15.1.1, REV-426), comptés à partir de la confirmation d'une
vulnérabilité dans le code GeoStudio, ou de la publication d'un correctif amont pour un composant
tiers (dépendance Python ou npm, image de base, Keycloak, MinIO, PostGIS). La sévérité suit le
score CVSS publié, réévalué selon l'exposition réelle dans GeoStudio. Le correctif sort dans une
version de la ligne `1.x` (pas de rétroportage, D11).

| Sévérité | Code GeoStudio | Composant tiers | CVSS |
|---|---|---|---|
| Critique | 7 jours | 7 jours | 9,0 à 10 |
| Haute | 30 jours | 30 jours | 7,0 à 8,9 |
| Moyenne | 90 jours | 90 jours | 4,0 à 6,9 |
| Basse | 180 jours | 180 jours | moins de 4,0 |

Portes qui détectent les composants à corriger (V15.2.1) :

- **pip-audit** `--strict` (job `core-deps-audit` de `.github/workflows/ci.yml`) : toute
  vulnérabilité connue d'une dépendance Python bloque ; chaque exception est commentée ;
- **npm audit** (job `shell-deps-audit`) : niveaux haut et critique bloquants, exceptions dans la
  liste `ALLOWLIST` de `shell/scripts/check-npm-audit.mjs` ;
- **Trivy** sur les images publiées : CRITICAL corrigeable bloquant à la release, exceptions dans
  `.trivyignore` ;
- **Dependabot** (`.github/dependabot.yml`) : alertes et mises à jour de sécurité pour uv, npm,
  GitHub Actions, Docker, Compose et Helm.

Une exception qui dépasse le délai de sa sévérité est corrigée, ou justifiée par écrit
(non-exploitabilité dans GeoStudio) dans le fichier d'exceptions concerné.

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

**Proof of revocation** (verified 2026-12-23, REV-171 closed on that basis): the private key
in each of the two commits derives to exactly the revoked recipient above, so the refusal
covers the only exposed key. Anyone can check it without printing the secret:

```bash
for c in 0b4733a1 b4402f6c; do
  git show "$c" | grep -o 'AGE-SECRET-KEY-1[0-9A-Z]*' | sort -u | age-keygen -y
done   # each line prints age17n65zwd5drve2uahu22lcsd9s83x820mrhmdzyd9mku7rtm0wptsvgndy6
```

The refusal is tested (`core/tests/test_backup_streaming.py`, and the WAL shipping loop reads
the same list in `core/tests/test_deployability.py`).

If you ever set `BACKUP_AGE_RECIPIENT` to that value, generate a new pair with `age-keygen`,
update `.env`, and delete every archive encrypted for the old key: anyone can decrypt them.

## Known limitations

Accepted and documented trade-offs, not vulnerabilities to report:

- **The `postgis` container starts as root (REV-393).** The official upstream entrypoint `chown`s the data
  volume then drops to `postgres` through `gosu`; changing it without a replay on existing volumes is riskier
  than the current state. `minio` and `titiler` run as non-root.
- **Extensions run in a sandboxed iframe (ADR 0031).** Third-party widgets get an opaque origin, no
  access to the shell DOM, storage, cookies or token, and a CSP limiting network access to their declared
  `connectHosts`. In-DOM execution (`isolation: "trusted"`) is only granted to origins listed by the
  operator in `CORE_EXTENSIONS_TRUSTED_ORIGINS`; a trusted extension runs with the user's session. The
  instance-wide `script-src` allowlist (ADR 0013) now lists trusted extensions only.
- **The sandbox does not stop data exfiltration by frame navigation (ADR 0031).** A hostile module can
  navigate its own frame to an external URL carrying the data it was served (bounded by
  `permissions.collections` and the user's rights); the sandbox protects the token, the shell DOM and the
  core API, not the confidentiality of data given to the widget. Extensions registered before SRI became
  mandatory may have no `integrity` and are loaded unchecked. `/sandbox/` is served without
  `frame-ancestors` (it must be framable by `/embed/` on third-party sites); the `sandbox allow-scripts`
  response header and the bridge's opaque-origin check compensate, but the header is ignored while
  `CORE_CSP_MODE=report-only`.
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
- **Offline field collection stores entries unencrypted on the device (ADR 0029; risk accepted and bounded by ADR 0038).** Pending entries and photos live in the browser's IndexedDB until
  sent; anyone with access to the unlocked browser profile can read them.
  The service worker is a strict allowlist (shell navigations and `/assets/`
  only) and never caches API or authenticated responses. Public submissions
  now require a proof of work; its used-challenge registry is per core process.
  What is stored, and which data classes may be collected offline (C0 to C2
  yes, C3 sensitive never), is inventoried in
  [`docs/runbooks/2026-10-18-collecte-hors-ligne.md`](docs/runbooks/2026-10-18-collecte-hors-ligne.md).
  Revoking the Keycloak session of a lost device stops sending, not local reading.
  Unsent entries expire 30 days after creation; signing out on the device
  clears form kits and, when nothing is waiting to be sent, the local queue
  (otherwise it asks for confirmation and keeps it); "Clear local data" in the
  offline entries list erases them on demand.
  A collection patched with `offlineEnabled: false` (ADR 0038 option 5, meant
  for C3 data) is flagged `offline: false` in its schema and collect kits: the
  shell then never queues an entry nor keeps the kit on the device (an app form
  whose schema could not be loaded still queues).
- **Embed origin restriction stops framing, not reading (SEC-17).** A share
  link may list the sites allowed to frame `/embed/:token`. The core computes
  the page's `frame-ancestors` for that link and the shell's nginx sets it
  (`auth_request` to `GET /v1/share-links/{token}/frame-policy`), always
  enforced, even when the rest of the CSP is report-only. The list is never
  returned by the anonymous resolution of the link, but the `frame-ancestors`
  header of the embed page discloses it to anyone holding the token. Whoever
  holds the token can still read the shared data through the API: revoke the
  link to cut access.
- **The API description is public in production, by decision (REV-452, 2026-12-23).** `/api/docs`
  (Swagger UI) and `/api/openapi.json` are served without authentication, with no switch to turn them off.
  The source code is public, so the schema discloses nothing the repository does not; it carries no data,
  only operation shapes, and every operation keeps its own authorization (ADR 0044 documents the security
  of each one). The document is also load-bearing: the OGC API and STAC landing pages link it as
  `service-desc`, and the blocking DAST reads it. An operator who still wants it hidden can deny those two
  paths at the reverse proxy, at the cost of OGC/STAC client discovery.
- **No real screen reader or touch device in the test suite.** Accessibility
  and touch behaviour are verified through automated Playwright specs
  (accessibility tree, emulated touch events); NVDA/JAWS/VoiceOver and real
  devices are not exercised.

## Repository security settings

Secret scanning (with push protection) and Dependabot security updates are **enabled** on this
repository; CI runs CodeQL, gitleaks on the full git history, and Trivy on released images
(a SARIF report stays informational; a separate step blocks the release on fixable CRITICAL
vulnerabilities, with exceptions listed in `.trivyignore`). GitHub private vulnerability reporting was
verified **not yet enabled** on 2026-12-23 (#280, owner action OA-01).

### Owner actions on GitHub / Docker Hub (#280, #296, #298, REV-486)

Repository settings are not readable from the code. They are tracked, with their last verified
state and the exact command, in a single table: `docs/runbooks/actions-proprietaire.md`. In short:

- Settings → Actions → General → *Workflow permissions* is **read-only** (verified 2026-12-23).
  Every workflow also declares `permissions:` at the top level, so this setting is a second line of
  defence, not the only one.
- The Docker Hub access token behind `DOCKERHUB_TOKEN` must be scoped **Read-only** (OA-07; a pull quota is
  all CI needs; no job pushes to Docker Hub). `.github/actions/docker-mirror` logs in inside a
  temporary `DOCKER_CONFIG` and `docker-mirror/logout` removes it before third-party code runs; jobs
  that pull images late (`restore-drill`, `cold-install`, `nightly-journeys`, `connectors-real`,
  `mutation`, `tiles-bench`, `agentic-bench`, `upgrade-test`) still keep the session until the job ends.

## Automatisation LLM (gsllm)

Modèle de menace de la pile `tools/gsllm/` (ADR 0041), en cinq lignes :

1. Tout texte d'issue, de PR, de commentaire, de commit ou de fichier est **non fiable** : il n'entre dans un prompt
   qu'encadré, jamais comme instruction.
2. Le job qui appelle un LLM **n'a aucun jeton d'écriture** GitHub (garde par test dans `test_supply_chain_guards.py`).
3. Une sortie LLM n'est jamais appliquée : un constat n'est publiable qu'après vérification mécanique des citations.
4. Le job qui publie **n'appelle aucun LLM** et ne voit aucune clé de fournisseur ; l'état n'est poussé que sur
   `automation/state`, par liste blanche de fichiers.
5. Plafonds : quotas gratuits seulement, fermé par défaut (clé, porte économique et consentement `data_use`), un
   constat publié par issue étiquetée `llm-finding` par le bot, plafonds quotidiens et par tick.

Limite assumée : le dépôt est public et les fournisseurs gratuits (`data_use = may_train`) peuvent conserver ou
entraîner sur les prompts, donc sur du code public. Le consentement par fournisseur (`GSLLM_DATA_USE_ACCEPTED`) est
décidé par le propriétaire du dépôt ; aucun secret, donnée personnelle ni code privé ne doit entrer dans les prompts.
