# Kit de conformité GeoStudio

> **Modèle fourni par GeoStudio — À compléter par l'exploitant ; ne constitue pas un avis juridique.**

Ce kit aide l'organisation qui exploite une instance GeoStudio à produire ses documents
RGPD et d'homologation de sécurité. Il décrit ce que **le logiciel** fait (avec la preuve
dans le code), et laisse en cases « À compléter par l'exploitant » ce qui dépend de son
contexte : finalités, bases légales, hébergement, durées de conservation.

## Partage des responsabilités (D12)

| Acteur | Responsable de |
|---|---|
| **Logiciel GeoStudio** | Mesures techniques intégrées : autorisation unique `can()`, RLS PostGIS, masquage de champs, journal d'audit scellé, coffre de secrets chiffré, gardes d'egress, purge et export RGPD. |
| **Hébergeur** | Sécurité physique et d'infrastructure, qualification éventuelle (SecNumCloud, HDS), sauvegardes hors site, réseau. |
| **Exploitant** (responsable de traitement ou sous-traitant) | Configuration de l'instance, choix des services tiers (LLM, géocodage, fonds de carte), registre, AIPD, contrats, information des personnes. |

## Documents

1. [Registre des traitements (art. 30 RGPD)](registre-traitements.md)
2. [Modèle d'AIPD (trame CNIL)](aipd-modele.md)
3. [Clauses de sous-traitance (art. 28 RGPD)](clauses-sous-traitance-art28.md)
4. [Dossier d'homologation RGS (EBIOS RM léger)](homologation-rgs.md)
5. [Carte des flux de données sortants](flux-de-donnees.md) — dont le **mode souverain**

## Références

- [`SECURITY.md`](https://github.com/tlenenao/geostudio/blob/main/SECURITY.md) — politique de sécurité et limites assumées.
- [ADR 0015 — tombstone RGPD](../adr/0015-tombstone-rgpd-statu-quo.md)
- [ADR 0029 — collecte terrain hors ligne](../adr/0029-collecte-terrain-hors-ligne.md)
- [Modèle de menace](../securite/modele-de-menace.md) et [matrice ASVS 5.0 L2](../securite/asvs-l2.md)
