# Note de décision — plateforme de composants (#283) et UI générative (#281), état au 2026-12-24

Statut : **note d'aide à la décision**, ne tranche rien. Auteur : Claude. Pour : Tanguy.
Sources internes relues dans le code de `dev` (cc95e9aae), pas dans les récits.

## 1. Ce qui est déjà tranché (ne pas rouvrir)

- ADR 0040 (2026-12-22) : option C retenue (plateforme universelle), contre la recommandation d'origine A.
- ADR 0042 : manifeste de composant v2 (JSON Schema, `capabilities`, `effects`), contrat DOM v1 gelé jusqu'en 2.0.
- ADR 0043 : UI éphémère = **sous-ensemble d'`AppConfig`** ; aucune dépendance OpenUI/A2UI, des traducteurs maison
  convertissent *vers* ce format. ADR 0047 (registre local, signature des manifestes) : **proposée**, non arbitrée.

## 2. Ce qui existe dans le code (vérifié)

Présent : `core/app/configs/component_manifests.py`, `ephemeral_ui.py` ; `core/app/genui/{a2ui,openui,jsonforms,adapter}.py`
(traducteurs fermés par défaut) ; outil MCP `compose_ui` (`core/app/mcp/tools/ui.py`) ; `shell/src/renderers/dom/`
(second renderer sans React, parité testée) ; `shell/src/builder/copilot/ephemeralUi.ts`. Le premier critère de #283
(« second renderer concret ») est donc satisfait ; les issues décrivent un état antérieur.

## 3. État de l'art (lu le 2026-12-24)

- OpenUI, https://github.com/thesysdev/openui : licence MIT ; « compact, streaming-first language for model-generated
  UI » (OpenUI Lang) ; une vingtaine de paquets (`lang-core`, `react-lang`, `react-ui`, runtimes Vue/Svelte/Angular/mobile) ;
  composants restreints à ceux enregistrés ; paquet `@openuidev/a2ui` (client A2UI v1.0). Page sans release ni date de
  dernier commit : maturité non établie par cette lecture ; 25,2 k étoiles, 131 issues ouvertes.
- A2UI, https://github.com/a2ui-project/a2ui et https://a2ui.org/ : Apache-2.0 ; protocole v1.0 (message `createSurface`
  vu) ; UI = données déclaratives « jamais du code exécutable », catalogue verrouillé par l'hôte ; renderers React,
  Angular, Lit, Flutter, SwiftUI ; HTML/JS généré possible mais en iframe sandbox. Releases vides, mainteneurs non nommés.
- Non lu : les spécifications détaillées (le dépôt a été fixé par nos traducteurs aux commits `e5b34f59902b` et
  `96cbaec170c2`, cités dans `core/app/genui/`). Statut stable/draft d'A2UI v1.0 non confirmé par la page.

## 4. Options restantes

- **O1. Statu quo ADR 0040/0043** : format maison + traducteurs fermés. Aucune dépendance, aucun second modèle ;
  coût : suivre deux specs tierces mouvantes (épinglage de commit, tests fuzz).
- **O2. Adopter un renderer tiers** (`react-lang` ou client A2UI) : gain de streaming/ergonomie ; coût : second
  modèle de rendu, surface d'attaque, dépendance à un projet sans release lisible. Contredit l'ADR 0043.
- **O3. Geler** : ne plus étendre (traducteurs, renderer DOM) tant qu'aucun usage réel du copilote n'est mesuré
  (critères 2-3 de l'ADR 0040).

## 5. Recommandation

O1 maintenu, avec arrêt d'extension (O3) sur les traducteurs jusqu'à mesure d'usage ; ne pas adopter O2 avant une
release publiée et datée des deux projets. **Fusionner #281 dans #283** : l'ADR 0040 les traite déjà ensemble, #281
n'a plus de reste propre (ADR 0043 + `compose_ui` + traducteurs). Garder un seul ticket « Component Platform »
avec une liste de cases (C0 livré, C1 livré, ADR 0047 en attente, évolution contrat DOM v2 non engagée).

## 6. Questions à Tanguy

1. Fusion : (a) fermer #281 en renvoyant à #283 ; (b) garder les deux ouvertes ; (c) fermer les deux, suivi par ADR.
2. Traducteurs OpenUI/A2UI : (a) étendre au fil des demandes ; (b) geler jusqu'à mesure d'usage ; (c) retirer A2UI.
3. ADR 0047 (registre local, signature) : (a) accepter tel quel ; (b) différer post-1.0 ; (c) rejeter.
   → **(a) retenu le 2026-12-24** (décision de Tanguy) ; questions ouvertes tranchées dans l'ADR.
