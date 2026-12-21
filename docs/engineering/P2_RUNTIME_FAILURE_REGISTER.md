# Registre central des incidents et des problèmes ouverts — runtime reviewer P2

> **Document opérationnel de référence pour Claude.** À lire intégralement avant toute modification de `scripts/free_only_gateway.py`, `scripts/repo_orchestrator.py`, `scripts/provider_catalog.py`, `scripts/quota_scheduler.py`, `scripts/mission_state.py`, des profils reviewer ou des workflows P2.
>
> Consolidation initiale le 2026-12-20, puis mise à jour après les runs #50678593775 et #50678593874. Ce registre est volontairement conservateur : un point dont la correction n'a pas été vérifiée dans le code et par un test approprié reste ouvert. Les rapports d'exécution demeurent les preuves primaires.

## 1. Règles de tenue du registre

1. Chaque échec CI, smoke, mission réelle, test de fournisseur ou incident de quota doit produire une entrée ici, avec run/commit, symptôme exact, impact, cause (confirmée ou hypothèse), correctif attendu, test de non-régression et statut.
2. Ne jamais transformer « test vert », « modèle découvert », « clé valide », « dispatch commencé » ou « réponse HTTP reçue » en preuve de réussite reviewer. Une confrontation n'est réussie que si un reviewer **indépendant du fournisseur ET du modèle d'origine** retourne un verdict complet, conforme au contrat, accepté et conservé dans le rapport.
3. Distinguer strictement : confirmé, hypothèse, non reproduit, corrigé en code, couvert par test, validé en réel. Ne pas fermer un incident sans preuve pour chaque niveau requis.
4. Mettre à jour simultanément ce registre et les tests/documentations concernés dans le même commit que le correctif. Ajouter les nouveaux incidents au fil de l'eau ; ne pas attendre la clôture d'une mission.
5. Conserver les liens GitHub Actions et les identifiants d'artefacts. Les artefacts expirent : recopier ici les informations nécessaires et ne pas dépendre de leur disponibilité permanente.
6. La liste « problèmes ouverts » ci-dessous est exhaustive **pour les constats établis dans les éléments examinés à la date de consolidation**, mais l'historique P2 antérieur n'a pas encore fait l'objet d'un dépouillement intégral. Claude doit compléter ce dépouillement avant de déclarer l'inventaire historique exhaustif.

## 2. Incidents consignés

### INC-P2-001 — Aucun reviewer indépendant disponible après les spécialistes

- **Sévérité :** P0 — bloque la qualification live.
- **Exécution :** [GitHub Actions #50591517510](https://github.com/tlenenao/geostudio/actions/runs/50591517510)
- **Mission :** `p2-reviewer-live-full-50591517510`
- **Commit testé :** `e907f73ab1c892a1ce9b959634aa76ba112a2c21`
- **Symptôme final :** `ProviderError: no independent reviewer route has current role-sized quota capacity`.
- **Résultat observé :** 3 spécialistes terminés ; 0 reviewer confirmé ; 0 confrontation ; mission `partial` puis workflow en échec. 5 appels, 19 623 tokens prompt et 7 141 tokens completion. Le graphe comportait six rôles : repository_mapper, bug_hunter, test_analyst, security_auditor, dependency_researcher et architecture_reviewer.
- **Éléments techniques :**
  - Les diagnostics de ce run indiquaient Groq : 11 modèles découverts, 2 éligibles ; Cloudflare : 1 découvert, 1 éligible ; Gemini : 50 découverts, 0 éligible ; OpenRouter : 448 découverts, 0 éligible ; Kilo : 474 découverts, 0 éligible ; NVIDIA : 33 découverts, 0 éligible.
  - La sélection a tenté Groq `openai/gpt-oss-120b` pour le rôle architecture_reviewer ; la réponse a été tronquée (`finish_reason=length`) et rejetée par le gateway.
  - La sélection de reviewer doit exclure le fournisseur d'origine des constats à confronter. Avec seulement Groq et Cloudflare réellement éligibles, les exclusions par origine et la consommation de quota des spécialistes ont laissé trop peu de capacité indépendante.
  - Une nouvelle tentative du rôle architecture_reviewer est visible dans la trace, sans verdict reviewer accepté.
- **Causes :**
  - **Confirmé :** les trois spécialistes terminés ont produit des constats dont l'origine était Groq ; la seule route réellement indépendante était Cloudflare.
  - **Confirmé :** Cloudflare a consommé 7 716 tokens sur `repository_mapper`, puis 4 284 tokens sur `dependency_researcher` (2 956 prompt + 1 328 completion), atteignant la limite TPM locale de 12 000 avant la confrontation.
  - **Confirmé :** les réponses Cloudflare de `dependency_researcher` et Groq de `architecture_reviewer` ont été rejetées avec `finish_reason=length`. Le dispatch Cloudflare a été settlé conservativement avec la totalité des tokens réservés.
  - **Cause racine confirmée :** le scheduler réserve du budget mission et une fenêtre de temps pour le reviewer, mais ne réserve pas de capacité fournisseur TPM/RPM avant les spécialistes. Le probe `derive_reviewer_quota_pool` intervient après les spécialistes et libère immédiatement sa réservation. Les spécialistes peuvent donc consommer le seul quota d'un fournisseur indépendant.
- **Correctifs/critères de clôture :**
  1. Recalculer les routes viables par constat/fournisseur d'origine, avec capacité réellement disponible au moment du dispatch.
  2. Ne jamais compter un autre modèle du même fournisseur comme reviewer indépendant.
  3. Réserver la capacité reviewer avant de consommer le budget des spécialistes et libérer/settler chaque réservation de façon exacte.
  4. Traiter les réponses tronquées : budget de sortie cohérent, prompt/contrat compact, détection explicite de troncature et fallback vers un autre fournisseur indépendant uniquement si quota et éligibilité sont prouvés.
  5. Ajouter des tests de régression couvrant les origines mixtes, le pool vide, la consommation concurrente, la troncature et le fallback.
  6. Rejouer une mission réelle représentative et obtenir au moins une confrontation indépendante complète ; viser plusieurs confrontations sur plusieurs constats et origines avant GO production.
- **Statut :** OUVERT — échec live confirmé ; aucune preuve de clôture réelle.

### INC-P2-002 — Échec du contrat reviewer Groq puis fallback OpenRouter en 429

- **Sévérité :** P0 — couverture reviewer incomplète.
- **Exécution :** [GitHub Actions #50588721512](https://github.com/tlenenao/geostudio/actions/runs/50588721512)
- **Résultat observé :** 3 spécialistes terminés ; 4 constats bruts ; 1 constat consolidé ; 1 cible reviewer ; aucun reviewer terminé. La réponse Groq a échoué au contrat avec `findings_missing`, puis le fallback OpenRouter a répondu HTTP 429. Couverture reviewer incomplète.
- **Causes :**
  - **Confirmé :** le contenu Groq ne contenait pas le champ contractuel requis `findings`.
  - **Confirmé :** OpenRouter a refusé la tentative de fallback avec 429.
  - **À préciser :** si la taille du prompt, les instructions, le schéma de sortie ou le comportement du modèle ont provoqué l'omission du champ ; si le 429 était une limite RPM, quota, capacité fournisseur ou autre cause (lire les en-têtes/diagnostics du run si disponibles).
- **Correctifs/critères de clôture :**
  1. Validation stricte du schéma de verdict avant acceptation.
  2. Réessai/fallback borné et respectueux de `Retry-After`, sans boucle ni surconsommation.
  3. Recalculer l'éligibilité et le quota de la route de secours au moment du fallback.
  4. Tester `findings_missing`, réponse vide, JSON invalide, 429 et absence de route alternative.
  5. Prouver en réel une confrontation indépendante acceptée.
- **Statut :** OUVERT — échec live confirmé ; les évolutions ultérieures doivent être vérifiées contre ces cas.

### INC-P2-004 — Rapport JSON invalide sur la branche d'échec

- **Sévérité :** P1 — les preuves d'une mission échouée ne sont pas consommables automatiquement.
- **Exécutions avec artefacts invalides :** [#50468910162](https://github.com/tlenenao/geostudio/actions/runs/50468910162), [#50470889435](https://github.com/tlenenao/geostudio/actions/runs/50470889435), [#50479899164](https://github.com/tlenenao/geostudio/actions/runs/50479899164), [#50480730851](https://github.com/tlenenao/geostudio/actions/runs/50480730851), [#50481699321](https://github.com/tlenenao/geostudio/actions/runs/50481699321), [#50591517510](https://github.com/tlenenao/geostudio/actions/runs/50591517510).
- **Symptôme :** les six rapports p2-mission-report.json des runs listés ci-dessus se terminent par les deux caractères littéraux `\\n` après l'objet JSON. json.loads() échoue avec Extra data. Le rapport de qualification P2.7 #50588721512, au format distinct, est parseable.
- **Cause confirmée :** la branche d'exception écrivait une séquence échappée au lieu d'un saut de ligne réel.
- **Correctif :** centraliser les deux chemins dans `write_report()` et ajouter un test de parsing du rapport d'échec.
- **Statut :** CORRIGÉ EN CODE ET TESTS CI — 233 tests verts dans le run #50678593775.

### INC-P2-005 — Route Groq activable sans preuve du plan Free du compte

- **Sévérité :** P0 — risque de routage vers une offre facturée.
- **Exécution de preuve :** [GitHub Actions #50591517510](https://github.com/tlenenao/geostudio/actions/runs/50591517510).
- **Symptôme :** le run a utilisé deux modèles Groq après découverte catalogue et correspondance à l'allowlist, sans contrôle explicite du plan réel du compte.
- **Cause confirmée :** le chemin `allowlist` marquait le modèle éligible sans vérifier le plan Free du compte ni une confirmation explicite des conditions d'utilisation des données.
- **Correctif :** exiger `GROQ_FREE_PLAN_CONFIRMED=true` et `GROQ_FREE_DATA_USE_ACCEPTED=true`. À défaut, aucun modèle Groq n'est routable.
- **Statut :** CORRIGÉ EN CODE ET TESTS CI — 233 tests verts dans le run #50678593775 ; aucune réactivation live avant vérification explicite par le propriétaire.

### INC-P2-006 — Fixtures CI non alignées sur les nouvelles barrières free-tier

- **Sévérité :** P2 — régression des tests automatisés pendant le durcissement des politiques de routage.
- **Exécutions en échec :** [Repository Reviewer CI #50678388724](https://github.com/tlenenao/geostudio/actions/runs/50678388724), [Repository Reviewer CI #50678477330](https://github.com/tlenenao/geostudio/actions/runs/50678477330), [Provider Connectivity Check #50678388658](https://github.com/tlenenao/geostudio/actions/runs/50678388658) et [Provider Connectivity Check #50678477284](https://github.com/tlenenao/geostudio/actions/runs/50678477284).
- **Symptôme :** des tests synthétiques continuaient à attendre un dispatch Groq sans confirmation Free Plan, ou un dispatch Kilo alors que le fournisseur était désormais hard-disabled.
- **Cause confirmée :** les fixtures de tests ne distinguaient pas suffisamment les tests de sérialisation d'une requête synthétique et l'éligibilité réelle d'un fournisseur.
- **Correctif :** les tests Groq injectent désormais explicitement les deux confirmations ; le test Kilo vérifie qu'aucun dispatch réseau n'est effectué, même si l'ancienne variable d'opt-in est présente.
- **Validation :** [Repository Reviewer CI #50678593775](https://github.com/tlenenao/geostudio/actions/runs/50678593775) — 233 tests réussis ; [Provider Connectivity Check #50678593874](https://github.com/tlenenao/geostudio/actions/runs/50678593874) — tests et smoke de connectivité réussis.
- **Statut :** CORRIGÉ ET VALIDÉ EN CI.

### INC-P2-007 — Workflow de découverte imposant des consentements et un fournisseur désactivé

- **Sévérité :** P1 — configuration de gouvernance incohérente, même si le workflow est limité à la découverte catalogue.
- **Preuve :** le workflow `.github/workflows/provider-check.yml` injectait `GEMINI_FREE_DATA_USE_ACCEPTED`, `NVIDIA_FREE_DATA_USE_ACCEPTED` et `OPENROUTER_FREE_DATA_USE_ACCEPTED` avec la valeur littérale `true`, et exposait encore les variables/secret Kilo ainsi que Kilo dans `REQUIRED_PROVIDERS`.
- **Impact :** la découverte pouvait déclarer des routes éligibles sans consentement explicitement configuré par le propriétaire ; le workflow contredisait également la désactivation Kilo.
- **Correctif :** remplacer les consentements codés en dur par des variables GitHub contrôlées par le propriétaire, ajouter les confirmations Groq, retirer Kilo et le limiter à la découverte catalogue sans inférence.
- **Validation :** le script `check_providers.py` confirme explicitement `inference_calls=0`. La validation du workflow après ce changement reste à exécuter.
- **Statut :** CORRIGÉ ET VALIDÉ — Provider Connectivity Check #50678760769 : tests et découverte catalogue réussis ; matrice d'inférence et mission live explicitement ignorées.

### INC-P2-003 — Déclenchement non intentionnel d'une qualification live par push temporaire

- **Sévérité :** P2 — gouvernance des exécutions et consommation de quotas.
- **Exécution :** [GitHub Actions #50591517510](https://github.com/tlenenao/geostudio/actions/runs/50591517510)
- **Commit déclencheur :** `e907f73ab1c892a1ce9b959634aa76ba112a2c21`.
- **Symptôme :** les 33 exécutions P2 recensées entre le 19 et le 20 décembre ont toutes eu l'événement push (26 échecs et 7 annulations). Le workflow P2 était alors déclenché par push ; le dernier ajustement temporaire de qualification a été retiré et le workflow restauré en déclenchement manuel dans cfc8276efe4c8a84972374e0afa5fc96cd1a54a7.
- **Cause :** changement temporaire du déclencheur de workflow pour contourner l'absence d'action de dispatch disponible.
- **Correctif appliqué :** déclencheur automatique temporaire retiré ; le workflow est revenu au déclenchement manuel.
- **Prévention :** ne jamais ajouter un déclencheur push à une mission live pour la lancer. Utiliser uniquement le déclenchement manuel autorisé ; vérifier les événements avant toute exécution. Les tests de régression CI doivent rester séparés des appels d'inférence réels.
- **Statut :** CORRIGÉ EN CONFIGURATION — le workflow reviewer-p2-smoke.yml est vérifié workflow_dispatch uniquement sur le HEAD courant. provider-check.yml conserve un push, mais check_providers.py est catalogue-only (inference_calls=0) et les étapes d'inférence/mission restent conditionnées par marqueur explicite.

## 3. Inventaire exhaustif des problèmes encore ouverts

Les items ci-dessous restent ouverts jusqu'à preuve de correction et de validation. Les points explicitement marqués « audit requis » ne sont pas des défauts réaffirmés : ce sont des incertitudes documentaires ou d'intégration qui empêchent de déclarer la fiabilité complète.

### P0 — Bloquants pour GO live/production

- [ ] **OPEN-001 — Capacité reviewer indépendante réelle.** Le pool doit être calculé par origine de chaque constat, exclure tous les fournisseurs et modèles présents dans la provenance consolidée (`origin_sources`), intégrer quotas restants et réservations actives, et ne jamais compter une route théorique. Correctif de préservation de toutes les origines ajouté en code et tests ; validation CI encore requise.
- [ ] **OPEN-002 — Préservation du budget reviewer.** Démontrer que les spécialistes ne peuvent pas consommer la réserve nécessaire aux reviewers ; réservations, settlement, release, expiration et recalcul doivent être cohérents.
- [ ] **OPEN-003 — Troncature de réponse.** Une réponse avec `finish_reason=length` doit être identifiée comme incomplète, ne jamais être acceptée comme verdict, et déclencher un fallback indépendant viable ou un échec explicite.
- [ ] **OPEN-004 — Robustesse du contrat reviewer.** Couvrir `findings_missing`, champs manquants, verdict non autorisé, réponse vide, JSON invalide, refus fournisseur, contenu tronqué et réponse sémantiquement incohérente. Aucun verdict partiel ne doit compter.
- [ ] **OPEN-005 — Fallback multi-fournisseurs sous quotas.** Respecter 429, `Retry-After` (delta-seconds et HTTP-date), reset windows, RPM/TPM/RPD/TPD, backoff borné et réservations ; ne pas retenter aveuglément une route épuisée. Le parsing de `Retry-After` est couvert par les tests unitaires du run #50678593775 ; le comportement complet de fallback sous 429 et quotas réels reste à valider.
- [ ] **OPEN-006 — Qualification live multi-origines.** Exécuter une mission représentative avec plusieurs spécialistes, plusieurs constats et plusieurs confrontations indépendantes acceptées ; prouver la diversité fournisseur et l'absence d'auto-review. Une suite unitaire verte ne suffit pas.
- [ ] **OPEN-007 — Éligibilité free-tier démontrée pour chaque route activée.** Vérifier les conditions du compte et du modèle, l'absence de facturation, les quotas et les conditions de traitement des données. Découverte catalogue, clé API et réponse HTTP ne sont pas des preuves d'inférence gratuite. Le code exige désormais une confirmation explicite du plan Free et des conditions de données Groq ; les variables ne doivent être activées qu'après vérification du compte.
- [ ] **OPEN-008 — Durabilité des quotas et de l'état de mission en CI.** Vérifier le transfert et la reprise des bases SQLite (quotas, réservations, mission, journal) entre runners ; empêcher qu'un runner éphémère remette les compteurs à zéro et permette un dépassement.
- [ ] **OPEN-009 — Qualification de la couverture reviewer.** Le workflow doit échouer si aucun verdict indépendant complet n'est accepté, et publier un résumé exploitable des constats couverts/non couverts, raisons d'exclusion et routes testées.

### P1 — Fiabilité, traçabilité et exploitation

- [ ] **OPEN-010 — Matrice d'éligibilité fournisseur à jour.** La documentation a été réconciliée avec le run 50591517510 et les nouvelles barrières Groq/Kilo. Il reste à documenter, à partir des réponses de compte et variables réellement configurées, les raisons précises d'inéligibilité de Gemini, OpenRouter et NVIDIA ; ne pas activer sans consentement/conditions vérifiées.
- [ ] **OPEN-011 — Traçabilité de bout en bout.** Chaque tentative doit avoir un identifiant stable et des événements distincts (sélection, réservation, dispatch commencé, réponse reçue, validation contrat, acceptation/rejet, settlement/release). Le run #50588721512 confirme une incohérence : le rôle reviewer apparaît dans provider_dispatch_successful_roles sans verdict accepté et reviewer_dispatch_attempts=0 malgré deux tentatives. Une tentative dispatchée mais rejetée ne doit jamais compter comme succès.
- [ ] **OPEN-012 — Diagnostic de quota explicite.** Pour chaque route rejetée, produire une raison structurée (éligibilité, origine, capacité TPM/RPM, reset, deadline, réservation, santé, consentement) plutôt qu'un simple « aucun reviewer disponible ».
- [ ] **OPEN-013 — Réconciliation documentation/code/tests.** Les affirmations périmées sur Cloudflare, Groq et le branchement du scheduler ont été corrigées dans la documentation. Il reste un audit ligne à ligne des autres affirmations et des contrôles automatiques empêchant les divergences futures.
- [ ] **OPEN-014 — Registre alimenté automatiquement ou systématiquement.** Toute exécution P2 terminée en échec/partial doit faire l'objet d'une entrée ici. Évaluer un contrôle CI qui vérifie la présence d'un incident lié au run, sans laisser l'agent modifier le registre sur la seule base d'un résumé non vérifié.
- [ ] **OPEN-015 — Conservation des preuves.** Les rapports P2 ont une rétention d'artefacts limitée (le workflow actuel indique 14 jours). Les six rapports de mission complets récupérés sont en plus invalides JSON à cause du suffixe littéral \\n (corrigé pour les nouveaux rapports). Conserver dans le dépôt un résumé expurgé et durable des métriques, événements, erreurs et versions, sans secret ni donnée sensible.
- [ ] **OPEN-016 — Dépouillement historique P2.1–P2.7.** Inventaire des 33 exécutions P2 du 19–20 décembre réalisé ; 6 rapports de mission complets et 1 rapport P2.7 ont été récupérés/analysés ; 26 exécutions sont en échec et 7 annulées. Les 6 rapports complets ont le défaut JSON recensé ; les runs sans artefact ont été classés à partir des logs disponibles. La correspondance exacte de chaque run aux étiquettes P2.1–P2.5 et le dépouillement de tous les logs sans artefact restent à terminer. Ne pas déclarer l'historique exhaustif avant cette dernière vérification.
- [ ] **OPEN-017 — Couverture de tests ciblée.** Vérifier l'existence et la pertinence de tests pour les cas de concurrence de réservations, expiration, release après exception, réponse fournisseur ambiguë après dispatch, retry idempotent, deadline reviewer et origine multiple ; ajouter les cas manquants.
- [ ] **OPEN-018 — Séparation stricte tests CI / missions live.** Garder les tests automatiques sans inférence par défaut ; toute mission live doit être manuelle, explicitement bornée, sérialisée et identifiable, sans déclencheur push accidentel.
- [x] **OPEN-019 — CI runtime reliability qualifiée.** Run [#50753685329](https://github.com/tlenenao/geostudio/actions/runs/50753685329) sur HEAD `21c19cb346798e5a8babed77a35566c3edf195b9` : les quatre jobs statique, unitaires, contrats reviewer et contrats workflow sont SUCCESS ; toutes les étapes sont terminées, aucun job SKIPPED.
- [x] **OPEN-020 — Isolation des contrôles live fournisseur.** `llm-smoke.yml` et `provider-check.yml` sont strictement manuels (`workflow_dispatch`) ; le job D du run [#50682890772](https://github.com/tlenenao/geostudio/actions/runs/50682890772) valide l'absence de déclencheur `push`/`pull_request` et l'épinglage SHA complet de toutes les actions externes.

## 4. Contraintes impératives fournisseur et budget

- Budget d'inférence : **0 $**. Utiliser exclusivement des offres réellement gratuites ; aucun recours à une route facturée, un crédit payant ou un essai susceptible de débiter.
- **Cerebras est exclu définitivement** du projet GeoStudio : ne pas le rechercher, le proposer, le configurer ou le réintroduire, sauf révocation explicite de cette décision par le propriétaire.
- **Kilo reste désactivé** tant que l'éligibilité gratuite réelle, les conditions du compte et les limites ne sont pas prouvées. La présence d'une clé ou d'un catalogue ne suffit pas.
- Les clés API déjà obtenues sans carte bancaire ne prouvent pas que l'inférence est gratuite.
- Gemini, OpenRouter et NVIDIA ne doivent pas être activés sur la seule base de la découverte de modèles ; vérifier explicitement les consentements de traitement des données et les conditions free-tier.
- Ne jamais afficher, journaliser ou committer de secret.

## 5. Définition de clôture d'une mission P2

Une mission ne peut être déclarée **GO** que si :
1. les tests automatisés passent, y compris les tests ciblés de non-régression ;
2. les routes utilisées sont démontrées gratuites et éligibles pour le compte courant ;
3. les spécialistes attendus ont terminé ou leurs échecs sont explicitement qualifiés ;
4. au moins une confrontation indépendante complète est acceptée — plusieurs sont requises pour une qualification robuste multi-fournisseurs ;
5. chaque confrontation exclut réellement le fournisseur et le modèle d'origine ;
6. aucun verdict tronqué, vide ou hors contrat n'est compté ;
7. les quotas/réservations restent dans les limites et sont traçables ;
8. le rapport final liste les constats non revus, les raisons, les appels, tokens et fournisseurs ;
9. le registre est mis à jour avec les incidents et les preuves de clôture.

Tant que les P0 ci-dessus ne sont pas fermés et qualifiés en réel, le statut maximal est **GO LIMITÉ / qualification en cours**, jamais GO production.

## 6. Compléments de l'audit historique P2.1–P2.7

L'API Actions expose des intitulés de workflow génériques plutôt qu'une étiquette stable P2.1, P2.2, etc. La chronologie ci-dessous conserve donc les IDs réels et ne fabrique pas de correspondance de version lorsque le dépôt ne la prouve.

| Période | Runs examinés | Résultat et preuve |
|---|---|---|
| 19 décembre, 08:36–08:54 | #50466129112 à #50467294677 | Série de régressions reviewer/live déclenchées par push. Plusieurs runs échouent sur des assertions de parsing d'enveloppe et de budget ; un run échoue faute de route free vérifiée ; plusieurs runs annulés. Aucun artefact de mission exploitable. |
| 19 décembre, 09:07–09:31 | #50467552513 à #50470889435 | Série de runs de régression et mission complète. Les logs montrent des échecs de tests puis des missions épuisant le budget ou n'achevant aucun spécialiste. L'artefact #50468910162 rapporte 0 spécialiste, 0 finding et un BudgetExceeded ; #50470889435 rapporte 0 spécialiste, 0 finding, 15 appels et des erreurs vides/timeouts/troncatures chez plusieurs fournisseurs. |
| 19 décembre, 11:06–11:27 | #50479809107 à #50481699321 | Répétitions de la mission complète. #50479899164 : 0 spécialiste, 0 finding, 16 appels, BudgetExceeded. #50480730851 : 3 spécialistes, 22 findings, 17 appels, aucun reviewer. #50481699321 : 4 spécialistes, 28 findings, 17 appels, aucun reviewer. Les traces montrent des réponses Kilo vides/timeouts, des réponses Groq tronquées/429 et des erreurs Cloudflare. |
| 20 décembre, 06:00 | #50588721512 — P2.7 trace smoke | 3 spécialistes, 4 findings bruts, 1 consolidé, 1 cible, 0 verdict accepté. Groq rejette le contrat (findings_missing), OpenRouter répond 429. Deux tentatives reviewer dans les événements mais compteurs incohérents dans le résumé. |
| 20 décembre, 06:31 | #50591517510 — mission complète | 3 spécialistes, 0 reviewer, 0 confrontation ; 5 appels, 19 623 tokens prompt et 7 141 completion. Cloudflare TPM épuisé avant le reviewer ; deux réponses spécialistes tronquées. |

**Artefacts récupérés :** les rapports complets #50468910162, #50470889435, #50479899164, #50480730851, #50481699321 et #50591517510 ; le rapport de smoke P2.7 #50588721512. Les six rapports complets sont invalides JSON à cause du suffixe littéral \\n. Le rapport P2.7 au format smoke est parseable. Plusieurs autres runs n'ont pas d'artefact, généralement parce que les tests ont échoué avant la phase de mission ou que l'exécution a été annulée.

### INC-P2-008 — Utilisation historique de Kilo sans preuve d'éligibilité free-tier du compte

- **Sévérité :** P0 — violation de la barrière free-only.
- **Exécutions avec dispatchs Kilo observés :** #50470889435, #50479899164, #50480730851 et #50481699321.
- **Symptôme :** les rapports et traces historiques montrent des dispatchs Kilo sur plusieurs rôles, avec réponses vides, timeouts et erreurs de fournisseur. Aucune preuve d'éligibilité gratuite réelle du compte ni des conditions de traitement des données n'accompagne ces exécutions.
- **Cause confirmée :** l'ancien chemin autorisait le routage via ENABLE_KILO_FREE=true, à partir de métadonnées catalogue/prix modèle, sans preuve suffisante au niveau du compte.
- **Correctif :** hard-disable Kilo dans le gateway, retrait de ses secrets/variables des workflows P2, suppression de l'override reviewer et tests garantissant zéro dispatch même si l'ancien opt-in est présent.
- **Validation :** 233 tests réussis dans Repository Reviewer CI #50678593775 ; le contrôle de connectivité #50678760769 passe également sans matrice d'inférence.
- **Statut :** CORRIGÉ EN CODE ET TESTS CI — Kilo demeure désactivé.

### INC-P2-009 — Métriques reviewer contradictoires avec les tentatives réellement observées

- **Sévérité :** P1 — observabilité et critères de couverture non fiables.
- **Exécution :** #50588721512, artefact geostudio-mission-smoke.
- **Résultat réel :** 3 spécialistes terminés ; 4 constats bruts ; 1 constat consolidé ; 1 cible reviewer ; 0 reviewer accepté ; couverture incomplète. Le reviewer Groq a échoué avec findings_missing, puis OpenRouter a répondu HTTP 429.
- **Incohérence confirmée :** provider_dispatch_successful_roles inclut independent_critic alors qu'aucun verdict n'a été accepté ; reviewer_dispatch_attempts vaut 0 alors que deux dispatchs reviewer apparaissent dans provider_events.
- **Critère :** séparer réponse HTTP/dispatch, validation du contrat, acceptation du verdict et couverture ; dériver les compteurs du journal d'événements sans compter un dispatch rejeté comme succès.
- **Statut :** OUVERT — lié à OPEN-011 et OPEN-009.


### INC-P2-010 — Perte de provenance multi-origines lors de la consolidation des findings

- **Sévérité :** P0 — risque d'auto-review après consolidation.
- **Branche / commits :** `agent/runtime-reliability-p0-p1`, commits `fac2038b386cb39a655c9c147e5f17728fbade75` et `959598a70a512ad5a2c2bab2b9f032fb503d3c51`.
- **Symptôme confirmé dans le code avant correctif :** `consolidate_findings()` fusionnait plusieurs constats équivalents, mais ne conservait que `origin_provider` / `origin_model` du premier constat. `independent_confirmations` ne contenait que les couples considérés indépendants ; les corroborations du même fournisseur ou du même modèle disparaissaient donc de la provenance.
- **Impact :** si un constat consolidé provenait de plusieurs fournisseurs, le reviewer pouvait être filtré uniquement contre le fournisseur du premier constat. Un fournisseur contributeur secondaire pouvait alors relire un finding auquel il avait participé.
- **Correctif en code :** ajout de `origin_sources` conservant chaque couple fournisseur/modèle/role distinct, indépendamment de la qualification de confirmation indépendante ; ajout de `finding_origin_pairs()` ; exclusion de toutes les origines dans le calcul de capacité reviewer, le fallback de compatibilité et le dispatch reviewer.
- **Tests ajoutés :** vérification de la conservation des origines même lorsque les sources partagent le fournisseur ou l'identifiant de modèle, et de la restitution de tous les couples par le helper.
- **Validation :** tests non exécutés dans cet environnement. Le workflow autonome `Reviewer runtime regression tests` a été ajouté, mais aucun run n'est visible à ce stade. La PR de contrôle #297 a été fermée sans fusion après détection d'une divergence historique majeure de la branche. Aucune qualification live effectuée.
- **Statut :** CORRIGÉ EN CODE — VALIDATION AUTOMATIQUE EN ATTENTE ; OPEN-001 reste ouvert jusqu'à validation intégrée et preuve de capacité indépendante réelle.


## 7. Incidents CI/CD — mission P0.1

### INC-CI-001 — Absence de pipeline déterministe complet sur la branche de mission

- **Identifiant :** INC-CI-001.
- **Sévérité :** P1 — les régressions runtime ne sont pas bloquées de manière complète sur la branche de mission.
- **Symptôme confirmé :** le commit HEAD initial `76bb00c80660d1bcfe912926d473d1afb5ce9e5a` ne possède aucun run `push` associé. Le workflow principal `ci.yml` ne cible que `main` et `dev`. Le workflow `repo-reviewer-ci.yml` ne cible que `main` en pull request et exécute ses validations dans un job unique. Le workflow autonome `reviewer-runtime-tests.yml` ne lance que la découverte racine.
- **Cause confirmée :** couverture des déclencheurs et séparation des jobs insuffisantes ; la découverte depuis `scripts` ne descend pas dans `scripts/repo_reviewer` car ce dossier ne contient pas de `__init__.py`.
- **Fichiers concernés :** `.github/workflows/runtime-reliability.yml`, `.github/workflows/repo-reviewer-ci.yml`, `.github/workflows/reviewer-runtime-tests.yml`, `scripts/repo_reviewer/test_reviewer.py`, `docs/engineering/P2_RUNTIME_FAILURE_REGISTER.md`.
- **Correctif appliqué dans ce commit :** ajout d'un pipeline dédié avec quatre jobs déterministes indépendants ; déclencheurs push sur la branche de mission, pull request vers `dev` et `main`, et exécution manuelle ; découverte explicite du sous-module reviewer ; tests live exclus des jobs déterministes. Les deux anciens workflows automatiques redondants sont conservés en déclenchement manuel pour diagnostic historique.
- **Test de reproduction :** comparer les déclencheurs et exécuter `python3 -m unittest discover -s scripts -p 'test_*.py' -v` puis `python3 -m unittest discover -s scripts/repo_reviewer -p 'test_*.py' -v`.
- **Résultat :** run [#50682890772](https://github.com/tlenenao/geostudio/actions/runs/50682890772) : A Static validation SUCCESS ; B Unit tests SUCCESS (233 tests racine + 7 tests sous-module) ; C Reviewer runtime contracts SUCCESS ; D Workflow contracts SUCCESS. Chaque job et chaque étape ont été récupérés ; aucun job SKIPPED.
- **Statut :** CORRIGÉ ET VALIDÉ EN RÉEL — quatre jobs verts sur GitHub Actions.


### INC-CI-002 — Faux positif dans le détecteur de secrets du contrat workflow

- **Identifiant :** INC-CI-002.
- **Sévérité :** P2 — bloque à tort la validation du workflow.
- **Exécution :** [GitHub Actions #50682212621](https://github.com/tlenenao/geostudio/actions/runs/50682212621), job `D — Workflow contracts`, étape `Verify runtime CI triggers, jobs, permissions and safety boundaries`.
- **Symptôme :** l'étape échoue sur `AssertionError: deterministic CI must not receive provider secrets`, alors que le workflow déterministe ne référence aucun secret.
- **Cause confirmée :** le contrôle cherchait la sous-chaîne littérale `secrets.` dans l'intégralité du workflow, y compris dans son propre code de validation.
- **Fichier concerné :** `.github/workflows/runtime-reliability.yml`.
- **Correctif appliqué :** limiter la détection aux expressions GitHub Actions qui injectent effectivement un secret (`${{ secrets.NAME }}`), au lieu de toute occurrence textuelle.
- **Test de reproduction :** relancer le job D ; vérifier que le détecteur accepte sa propre règle tout en rejetant une vraie expression `${{ secrets.API_KEY }}`.
- **Résultat :** faux positifs observés dans les runs [#50682212621](https://github.com/tlenenao/geostudio/actions/runs/50682212621) et [#50682330523](https://github.com/tlenenao/geostudio/actions/runs/50682330523). Les assertions auto-référentielles ont été retirées. Run [#50682890772](https://github.com/tlenenao/geostudio/actions/runs/50682890772) : job D SUCCESS ; les contrôles passent.
- **Statut :** CORRIGÉ ET VALIDÉ EN RÉEL.


### INC-CI-003 — Workflows de contrôle fournisseur déclenchables automatiquement

- **Identifiant :** INC-CI-003.
- **Sévérité :** P1 — risque de consommation involontaire de quotas/catalogue ou d'inférence live lors d'un push de code.
- **Symptôme confirmé :** `llm-smoke.yml` se déclenchait sur push de la branche de mission et exécutait une inférence ; `provider-check.yml` se déclenchait sur push de scripts et effectuait une découverte fournisseur, avec une matrice live conditionnée par un marqueur de commit.
- **Cause confirmée :** des déclencheurs push étaient utilisés pour des contrôles nécessitant des clés API et potentiellement des appels externes.
- **Fichiers concernés :** `.github/workflows/llm-smoke.yml`, `.github/workflows/provider-check.yml`, `.github/workflows/runtime-reliability.yml`.
- **Correctif appliqué :** les deux workflows fournisseur sont désormais déclenchables uniquement par `workflow_dispatch`. Le job D du pipeline déterministe vérifie cette isolation ainsi que l'épinglage SHA complet de toutes les actions externes des workflows.
- **Test de reproduction :** inspecter le bloc de déclencheurs de ces deux workflows et exécuter le job D ; un déclencheur `push` ou `pull_request` doit faire échouer le contrat.
- **Résultat :** configuration corrigée ; job D du run [#50682890772](https://github.com/tlenenao/geostudio/actions/runs/50682890772) SUCCESS, incluant la vérification des déclencheurs manuels et des SHA d'actions.
- **Statut :** CORRIGÉ ET VALIDÉ EN RÉEL.

### État des secrets et des tests live au terme de P0.1

- Le workflow déterministe `.github/workflows/runtime-reliability.yml` ne référence aucun secret fournisseur et n'effectue aucun appel LLM.
- `llm-smoke.yml` et `provider-check.yml` sont réservés au déclenchement manuel. `reviewer-p2-smoke.yml` reste également manuel.
- Les noms de secrets présents dans les workflows live sont des références GitHub Secrets ; leur présence effective n'est pas lisible via l'API GitHub disponible dans cet environnement. Aucune valeur n'a été lue ni journalisée.
- Aucun test d'inférence live n'a été déclenché pendant P0.1 : l'objectif était la fiabilité déterministe sans consommation de quotas gratuits. L'absence de test live est intentionnelle et ne constitue pas un succès de fournisseur.
- La tentative de clone local a échoué car l'environnement d'exécution ne résout pas `github.com` (DNS). Les validations et tests ont donc été exécutés sur les runners GitHub-hosted Ubuntu et leurs logs ont été récupérés.


### INC-CI-004 — Déclenchement manuel du smoke LLM neutralisé par une condition sur le message de commit

- **Identifiant :** INC-CI-004.
- **Sévérité :** P1 — le contrôle live manuel ne pouvait pas s'exécuter même lorsqu'il était demandé.
- **Symptôme confirmé :** `llm-smoke.yml` était limité à `workflow_dispatch`, mais son job exigeait simultanément `contains(github.event.head_commit.message, '[llm-smoke]')`. L'événement `workflow_dispatch` ne fournit pas `head_commit.message` ; le job était donc systématiquement ignoré.
- **Cause confirmée :** réutilisation d'un marqueur de commit conçu pour les événements push dans un workflow exclusivement manuel.
- **Fichiers concernés :** `.github/workflows/llm-smoke.yml`, `scripts/llm_smoke.py`, `.github/workflows/runtime-reliability.yml`.
- **Correctif appliqué :** ajout d'un input manuel booléen `run_smoke` ; préflight qui affiche explicitement `SKIPPED` et n'envoie aucune requête si `GROQ_API_KEY` est absent ; exécution conditionnée à la présence du secret ; plafond ramené à une seule tentative d'inférence ; ajout d'un contrat CI déterministe vérifiant ces propriétés.
- **Test de reproduction :** le contrat CI vérifie l'input dispatch, l'absence de dépendance à `head_commit.message`, le statut SKIPPED en absence de secret, la condition de lancement et `max_calls=1`.
- **Résultat :** run [#50753685329](https://github.com/tlenenao/geostudio/actions/runs/50753685329), job D SUCCESS ; le contrat confirme que le déclenchement manuel est indépendant du message de commit, que l'absence du secret produit SKIPPED sans appel et que le budget est limité à une tentative.
- **Statut :** CORRIGÉ ET VALIDÉ EN CI — confirmé à nouveau par le run #50753685329.


### INC-CI-005 — Étapes live du workflow provider-check inatteignables via workflow_dispatch

- **Identifiant :** INC-CI-005.
- **Sévérité :** P1 — les contrôles live explicitement demandés ne pouvaient pas être exécutés ; le workflow ne permettait pas non plus de distinguer clairement un contrôle volontairement non lancé d'un succès.
- **Symptôme confirmé :** `.github/workflows/provider-check.yml` ne déclare que `workflow_dispatch`, mais les étapes `provider_matrix` et `orchestrator_smoke` dépendaient de marqueurs lus dans `github.event.head_commit.message`. Cet événement ne fournit pas ce champ ; ces étapes restaient donc inaccessibles via l'interface de lancement manuel.
- **Cause confirmée :** conditions issues d'un ancien mécanisme de marqueur de commit conservées après le passage au déclenchement exclusivement manuel.
- **Fichiers concernés :** `.github/workflows/provider-check.yml`, `.github/workflows/runtime-reliability.yml`, `scripts/provider_matrix_smoke.py`, `scripts/test_provider_matrix_smoke.py`, `scripts/test_provider_check_workflow_contract.py`.
- **Correction appliquée :**
  1. Ajout des inputs booléens `run_provider_matrix` et `run_mission_smoke`, tous deux à `false` par défaut ; suppression de toute dépendance à `head_commit.message`.
  2. Ajout de statuts et raisons `SKIPPED` explicites lorsque les secrets catalogue manquent ou lorsque l'opt-in live est désactivé.
  3. Interdiction de lancer matrice et mission dans le même dispatch afin de préserver les quotas gratuits.
  4. Retrait de Kilo des fournisseurs requis et de la liste de probes ; son exclusion est explicitement documentée car l'éligibilité gratuite effective n'est pas démontrée.
  5. Conservation des contrôles déterministes sans secrets et ajout d'un contrat CI dédié.
- **Tests ajoutés :** contrat unitaire vérifiant les valeurs par défaut, l'activation explicite, l'absence de dépendance au message de commit, l'exclusion Kilo, les statuts SKIPPED, l'absence de masquage d'échec et la séparation des deux campagnes live. Le test de matrice vérifie que Kilo n'est pas appelé.
- **Résultat GitHub Actions :** [Runtime Reliability CI #50757928114](https://github.com/tlenenao/geostudio/actions/runs/50757928114) — run final sur le commit `3e8f25081ac64643096e1255672e4a2bb1c18d33` ; jobs A, B, C et D SUCCESS — jobs A, B, C et D SUCCESS ; 240 tests scripts + 7 tests du sous-module ; YAML de tous les workflows valide ; contrat `provider-check` exécuté avec succès. Le run précédent #50757679080 a détecté une erreur YAML et une assertion de test obsolète ; les deux ont été corrigées avant le run vert. Aucun appel d'inférence fournisseur n'a été effectué.
- **Limitation de validation manuelle :** le connecteur GitHub disponible permet de lire les workflows/runs mais n'expose pas l'API POST `workflow_dispatch`. Le lancement réel de `provider-check.yml` avec les deux inputs à `false` reste donc à effectuer depuis l'interface GitHub Actions par un mainteneur. L'activation d'un test live reste désactivée et n'est pas demandée pour cette vérification par défaut.
- **Limitations restantes :** le comportement de dispatch manuel est couvert par le contrat CI et la syntaxe est validée, mais aucun run `workflow_dispatch` réel de `provider-check.yml` n'est encore disponible comme preuve d'exécution. Aucun fournisseur n'est déclaré opérationnel sur la base de cette correction.
- **Statut :** CORRECTIF ET CONTRATS CI VALIDÉS — RUN MANUEL RÉEL EN ATTENTE.


### INC-CI-006 — Contrôle des SHA d'actions limité au seul workflow runtime

- **Identifiant :** INC-CI-006.
- **Sévérité :** P2 — couverture incomplète du garde-fou de supply-chain CI.
- **Symptôme confirmé :** le job D vérifiait les SHA complets uniquement dans `.github/workflows/runtime-reliability.yml`, alors que l'exigence s'applique à tous les workflows du dépôt.
- **Cause confirmée :** le validateur lisait un seul fichier au lieu de parcourir l'ensemble de `.github/workflows/`.
- **Fichier concerné :** `.github/workflows/runtime-reliability.yml`.
- **Correctif appliqué :** le contrôle parcourt maintenant les 18 fichiers `.yml/.yaml`, ignore uniquement les actions locales et les références `docker://`, et exige un SHA hexadécimal complet de 40 caractères pour chaque action externe.
- **Test de reproduction :** le job D doit échouer si une action externe d'un workflow quelconque est référencée par tag ou SHA incomplet ; il doit passer lorsque toutes sont épinglées.
- **Résultat :** run [#50753685329](https://github.com/tlenenao/geostudio/actions/runs/50753685329), job D SUCCESS ; log explicite `Workflow action pinning: OK (18 workflow files)`.
- **Statut :** CORRIGÉ ET VALIDÉ EN RÉEL.
