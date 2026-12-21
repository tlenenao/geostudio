# 05 — Produit et expérience utilisateur (parcours, cohérence, complétude face au marché)

Base : branche `analyse-v1.0` @ `5bb44ab8` (v0.2.0). Lecture seule. Sources relues : `audit-2026-10-16/99-synthese.md`, `parcours/*.md` (6 personas), `concurrents/{arcgis-apps,oss-geo,france,tendances-ia,data-bi}.md`, `2026-09-24-diagnostic-ui-ux.md`, `2026-10-23-plan-lancement-grand-public.md`, vision (`2026-07-15-vision-geostudio.md`, `2026-07-04-plateforme-webgis-nouvelle-generation.md`). Chaque constat d'audit antérieur repris a été revérifié dans le code (piège n°12) : statut indiqué.

## 1. État des lieux mesuré

| Mesure | Valeur | Preuve |
|---|---|---|
| Routes du shell | **32** : 25 protégées (dont 8 `/admin/*` et 1 `/internal/*`) + 7 publiques/hors chrome | `shell/src/shell/routes.tsx:279-405` |
| Domaines de la barre de navigation | 8, dont **5 ne sont que le catalogue filtré par `?type=`** (Cartes, Données, Apps & sites, Automatisation, Analytique) | `shell/src/shell/chrome/domainRoutes.ts:9-30` |
| Listes en double | `/bookmarks` = catalogue `fixedType="bookmark"` = `/?type=bookmark` ; `/reports` = catalogue `fixedType="report"` | `routes.tsx:122-131,244-253`, `CatalogPage.tsx:199-215` |
| Types de ressource / kinds créables | 13 types d'item ; 7 kinds dans « Nouveau » (app, dashboard, map, site, dataset, pipeline, visual-query) | `shell/src/api/types.ts:5-18`, `shell/src/shell/NewItemButton.tsx:26` |
| Destinations Paramètres/Administration | 9 (général + 8 admin) | `shell/src/shell/chrome/SettingsNav.tsx:21-50` |
| Widgets de builder / gabarits | ~33 types de widget ; 13 gabarits, aucun ne porte de données | `builder/widgets/*.tsx`, `builder/templates.data.json` |
| Écrans de consultation d'un même contenu | 5 (`/apps/:pk`, `/public/items/:pk`, `/embed/:token`, `/sites/:slug`, `/public/datasets/:id`) | `routes.tsx:399-405` |
| Surface fonctionnelle | 274 routes REST ; **346 fonctionnalités inventoriées sur 66 libellés de domaine** (« Carte », « Cartes », « Cartographie » coexistent) | `grep @router` sur `core/app` ; `docs/revue/inventaire-fonctionnalites.jsonl` |
| i18n | 2395 clés fr = 2395 clés en (parité complète de l'interface) | `shell/src/i18n/catalog.fr.ts`, `domains/*.ts`, `en/*.ts` |
| Notes des parcours personas (2026-10-16) | admin 5,8 · analyste SIG 4,4 · data engineer 4,3 · **décideur 4,4** · dev tiers 5,0 · auditeur 7,4 → **moyenne 5,2/10** | `audit-2026-10-16/parcours/*.md` §1 |
| Parité marché (moyenne des 8 référentiels) | ~61 % (EB 70, Dashboards 50, Field Maps 12, StoryMaps 25, France 52) | `99-synthese.md` §2 |
| Copilote IA | monté sur 3 écrans seulement (builder d'app, SQL Lab, requête visuelle) ; `CORE_LLM_PROVIDER` vide par défaut | `grep CopilotPanel` ; `.env.example:89` |

Lecture : le produit est **large et techniquement sain** (5 parcours sur 6 sans blocage d'infrastructure, a11y axe à 0 violation, i18n complète), mais l'expérience est celle d'une **collection d'outils derrière un catalogue unique** : la navigation simule des espaces qui n'existent pas, et aucun parcours n'enchaîne données → carte → app → partage sans que l'utilisateur sache déjà où aller.

## 2. Forces à préserver

- Import de fichier qui ouvre directement une carte auto-cadrée (`ImportFileButton.tsx:288-293`) : le meilleur embryon de « wow ».
- Un seul runtime `AppRenderer` pour app, dashboard, site, public, embed (règle d'archi n°3) : rend la fusion de surfaces bon marché.
- Contexte analytique temps × emprise + cross-filter + signets à URL `?ctx=` : différenciateur réel face à EB/Dashboards.
- Sécurité unifiée visible (RLS, masquage, limites géo) et copilote sous `can()` avec confirmation d'écriture : argument de confiance pour le secteur public.
- Parité fr/en, axe 0 violation, `<main>`/`<h1>` partout, ⌘K : socle a11y/i18n rare dans l'OSS géo.

## 3. Constats

Classés par valeur/effort (les premiers = fort impact, faible effort).

| id | type | constat | preuve | impact | effort | v1.0 |
|---|---|---|---|---|---|---|
| UX-01 | améliorer | **Navigation en trompe-l'œil** : 5 des 8 domaines pointent vers le même catalogue filtré ; « Analytique » ouvre la liste des signets, qui contient un lien vers `/bookmarks`, qui est la même liste. Le commentaire du code dit « en attendant SP-30b+ » : l'attente est devenue l'état final. | `domainRoutes.ts:3-8,9-21` ; `routes.tsx:122-131` ; `CatalogPage.tsx:204-208` | fort | M | bloquant |
| UX-02 | améliorer | **Le persona n°1 (décideur) reçoit le rôle Créateur** : tout nouveau compte OIDC est Créateur (menus Nouveau/Importer sur mobile), alors que le guide de démarrage promet « Lecteur ». Doc fausse + produit sur-exposé au consommateur. Décideur F8 (note de rôle) toujours vrai. | `core/app/users/repository.py:53-58` ; `docs/guides/demarrage.md:11-13` ; vision `plateforme-webgis-nouvelle-generation.md:84-85` | fort | S | bloquant |
| UX-03 | améliorer | **La page d'usage d'une app n'a ni retour, ni cloche, ni en-tête** (route hors `ProtectedLayout`) : l'élu qui reçoit un lien est enfermé dans la page. Décideur F7 toujours vrai. | `routes.tsx:399` ; `AppRuntimePage.tsx:230` (seul `<h1 sr-only>`, aucun lien) | fort | S | bloquant |
| UX-04 | améliorer | **KPI faux sans avertissement sur `sum`** : le `count` a été corrigé (`total`), mais `sum` additionne la page chargée (100 lignes) ; `SampleBadge` existe sur carte/graphique/pivot mais pas sur l'indicateur. AUD-002 partiellement vrai. | `builder/widgets/indicator.tsx:192-196` ; `SampleBadge` importé dans `chart.tsx:26`, `pivot.tsx:9`, `mapWidget.tsx:34`, absent d'`indicator.tsx` | fort | S | bloquant |
| UX-05 | enrichir | **Pas de « wow » en 5 minutes** : le seed de démo est une commande CLI (`docker compose exec core …`), le catalogue vide dit seulement « Créez votre première carte… », les 13 gabarits n'apportent aucune donnée (AUD-022 partiel : liaison à une collection existante seulement). Un nouvel utilisateur ne voit rien de différenciant sans préparer ses propres données. | `README.md:101-107` ; `i18n/domains/misc.ts:72-73` ; `CatalogPage.tsx:418-422` ; `NewItemButton.tsx:48-51` | critique | M | bloquant |
| UX-06 | enrichir | **Aucun chaînage entre objets** : après l'import → carte, rien ne propose « faire un tableau de bord / une app / un partage de cette carte ». Le menu d'item se limite à modifier/partager/publier/vignette/programmer un rapport/supprimer. L'utilisateur doit savoir qu'il faut repasser par Nouveau → Dashboard → choisir la source. | `shell/src/shell/ItemActions.tsx` (clés `actions.*`) ; aucun `createDashboardFrom*` (grep vide) | fort | M | bloquant |
| UX-07 | améliorer | **Le différenciateur IA est invisible** : copilote absent de « Nouveau », du catalogue, de l'éditeur de carte et du runtime ; désactivé par défaut. Le cas d'usage prioritaire de la vision « interroger en langage naturel » n'est pas servi au décideur. | `grep CopilotPanel` → `AppBuilderPage`, `SqlLabPage`, `VisualQueryWizardPage` seulement ; `NewItemButton.tsx` (0 occurrence `copilot`) ; `.env.example:89` ; vision `plateforme-webgis…:93` | fort | M | bloquant |
| UX-08 | améliorer | **Partage incomplet d'un tableau de bord** (décideur F1, partiel) : l'avertissement de dépendances existe mais exclut explicitement les sources passant par un dataset ; le widget affiche toujours « Erreur de données » sans cause ni action. | `shell/src/shell/referencedCollections.ts:5-9,19-21` ; `builder/widgets/chart.tsx:419,448` (`common.dataError`) | fort | M | bloquant |
| UX-09 | optimiser | **Trois portes vers le même objet** : app, dashboard et site sont trois kinds du même runtime ; « requête visuelle » et « pipeline » sont deux kinds pour un seul objet `pipeline`, avec routage à deviner (`resolvePipelineEditorPath`). 7 choix dans « Nouveau » dont 4 redondants. | `NewItemButton.tsx:26,109-113` ; `resolvePipelineEditorPath.ts:10-17` ; CLAUDE.md règle n°3 | moyen | M | souhaitable |
| UX-10 | optimiser | **Route de développement exposée en production** : `/internal/kit-gallery` accessible à tout utilisateur authentifié. | `routes.tsx:388` ; `routeReachability.test.ts:38` | moyen | S | bloquant |
| UX-11 | améliorer | **Libellés incohérents** : le domaine « Tâches » affiche la page d'usage (`UsagePage`) ; SQL Lab n'est atteignable que par un lien conditionnel dans la liste des signets ou ⌘K, alors que le guide écrit « Analytique → SQL Lab ». | `routes.tsx:389-395` ; `catalog.fr.ts:63` ; `CatalogPage.tsx:209-215` ; `demarrage.md:35` | moyen | S | bloquant |
| UX-12 | améliorer | **Alertes sans écran propre** : ouvrir une alerte du catalogue redirige vers l'édition de son dataset ; un décideur (lecteur) ne peut ni s'abonner ni voir ses alertes ailleurs que dans la cloche. (L'envoi aux groupes du partage est corrigé, AUD-130.) | `shell/useOpenItem.ts:67-79` ; `core/app/alerts/jobs.py:599-603` | moyen | M | souhaitable |
| UX-13 | améliorer | **5 URL de consultation pour un même contenu**, choisies selon le contexte (auth, publié, lien, site, dataset) : pas d'URL canonique à partager, l'utilisateur ne sait pas laquelle donner. | `routes.tsx:399-405` | moyen | M | souhaitable |
| UX-14 | améliorer | **Cibles tactiles et options inadaptées au décideur** : menu ⋮ des widgets en `px-1 text-xs` (< 24 px, WCAG 2.5.8), GeoJSON/GPKG proposés sur un KPI ; filtre de période = deux `<input type=date>` sans plage prédéfinie (« 7 jours », « mois en cours »). Décideur F5/F6 toujours vrais. | `builder/widgets/ExplorerMenu.tsx:14,120` ; `dateRangeFilter.tsx:58-66` | moyen | S | bloquant |
| UX-15 | enrichir | **Pas d'aperçu mobile dans le builder** alors que le persona prioritaire est sur mobile : `breakpoints: {}` et aucun sélecteur d'appareil. | `builder/PageManager.tsx:27` ; grep `previewDevice` vide | moyen | M | souhaitable |
| UX-16 | enrichir | **Fonds et référentiels français absents d'office** : ni fond IGN, ni cadastre, ni couche administrative préconfigurés ; seulement des fonds par tenant à créer. C'est le « wow » attendu par une collectivité. | `concurrents/france.md:11,19` ; `/v1/basemaps` par tenant | fort | M | souhaitable |
| UX-17 | améliorer | **Surface livrée sans écran** : les contrôles de qualité de collection (`quality-checks`) n'ont aucune UI (types générés seulement). Classe « livré ≠ visible ». | `core/app/quality/routes.py:50,95,111` ; shell : seul `api/generated/core-schema.d.ts` | moyen | S | souhaitable |
| UX-18 | enrichir | **Pas de déclaration d'accessibilité RGAA** ni de page dédiée ; axe couvre environ un tiers des critères. Exigence légale pour la cible secteur public (porte G8 du plan v0.2.0 non tenue). | grep `rgaa\|déclaration d'accessibilité` dans `shell/src` = 0 ; `france.md:28` | fort | M | bloquant |
| UX-19 | améliorer | **La promesse 1.0 de la vision est une promesse d'infrastructure** (Kubernetes, Helm, multi-tenant, SSO, audit, marketplace), sans persona ni parcours ; deux de ses 6 items sont absents (tenant toujours « default », AUD-010 différé ; aucune marketplace). | `docs/vision/2026-07-15-vision-geostudio.md:199-205` ; `core/app/auth/dependency.py:205` (AUD-010) | fort | S | bloquant |
| UX-20 | améliorer | **Les portes de lancement sont toutes techniques** : les 9 portes G1-G9 ne contiennent aucun critère de parcours, d'onboarding ou de cohérence de navigation. | `2026-10-23-plan-lancement-grand-public.md:9-19` | fort | S | bloquant |
| UX-21 | optimiser | **Pas de taxonomie produit** : 346 fonctionnalités rangées sous 66 libellés de domaine hétérogènes. Impossible de dire ce qu'est la 1.0 en une phrase. | `docs/revue/inventaire-fonctionnalites.jsonl` (comptage par `domaine`) | moyen | S | souhaitable |
| UX-22 | optimiser | **Palette de pipeline surdimensionnée pour un no-code** : 91 op exposées par défaut (121 avec flags), 13 gabarits d'app dont plusieurs de niche (comparateur, galerie de fonds, atlas) : le choix noie la découverte. | CLAUDE.md « Lot 9 » ; `builder/templates.data.json` (13 entrées) | moyen | S | souhaitable |
| UX-23 | enrichir | **Aucune collaboration** (commentaires, annotations partagées, mentions) : AUD-147 toujours vrai, c'est l'argument central de Felt. | grep `Comment` sur `core/app` vide | moyen | L | post-1.0 |
| UX-24 | enrichir | **Pas d'import de projet QGIS ni de style SLD** (export SLD seul) : le géomaticien ne peut pas « publier son projet » comme sur QGIS Cloud. | `concurrents/oss-geo.md:30` ; `core/app/styles/sld.py` | moyen | L | souhaitable |
| UX-25 | enrichir | **Pas de tuilage pré-généré (PMTiles/MBTiles)** : plafond 5000 entités par tuile dynamique ; les gros jeux importés (point fort de Felt) sont échantillonnés. | `core/app/features/tiles.py:49` ; grep `pmtiles` vide | moyen | L | post-1.0 |

### Parcours « wow » en 5 minutes : existe-t-il ?

**Non, pas sans préparation.** Le meilleur chemin actuel, chronométré par lecture du code : `bootstrap-env.sh` + `compose up` → connexion (mock) → **catalogue vide** → Importer un fichier → carte auto-cadrée (bon moment) → puis impasse : pour un tableau de bord il faut Nouveau → Dashboard → gabarit → lier une collection → ajouter des widgets à la main ; le copilote est éteint ; le partage à un élu exige de partager 3 objets. Le parcours cible proposé pour la 1.0 :

1. Premier écran = **« Démarrer » avec 3 cartes** : « Importer mes données », « Explorer un exemple » (jeu de démo chargé depuis l'UI, pas en CLI), « Décrire ce que je veux » (copilote).
2. Fichier déposé → carte stylée auto (fait) → bouton **« Créer un tableau de bord à partir de cette carte »** (KPI + graphique + carte + filtre de période pré-câblés sur la collection).
3. **« Partager »** propage le droit de lecture aux données dépendantes et affiche un lien unique (une URL canonique), lisible sur mobile avec retour et cloche.

### 10 manques face au marché qui freinent l'adoption

| # | Manque | Référence | Constat lié |
|---|---|---|---|
| 1 | Données d'exemple et contenus prêts à l'emploi dans l'UI | ArcGIS Online (Living Atlas), Felt | UX-05, UX-16 |
| 2 | Enchaînement « carte → app/dashboard → partage » en un geste | ArcGIS Online « Create app », Felt | UX-06, UX-08 |
| 3 | IA de création accessible dès l'entrée, et question en langage naturel côté lecteur | Felt AI, ArcGIS assistants, Superset/Looker agents | UX-07 |
| 4 | Aperçu responsive / mise en page mobile dans le builder | Experience Builder | UX-15 |
| 5 | Fonds et référentiels nationaux (IGN, cadastre, découpages) prêts | AGOL Living Atlas, geOrchestra | UX-16 |
| 6 | Filtres natifs riches (plages prédéfinies, filtres en cascade, drill-down) | Superset, Dashboards | UX-14 |
| 7 | Collaboration : commentaires, annotations partagées | Felt | UX-23 |
| 8 | Publier un projet QGIS (styles, mises en page) | QGIS Cloud | UX-24 |
| 9 | Gros volumes fluides (tuiles pré-générées) | Felt, Mapbox | UX-25 |
| 10 | Organisation SaaS multi-tenant (inscription, organisation, invitations) | ArcGIS Online, Felt | UX-19 (AUD-010) |

## 4. Ce que « parfait en 1.0 » veut dire pour ce domaine

| # | Porte go/no-go | Mesure |
|---|---|---|
| P1 | **Parcours wow** : sur instance neuve, un utilisateur neuf passe de « fichier » (ou « exemple ») à **tableau de bord partagé ouvert sur mobile par un second compte**, sans CLI | ≤ 5 min et ≤ 15 clics, spec E2E dédiée verte |
| P2 | **Navigation honnête** : chaque entrée de navigation ouvre un écran distinct ; 0 liste en double ; 0 route `/internal` en prod ; ≤ 6 entrées de premier niveau | test de routes + `routeReachability` étendu |
| P3 | **Personas** : les 6 parcours de l'audit 2026-10-16 rejoués sur stack réelle | chaque note ≥ 7/10, aucune étape < 5 (décideur mobile inclus) |
| P4 | **Chiffres justes** : aucun widget n'affiche un agrégat calculé sur une page partielle sans badge | test paramétré sur tous les widgets à agrégat |
| P5 | **Accessibilité déclarée** : déclaration RGAA publiée (taux mesuré par audit manuel) + cibles ≥ 24 px vérifiées automatiquement | page de déclaration + règle de test |
| P6 | **Produit en une phrase** : taxonomie ≤ 8 domaines de l'inventaire, README et écran d'accueil disant la même promesse | revue Tanguy + `feature_health_cli` regroupé |

## 5. Ce qu'il faut supprimer ou geler avant 1.0

| Surface | Action | Raison |
|---|---|---|
| `/internal/kit-gallery` | retirer du routeur de production (build dev seulement) | UX-10 |
| Domaines Cartes/Données/Apps/Automatisation/Analytique en `?type=` | remplacer par **4 espaces** : Accueil/Catalogue, Créer (cartes, apps), Données (collections, imports, pipelines), Administration ; « Vues » et « Rapports » deviennent des onglets du catalogue | UX-01, UX-11 |
| Kinds `dashboard` et `site` dans « Nouveau » | fusionner en « App » avec gabarits (dashboard, site, story) ; garder les kinds en interne | UX-09 |
| Kind `visual-query` | devenir un mode de l'éditeur de pipeline, pas un type créable | UX-09 |
| Gabarits de niche (comparateur, galerie de fonds, atlas, deux colonnes) | ne garder que 5 gabarits, chacun livré avec des données d'exemple | UX-05, UX-22 |
| Op de pipeline expérimentales (32) et op avancées | rester masquées ; palette « essentiels » (~25 op) par défaut, reste derrière « Avancé » | UX-22 |
| Widget « Analyse » (10 outils de pipeline dans un widget) | geler hors des gabarits par défaut | double emploi avec pipelines |
| `/tasks` libellé « Tâches » | renommer « Activité » ou fusionner dans Paramètres | UX-11 |

## 6. Questions produit pour Tanguy

1. **Qui est l'utilisateur d'entrée de la 1.0 ?** Décideur consommateur (vision : persona n°1) ou créateur ? Cela fixe le rôle par défaut (UX-02) et l'écran d'accueil.
2. **1.0 auto-hébergée mono-organisation ou SaaS multi-tenant ?** La vision 1.0 promet le multi-tenant, AUD-010 est différé : il faut retirer la promesse ou la livrer.
3. **Le copilote fait-il partie de la promesse par défaut ?** Si oui, quel fournisseur sans configuration (modèle local, clé fournie) ; sinon, retirer l'IA du pitch d'accueil.
4. **Positionnement** : la réponse Q2 (« produit horizontal, parité FME ») contredit la cible collectivités françaises (IGN, RGAA, cadastre). Laquelle porte l'annonce 1.0 ?
5. **Fusion App/Dashboard/Site** en un seul type visible : acceptable pour la compatibilité MCP/API (les kinds restent en interne) ?
6. **Jeu de démonstration embarqué** : données françaises ouvertes (BAN, ADMIN EXPRESS, un extrait de cadastre) dans l'image, ou téléchargées au premier lancement ?
