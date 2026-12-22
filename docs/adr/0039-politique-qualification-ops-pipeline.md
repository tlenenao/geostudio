# ADR 0039 — Politique de qualification des opérations de pipeline (proposition)

- Statut : **acceptée** (2026-12-22, Tanguy) : option B retenue (politique écrite, preuve de run réel exigée, sans nouvel outil).
- Source : issue #279 ; ADR 0028 ; tableau et constats : `docs/revue/2026-12-22-qualification-ops-pipeline.md`.
- Cette proposition ne ferme pas l'issue : référence `Refs #279`.

## Contexte

L'issue demande de classer les 32 opérations « expérimentales » en qualifiée / expérimentale / retirée.
Le code a déjà fait ce classement : 16 sont supprimées (`REMOVED_OPS`, `contracts.py:895`), 16 sont
« graduées » et `EXPERIMENTAL_OPS` est vide (`contracts.py:713`, verrou `test_pipeline_catalog_v1.py:7`).
Ce qui manque est la **preuve** : `connectors-real.yml` n'a jamais tourné sur un runner (REV-485), et le
mécanisme « expérimental » est conservé sans contenu, sans règle écrite pour une opération future.

## Options

**A. Statu quo.** Mécanisme vide conservé, graduation implicite. Risque : une opération future entre
« qualifiée » sans règle, et les 16 restent sans preuve.

**B. Politique écrite + preuve exigée (recommandée).** Règle : une opération qui parle à un service tiers
n'est exposée par défaut qu'avec (1) un test dédié dans `core/tests/realservice/` contre le vrai service
conteneurisé, (2) un run vert de `connectors-real.yml` de moins de 90 jours consigné (URL) dans la
documentation, (3) nettoyage de ses ressources. À défaut, elle entre dans `EXPERIMENTAL_OPS`
(masquée, refusée à l'écriture et à l'exécution, flag opérateur) ; si aucun besoin n'apparaît en deux
versions mineures, elle est retirée (`REMOVED_OPS`, avec remplacement). Le test
`test_no_experimental_op_in_1_0` reste le verrou de la 1.0 ; un test miroir vérifie que chaque opération
tierce du catalogue figure dans un fichier `realservice`.

**C. Retirer aussi le mécanisme.** Supprimer le flag et les champs `experimental` : simplifie, mais casse
le contrat d'API publié (ADR 0030) et supprime la voie d'entrée progressive des futures opérations.

## Recommandation

**B**, sans nouvel outil. Séquence : (1) jouer `connectors-real` et consigner les URLs (action
propriétaire) ; (2) tests prioritaires : mssql/oracle, `writer.email`, `reader.wfs` via le graphe,
`transform.isochrone`, GCS/Azure Blob (ou restreindre la doc à S3) ; (3) ajouter le test miroir.

## Conséquences

- Les 16 opérations restent exposées ; si le run réel échoue pour l'une d'elles, elle repasse dans
  `EXPERIMENTAL_OPS` (changement d'une ligne, sans migration) le temps du correctif.
- La documentation et le catalogue précisent les dépendances externes et la date de la dernière preuve.
- Les entrées historiques du CHANGELOG (v0.2, « 32 opérations ») ne sont pas réécrites.

## Critère de clôture de #279

Tanguy valide B (ou autre). L'issue est fermée quand : le tableau est à jour (fait par le document de
revue), chaque opération qualifiée a une URL de run vert récent consignée, les écarts 2 et 3 du document de
revue sont soit comblés soit actés comme limites documentées.
