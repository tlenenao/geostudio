# Revue finale de branche : analyse spatiale liée à la carte (2026-12-25)

Aucun bloquant établi. À corriger avant la fusion dans `dev` (I1 à I6), le reste à trancher.

- [x] **I1** clé primaire texte : `geojson-vt` change l'identifiant (`01001` devient `1001`, `2A004` devient `2`), sélection
  fausse (`shell/src/map/mapSelection.ts`, `makeFeatureClickHandler`). Porter la clé brute dans les propriétés.
- [x] **I2** `runAnalysis` garde le délai client de 15 s (`shell/src/api/domains/analysis.ts`) : aperçu coupé avant les 30 s du
  cœur, collection créée en double après un second clic.
- [x] **I3** `/analysis` hors du budget d'appels (`_ANALYTICS_RE`) et des créneaux par tenant (`_tenant_slot`).
- [x] **I4** `nearest` : durée de la voie collection bornée à 300 s, aperçu à 30 s ; pas de plafond de paires, qui refuserait des
  runs de pipeline légitimes.
- [x] **I5** widget Analyse : paramètres modifiés après l'aperçu, « Enregistrer » crée autre chose que ce qui est affiché.
- [x] **I6** une source « Analyse » ignore l'entité cliquée sur la carte de sa source d'entrée (`analyticsPatch.ts`).
- [x] **M1** résultat laissé sur la carte au démontage du widget (onglet, modale).
- [x] **M2** « Analyser toute la collection » laisse la sélection sur la carte : voulu, « Effacer la sélection » la retire.
- [x] **M3** sélection conservée quand un filtre masque ses entités : voulu, le nombre choisi reste affiché.
- [x] **M4** `generatedPropsPanel.tsx` ne résout pas les collections d'une source « Analyse ».
- [x] **M5** `AnalysisSourceFields` : saisie périmée après annuler/rétablir.
- [x] **M6** l'intervalle de rafraîchissement de l'entrée n'est pas hérité.
- [x] **M7** Maj+glisser ne zoomait plus : sélection réservée aux cartes dont `selectionChanged` est câblé.
- [x] Plafonds à documenter dans `docs/guides/limites-et-validation.md`.
- [x] **Trouvé ensuite** une sélection de plus de 4 096 caractères rendait `500` : `inline_where` revalidait les filtres avec la
  borne ordinaire des corps de requête.

Clos le 2026-12-26 : suites et couverture rejouées en CI (`dev` 7e503ac0b), bilan régénéré, essai dans un navigateur sur une
vraie pile OIDC. Cet essai a trouvé un message technique (« has no data yet ») sur une collection pas encore répliquée ;
il est gardé par le parcours nocturne `shell/e2e/journeys/j05/analysis-map.spec.ts`.
