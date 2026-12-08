# Analyse d'impact relative à la protection des données (AIPD) — modèle

> **Modèle fourni par GeoStudio — À compléter par l'exploitant ; ne constitue pas un avis juridique.**

Trame alignée sur la méthode de la CNIL (PIA). Les mesures techniques listées sont celles
que le logiciel fournit ; leur suffisance s'apprécie dans le contexte de l'exploitant.

## 1. Description du traitement

- Nature, portée, contexte, finalités : À compléter par l'exploitant.
- Données traitées : voir le [registre](registre-traitements.md).
- Supports : base PostgreSQL/PostGIS, stockage objet S3 (MinIO), lac GeoParquet, services tiers listés dans les [flux](flux-de-donnees.md).

## 2. Nécessité et proportionnalité

- Minimisation : le compte ne porte que les attributs OIDC utiles ; aucun mot de passe stocké.
- Exactitude et droits des personnes : export RGPD (`core/app/compliance/export.py`), anonymisation (`core/app/compliance/accounts.py`), effacement de la charge utile d'audit.
- Durées de conservation : À compléter par l'exploitant.
- Information des personnes : À compléter par l'exploitant.

## 3. Risques et mesures

### Accès illégitime aux données

| Mesure logicielle | Preuve |
|---|---|
| Porte d'autorisation unique `can()` | `core/app/sharing/authorization.py` |
| Row Level Security PostGIS par collection | `core/app/features/` |
| Masquage de champs sensibles (GAP-22) sur API, tuiles, lac, MCP | `core/app/collections/` |
| Limites géographiques par utilisateur | `core/app/collections/geo_limits_routes.py` |
| Coffre de secrets AES-GCM | `core/app/secrets/crypto.py` |
| Gardes d'egress SSRF | `core/app/egress_guard.py` |

Gravité / vraisemblance résiduelles : À compléter par l'exploitant.

### Modification non désirée des données

| Mesure logicielle | Preuve |
|---|---|
| Écritures soumises à `can()` et aux privilèges | `core/app/roles/` |
| Concurrence optimiste `If-Match` | `core/app/configs/`, `core/app/items/` |
| Journal d'audit append-only scellé | `core/app/audit/` |
| Historique de versions des configurations et journal avant/après des entités | `core/app/configs/`, `core/app/history/` |

Gravité / vraisemblance résiduelles : À compléter par l'exploitant.

### Disparition des données

| Mesure logicielle | Preuve |
|---|---|
| Sauvegardes chiffrées `age`, restauration scriptée | `deploy/backup/backup.sh`, `deploy/backup/restore.sh` |
| PITR optionnel | `docs/runbooks/` |
| Suppression irréversible seulement par privilège dédié et reçu | `core/app/compliance/purge.py` |

Gravité / vraisemblance résiduelles : À compléter par l'exploitant.

## 4. Validation

- Avis du DPO : À compléter par l'exploitant.
- Avis des personnes concernées : À compléter par l'exploitant.
- Décision du responsable de traitement : À compléter par l'exploitant.
