# Registre des activités de traitement (art. 30 RGPD)

> **Modèle fourni par GeoStudio — À compléter par l'exploitant ; ne constitue pas un avis juridique.**

Chaque tableau décrit un traitement réalisé par le logiciel. Les colonnes « finalité »
et « base légale » dépendent de l'usage : elles restent à remplir. Les catégories de
données et les mesures décrivent le comportement du logiciel.

**Responsable de traitement :** À compléter par l'exploitant (nom, adresse, DPO).

## 1. Comptes utilisateurs

| Rubrique | Contenu |
|---|---|
| Finalité | À compléter par l'exploitant (ex. accès à la plateforme cartographique) |
| Base légale | À compléter par l'exploitant |
| Catégories de données | Identifiant OIDC (`sub`), nom d'utilisateur, prénom, nom, e-mail, langue et fuseau (`core/app/users/models.py`) ; jamais de mot de passe (identité déléguée à Keycloak) |
| Personnes concernées | Agents et utilisateurs de l'organisation |
| Destinataires | Administrateurs du tenant |
| Durée | À compléter par l'exploitant ; anonymisation à la demande (`core/app/compliance/accounts.py`) |
| Mesures | Comptes désactivés refusés à toutes les entrées, synchronisation Keycloak (`core/app/compliance/identity_sync.py`), rôles à privilèges (`core/app/roles/`) |

## 2. Journal d'audit

| Rubrique | Contenu |
|---|---|
| Finalité | Traçabilité des écritures et des accès sensibles |
| Base légale | À compléter par l'exploitant (souvent obligation légale ou intérêt légitime) |
| Catégories de données | Identifiant de l'auteur, action, objet, horodatage, charge utile |
| Destinataires | Administrateurs, auditeurs |
| Durée | Rétention configurable, archives S3 (`core/app/audit/`) — à compléter par l'exploitant |
| Mesures | Table `audit_log` en ajout seul, scellée par chaîne de hachage ; charge utile effaçable (RGPD) sans casser la chaîne |

## 3. Contenus et données métier

| Rubrique | Contenu |
|---|---|
| Finalité | À compléter par l'exploitant |
| Base légale | À compléter par l'exploitant |
| Catégories de données | Collections géographiques importées ou saisies ; peuvent contenir des données personnelles selon l'usage — à compléter par l'exploitant |
| Destinataires | Utilisateurs autorisés par `can()` (`core/app/sharing/authorization.py`) et la RLS PostGIS |
| Durée | À compléter par l'exploitant |
| Mesures | RLS par collection, masquage de champs sensibles (GAP-22), limites géographiques, export RGPD (`core/app/compliance/export.py`) |

## 4. Collecte publique (formulaires, collecte terrain)

| Rubrique | Contenu |
|---|---|
| Finalité | À compléter par l'exploitant |
| Base légale | À compléter par l'exploitant |
| Catégories de données | Champs du formulaire choisis par l'auteur, pièces jointes, géométrie |
| Destinataires | Propriétaires de la collection cible |
| Durée | À compléter par l'exploitant |
| Mesures | Preuve de travail exigée par défaut, limiteur de débit, idempotence (`core/app/collect/`, ADR 0029) |

## 5. Copilote IA

| Rubrique | Contenu |
|---|---|
| Finalité | Assistance à la création de cartes, apps et requêtes |
| Base légale | À compléter par l'exploitant |
| Catégories de données | Messages de l'utilisateur, extraits des données consultées par les outils du copilote, consommation de jetons (`core/app/copilot/models.py`) |
| Destinataires | Fournisseur LLM configuré (instance ou tenant) — sous-traitant ultérieur, voir [flux](flux-de-donnees.md) |
| Durée | Trace de consommation : à compléter par l'exploitant |
| Mesures | Hôte du fournisseur affiché à l'utilisateur (SEC-22), garde d'egress `CORE_LLM_EGRESS_ALLOWLIST`, quota par tenant, écritures confirmées par clic |

## 6. Notifications et e-mails

| Rubrique | Contenu |
|---|---|
| Finalité | Informer des fins de traitement, alertes et rapports planifiés |
| Base légale | À compléter par l'exploitant |
| Catégories de données | Destinataire, contenu de l'alerte ou du rapport |
| Destinataires | Utilisateurs et adresses saisies dans les canaux d'alerte ; serveur SMTP de l'exploitant |
| Durée | À compléter par l'exploitant |
| Mesures | Préférence de notification par utilisateur, SMTP en TLS, garde d'egress (`core/app/notifications/`, `core/app/alerts/`) |
