# gsllm : relire, examiner, contre-expertiser — design

Validé par Tanguy le 2026-12-30 (« option B », lot 2). Amende l'ADR 0041.

## Constat

Les audits tournants et le triage de gsllm prenaient l'essentiel des quotas gratuits et doublaient les agents d'audit
externes. Le journal d'un passage tenait en une ligne : impossible de savoir ce qui avait été lu, par qui, ni pourquoi un
passage n'avait rien donné. Rien ne mesurait la fiabilité d'un modèle avant de lui faire confiance.

## Décisions

1. **Arrêter** les audits et triages automatiques ; garder la relecture des commits de `dev` et des PR.
2. **Compte rendu lisible** à chaque passage : branche, commit relu, version de l'outil, fichiers, modèles, constats,
   pannes et raisons. Tout texte de modèle, de fournisseur ou d'issue est neutralisé.
3. **Examen** de 30 cas (15 vrais, 15 faux) annotés à la lecture du code. Admission : ≥ 24, dont ≥ 12 de chaque côté.
   Les deux versions d'un même cas (avant/après correctif) ne sont jamais dans le même lot.
4. **Catalogues** : signaler les modèles gratuits apparus ou disparus, ne rien activer.
5. **Contre-expertise** par un modèle admis : les issues `[Audit]` une par une, avec le code de `main`, sans rien publier.

## Contraintes

- Aucun changement de workflow : le planificateur lit le YAML de `main` et le code de `dev`. Options gardées.
- L'état tient dans les 5 fichiers existants (`coverage.json`, clés `exam|`, `refute|`, `catalog|`).
- L'examen, la contre-expertise et les catalogues passent après les relectures, dans ce que la journée peut céder ; une
  erreur de leur part est écrite dans le compte rendu et n'efface aucune relecture.
- La clé d'un fournisseur désactivé n'est jamais envoyée : son catalogue public est lu anonymement ou pas du tout.

## Hors périmètre

Nouveaux types d'audit, déduplication sémantique, AI Horde. Définitivement : lecture du dépôt privé des journaux d'agents.
