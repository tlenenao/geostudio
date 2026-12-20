# GeoStudio — Plan d’exécution du nouvel agent
## Fiabilisation complète du runtime reviewer multi-agents P2

- **Dépôt :** https://github.com/tlenenao/geostudio
- **Branche exclusive :** `agent/runtime-reliability-p0-p1`
- **HEAD de départ vérifié :** `9e3c94fa5f55087a273bec30a8bcad8288399b9e`
- **Registre opérationnel obligatoire :** [P2_RUNTIME_FAILURE_REGISTER.md](P2_RUNTIME_FAILURE_REGISTER.md)
- **Mode :** investigation → diagnostic → planification technique → implémentation → tests → revue finale → commits → push → vérification.
- **Objectif :** rendre le runtime reviewer fiable, traçable et qualifiable, sans jamais confondre découverte de modèles, disponibilité théorique, dispatch, réponse HTTP et verdict reviewer accepté.

> **Instruction au nouvel agent :** tu es responsable de mener le chantier jusqu’à un état techniquement démontré. Ne te contente pas d’un audit ou d’une liste de recommandations. Après avoir établi l’état réel du code, implémente les correctifs réalisables, ajoute les tests de non-régression, mets à jour le registre et pousse les commits sur la branche autorisée. N’annonce jamais GO production sans les preuves exigées dans ce plan.

---

## 1. Mandat et contraintes non négociables

### 1.1 Périmètre

Le chantier porte sur le runtime de revue multi-agents P2, en particulier :

- sélection et indépendance des reviewers ;
- réservation, consommation, settlement et libération des quotas ;
- orchestration des spécialistes et des reviewers ;
- fallback multi-fournisseurs et gestion des erreurs ;
- validation du contrat et détection des réponses incomplètes ;
- persistance de l’état de mission et des compteurs ;
- traçabilité des tentatives et diagnostic des routes ;
- rapports de mission, workflows CI/live et conservation des preuves ;
- documentation et registre des incidents.

Les fichiers déjà identifiés comme surfaces sensibles sont notamment :

- `scripts/free_only_gateway.py`
- `scripts/repo_orchestrator.py`
- `scripts/provider_catalog.py`
- `scripts/quota_scheduler.py`
- `scripts/mission_state.py`
- les profils/prompts et schémas reviewer ;
- les scripts de qualification et workflows P2 ;
- `docs/engineering/P2_RUNTIME_FAILURE_REGISTER.md`
- `docs/engineering/repo-reviewer-multi-agent-runtime.md`

Cette liste est un point de départ, pas une limite : suivre les appels et les flux de données réels avant de conclure.

### 1.2 Contraintes fournisseurs et budget

1. **Budget d’inférence : 0 $.** N’utiliser que des offres dont la gratuité réelle est démontrée pour le compte, le modèle et la période concernés.
2. **Cerebras est définitivement exclu** de GeoStudio. Ne pas le rechercher, le proposer, le configurer ou le réintroduire, sauf révocation explicite du propriétaire.
3. **Kilo reste désactivé** tant que l’éligibilité gratuite effective, les conditions du compte et les quotas n’ont pas été vérifiés explicitement.
4. Une clé API, un modèle découvert, une réponse HTTP ou une inscription sans carte ne prouvent pas que l’inférence est gratuite.
5. Vérifier les conditions de traitement des données, les consentements nécessaires, les limites RPM/TPM/RPD/TPD et les fenêtres de réinitialisation.
6. Ne jamais utiliser de crédit payant, d’essai susceptible de facturer, ni de route dont le coût nul n’est pas établi.
7. Ne jamais exposer ou committer de secret. Ne pas imprimer les clés dans les diagnostics.

### 1.3 Gouvernance Git et exécutions

- Travailler exclusivement sur `agent/runtime-reliability-p0-p1`.
- Ne pas pousser sur `main`, ne pas créer de branche parallèle et ne pas réécrire l’historique.
- Vérifier le HEAD distant avant chaque série de modifications et avant chaque push.
- Ne pas ajouter de déclencheur `push` pour lancer une mission live.
- Les tests CI doivent rester sans inférence réelle par défaut.
- Toute mission live doit être manuelle, explicitement autorisée, bornée et identifiable.
- Ne pas consommer de quotas réels pour un smoke test improvisé. Préparer d’abord le code, les tests et le dossier de qualification.
- En cas d’absence d’autorisation ou d’outil de déclenchement manuel, arrêter avant l’appel live et fournir les instructions exactes pour le lancement contrôlé.

---

## 2. Sources de vérité et méthode d’audit

Lire intégralement, dans cet ordre :

1. `CLAUDE.md` ;
2. `docs/engineering/P2_RUNTIME_FAILURE_REGISTER.md` ;
3. `docs/engineering/repo-reviewer-multi-agent-runtime.md` ;
4. les workflows et scripts de mission P2 ;
5. le code effectivement exécuté et les tests correspondants ;
6. les rapports et artefacts GitHub Actions historiques.

**Le code et les preuves d’exécution priment sur les récits documentaires.** Toute affirmation du registre doit être revalidée contre le HEAD actuel. Un point peut être déjà corrigé, partiellement corrigé, non reproductible ou toujours ouvert : documenter précisément son état au lieu de supposer.

Pour chaque problème, établir une chaîne de preuve :

- fichier et fonction concernés ;
- chemin d’appel réel ;
- comportement observé ;
- scénario de reproduction ;
- test qui échoue avant correctif ;
- correctif ;
- test qui passe après correctif ;
- limites restantes et preuve live éventuelle.

Distinguer explicitement : **confirmé**, **hypothèse**, **non reproduit**, **corrigé en code**, **couvert par test**, **validé en réel**.

---

## 3. Phase 0 — Reprise propre et état des lieux

### Actions

1. Vérifier dépôt, branche, HEAD local/distant, état du working tree et derniers commits.
2. Confirmer que le workflow de mission live est toujours déclenché manuellement uniquement.
3. Lire les consignes et le registre sans les modifier au préalable.
4. Cartographier les points d’entrée de l’orchestrateur, les rôles, les profils, les fournisseurs, les routes, les quotas, les réservations et les rapports.
5. Reconstituer le flux complet d’un finding :
   - production par un spécialiste ;
   - normalisation et consolidation ;
   - attribution de l’origine fournisseur/modèle ;
   - sélection du reviewer ;
   - réservation ;
   - dispatch ;
   - parsing et validation ;
   - acceptation ou rejet ;
   - settlement/release ;
   - écriture dans le rapport et calcul de couverture.
6. Identifier ce qui a déjà été implémenté depuis les incidents initiaux : identifiants de tentative, événements de dispatch, pool de quotas dimensionné par rôle, exclusions d’origine et compatibilité des gateways de test.
7. Exécuter d’abord les tests ciblés existants, puis la suite CI pertinente, sans appels d’inférence.

### Livrable

Un état de départ concis dans le registre : HEAD examiné, commandes/tests exécutés, éléments confirmés, éléments déjà corrigés et écarts entre le registre et le code.

**Gate 0 :** aucun correctif ne commence tant que le chemin d’exécution et le modèle de données des quotas ne sont pas compris.

---

## 4. Phase 1 — Audit historique P2.1 à P2.7 (OPEN-016)

Cette phase doit combler la réserve historique du registre. L’inventaire actuel ne doit pas être qualifié d’historiquement exhaustif avant ce dépouillement.

### Actions

1. Lister les runs GitHub Actions associés aux workflows P2, en couvrant P2.1 à P2.7.
2. Pour chaque run pertinent, relever :
   - identifiant, date, workflow, événement déclencheur ;
   - commit testé ;
   - conclusion et jobs ;
   - artefacts disponibles et rapports de mission ;
   - nombre de spécialistes, findings bruts/consolidés ;
   - reviewers ciblés, dispatchés, acceptés et confrontations ;
   - fournisseurs/modèles utilisés ;
   - appels, tokens, erreurs, délais et motifs de fallback.
3. Consulter les logs et artefacts lorsqu’ils existent. Ne pas déduire une cause d’un simple résumé de workflow.
4. Comparer les incidents entre runs et regrouper uniquement ceux qui ont la même cause démontrée.
5. Créer une entrée distincte pour chaque incident non déjà enregistré.
6. Identifier les runs manquants, artefacts expirés et limites de preuve.
7. Vérifier les commits ayant modifié les workflows et les déclencheurs, notamment la restauration du mode manuel.

### Livrable

Une chronologie P2.1–P2.7 et un registre d’incidents complété, avec liens vers les runs et commits. Pour les preuves expirées, conserver les seules données déjà connues et signaler explicitement l’impossibilité de vérifier le détail.

**Gate 1 :** OPEN-016 ne peut être fermé que lorsque la période historique a été examinée de manière traçable et que les lacunes restantes sont explicitement qualifiées.

---

## 5. Phase 2 — Correctifs P0 : indépendance et capacité reviewer

Traiter les points OPEN-001, OPEN-002, OPEN-006 et OPEN-009.

### 5.1 Indépendance réelle

- L’indépendance s’évalue au minimum au niveau **fournisseur ET modèle**.
- Un autre modèle du même fournisseur n’est jamais un reviewer indépendant.
- Conserver l’origine fournisseur/modèle de chaque finding consolidé.
- Si plusieurs findings d’origines différentes sont regroupés, préserver leur provenance individuelle ; ne pas réduire abusivement les origines à un fournisseur unique.
- Déterminer les routes viables pour chaque finding ou groupe de findings selon une règle d’indépendance explicite.
- Exclure les routes dont l’éligibilité gratuite ou le consentement n’est pas prouvé.

### 5.2 Capacité et quotas

- Dimensionner le besoin reviewer à partir du rôle, du prompt, de la sortie maximale, des marges et de la deadline.
- Réserver la capacité reviewer avant de distribuer aux spécialistes le budget qui pourrait la consommer.
- Distinguer quota journalier, fenêtre glissante, RPM, TPM, capacité simultanée et réservations actives.
- Recalculer la capacité au moment réel du dispatch, pas seulement au démarrage de la mission.
- Rendre atomiques ou correctement synchronisées les opérations de réservation et de consommation.
- Définir sans ambiguïté les transitions de réservation : créée, confirmée, consommée, réglée, libérée, expirée ou échouée.
- Garantir qu’une exception, un timeout ou une réponse ambiguë ne laisse pas une réservation fantôme ni ne libère un quota déjà consommé.
- Ne jamais faire passer une capacité théorique ou une réservation de sonde encore active pour une capacité disponible.

### 5.3 Échec propre si aucun reviewer n’est disponible

Si aucun reviewer indépendant et suffisamment dimensionné n’est disponible :

- ne pas lancer de reviewer non indépendant ;
- ne pas compter la mission comme complète ;
- fournir les motifs d’exclusion par route ;
- distinguer « aucune route éligible », « quota insuffisant », « origine exclue », « deadline incompatible », « consentement absent » et « fournisseur indisponible » ;
- produire un état de mission partiel explicite et exploitable.

### Tests obligatoires

- origines mono-fournisseur et multi-fournisseurs ;
- exclusion du fournisseur et du modèle d’origine ;
- findings consolidés avec provenance multiple ;
- pool vide ;
- capacité juste suffisante et juste insuffisante ;
- réservation reviewer protégée contre la consommation des spécialistes ;
- deux dispatchs concurrents sur le même quota ;
- expiration, release, settlement et exception à chaque transition ;
- recalcul après consommation de quota ;
- deadline incompatible ;
- absence de route gratuite indépendante.

**Gate 2 :** les tests doivent prouver qu’aucun reviewer non indépendant n’est accepté et que la réserve reviewer ne peut pas être consommée par les spécialistes.

---

## 6. Phase 3 — Correctifs P0 : contrat, troncature et fallback

Traiter OPEN-003, OPEN-004 et OPEN-005.

### 6.1 Contrat reviewer strict

Définir un contrat canonique et le valider à la frontière du gateway, avant toute acceptation :

- JSON parseable ;
- champs obligatoires présents ;
- types et valeurs autorisés ;
- identifiants de findings connus ;
- verdicts autorisés ;
- justification exploitable ;
- aucune référence inventée à un finding ;
- cohérence entre verdict, findings et statut global.

Une réponse HTTP 200 n’est pas une réussite. Une réponse parseable mais sémantiquement invalide n’est pas une réussite. Une réponse partielle ne compte jamais dans la couverture.

### 6.2 Troncature et sorties incomplètes

- Inspecter les métadonnées de fin de génération du fournisseur.
- Détecter explicitement `finish_reason=length` et les équivalents.
- Rejeter toute réponse tronquée, même si le JSON semble parseable.
- Ajuster la taille des prompts et le budget de sortie à partir du contrat et du nombre de findings.
- Ne pas réduire silencieusement le contenu demandé au point de perdre la couverture.
- Définir une stratégie de fallback indépendante, uniquement après recalcul de son éligibilité et de sa capacité.

### 6.3 Fallback et erreurs fournisseur

- Gérer 429 en respectant `Retry-After` lorsqu’il est fourni.
- Distinguer rate limit, quota épuisé, erreur temporaire, erreur d’authentification, indisponibilité, timeout et réponse invalide.
- Appliquer backoff borné et nombre maximal de tentatives.
- Éviter les boucles et les retries qui doublonnent les consommations.
- Ne pas retenter immédiatement une route dont le quota ou la fenêtre ne permet pas de succès.
- Après un échec, recalculer la route de secours selon origine, modèle, capacité, quotas et deadline.
- Préserver l’identifiant logique du travail et créer un identifiant unique par tentative.
- Traiter le cas où le fournisseur a peut-être consommé la requête mais où le client n’a pas reçu la réponse : état ambigu, pas de remboursement arbitraire du quota.

### Tests obligatoires

- `findings_missing` ;
- champs manquants ou mauvais types ;
- verdict interdit ;
- finding inconnu ;
- réponse vide ;
- JSON invalide ;
- refus explicite ;
- réponse tronquée avec JSON invalide et avec JSON apparemment valide ;
- HTTP 429 avec et sans `Retry-After` ;
- 5xx, timeout, erreur réseau et réponse perdue après dispatch ;
- fallback indépendant disponible ;
- fallback non indépendant ;
- fallback sans quota ;
- deadline dépassée ;
- retry idempotent et limite de tentatives atteinte.

**Gate 3 :** aucune réponse incomplète ou hors contrat ne peut être comptée comme verdict ; tout fallback doit être borné et justifié.

---

## 7. Phase 4 — Traçabilité, état durable et diagnostics

Traiter OPEN-008, OPEN-011, OPEN-012 et OPEN-015.

### 7.1 Événements de tentative

Chaque tentative doit exposer un cycle cohérent, corrélé par identifiant stable :

1. sélection de route ;
2. motif de sélection ;
3. réservation créée/confirmée ;
4. dispatch commencé ;
5. réponse reçue ou erreur ;
6. validation du contrat ;
7. acceptation ou rejet ;
8. settlement ou release ;
9. résultat final de la tâche.

Une tentative dispatchée puis rejetée ne doit jamais être comptée comme dispatch réussi ou reviewer accepté. Les événements doivent permettre de reconstituer les tentatives et leurs transitions sans ambiguïté.

### 7.2 Diagnostic des routes

Pour chaque route candidate ou rejetée, produire une raison structurée et non secrète :

- fournisseur et modèle ;
- rôle demandé ;
- origine exclue ;
- éligibilité free-tier et preuve/état de vérification ;
- consentement ;
- capacité estimée et capacité restante ;
- quotas applicables et fenêtre de reset ;
- réservations actives ;
- deadline et budget requis ;
- état de santé ;
- raison finale d’acceptation ou d’exclusion.

Ne pas publier de secrets, en-têtes d’authentification ni données sensibles.

### 7.3 Persistance CI

Auditer précisément la persistance SQLite ou autre stockage de :

- compteurs et fenêtres de quota ;
- réservations ;
- états de mission ;
- journal d’événements ;
- résultats et tentatives.

Vérifier le transfert entre jobs/runners, les chemins d’artefacts, les opérations de restauration, les écritures concurrentes et les cas de reprise. Un runner éphémère ne doit pas remettre les compteurs à zéro et autoriser un dépassement.

Si une persistance inter-jobs ne peut pas être garantie, faire échouer explicitement la mission ou utiliser un mécanisme durable vérifiable ; ne jamais présenter une mémoire locale au runner comme un quota global.

### 7.4 Conservation des preuves

Chaque run P2 doit produire un résumé durable, expurgé et versionné ou conservé comme artefact avec une politique adaptée. Le rapport doit conserver au minimum les identifiants, versions, événements, erreurs, métriques, résultats de couverture et fournisseurs/modèles, sans secrets.

**Gate 4 :** un run doit pouvoir être audité après coup et les quotas ne doivent pas être réinitialisables par un simple changement de runner.

---

## 8. Phase 5 — Éligibilité fournisseurs et documentation

Traiter OPEN-007, OPEN-010 et OPEN-013.

### Actions

1. Construire une matrice par fournisseur et modèle réellement utilisé.
2. Pour chaque entrée, documenter :
   - statut de clé (présente/absente, sans jamais afficher sa valeur) ;
   - statut de découverte catalogue ;
   - preuve d’éligibilité gratuite réelle ;
   - quotas et fenêtres ;
   - limites de contexte et sortie ;
   - conditions de données et consentement ;
   - rôles autorisés ;
   - motifs d’exclusion.
3. Distinguer les états « découvert », « authentifié », « test de connectivité réussi », « free-tier vérifié », « capacité actuelle suffisante » et « utilisé avec succès ».
4. Réconcilier la documentation runtime avec le code et les résultats des runs.
5. Vérifier particulièrement les affirmations historiques concernant Groq, Cloudflare, Gemini, OpenRouter et NVIDIA.
6. Ne pas activer un fournisseur dont les conditions gratuites ou les consentements ne sont pas établis.
7. Maintenir Kilo désactivé tant que ses conditions ne sont pas prouvées ; ne pas réintroduire Cerebras.

**Gate 5 :** aucune route activable ne peut être considérée gratuite sur la seule base de sa présence dans un catalogue ou d’une clé valide.

---

## 9. Phase 6 — Tests, falsification et revue finale

Traiter OPEN-017 et effectuer une revue transversale de toutes les phases.

### Exigences

- Exécuter les tests ciblés après chaque correctif.
- Ajouter des tests de régression déterministes, sans dépendance réseau ni inférence réelle.
- Tester les scénarios d’erreur et les transitions d’état, pas uniquement les cas heureux.
- Pour chaque nouveau garde-fou, vérifier qu’un scénario qui viole la règle échoue effectivement.
- Vérifier les appels croisés entre gateway, scheduler, orchestrateur, mission state et rapport.
- Contrôler les chemins de lecture/écriture et la compatibilité des formats de rapport.
- Vérifier les tests de concurrence par recouvrement réel des opérations, pas par simple assertion de durée.
- Exécuter la suite de tests pertinente puis les contrôles CI disponibles.
- Faire une revue finale du diff complet de branche, pas seulement des commits pris séparément.
- Vérifier qu’aucun secret, artefact volumineux, donnée sensible ou changement de workflow non voulu n’a été ajouté.

### Rapport de tests attendu

Pour chaque commande : commande exacte, résultat, nombre de tests, durée si utile, statut et limites. Ne jamais écrire « tests passés » sans les avoir exécutés.

**Gate 6 :** toutes les régressions P0/P1 couvertes par le périmètre doivent être vertes avant qualification live.

---

## 10. Phase 7 — Préparation et qualification live contrôlée

La qualification live est distincte des tests CI et consomme de vrais quotas. Elle ne doit pas être lancée automatiquement par un push.

### Préconditions

- Gates 0 à 6 satisfaits ;
- routes gratuites et conditions de données vérifiées ;
- quota reviewer réservé et capacité suffisante ;
- workflow manuel vérifié ;
- paramètres de mission et limites d’appels/tokens définis ;
- critères d’arrêt et de succès définis ;
- aucune route payante ou non consentie ;
- rapport et artefacts de preuve configurés.

### Mission représentative

Préparer une mission avec :

- plusieurs spécialistes ;
- plusieurs findings ;
- plusieurs origines fournisseur/modèle ;
- plusieurs confrontations ;
- exclusion vérifiable de l’origine de chaque finding ;
- au moins un fallback testé si les quotas et routes gratuites le permettent ;
- rapport final détaillant couverture, échecs et consommation.

Ne pas forcer artificiellement plusieurs fournisseurs si aucune capacité gratuite indépendante n’est disponible. Dans ce cas, produire un échec explicite et documenté, sans consommer inutilement les quotas.

### Critères de réussite

- au moins une confrontation indépendante complète et acceptée pour la qualification minimale ;
- plusieurs confrontations et origines pour la qualification robuste multi-fournisseurs ;
- zéro auto-review fournisseur/modèle ;
- zéro verdict tronqué ou hors contrat accepté ;
- quotas et réservations conformes ;
- toutes les tâches et findings couverts ou explicitement signalés non couverts ;
- rapport durable et exploitable.

Si le lancement live n’est pas autorisé ou si la capacité gratuite est insuffisante, laisser le statut **PRÊT POUR QUALIFICATION LIVE** ou **GO LIMITÉ**, jamais GO production.

---

## 11. Phase 8 — Registre, commits et livraison

### Mise à jour du registre

Pour chaque OPEN :

- statut réel après audit ;
- fichiers/fonctions concernés ;
- preuve du correctif ;
- tests associés ;
- run live éventuel ;
- raison de fermeture ou motif restant ouvert.

Créer une entrée INC pour tout nouvel incident CI/live/fournisseur/quota/fallback/mission partielle. Ne pas fermer un incident uniquement parce qu’un test unitaire passe.

### Commits et push

- Faire des commits cohérents et lisibles, idéalement par lot fonctionnel.
- Inclure le registre et la documentation dans les commits de correctifs correspondants.
- Ne pas inclure de changement étranger au chantier.
- Push uniquement vers `agent/runtime-reliability-p0-p1`.
- Vérifier le SHA distant après chaque push.
- Ne jamais déclencher une mission live via un push.

### Rapport final obligatoire

Le compte rendu final doit contenir :

1. HEAD initial et HEAD final ;
2. problèmes ouverts traités et statut de chacun ;
3. incidents historiques ajoutés ;
4. architecture et comportements corrigés ;
5. fichiers modifiés ;
6. commandes et résultats des tests ;
7. commits et liens GitHub ;
8. statut CI ;
9. statut live, ou raison précise de non-exécution ;
10. quotas/fournisseurs réellement utilisés, sans secrets ;
11. problèmes encore ouverts et risques résiduels ;
12. verdict : **NO-GO**, **GO LIMITÉ / prêt pour qualification**, ou **GO production** avec preuves.

---

## 12. Matrice de suivi initiale

Le nouvel agent doit conserver les identifiants du registre et les mettre à jour, pas créer une seconde liste concurrente.

| ID | Priorité | Sujet | Phase |
|---|---:|---|---:|
| OPEN-001 | P0 | Capacité reviewer indépendante réelle | 2 |
| OPEN-002 | P0 | Préservation du budget reviewer | 2 |
| OPEN-003 | P0 | Détection et traitement de la troncature | 3 |
| OPEN-004 | P0 | Robustesse du contrat reviewer | 3 |
| OPEN-005 | P0 | Fallback multi-fournisseurs sous quotas | 3 |
| OPEN-006 | P0 | Qualification live multi-origines | 7 |
| OPEN-007 | P0 | Preuve d’éligibilité free-tier | 5 |
| OPEN-008 | P0 | Durabilité quotas/état en CI | 4 |
| OPEN-009 | P0 | Couverture reviewer et critères d’échec | 2 |
| OPEN-010 | P1 | Matrice d’éligibilité fournisseur | 5 |
| OPEN-011 | P1 | Traçabilité de bout en bout | 4 |
| OPEN-012 | P1 | Diagnostic structuré des quotas | 4 |
| OPEN-013 | P1 | Réconciliation documentation/code/tests | 5 |
| OPEN-014 | P1 | Alimentation systématique du registre | 8 |
| OPEN-015 | P1 | Conservation durable des preuves | 4 |
| OPEN-016 | P1 | Audit historique P2.1–P2.7 | 1 |
| OPEN-017 | P1 | Couverture de tests ciblée et falsification | 6 |
| OPEN-018 | P1 | Séparation CI et missions live | 0, 7 |

---

## 13. Définition finale du succès

Le chantier n’est pas terminé parce que le workflow est vert, que les spécialistes ont répondu ou que des modèles sont listés comme disponibles.

Il est terminé lorsque :

- l’historique P2 est dépouillé et le registre fiable ;
- tous les P0 sont corrigés et couverts par des tests pertinents ;
- les P1 sont corrigés ou explicitement justifiés comme restant ouverts ;
- les routes activées sont réellement gratuites et conformes aux conditions ;
- l’indépendance reviewer est démontrée au niveau fournisseur et modèle ;
- les réservations et quotas sont cohérents sous concurrence, échec et reprise ;
- aucune réponse incomplète ne peut être acceptée ;
- les rapports permettent de comprendre chaque décision et chaque tentative ;
- CI et live sont strictement séparés ;
- une qualification live contrôlée apporte les preuves attendues, ou le statut reste explicitement limité ;
- les commits sont poussés sur la branche autorisée et vérifiés.

**Règle de clôture absolue : en l’absence de confrontation indépendante acceptée en réel, ne jamais déclarer GO production.**
