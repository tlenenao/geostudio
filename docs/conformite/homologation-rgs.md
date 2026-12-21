# Dossier d'homologation de sécurité (RGS) — EBIOS RM léger

> **Modèle fourni par GeoStudio — À compléter par l'exploitant ; ne constitue pas un avis juridique.**

Trame d'analyse de risques simplifiée pour l'autorité d'homologation. L'analyse technique
détaillée est dans le [modèle de menace](../securite/modele-de-menace.md) et la
[matrice ASVS 5.0 L2](../securite/asvs-l2.md).

## Atelier 1 — Socle

- **Valeurs métier** : données géographiques de l'organisation, applications publiées, comptes et habilitations, continuité de service.
- **Biens supports** : cœur FastAPI, workers, PostgreSQL/PostGIS, stockage S3, Keycloak, proxy Traefik.
- **Événements redoutés** : fuite de données non publiques ; altération de données de référence ; indisponibilité prolongée ; usurpation d'un compte administrateur.
- Gravité de chaque événement : À compléter par l'exploitant.

## Atelier 2-3 — Sources de risque et scénarios

| Source | Scénario stratégique | Vraisemblance |
|---|---|---|
| Attaquant externe opportuniste | Exploitation d'une surface publique (formulaire, catalogue, OGC) | À compléter par l'exploitant |
| Utilisateur interne malveillant | Lecture hors habilitation, exfiltration via export | À compléter par l'exploitant |
| Prestataire tiers (LLM, géocodage) | Réutilisation des données transmises | À compléter par l'exploitant |

## Atelier 4-5 — Mesures

### Fournies par le logiciel

| Mesure | Preuve |
|---|---|
| Journalisation append-only scellée | `core/app/audit/` |
| Chiffrement des secrets (AES-GCM) | `core/app/secrets/crypto.py` |
| MFA (OTP) des administrateurs, realm Keycloak durci (v0.4-D) | `deploy/keycloak/` |
| Moindre privilège en base : rôles migrateur / applicatif séparés (v0.4-D) | `docker-compose.yml` (service `db-init`) |
| CSP en mode enforce, intégrité SRI des extensions | `core/app/security/`, ADR 0013 |
| DAST bloquant en CI, matrice ASVS L2 (v0.4-D) | `.github/workflows/`, `docs/securite/asvs-l2.md` |
| Gardes d'egress et mode souverain | [flux de données](flux-de-donnees.md) |

### À la charge de l'hébergeur (D12)

- Qualification de l'hébergement (RGS, SecNumCloud, HDS selon le besoin) : À compléter par l'exploitant.
- Sécurité physique, réseau, durcissement des hôtes, gestion des correctifs système : À compléter par l'exploitant.
- Sauvegardes hors site et tests de restauration : À compléter par l'exploitant.

## Risques résiduels et décision

- Risques résiduels acceptés : À compléter par l'exploitant (voir les limites assumées de `SECURITY.md`).
- Décision d'homologation, durée de validité : À compléter par l'exploitant.
