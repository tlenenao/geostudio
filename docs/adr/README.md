# Architecture Decision Records (ADR)

Ce dossier consigne les décisions d'architecture qui contraignent durablement
le code de GeoStudio — le pendant, au niveau du code, des arbitrages `Axx` de
`docs/vision/2026-07-04-feuille-de-route-geostudio.md` §7-8 et des
« Décisions figées » de `CLAUDE.md`. Une décision qui mérite un ADR est une
décision qu'on ne veut pas re-débattre à chaque session — si elle doit
changer, un nouvel ADR la remplace explicitement (voir « Statut » ci-dessous),
il ne modifie jamais un ADR existant en silence.

## Format (MADR-lite)

Un fichier par décision : `docs/adr/NNNN-titre-court.md`, avec :

- Un en-tête `Statut: acceptée` ou `Statut: remplacée par ADR-xxxx`.
- Une ligne `Source :` pointant vers l'arbitrage `Axx` du document vision
  d'origine (ou vers `CLAUDE.md` « Décisions figées » quand aucun `Axx` dédié
  n'existe) — traçabilité vers le tableau complet options/avantages/
  inconvénients, jamais dupliqué ici.
- `## Contexte` — résumé de 3-6 lignes du problème, pas une reformulation du
  tableau source.
- `## Décision` — l'option retenue, en une phrase.
- `## Conséquences` — ce que ce choix implique concrètement pour le code.

## Quand écrire un ADR

Toute décision qui contraint durablement l'architecture et qu'on ne veut pas
re-débattre — pas chaque choix d'implémentation. Les 35+ arbitrages `Axx` du
document vision ne sont pas tous dupliqués ici : ce dossier n'en retient
qu'un sous-ensemble représentatif des décisions les plus fondamentales et les
plus susceptibles d'être re-débattues sans ce filet. Le document vision reste
la référence complète pour tout arbitrage non repris ici.

## Comment proposer un ADR

Une pull request normale (cf. `CONTRIBUTING.md`) qui ajoute un fichier
`docs/adr/NNNN-titre-court.md` suivant le format ci-dessus, et met à jour le
tableau ci-dessous. Aucun outillage automatisé (pas de générateur de numéro,
pas de lint de format) — un seul committer humain à ce stade ne justifie pas
plus.

## Index

| N° | Titre | Statut | Source |
|---|---|---|---|
| [0001](0001-moteur-autorisation-can.md) | Moteur d'autorisation maison + `can()` unique | acceptée | A1 |
| [0002](0002-groupes-geres-par-le-coeur.md) | Groupes gérés par le cœur, pas par Keycloak | acceptée | A2 |
| [0003](0003-rls-postgis-differee.md) | RLS PostGIS différée à SP-3, données métier seulement | acceptée | A3 |
| [0004](0004-ogc-api-features-ecriture.md) | OGC API Features comme API d'écriture | acceptée | A4 |
| [0005](0005-procrastinate-file-jobs.md) | procrastinate comme file de jobs | acceptée | A5 |
| [0006](0006-cel-langage-expressions.md) | CEL comme langage d'expressions | acceptée | A8 |
| [0007](0007-web-components-lit-sdk.md) | Web Components (Lit) comme technique de SDK | acceptée | A10 |
| [0008](0008-structure-depot-core.md) | Structure du dépôt / module `core/` | acceptée | A14 |
| [0009](0009-tenant-id-audit-log-partout.md) | `tenant_id`+`audit_log` sur toute table dès la première migration | acceptée | CLAUDE.md « Décisions figées » |
| [0010](0010-client-ts-genere-openapi.md) | Client TS généré depuis l'OpenAPI du cœur | acceptée | A11 |
| [0011](0011-sortie-geonode-superset-redis.md) | Sortie de GeoNode/Superset/Redis, jalon M1 | acceptée | CLAUDE.md « Décisions figées » |
| [0012](0012-positionnement-connecteurs.md) | Positionnement des connecteurs : entrepôts/SQL/objet d'abord, le reste à la demande | acceptée | Q2 (2026-09-15), REV-123 |
| [0013](0013-script-src-extensions-origines-declarees.md) | `script-src` : origines des extensions déclarées (table `extensions`) | acceptée avec limite assumée | Spec clôture 38 REV, arbitrage 166 ; REV-166 |
| [0014](0014-supply-chain-cosign-digests.md) | Chaîne d'approvisionnement : cosign keyless, SBOM, digests | acceptée | Spec clôture 38 REV, arbitrage 281 b ; REV-281 |
| [0015](0015-tombstone-rgpd-statu-quo.md) | Tombstone RGPD : statu quo (conditionnel DPO) | conditionnelle (avis écrit du DPO requis) | Spec clôture 38 REV, arbitrage 272 a ; REV-272 |
| [0016](0016-cles-api-service.md) | Clés d'API de service : secret machine, identité du créateur, porte `can()` unique | acceptée | ARC-06 |
| [0017](0017-soumission-publique-moderee.md) | Soumission publique anonyme : écriture `pending` seulement, derrière un jeton | acceptée | ARC-10 |
| [0018](0018-ows-wfs-par-le-coeur.md) | OWS (WFS 2.0, OGC API Tiles) servis par le cœur, sans sidecar GPL | acceptée | ARC-11 |
| [0019](0019-borne-ha-documentee.md) | HA : borne de la Vague 1, puis HA multi-réplicas livrée (limiteur partagé, élection CDC, verrou de migration) | acceptée | ARC-18/19/32 |
| [0020](0020-rendu-wms-wmts-interne.md) | WMS/WMTS : renderer interne du cœur, sans sidecar GPL | acceptée | ARC-20 |
| [0021](0021-relations-entre-collections.md) | Relations entre collections : clé étrangère logique déclarée | acceptée | ARC-21 |
| [0022](0022-groupes-externes-alimentes-par-claims.md) | Groupes externes : appartenance alimentée par les claims | acceptée | ARC-24 |
| [0024](0024-raster-cog-proxy-titiler-authentifie.md) | Raster : COG seul, proxy TiTiler authentifié par `can()` | acceptée | ARC-33 |
| [0025](0025-routage-valhalla-service-externe.md) | Routage/isochrones : Valhalla (MIT) en service externe | acceptée | ARC-34 |
| [0026](0026-temps-reel-sse-lecture-seule.md) | Temps réel : une seule voie, SSE en lecture seule (premier cas : widget en direct) | acceptée | REV-114, ARC-35, Z07 |
| [0027](0027-webhooks-sortants-et-declencheurs.md) | Webhooks sortants et déclencheurs fichier/S3 : outbox transactionnelle | acceptée | rang 6 FME |
| [0028](0028-fermeture-fme-statuts-terminaux.md) | Fermeture de la matrice FME : statuts terminaux, secrets OAuth2/MongoDB, writers externes non rejoués | acceptée | Fermeture FME |
| [0029](0029-collecte-terrain-hors-ligne.md) | Collecte de terrain hors-ligne : file locale idempotente et PWA en liste blanche | acceptée | L8 (AUD-004/070/071) |
| [0030](0030-stabilite-et-depreciation-du-contrat.md) | Stabilité et dépréciation du contrat public (REST, MCP, documents, webhooks, env) | acceptée | CORE-16, GEO-03 |
| [0031](0031-sdk-ouvert-sandbox-iframe.md) | SDK d'extensions ouvert aux tiers : sandbox iframe, mode de confiance réservé à l'opérateur | acceptée (remplacée en partie par 0042) | D6, GEO-20, SEC-09 |
| [0032](0032-perimetre-ogc-1-0.md) | Périmètre OGC 1.0 : on n'annonce que ce qui est vérifié | acceptée | couloir v0.6-I |
| [0033](0033-standards-ogc-en-lecture-par-defaut.md) | Standards OGC en lecture actifs par défaut | acceptée | GEO-11 |
| [0036](0036-rebasage-alembic-sur-v0-2-0.md) | Rebasage Alembic sur le schéma de v0.2.0 (`0163`) : instantané prouvé en 1.0, révision de base reportée | proposée | CORE-24, D-L1 ; REV-532 |
| [0037](0037-perimetre-multi-tenant-une-instance-un-tenant.md) | Périmètre multi-tenant : une instance = un tenant | acceptée | issue #277, D1 |
| [0038](0038-menace-donnees-collecte-hors-ligne.md) | Menace sur les données de collecte hors ligne | acceptée | issue #278, ADR 0029 |
| [0039](0039-politique-qualification-ops-pipeline.md) | Politique de qualification des opérations de pipeline | acceptée | issue #279, DATA-08 |
| [0040](0040-ui-generative-et-plateforme-de-composants.md) | UI générative et plateforme de composants : cadrage | acceptée | issues #281, #283 |
| [0041](0041-pile-llm-gsllm.md) | Pile LLM gsllm : automatisation à quotas gratuits, adverse et cloisonnée | acceptée | plan gsllm |
| [0042](0042-manifeste-de-composant-v2.md) | Manifeste de composant v2 (plateforme universelle, voie C0) ; remplace en partie l'ADR 0031 | acceptée | ADR 0040, issue #283 |
| [0043](0043-ui-generative-ephemere.md) | UI générative éphémère : sous-ensemble d'AppConfig rendu dans le chat (voie C1) | acceptée | ADR 0040, issue #281 |
| [0044](0044-contrat-api-securite-et-erreurs-rfc7807.md) | Contrat d'API : sécurité par opération et erreurs RFC 7807 dans l'OpenAPI | acceptée | issues #312, #310 |
| [0045](0045-analyse-antivirus-clamav-optionnelle.md) | Analyse antivirus des téléversements : ClamAV optionnel en service séparé | acceptée | REV-451 |
| [0046](0046-wfs-t-hors-perimetre.md) | WFS transactionnel (WFS-T) hors périmètre : une seule voie d'écriture, OGC API Features Part 4 | acceptée | plan post-nuit, I05 |
| [0047](0047-registre-local-et-signature-des-extensions.md) | Registre local d'extensions et signature des manifestes tiers | acceptée (2026-12-24) | ADR 0042 § 8, P09 |

Le numéro 0023 est réservé (ARC-31 hors ligne, cf. ADR 0028 ; 0026 = ARC-35, temps réel), 0034 et
0035 n'ont pas d'ADR : ne pas les réutiliser sans vérifier.
