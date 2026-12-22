# Feuille de route GeoStudio v0.2.0 → v1.0 (2026-12-06)

Source : analyse profonde en 8 domaines, `docs/revue/analyse-v1.0/01` à `08` (≈ 205 constats prouvés
`chemin:ligne`, sur `origin/main` @ `5bb44ab8`, release v0.2.0). Les constats sont cités par leur id
(`CORE-nn`, `SEC-nn`, `DATA-nn`, `SHELL-nn`, `UX-nn`, `OPS-nn`, `GEO-nn`, `QDC-nn`). Les plus graves
ont été revérifiés à la main dans le code avant d'écrire ce document (§ 7).

**Statut : décisions actées par Tanguy le 2026-12-06 (§ 6).** Les mentions *(défaut proposé)* du
corps sont confirmées, sauf D6 (SDK ouvert aux tiers), D7b (vLLM), D10 (auto-évaluation) et D11
(pas d'engagement de support), répercutées ci-dessous. À reporter dans les arbitrages de
`2026-07-04-feuille-de-route-geostudio.md` § 8.

---

## 1. Diagnostic en une page

GeoStudio v0.2.0 est **large et bien outillé** : 5 600 tests cœur et 3 200 shell, une couverture
de 93 %, des pipelines d'environ 155 op, la chaîne données → carte → app → portail, le MCP sous
`can()`, STAC/DCAT/OGC, un Helm et des images signées. Ce qui le sépare d'une 1.0 n'est **pas un
manque de fonctionnalités**. Ce sont cinq défauts transversaux, visibles dans tous les domaines :

| # | Défaut transversal | Ce que ça veut dire | Constats |
|---|---|---|---|
| T1 | **Vert ≠ juste, toujours** | Distances en degrés sans le dire, KPI `sum` sur 100 lignes sans badge, tableau trié sur la 1re page, sorties non déterministes (19 `row_number() OVER ()`), pipelines lisant un lac périmé. Aucun oracle indépendant ne vérifie les chiffres, et le « score santé » de 98,7 ne mesure que la couverture. | DATA-01/02/03/06/09, SHELL-05, UX-04, QDC-03/04 |
| T2 | **Aucun contrat n'est figé** | L'OpenAPI publiée omet environ 50 routes (exportée avec les flags éteints). Les versions restent à 0.1.0 partout. Les documents déclaratifs n'ont pas de `schemaVersion`, les codes d'erreur dérivent du texte, il n'existe ni politique de dépréciation ni détection de rupture. La 0.2.0 a cassé `/v1` sans règle écrite. | CORE-02/03/15/16, GEO-02/03/04, QDC-01/09 |
| T3 | **Le chemin réel n'est jamais prouvé** | L'installeur est testé contre un faux `docker`. Aucun test de montée N-1 → N. Le drill de restauration est resté rouge 5 semaines sans que personne le voie. Les 765 tests de parcours sur stack réelle ne tournent jamais en CI, et l'E2E en CI est 100 % mocké avec `retries: 2`. | OPS-03/04/06/07, QDC-05/07, SHELL-11 |
| T4 | **Le déploiement par défaut n'est pas défendable** | Un superutilisateur `gis` unique sert au cœur, aux workers **et** à Keycloak. Realm livré avec `sslRequired: none`, des comptes de démo et ROPC. Clé `age` privée dans l'historique de `main`. Martin, sans usage produit, publie tout en contournant la RLS. Les scopes MCP ne sont jamais exigés. Tailscale obligatoire, aucune sauvegarde par défaut, alertes envoyées vers `127.0.0.1:1`. | SEC-01/02/05/06/07/08, GEO-05/23, OPS-01/02/10 |
| T5 | **Le produit est dispersé** | 5 des 8 domaines de navigation ouvrent le même catalogue filtré. Pas de parcours « wow » sans CLI. Le copilote (le différenciateur) est invisible et éteint. Le décideur (persona n°1) reçoit le rôle Créateur. Moyenne des parcours personas : 5,2/10. | UX-01/02/03/05/07/19/20 |

Conséquence : **la 1.0 est un programme de consolidation, pas d'extension.** Toute capacité
nouvelle qui ne sert pas l'une des portes du § 2 est post-1.0.

---

## 2. Ce que « v1.0 parfaite » veut dire : 13 portes go/no-go

« Parfait » n'est pas vérifiable. La 1.0 sort quand **les 13 portes sont vertes**. Un écart se
corrige, ou se déclare par écrit dans les notes de version.

**Promesse 1.0 (par persona, UX-19 ; source : `shell/e2e/journeys/personas.json`) :** une plateforme
géospatiale open-source, auto-hébergée par chaque organisation, francophone d'abord, où :

- **le décideur** ouvre sur son téléphone le tableau de bord partagé par son service et lit des chiffres justes, sans formation ;
- **l'analyste SIG** importe son fichier, le croise avec les référentiels IGN et publie carte et agrégats en une session ;
- **le data engineer** automatise une chaîne de données planifiée, testée et isolée, sans code serveur ;
- **l'administrateur** installe en une commande, sauvegarde, restaure et met à jour sans perte ;
- **le développeur tiers** intègre une app dans son site et pilote la plateforme par API ou par agent IA, sous les droits de l'utilisateur ;
- **l'auditeur** vérifie qui a vu et modifié quoi, que chaque partage est borné, et trouve le dossier de conformité prêt.

Posture : **une instance dédiée par organisation** (pas de SaaS mutualisé en 1.0).

| # | Porte | Preuve mesurable | Origine |
|---|---|---|---|
| **V1** | **Chiffres justes** | ≥ 1 test d'oracle indépendant (PostGIS `geography`, `pyproj.Geod`, Shapely) par famille de calcul exposée. 0 paramètre de distance sans unité. Même entrée → même sortie sur 3 runs à `threads=4`. 0 widget affichant un agrégat partiel sans badge. | DATA P1/P2, UX P4, QDC P1 |
| **V2** | **Contrat gelé et outillé** | OpenAPI générée avec **tous** les flags, version `1.0.0`. `oasdiff breaking` bloquant en CI. Catalogue énuméré des codes d'erreur. `schemaVersion` + migrateur sur chaque kind déclaratif. ADR « stabilité et dépréciation » couvrant REST, MCP, documents, webhooks et env. | CORE P1, GEO P2/P3, QDC P4 |
| **V3** | **Version unique** | tag = `pyproject` = `package.json` = Tauri = Helm = `info.version`, vérifié par la porte de release. Version affichée dans l'UI. | CORE P6, QDC P3 |
| **V4** | **Installation en 15 min sur machine vierge** | Job CI hebdo et sur tag : VM vierge → `install.sh` sur images publiées (0 build) → login OIDC réel → création de carte, en < 15 min sur 8 Go. Deux entrées réseau (DNS + ACME, reverse-proxy existant), Tailscale en option. | OPS G1 |
| **V5** | **Mise à jour et restauration prouvées** | Job N-1 → N sur une base peuplée, comptages et sommes de contrôle identiques à 100 %. `scripts/upgrade.sh`. Sauvegarde active dès l'installation. Drill hebdo sur **images publiées**, vert 4 semaines avant le tag, échec notifié. | OPS G2/G3 |
| **V6** | **Moindre privilège et identité** | core/worker sur un rôle `NOSUPERUSER NOBYPASSRLS` ; toute requête utilisateur sous un rôle soumis à la RLS (`SET ROLE gis_rls`) ; le runtime ne peut ni désactiver la garde d'`audit_log` ni lire la base Keycloak (propriété des tables de collection par le runtime acceptée en 1.0, D1). Keycloak sur sa base. Realm durci (TLS, politique de mot de passe, MFA admin, sans démo ni ROPC). Désactivation d'un compte → clés, liens et planifications révoqués en ≤ 1 min. Rôle par défaut configurable. | SEC P2/P4 |
| **V7** | **Sécurité attestée** | 0 secret dans l'historique atteignable. Alertes CodeQL/secret/Dependabot à 0 ou rejetées par écrit. Trivy CRITICAL bloquant. DAST (ZAP ou schemathesis) en CI. Matrice ASVS L2 publiée. Modèle de menace écrit. Sécurité déclarée **auto-évaluée** dans les notes de version (D10 : pas de pentest externe). | SEC P1/P3/P6 |
| **V8** | **Standards certifiables** | TeamEngine (`ogcapi-features10`, `ogcapi-tiles10`, WMS 1.3) à 0 échec en CI. `stac-api-validator`, SHACL DCAT-AP et XSD ISO 19139 à 0 erreur. Toute classe non testée retirée de `/conformance`. | GEO P1 |
| **V9** | **Performance** | LCP p75 < 2,5 s (4G, CPU ×4) sur `/`, `/public`, `/maps/:id` et `/apps/:id`. INP p75 < 200 ms sur un dashboard de 10 widgets. Tuile p95 < 250 ms à froid et < 30 ms en cache à 10^6 entités. Pipeline type sur 10^6 entités en < 15 min, sans OOM, dans 2 Go. | SHELL P1/P2, GEO P4, DATA P4 |
| **V10** | **Réel en CI** | ≥ 30 % des parcours `e2e/journeys` en nocturne sur stack réelle, verts 7 nuits d'affilée. E2E sur PR à `retries: 0` avec quarantaine nominative et datée. 0 `bug()` restant. | QDC P2, SHELL P4 |
| **V11** | **Produit cohérent** | Parcours « fichier → tableau de bord partagé ouvert sur mobile par un 2e compte » en ≤ 5 min et ≤ 15 clics, sans CLI (spec E2E). ≤ 6 entrées de navigation, chacune ouvrant un écran distinct. Les 6 parcours personas rejoués à ≥ 7/10. Déclaration RGAA publiée. | UX P1-P5 |
| **V12** | **Ouvert aux externes** | Contributeur opérationnel en 30 min (une commande stack, une commande tests du module). README, démarrage et déploiement en FR **et** EN. Références générées (env, op, CEL, MCP). Site de doc versionné. GOVERNANCE + DCO publiés ; SECURITY.md dit explicitement « pas d'engagement de support » (D11). | QDC P5/P6, QDC-10/11 |
| **V13** | **Parcours par persona** | Chacun des 6 personas de la promesse a ≥ 1 parcours `e2e/journeys` listé dans `nightly.txt` (`check-persona-gates.mjs`, bloquant au lint) et vert 7 nuits d'affilée sur stack réelle ; le rejeu humain des 6 parcours (V11) note chaque persona ≥ 7/10. | UX-19, UX-20 |

---

## 3. Le chemin : 5 jalons

Chaque jalon = une release taguée, des PR `dev → main`, le workflow superpowers habituel
(spec → plan → TDD → revue par tâche → revue finale de branche). Les efforts sont des
ordres de grandeur en jours-agent, non engageants.

### v0.2.1 : « Urgences » (≈ 1 semaine, que des S)

Ce qui est dangereux **aujourd'hui** sur une instance déployée, et coûte peu.

| Action | Constats |
|---|---|
| **Rotation de la clé `age`** exposée et correction du récit (« purgé » est faux). Décider la réécriture d'historique (§ 6). | SEC-01 |
| **Retirer Martin** du compose par défaut (ou profil `admin-tools`) : il contourne RLS et masquage. | GEO-23, OPS § 5 |
| **Exiger un scope `mcp:write`** pour les écritures des agents externes. | GEO-05 |
| **Purge de `procrastinate_jobs`/`events`** (rétention 30 j, environ 8 000 lignes par jour aujourd'hui). | CORE-01 |
| `statement_timeout` + `idle_in_transaction_session_timeout` au niveau du rôle. | CORE-14 |
| Supprimer le repli silencieux sur SQLite au démarrage (échec rapide si `DATABASE_URL` est absente). | CORE-04 |
| Limiteur de débit : clé par sujet vérifié et non plus par en-tête brut. Plafond de rechargement JWKS. | SEC-07 |
| Rôle par défaut configurable (`CORE_DEFAULT_ROLE`, défaut Lecteur). Guide corrigé. | SEC-06, UX-02 |
| Retirer `/internal/kit-gallery` du build de prod. | UX-10 |
| Aligner toutes les versions sur le tag et étendre la porte de release à ces fichiers. | CORE-15, QDC-01 |
| Rendre Trivy bloquant, rejeter l'alerte CodeQL n°28 (faux positif), étendre gitleaks à l'historique. | SEC-11 |
| Mettre à jour SECURITY.md (versions, signalement privé, `security.txt`), CONTRIBUTING et CLAUDE.md (§ 7). | SEC-10, QDC-02 |
| Le drill de restauration dérive la liste des buckets de la même source que la sauvegarde. Un échec notifie. | OPS-03 |

### v0.3 : « Socle juste » (T1 + bornes du cœur ; ≈ 4-6 semaines)

| Chantier | Contenu | Constats | Effort |
|---|---|---|---|
| Oracle de justesse | Tests de propriété (`hypothesis`) et références indépendantes par famille : agrégats, temporel, géométrie, reprojection, tuiles. Tests métamorphiques. | DATA-09, QDC-03 | L |
| Unités explicites | `meters`/`native` sur toutes les distances et tolérances (`spatialJoin dwithin`, `simplify`, `snapToLayer`, `reducePrecision`, `neighborFinder`), `meters` par défaut. | DATA-01 | M |
| Déterminisme | Tri par clé primaire sur les 19 `row_number()`, `match="first"` réellement stable, rattachement par clé et non par numéro de ligne. | DATA-02 | M |
| Chiffres affichés | Décision AUD-002 B (bascule auto vers `statistics` exacte, *défaut proposé*), badge d'échantillon sur l'indicateur, tableau paginé et trié côté serveur. | DATA-06, SHELL-05, UX-04 | M |
| Fraîcheur du lac | `asOf` sur tout lecteur du lac, option « lac à jour à T » pour `reader.collection`, mesure et correction du débit CDC (REV-368). | DATA-03/04 | M |
| Config typée | Un objet de settings validé au démarrage (114 variables, 284 lectures), valeurs `ChangezMoi…` refusées. | CORE-06, SEC § 5 | M |
| Codes d'erreur | Catalogue énuméré indépendant du texte. | CORE-03 | M |
| Tests sur PostGIS | Sortir SQLite du code de prod (19 branches `dialect`, 11 `retry_on_sqlite…`). | CORE-05 | L |

### v0.4 : « Installable, exploitable, défendable » (T3 + T4 ; ≈ 6 semaines)

| Chantier | Contenu | Constats | Effort |
|---|---|---|---|
| Entrée réseau | Modes DNS + ACME et reverse-proxy existant, Tailscale optionnel. README corrigé. | OPS-01 | M |
| Install sur images | « Essayer » et la prod consomment les images publiées (0 build). Job CI VM vierge chronométré (V4). | OPS-04/06 | M |
| Mode « mini » | Cœur, worker, PostGIS, MinIO et Keycloak (≈ 5 conteneurs, 4 Go). TiTiler, export, routage et observabilité en profils. | OPS § 5 | M |
| Sauvegarde par défaut | L'installeur génère la clé `age`. Webhook demandé. RPO 24 h, PITR en option (§ 6). | OPS-02, AUD-032 | M |
| Montée de version | `scripts/upgrade.sh` + job N-1 → N sur base peuplée (V5). | OPS-07/17 | M |
| Release vérifiable | Release GitHub avec compose par digests, SBOM et chart Helm OCI. Cosign vérifié par l'installeur. | OPS-05 | S |
| Surveillance | Point de contact obligatoire, règle `up==0`, 0 SLO en `noDataState: OK`, SLO tuiles du cœur. | OPS-10/11 | S |
| Moindre privilège en base | Rôles séparés (runtime, migrations, CDC, Keycloak sur sa base). Test de déployabilité. | SEC-02 | M |
| Realm durci | Realm de prod séparé du realm de dev. TLS, mots de passe, MFA admin. | SEC-08 | S |
| Cycle de vie de l'identité | État « désactivé » côté cœur, révocation des clés, liens et planifications. | SEC-05 | M |
| Parcours réels en CI | Sous-ensemble nocturne de `e2e/journeys` sur stack réelle, `retries: 0` sur PR. | QDC-05/07, SHELL-11 | M |
| Isolation ETL | File `etl` sur worker dédié, un sous-processus par run, limites mémoire réelles (AUD-029). | DATA-05/11 | L |

### v0.5 : « Produit cohérent et rapide » (T5 + perf ; ≈ 6 semaines)

| Chantier | Contenu | Constats | Effort |
|---|---|---|---|
| Navigation | 4 espaces (Accueil/Catalogue, Créer, Données, Administration). « Vues » et « Rapports » deviennent des onglets. « Tâches » devient « Activité ». | UX-01/11 | M |
| Parcours « wow » | Données d'exemple chargeables depuis l'UI, chaînage carte → tableau de bord → partage, page d'app avec retour et cloche. Spec E2E V11. | UX-03/05/06 | L |
| Une seule « App » | App, Dashboard et Site fusionnés en un type visible avec gabarits (les kinds restent internes). Visual-query devient un mode du pipeline. 5 gabarits avec données. | UX-09/22 | M |
| IA visible | Copilote dans « Nouveau », la carte et la vue lecteur. Fournisseur configurable à l'installation. | UX-07 | M |
| Carte légère | deck.gl et 3D-Tiles chargés à la demande, préchargement des routes, budgets par chunk bloquants, LCP en CI nocturne. | SHELL-01/02/03 | M |
| Interactions fluides | `placeholderData`, `memo` sur `WidgetHost`, 0 spinner après le premier chargement. | SHELL-04 | M |
| Contrat typé du shell | DTO de `ItemClient` dérivés de l'OpenAPI, schémas de props des widgets publiés, un seul repli `unsupported`, `ui/` legacy supprimé. | SHELL-07/10 + § 5 | L |
| Accessibilité | Audit RGAA manuel et déclaration publiée, cibles ≥ 24 px vérifiées. | UX-14/18 | M |

### v0.6 = 1.0-rc : « Contrats gelés » (T2 + standards + IA ; ≈ 6 semaines)

| Chantier | Contenu | Constats | Effort |
|---|---|---|---|
| OpenAPI complète | Export avec tous les flags, `x-experimental` sur ce qui est hors contrat, `oasdiff` bloquant. ADR de stabilité. | CORE-02/16, GEO-02/03 | M |
| Documents versionnés | `schemaVersion` + migrateurs montants testés sur un corpus 0.2. JSON Schema de chaque kind en REST et en resource MCP. | GEO-04/14 | L |
| Conformité | TeamEngine, validateur STAC, SHACL et XSD en CI. `/conformance` réduite au vérifié. ADR « périmètre OGC 1.0 ». | GEO-01/24 | L |
| STAC honnête | Assets téléchargeables, COG hébergés dans STAC. | GEO-10 | M |
| Tuiles | Cache serveur des MVT, index d'attribut déclaratifs (spec 0181), mesures rejouées. | GEO-06/07 | M |
| Catalogue d'op | 0 op `experimental` : environ 16 graduées par conteneur de CI, environ 12 supprimées (§ 5). Palette « essentiels ». | DATA-07/08 | L |
| Banc agentique | ≥ 30 tâches de bout en bout, ≥ 85 % de réussite sur 2 fournisseurs (dont un modèle servi par **vLLM**, D7b ; à vérifier : le client OpenAI-compatible existant suffit peut-être). | GEO-13 | M |
| SDK ouvert aux tiers (D6) | Mode iframe sandbox + `postMessage`, test E2E de falsification (une extension ne lit ni le jeton ni l'API hors canal), props des widgets schématisées, contrat DOM gelé en v1. | GEO-20, SEC-09, SHELL-10 | L |
| Docs 1.0 | FR et EN, références générées, site versionné, GOVERNANCE, politique de support, `make test`/devcontainer. | QDC-10/11/12/13/15 | L |

### v1.0.0 : sortie

- Auto-évaluation sécurité publiée (V7), drill vert 4 semaines (V5), 7 nuits de parcours réels verts (V10),
  personas ≥ 7/10 (V11).
- Gel de 2 semaines : correctifs seulement, `oasdiff` contre `1.0.0-rc` à 0 rupture.
- Notes de version : ruptures depuis 0.2, frontières assumées, ce qui reste en préversion.

**Ordre de grandeur total : 5 à 7 mois de travail agent**, à condition que les décisions du § 6
soient prises avant v0.3. v0.3 et v0.4 peuvent avancer en 2-3 couloirs parallèles (cœur/données,
déploiement/sécurité, shell), avec des migrations réservées par couloir comme au plan v0.2.0.

---

## 4. Post-1.0 (explicitement hors périmètre)

Multi-tenant mutualisé réel (RLS sur les tables de plateforme, AUD-010, SEC-03/04). Lac transactionnel DuckLake. HA multi-réplicas
supportée (CORE-08). desktop-etl. FeatureServer ArcGIS, WFS-T, WCS. Notebooks/GeoAnalytics.
Hors-ligne avancé (Background Sync). Connecteurs SaaS supplémentaires. RTL. Certification OGC payante.

### Arbitrages du 2026-12-22 (ADR 0037 à 0040, acceptées)

- **D1 confirmé** (ADR 0037) : une instance = un tenant, assumé et documenté.
- **Collecte hors ligne** (ADR 0038) : clair sur l'appareil, borné par TTL, purge, avertissement et drapeau `offline:false` ; pas de chiffrement en 1.0.
- **Pipeline** (ADR 0039) : une opération qui parle à un service tiers exige une preuve de run réel datée, sinon `experimental`.
- **UI générative et plateforme universelle de composants** (ADR 0040, issues #281/#283) : **option C retenue**, contre la recommandation d'origine. Elle déroge à « la 1.0 est un programme de consolidation » et au contrat DOM v1 (ADR 0031) : phasage, périmètre et remplacement explicite de l'ADR 0031 renvoyés au brainstorming global de réorganisation du dépôt.
- **ADR 0042 à 0044 acceptées** (2026-12-22, Tanguy) : C0 étendu au runtime des capacités dans le shell, derrière `AppRenderer` (manifeste v2, contrat DOM v1 gelé jusqu'en 2.0, ADR 0031 remplacée en partie) ; second renderer DOM sans framework pour le sous-ensemble sans effet ; UI générative éphémère par `compose_ui`, extensions sandboxées comprises, avec interopérabilité OpenUI/A2UI par traducteurs maison ; contrat d'API avec sécurité par opération, privilège déclaratif et erreurs RFC 7807. Exécution en 3 couloirs (A release/CI/API/sécurité, B manifeste et runtime, C interopérabilité, renderer DOM, a11y/i18n/E2E et docs).

---

## 5. Supprimer ou geler avant 1.0 (consolidé)

| Surface | Action | Constats |
|---|---|---|
| Martin (`martin-config.yaml`, `/admin/martin`, SLO Martin) | supprimer | GEO-23, OPS-11 |
| TiTiler | profil `raster` | OPS § 5 |
| 12 op sans rejeu possible (trello, sns, kinesis, servicebus, azurequeue, cloudfile, mcpCall, arcgisonline, googlesheets…) | supprimer | DATA § 5 |
| ~16 op expérimentales rejouables | graduer par conteneur de CI, sinon supprimer | DATA-08 |
| `app/pipelines/ops/qgis_algorithms.*` | déplacer hors de `app/` | CORE § 5 |
| Repli SQLite, `retry_on_sqlite_row_corruption` | supprimer | CORE-04/05 |
| Pilotes des op expérimentales dans l'image | extras ou image « connecteurs » | CORE-07 |
| Géocodage par lot synchrone | déprécier au profit de `/v1/geocode/jobs` | CORE § 5 |
| Modules `geom2`/`raster2`/`readers2`/`dbio2`/`reliquats` | renommer avant gel | CORE § 5 |
| `shell/src/ui/{button,card,input}.tsx`, ~350 stubs `unsupported()`, `builder/examples` dans le bundle | supprimer | SHELL § 5 |
| `/internal/kit-gallery` | build de dev seulement | UX-10 |
| Comptes `alice`/`bob`, ROPC, `start-dev` en prod | realm de dev séparé | SEC-08 |
| Kinds `dashboard`/`site`/`visual-query` dans « Nouveau » | fusionner en « App » ou mode du pipeline | UX-09 |
| `create_sidecar_app`, desktop-etl, `desktop-etl-spike.yml` | geler en préversion hors contrat 1.0 | GEO § 5, OPS § 5 |
| Extensions sans `integrity` ou hors sandbox | refuser dès que la sandbox (v0.6) est livrée | SEC § 5 |
| `docs/superpowers/` (412 k lignes), matrice gelée, rapports de rejeu datés, § Livré de CLAUDE.md | archiver | QDC § 5 |

---

## 6. Décisions actées (Tanguy, 2026-12-06)

| # | Décision | Choix |
|---|---|---|
| D1 | Posture tenant | **Instance dédiée par organisation** ; multi-tenant mutualisé post-1.0 |
| D2 | Public cible | **Francophone d'abord** ; README, démarrage et déploiement aussi en anglais |
| D3 | Utilisateur d'entrée | **Décideur / Lecteur** : rôle par défaut Lecteur (configurable), accueil orienté consultation |
| D4 | Clé `age` exposée | **Rotation seule**, consignée dans SECURITY.md ; pas de réécriture d'historique |
| D5 | Entrée réseau | **DNS + ACME et reverse-proxy existant** ; Tailscale optionnel |
| D6 | SDK d'extensions | **Ouvert aux tiers** : sandbox iframe dans le périmètre 1.0 (v0.6) |
| D7 | Copilote | **Dans la promesse**, fournisseur demandé à l'installation |
| D7b | 2e fournisseur LLM | **vLLM** (auto-hébergé, API compatible OpenAI) |
| D8 | ETL par défaut | **Oui**, une fois l'isolation livrée (v0.4) |
| D9 | RPO | **24 h** (pg_dump actif par défaut), PITR documenté en option |
| D10 | Pentest | **Auto-évaluation** : DAST + ASVS L2 + modèle de menace, déclarée comme telle |
| D11 | Support | **Pas d'engagement** de support ni de rétroportage |
| D12 | Contributions | **PR humaines acceptées avec DCO**, processus agent documenté publiquement |
| D13 | Widget carte | **Référence un item `map`** (migration de la config inline) |
| D14 | Plancher de mise à jour | **Depuis ≥ v0.2.0** |
| D15 | OGC en lecture (ADR 0033, « acceptée », 2026-12-07) | **WFS, Tiles, WMS et WMTS actifs par défaut** en lecture |
| D16 | Helm | **Supporté** |
| D17 | React Compiler, DuckLake | **Post-1.0** |
| D18 (délégation, 2026-12-07) | Décision bloquante sans réponse sous 30 min | **Option la plus prudente et réversible**, consignée « à valider par Tanguy » (ADR ou ledger), exécution poursuivie ; seules les actions irréversibles ou publiques non couvertes attendent |
| UX | App / Dashboard / Site | **Un seul type visible « App »** avec gabarits ; kinds conservés en interne pour API/MCP |

Décisions du 2026-12-07 (Tanguy) :

| # | Décision | Choix |
|---|---|---|
| D13b | Partage des dépendances | **Strict** : pas de lecture transitive (le widget affiche « accès refusé ») ; **suggestions de partage** et **moteur d'analyse et de visualisation des dépendances** sur chaque page d'item, avec correctifs confirmés (partage manquant, référence cassée, carte ou collection illisible par le public d'une app publiée). Dans la 1.0, avant le tag v0.6.0 : couloir **DEPS** (`docs/superpowers/specs/2026-12-07-v06-m-moteur-dependances-design.md`) |
| ADR 0033 | OWS en lecture | **WFS, Tiles, WMS et WMTS actifs par défaut en lecture** (ADR 0033, couloir K, tâche 7) |
| Helm | Statut du chart | **« Supporté »** |
| Post-1.0 | React Compiler, DuckLake | **Reportés après la 1.0** |

Reste à trancher dans la spec de son chantier : A28 (modèle dataset).

---

## 7. Récits démentis par le code (piège n°12) : à corriger dans les docs de pilotage

| Affirmation actuelle | Réalité vérifiée | Où corriger |
|---|---|---|
| Clé `age` de test « purgée / redactée, absente de HEAD : résolu » | Clé privée complète dans `b4402f6c`, atteignable depuis `origin/main` (vérifié : `git merge-base --is-ancestor`, 6 occurrences du motif) | CLAUDE.md, backlog, SECURITY.md |
| `secret_scanning` désactivé | Activé | CLAUDE.md, SECURITY.md |
| Push CI limité à `main` (V6) | Annulé par le revert `33f021e1` | CLAUDE.md |
| Catalogue de pipelines : 152 op brutes / 91 exposées | 155 / 94 | CLAUDE.md |
| Marge de bundle : 6 Ko | 4,6 Ko | CLAUDE.md |
| ADR 0014 : cosign jamais exécuté sur une vraie release | Exécuté depuis le 2026-12-05 | ADR 0014 |
| README : Tailscale « en option » | Obligatoire dans `install.sh:311-324` (vérifié) | README |
| Guide : nouveau compte = Lecteur | Créateur (`users/repository.py:58`, vérifié) | guide de démarrage |
| Suite cœur « ~47 min » | 54 min-CPU, ~18 min en CI (4 shards) | brief, CLAUDE.md |

Vérifiés à la main pour ce document : SEC-01, SEC-02 (`docker-compose.yml:31,1071-1072`),
OPS-01, CORE-01 (`observability.py:242`), UX-02/SEC-06, GEO-05 (`mcp/server.py:25`
`required_scopes=[]`), GEO-23 (`martin-config.yaml` sans `tables:`, connexion en `gis`).
