# ADR 0040 — UI générative (OpenUI / A2UI) et plateforme universelle de composants : cadrage (proposition)

> **Amendement du 2026-12-24 (décision de Tanguy) : le traducteur A2UI est retiré.** `core/app/genui/a2ui.py`
> et le format `"a2ui"` de `compose_ui` n'existent plus (refus typé `unsupported_format`) ; OpenUI et JSON Forms
> sont conservés. Le texte ci-dessous reste le récit de la décision d'origine et n'est pas réécrit.

- Statut : **acceptée** (2026-12-22, Tanguy) : **option C retenue** (plateforme universelle de composants, manifeste v2), contre la
  recommandation d'origine (A). Phasage, périmètre et articulation avec le SDK ouvert (ADR 0031, qui devra être
  remplacé explicitement par un nouvel ADR) renvoyés au brainstorming global de réorganisation du dépôt ; aucun
  code ni dépendance avant ce cadrage.
- Source : issues #281 (GenUI OpenUI/A2UI) et #283 (plateforme universelle de composants) ; ADR 0031 ;
  `CLAUDE.md` « Règles d'architecture non négociables » ; `docs/vision/2026-12-06-feuille-de-route-v1.0.md` (§ 1 : « la 1.0 est un programme de consolidation, pas d'extension » ; § 4 Post-1.0).
- Cette proposition ne ferme pas les issues : références `Refs #281`, `Refs #283`.

## Constat vérifié dans le code

- **Un seul runtime** : `AppRenderer({ config, mode })` (`shell/src/builder/AppRenderer.tsx:88`, modes
  edit/preview/runtime, `editable = mode === "edit"` l. 111), conforme à la règle 3 de CLAUDE.md.
- **Registre React interne** : `WidgetDefinition` (`shell/src/builder/registry.ts:24`) = type, props par
  défaut, `events`, `actions`, `configSchema` (sous-ensemble scalaire éditable par le copilote), `PropsPanel`,
  `Component`. Ce n'est pas un manifeste indépendant du framework : il contient des composants React.
- **Extensions** : manifeste déclaratif (`shell/src/builder/wc/manifest.ts`, props scalaires + `dataSource`,
  `events`, `actions`, `permissions`, `sdkVersion`), adaptées au registre par `registerWcWidget.ts`,
  exécutées par `WcHost.tsx` (in-DOM) ou `sandbox/SandboxHost.tsx` (iframe, ADR 0031). Le contrat DOM v1
  et le protocole v1 sont **gelés** (`domContract.ts`, test de parité `domContract.test.tsx`).
- **Validation côté cœur** : `core/app/configs/widget_registry.py` n'accepte que les types natifs listés dans
  `builtin_widget_types.json` (tenu en parité avec le registre React par un test) ou l'id d'une extension
  activée du tenant. Le document (AppConfig) est donc déjà un schéma validé à l'écriture.
- **Copilote** : il agit par opérations sur le document (`shell/src/builder/copilot/applyClientOp.ts` :
  « toute opération traverse le même chemin que l'UI manuelle »), appliquées via `setDraft` (undo SP-19).
  Le copilote modifie donc déjà le **même modèle canonique** que le builder ; le besoin nouveau de #281
  est une surface **éphémère** (réponse interactive non enregistrée), pas un second éditeur.

## Analyse

Ce qui est déjà vrai : un modèle canonique unique, une mutation commune manuelle/IA, une validation
cœur, un SDK de tiers sandboxé et gelé. Ce qui manque pour #281 : un format de description d'UI
éphémère et un moyen de le rendre depuis le chat. Ce qui manque pour #283 : un manifeste de composant
indépendant du framework avec des « capacités » (données, sélection, événements) et des adaptateurs
de rendu interchangeables.

Risques (hypothèses, non mesurées) :

1. **Second modèle de document.** OpenUI Lang ou A2UI comme format canonique violerait la règle 2
   (document déclaratif schématisé unique). Seule une traduction *vers* `AppConfig` ou un sous-ensemble
   de widgets du catalogue est compatible.
2. **Surface d'attaque.** Une UI produite par un LLM qui appelle des actions/données = un nouveau
   chemin d'exécution ; il devrait traverser `can()` et les opérations existantes, jamais un client
   propre au moteur GenUI. Le copilote a déjà sa gouvernance (`core/app/copilot/governance.py`, jeton de
   confirmation).
3. **Contrat gelé et coût de 1.0.** ADR 0030 et 0031 gèlent contrat DOM v1 / protocole v1. Un manifeste
   « universel » v2 ouvrirait une seconde génération de SDK avant d'avoir un auteur tiers réel.
4. **Abstraction sans cas d'usage** : le garde-fou de #283 lui-même (« pas d'abstraction universelle
   théorique ») n'est pas satisfait tant qu'aucun deuxième renderer concret n'est demandé.
5. **Portée 1.0** : la feuille de route gèle toute capacité qui ne sert pas les portes de la 1.0.

## Options

- **A. Différer post-1.0 avec critère d'entrée explicite (recommandée).**
- **B. POC borné maintenant** : copilote génère une composition à partir du catalogue existant, rendue
  éphémèrement par `AppRenderer` en mode `preview`, convertible en `AppConfig`. Coût : une tranche,
  mais détourne la 1.0.
- **C. Plateforme universelle (#283 complète)** : manifeste v2 + capacités + adaptateurs multiples.
  **Retenue par Tanguy le 2026-12-22** (l'analyse d'origine la jugeait prématurée et en tension avec le gel du contrat ; cette tension est à résoudre au cadrage, pas niée).

## Recommandation

**A.** Poser le critère, ne rien construire. Si Tanguy veut avancer sans attendre, **B réduit** est
l'unique voie compatible avec les règles (réutilise le registre, aucun second modèle, aucune dépendance de
production) ; C n'est à reconsidérer qu'après B.

## Ce qui doit être vrai pour reprendre (critère d'entrée)

1. La 1.0 est publiée et les portes de `scripts/release/check_gates.py` sont vertes.
2. Un besoin utilisateur concret est documenté : au moins deux requêtes du copilote dont la réponse
   gagne nettement à une UI interactive (ex. les quatre cas de #281), vues en usage réel.
3. Le copilote est activé et utilisé en production sur au moins une instance (mesure d'usage), sinon
   le gain d'une UI générative est invérifiable.
4. Le POC de B est cadré : rendu par `AppRenderer` (pas de second moteur), traduction vers `AppConfig`
   ou refus, actions et données **par les opérations existantes** (donc par `can()`), test d'alternance
   copilote → édition visuelle → copilote sans perte.
5. Pour #283 : un second renderer ou un auteur de composant tiers réel exprime le besoin ; décision
   sur l'évolution du contrat DOM v1 prise par un nouvel ADR remplaçant 0031 explicitement.
6. Évaluation OpenUI/A2UI : licence compatible Apache-2.0, maturité, pas de dépendance à un fournisseur
   LLM ou cloud, et traduction possible vers `AppConfig` (à démontrer, non présumé).

## Conséquences

- Aucun changement de code à ce stade. #281 et #283 restent ouvertes, rattachées au brainstorming global ; le
  critère d'entrée ci-dessous devient la liste des **prérequis à lever** (ou à réviser explicitement) par le cadrage.
- Pas de nouvelle dépendance ni de nouveau type persistant.

## Critère de clôture de #281 et #283

Tanguy tranche A, B ou C. Si A : étiquette « post-1.0 » et renvoi vers cet ADR (issues laissées ouvertes
ou fermées « différées » à son choix). Si B : un plan SP dédié avec les critères du POC révisé de #281.
