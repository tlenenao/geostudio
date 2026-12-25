# Revue finale de branche : analyse spatiale liée à la carte (2026-12-25)

Aucun bloquant établi. À corriger avant la fusion dans `dev` (I1 à I6), le reste à trancher.

- [ ] **I1** clé primaire texte : `geojson-vt` change l'identifiant (`01001` devient `1001`, `2A004` devient `2`), sélection
  fausse (`shell/src/map/mapSelection.ts`, `makeFeatureClickHandler`). Porter la clé brute dans les propriétés.
- [ ] **I2** `runAnalysis` garde le délai client de 15 s (`shell/src/api/domains/analysis.ts`) : aperçu coupé avant les 30 s du
  cœur, collection créée en double après un second clic.
- [ ] **I3** `/analysis` hors du budget d'appels (`_ANALYTICS_RE`) et des créneaux par tenant (`_tenant_slot`).
- [ ] **I4** `nearest` : borner le nombre de paires candidates et la durée de la voie collection.
- [ ] **I5** widget Analyse : paramètres modifiés après l'aperçu, « Enregistrer » crée autre chose que ce qui est affiché.
- [ ] **I6** une source « Analyse » ignore l'entité cliquée sur la carte de sa source d'entrée (`analyticsPatch.ts`).
- [ ] **M1** résultat laissé sur la carte au démontage du widget (onglet, modale).
- [ ] **M2** « Analyser toute la collection » laisse la sélection sur la carte.
- [ ] **M3** sélection conservée quand un filtre masque ses entités.
- [ ] **M4** `generatedPropsPanel.tsx` ne résout pas les collections d'une source « Analyse ».
- [ ] **M5** `AnalysisSourceFields` : saisie périmée après annuler/rétablir.
- [ ] **M6** l'intervalle de rafraîchissement de l'entrée n'est pas hérité.
- [x] **M7** Maj+glisser ne zoomait plus : sélection réservée aux cartes dont `selectionChanged` est câblé.
- [ ] Plafonds à documenter dans `docs/guides/limites-et-validation.md`.

Reste aussi : suite complète du cœur avec couverture, bilan des fonctionnalités régénéré, export autoporté, suite Playwright complète
rejouée, essai dans un navigateur sur une vraie installation.
