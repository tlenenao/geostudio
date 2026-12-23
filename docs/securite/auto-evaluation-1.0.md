# Auto-évaluation de sécurité GeoStudio 1.0

<!-- asvs: conforme=108 partiel=92 non-conforme=21 non-applicable=32 -->

## Déclaration

La sécurité de GeoStudio 1.0 est **auto-évaluée** (décision D10 du 2026-12-06) :
aucun test d'intrusion externe n'a été mené. Cette page dit ce qui a été vérifié, comment, et ce qui reste ouvert. Elle ne vaut ni
certification ni engagement : le projet est fourni sans engagement de support ni de rétroportage (D11,
[SUPPORT.md](../../SUPPORT.md)).

## Périmètre

Le logiciel GeoStudio 1.0 déployé selon le guide de déploiement, **une instance dédiée par organisation**
(D1) : pas de multi-tenant mutualisé, l'isolation entre organisations est celle de deux instances.
Hors périmètre : l'hébergement, le système hôte, la configuration Keycloak modifiée par l'exploitant, les
extensions tierces activées en mode `trusted` (ADR 0031 : réglage de l'opérateur).

## Méthode

| Moyen | Outil et version | Où | Fréquence |
|---|---|---|---|
| Modèle de menace STRIDE par surface | [modele-de-menace.md](modele-de-menace.md) | revue écrite | à chaque version majeure |
| Matrice OWASP ASVS 5.0.0 niveau 2 | [asvs-l2.md](asvs-l2.md) | revue du code + tests cités | à chaque version majeure |
| DAST sur le contrat OpenAPI | schemathesis 4.35.0 (`scripts/ci/dast.sh`), en mode d'authentification `mock` | job CI `stack-smoke` | chaque push sur `dev`/`main` et chaque PR, sauf PR `dev` du même dépôt (condition `if:` du job) |
| DAST en OIDC réel + jetons forgés (audience, émetteur, `alg`, expiration, signature) | schemathesis 4.35.0 + `scripts/ci/dast_oidc_probes.py` (`scripts/ci/dast-oidc.sh`) | `.github/workflows/nightly-journeys.yml`, stack Keycloak | chaque nuit |
| SAST | CodeQL | `.github/workflows/codeql.yml` | push, pull request, hebdomadaire |
| Secrets dans l'historique atteignable | gitleaks (historique complet) | `.github/workflows/gitleaks.yml` | push et pull request |
| Vulnérabilités des images | Trivy : rapport SARIF CRITICAL/HIGH informatif, puis porte bloquante CRITICAL corrigeable | `.github/workflows/_build-and-push.yml` | chaque release (`release.yml`, `run_scans: true` ; coupé sur `publish-edge.yml`) |
| Chaîne d'approvisionnement | SBOM CycloneDX, signature cosign par digest (ADR 0014) | `release.yml` | chaque tag |
| Alertes GitHub (CodeQL, Dependabot, secret scanning) | `scripts/release/check_gates.py`, porte V7 | porte de release | chaque tag |

## Résultats

- ASVS niveau 2 : 253 exigences évaluées, décompte en commentaire de tête de page (recalculé par
  `core/tests/test_security_self_assessment.py`) : 108 conformes, 92 partielles,
  21 non conformes, 32 non applicables.
- Alertes CodeQL, Dependabot et secret scanning : la porte V7 exige **0 alerte ouverte** au tag ; une alerte
  rejetée l'est avec une justification écrite dans GitHub. État constaté le 2026-12-08 : voir « Écarts
  connus » (deux alertes ouvertes à traiter avant le tag).
- DAST : 0 erreur 5xx hors des défauts connus de `scripts/ci/dast-known-failures.txt` (liste vide à ce jour).
  Premier run sur runner : 18 196 cas, 0 échec, 280 s (run CI 51250017962, 2026-12-23, REV-417). La
  validation des jetons OIDC est attaquée chaque nuit (REV-457) ; Traefik reste hors du DAST.

## Écarts connus

### Exigences ASVS partielles ou non conformes

Une ligne par entrée de suivi du backlog (`docs/revue/2026-09-04-backlog.md`) ; la preuve et l'écart de
chaque exigence sont dans la [matrice](asvs-l2.md). « post-1.0 » : écart assumé, hors de la 1.0.

| Exigences | Suivi |
|---|---|
| partiel : V6.3.2 | REV-414 |
| partiel : V13.4.5 | REV-414, REV-452 |
| partiel : V10.4.6, V10.4.7, V10.7.1 | REV-415 |
| partiel : V16.4.2 | REV-416 |
| non conforme : V6.1.2, V6.2.4, V6.2.5, V6.2.11, V6.2.12 ; partiel : V6.2.3, V6.2.9 | REV-418 |
| non conforme : V6.3.3 ; partiel : V6.5.5, V6.8.4, V10.3.4 | REV-419 |
| non conforme : V6.4.4, V7.1.1, V7.1.2 ; partiel : V6.1.1, V6.1.3, V6.4.1, V6.4.3, V7.1.3, V7.3.1, V7.4.3, V7.5.1, V7.5.2, V7.6.1, V7.6.2 | REV-420 |
| non conforme : V10.4.5 ; partiel : V6.3.4, V7.3.2, V10.4.1, V10.4.4, V10.4.8, V10.4.11 | REV-421 |
| partiel : V10.5.1, V10.5.3, V10.5.4 | REV-422 |
| partiel : V7.2.4, V7.4.1 | REV-423 |
| non conforme : V11.1.2 ; partiel : V11.1.1, V11.2.2 | REV-424 |
| partiel : V11.2.3, V11.6.1 | REV-425 |
| non conforme : V15.1.1 ; partiel : V15.2.1 | REV-426 |
| partiel : V15.1.3 | REV-427 |
| partiel : V8.1.1, V8.1.2 | REV-428 |
| non conforme : V16.1.1 ; partiel : V16.2.2, V16.2.3, V16.2.5 | REV-429 |
| non conforme : V16.3.1 ; partiel : V16.2.1, V16.3.2, V16.3.3, V16.3.4 | REV-430 |
| partiel : V15.3.6 | REV-431 |
| partiel : V3.4.1, V3.4.3, V3.4.4, V3.4.6 | REV-432 |
| non conforme : V3.3.3 ; partiel : V3.3.1 | REV-433 |
| non conforme : V4.1.2 ; partiel : V12.1.1, V12.1.2 | REV-434 |
| partiel : V4.1.1 | REV-435 |
| partiel : V4.2.1, V13.4.4 | REV-436 |
| partiel : V1.3.6, V13.2.4, V13.2.5 | REV-437 |
| partiel : V13.2.2, V13.3.2 | REV-438 |
| non conforme : V14.1.2 ; partiel : V13.1.1, V14.1.1, V14.2.4 | REV-439 |
| partiel : V14.3.1, V14.3.3 | REV-440 |
| partiel : V14.3.2 | REV-441 |
| partiel : V14.2.1 | REV-442 |
| partiel : V1.3.4, V5.2.2 | REV-443 |
| partiel : V1.3.7 | REV-444, REV-449 |
| partiel : V1.3.11 | REV-445 |
| partiel : V1.5.1 | REV-446 |
| partiel : V2.1.1, V2.1.2, V2.1.3, V2.3.2 | REV-447 |
| partiel : V5.1.1 | REV-448 |
| partiel : V2.2.1 | REV-449 |
| non conforme : V5.4.3 | REV-451 |
| partiel : V15.2.3 | REV-452 |
| partiel : V5.2.1 | REV-453 |
| non conforme : V12.3.3, V12.3.4, V13.2.1 ; partiel : V1.1.1, V3.5.4, V8.4.1, V10.1.1, V10.4.2, V12.3.1, V13.3.1, V16.4.3 | post-1.0 |

### Alertes de sécurité ouvertes (constat du 2026-12-08)

| Référence | Nature | Suivi |
|---|---|---|
| CodeQL #28 | `py/weak-sensitive-data-hashing` sur `core/app/apikeys/service.py` | à corriger ou rejeter par écrit avant le tag (V7) |
| Secret scanning #1 | clé d'API Tailscale détectée le 2026-07-24, validité inconnue | à révoquer puis clore avant le tag (V7) |

### DAST

Aucun défaut connu : `scripts/ci/dast-known-failures.txt` est vide. Toute exclusion future exige une entrée
`REV-nnn` du backlog et figure ici.

## Risques résiduels

Repris du [modèle de menace](modele-de-menace.md#risques-résiduels) :

1. Multi-tenant non isolé en base.
2. Runtime propriétaire des tables de collection.
3. Extensions : mode trusted sans sandbox.
4. Désactivation non instantanée.
5. DAST en mode mock.
6. Admin du realm `master` sans OTP imposé.
7. Enregistrement dynamique de clients (DCR) ouvert.
8. `app.audit_maintenance` positionnable par le runtime.

## Signaler une vulnérabilité

Voir [SECURITY.md](../../SECURITY.md) : signalement privé par GitHub ou par courriel, sans SLA.
