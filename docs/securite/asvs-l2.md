# Matrice OWASP ASVS 5.0.0 niveau 2 — GeoStudio (1.0)

- **Référentiel** : OWASP ASVS 5.0.0, exigences de niveau 1 et 2 (253), liste extraite de la release
  officielle (`docs/securite/asvs-5.0.0-l2-ids.txt`, empreinte sha256 du fichier source en tête).
- **Date** : 2026-12-07. **Sécurité auto-évaluée** (décision D10) : aucun audit externe.
- **Méthode** : lecture du code et de la configuration livrée (realm Keycloak, compose, Helm), tests
  automatisés, DAST (`scripts/ci/dast.sh`) ; carte des surfaces dans le modèle de menace
  (`docs/securite/modele-de-menace.md`).
- **Statuts** : `conforme` (preuve citée), `partiel` (preuve + écart suivi), `non conforme` (écart suivi),
  `non applicable` (justification). Tout écart renvoie à une entrée `REV-nnn` de
  `docs/revue/2026-09-04-backlog.md` ou à un jalon (`v0.5`, `v0.6`, `post-1.0`).
- **Exigences relevant de Keycloak** : le cœur ne voit jamais de mot de passe ; les chapitres V6, V7 et V10
  évaluent la configuration livrée (`deploy/keycloak/geostudio-realm.json`, `scripts/lib/common.sh`).
  « Comportement natif de Keycloak 26 » signale un comportement du produit non testé dans ce dépôt.
- Les numéros de ligne citent l'état du code au 2026-12-07 ; `core/tests/test_security_docs.py` vérifie
  que chaque exigence figure une fois, que chaque fichier et chaque ligne cités existent, que chaque
  `REV-nnn` cité est une entrée du backlog, que chaque écart est suivi et que le décompte est juste.


## V1 — Encoding and Sanitization

| Exigence | Statut | Preuve |
|---|---|---|
| V1.1.1 | partiel | Décodage laissé à Starlette et pydantic (une passe) ; neutralisation des formules retirée une seule fois à l'import (`core/app/ingestion/parsers/text.py:156`) ; le repli silencieux de _decode_text a disparu avec les op Azure Queue retirées ; aucune règle de forme canonique n'est écrite (post-1.0) |
| V1.1.2 | conforme | Échappement au moment de produire la sortie : XML par escape et quoteattr (`core/app/ows/wfs.py:53`), HTML par html.escape juste avant l'assemblage (`core/app/public/routes.py:66`) ; côté shell, DOMPurify passe en dernier (`shell/src/builder/widgets/sanitizeMarkdown.ts:31`) et React échappe le reste |
| V1.2.1 | conforme | Échappement selon le contexte : HTML et attributs (`core/app/public/routes.py:66`), XML (`core/app/ows/wfs.py:53`), en-tête Content-Disposition avec nom assaini et filename* RFC 6266 (`core/app/attachments/routes.py:126`), Content-Type validé par fullmatch (`core/app/attachments/routes.py:117`) |
| V1.2.2 | conforme | Schémas d'URL sur liste blanche (http, https, mailto : `shell/src/builder/widgets/hero.tsx:8`, appliquée en `shell/src/builder/widgets/basic.tsx:169`) ; sources de carte limitées à https? ou chemin relatif (`shell/src/map/mapLibreStyle.ts:96`) ; chemin canonique encodé par quote (`core/app/public/routes.py:68`) ; liens markdown filtrés par DOMPurify |
| V1.2.3 | conforme | Aucun JavaScript généré avec des données ; JSON produit par pydantic ou json.dumps (`core/app/appexport/bundler.py:44`) ; Swagger servi sans donnée utilisateur (`core/app/main.py:108`) |
| V1.2.4 | conforme | Valeurs en paramètres liés et identifiants quotés par dialecte (`core/app/sql_ident.py:34`, `core/app/sql_ident.py:40`) ; CQL2 compilé en SQL paramétré (`core/app/features/cql2.py:170`) ; INSERT paramétrés (`core/app/features/repository.py:523`) ; SQL analyste en bac à sable DuckDB (`core/app/analytics/sql_sandbox.py:204`) ; `core/tests/test_sql_ident.py` |
| V1.2.5 | non applicable | Le cœur n'appelle jamais le système d'exploitation (ni subprocess, ni os.system, ni Popen dans core/app) ; GDAL est appelé en bibliothèque (pyogrio) sur un fichier temporaire au suffixe tiré d'une liste fermée (`core/app/ingestion/parsers/archive.py:102`) |
| V1.2.6 | non applicable | Pas de LDAP : authentification déléguée à Keycloak, sans fédération LDAP dans le realm livré (`deploy/keycloak/geostudio-realm.json`) |
| V1.2.7 | non applicable | Aucune requête XPath exécutée : les expressions XPath des XLSForm sont traduites en CEL, jamais évaluées (`core/app/xlsform/parser.py:247`) |
| V1.2.8 | non applicable | Aucun moteur LaTeX : ni dépendance dans `core/pyproject.toml`, ni appel dans core/app |
| V1.2.9 | conforme | Données insérées dans une regex passées par re.escape (`core/app/collections/domains.py:131`, `core/app/raster/routes.py:140`, `core/app/terrain3d/routes.py:118`) ; motifs de pipeline voulus par leur auteur, évalués par DuckDB avec apostrophe doublée (`core/app/pipelines/compiler.py:599`) |
| V1.3.1 | conforme | Markdown d'auteur rendu par marked puis DOMPurify.sanitize, point de passage unique (`shell/src/builder/widgets/sanitizeMarkdown.ts:20`), seuls consommateurs `shell/src/builder/widgets/richSection.tsx:43` et `shell/src/map/MapPopup.tsx:116` |
| V1.3.2 | conforme | Ni eval ni exec dans core/app et shell/src ; expressions utilisateur en CEL non Turing-complet (`core/app/features/cel_rules.py:26`, `shell/src/map/popupTemplate.ts:2`) ; SQL analyste en bac à sable DuckDB verrouillé (`core/app/analytics/sql_sandbox.py:204`) |
| V1.3.3 | conforme | Formules CSV et XLSX neutralisées (`core/app/cell_safety.py:16`, appliqué en `core/app/analytics/export.py:96`), noms de fichiers ramenés à un alphabet sûr et tronqués (`core/app/attachments/routes.py:99`), filtre CQL2 borné en longueur (`core/app/features/cql2.py:91`) |
| V1.3.4 | conforme | SVG d'icônes analysés par defusedxml, filtrés par liste blanche et resérialisés (`core/app/mapicons/svg.py:36`, `core/app/mapicons/svg.py:290`, `core/tests/test_mapicons_svg.py`) ; les vignettes d'item n'acceptent que JPEG, PNG, GIF ou WebP reconnus par leurs octets, SVG refusé (`core/app/items/routes.py:199`), et les deux routes de lecture les servent avec nosniff et une CSP sandbox (`core/app/items/routes.py:230`, `core/app/public/routes.py:264`) |
| V1.3.5 | conforme | Markdown assaini par DOMPurify (`shell/src/builder/widgets/sanitizeMarkdown.ts:22`), valeurs échappées puis insérées à la place de jetons (`shell/src/builder/widgets/sanitizeMarkdown.ts:30`) ; aucun CSS, XSL ou BBCode utilisateur ; couleur de thème contrainte par regex (`shell/src/builder/theme.ts:94`) |
| V1.3.6 | partiel | Garde d'egress unique (`core/app/egress_guard.py:55`) : http et https seulement, IP internes bloquées, IP validée épinglée (`core/app/net_pin.py`) ; `core/tests/test_egress_guard.py`, `core/tests/test_egress_dns_pinning.py` ; ports limités à 80/443 (`core/app/egress_guard.py:93`, `core/app/settings.py:252`) et allowlist d'instance (`core/app/settings.py:253`) ; listes blanches des domaines à URL utilisateur vides par défaut, choix documenté (REV-437) |
| V1.3.7 | conforme | Aucun moteur de gabarits serveur (ni Jinja ni string.Template) ; gabarits de courriel constants (`core/app/i18n_core.py:185`) ; gabarits de popup évalués en CEL côté client avec valeurs échappées (`shell/src/map/popupTemplate.ts:14`) ; le gabarit d'alerte écrit par l'utilisateur est désormais validé strictement, seuls les noms de champs simples connus sont substitués (`core/app/configs/schemas.py:601`, correctif REV-444), longueur bornée à 2000 à l'écriture (REV-449) |
| V1.3.8 | non applicable | Pas de Java ni de JNDI dans le code applicatif : le cœur est en Python et FastAPI, Keycloak est utilisé tel quel |
| V1.3.9 | non applicable | Pas de memcache : aucune dépendance memcache dans `core/pyproject.toml`, cache de tuiles en mémoire du process |
| V1.3.10 | conforme | messageTemplate d'alerte rendu par une substitution de champs nommés, jamais str.format : spécification de format, conversion, accès d'attribut ou d'index refusés avant toute allocation, à la validation comme au rendu (`core/app/configs/schemas.py:601`, `core/app/alerts/jobs.py:278`) ; refus en 422 y compris pour un Lecteur (`core/tests/test_alert_config_schema.py`, `core/tests/test_configs_privilege_guard.py:536`) |
| V1.3.11 | partiel | EmailMessage refuse CR et LF dans les en-têtes (`core/app/alerts/notify.py:118`) ; le writer de pipeline valide le destinataire par regex et liste de domaines (`core/app/pipelines/ops/messaging.py:345`) ; AlertChannelEmail.to est une chaîne libre sans validation (`core/app/configs/schemas.py:588`) (REV-445) |
| V1.4.1 | non applicable | Langages à mémoire sûre (Python, TypeScript) ; aucun code natif propre au dépôt |
| V1.4.2 | conforme | Entiers Python sans débordement ; bornes vérifiées aux frontières : int8 PostgreSQL (`core/app/features/repository.py:83`), produit largeur × hauteur WMS (`core/app/ows/wms_routes.py:314`), taille de présignature (`core/app/ingestion/schemas.py:11`), matrice de routage (`core/app/routing/client.py:319`) |
| V1.4.3 | non applicable | Mémoire gérée par ramasse-miettes (Python, JavaScript) ; aucun pointeur manipulé par le code du dépôt |
| V1.5.1 | conforme | defusedxml pour l'XML générique (`core/app/ingestion/parsers/xml_generic.py:44`), les GetCapabilities (`core/app/harvest/connectors/ows.py:12`) et les SVG (`core/app/mapicons/svg.py:32`) ; le XML Azure Queue (ElementTree) a disparu avec les op Azure Queue retirées ; KML et GML lus par GDAL : une entité externe n'est jamais résolue, à l'import comme à l'inspection (`core/tests/test_ingestion_xxe.py`) |
| V1.5.2 | conforme | Ni pickle, ni marshal, ni yaml.load, ni shelve dans core/app ; entrées JSON validées par pydantic avec unions à discriminateur fermées (`core/app/configs/schemas.py:592`) |

## V2 — Validation and Business Logic

| Exigence | Statut | Preuve |
|---|---|---|
| V2.1.1 | conforme | Structures attendues définies par pydantic et publiées par OpenAPI (`core/app/ingestion/schemas.py:7`), entités validées contre le schéma de leur table à un point d'entrée unique (`core/app/features/validation.py:92`) ; règles rassemblées dans `docs/guides/limites-et-validation.md` |
| V2.1.2 | conforme | Cohérences croisées : validateurs de modèle (`core/app/configs/schemas.py:204`), domaines et sous-types (`core/app/collections/domains.py:57`), règles CEL (`core/app/features/cel_rules.py:62`), If-Match ; documentées dans `docs/guides/limites-et-validation.md` |
| V2.1.3 | conforme | Limites par utilisateur (budgets du limiteur, `core/app/ratelimit/limiter.py:102`), par tenant (quotas, `core/app/quotas/service.py:264`) et d'instance (`core/app/settings.py:189`) documentées dans `docs/guides/limites-et-validation.md`, valeurs relues par `core/tests/test_asvs_documents.py` |
| V2.2.1 | conforme | Validation positive répandue (bornes et motifs, `core/app/routing/routes.py:49` ; Literal, `core/app/ingestion/schemas.py:27`) ; tout corps de requête JSON hérite de `core/app/input_model.py` (champs inconnus refusés, chaînes bornées, maxLength publié), gardé par `core/tests/test_strict_input_schemas.py` ; documents de config : clés inconnues refusées et chaînes d'alerte bornées à l'écriture (REV-449 fermé) |
| V2.2.2 | conforme | Le serveur revalide toute écriture : validate_for_write (`core/app/features/validation.py:92`), réappliqué à la modération (`core/app/public_submit/routes.py:548`), contrôle des relations (`core/app/relations/service.py:370`) |
| V2.2.3 | conforme | Combinaisons vérifiées : bbox min et max (`core/app/items/routes.py:78`), sources × cibles bornées (`core/app/routing/client.py:319`), requête d'alerte scalaire unique (`core/app/configs/schemas.py:645`), règles CEL inter-attributs (`core/app/features/cel_rules.py:62`) |
| V2.3.1 | conforme | Étapes enchaînées dans l'ordre : confirmation de pièce jointe exigeant la clé émise par le présigné (`core/app/attachments/routes.py:303`), clé d'import à usage unique (`core/app/ingestion/routes.py:226`), défi de preuve de travail émis avant la soumission (`core/app/public_submit/routes.py:129`), modération seulement sur l'état pending (`core/app/public_submit/routes.py:545`) |
| V2.3.2 | conforme | Limites appliquées et documentées (`docs/guides/limites-et-validation.md`, `core/app/routing/client.py:29`, quotas `core/app/quotas/service.py:264`) ; CORE_QUOTAS_ENABLED reste faux par défaut (`core/app/settings.py:143`), choix justifié par l'instance dédiée et validé par Tanguy le 2026-12-25 (REV-447) |
| V2.3.3 | conforme | Une transaction par requête, commit unique et rollback complet sur exception (`core/app/db.py:111`) ; effets S3 compensés au refus de quota (`core/app/quotas/service.py:301`) |
| V2.3.4 | conforme | Verrous consultatifs sur « compter puis insérer » des quotas (`core/app/quotas/service.py:247`) et des runs de pipeline (`core/app/pipelines/repository.py:96`) ; SELECT FOR UPDATE sur la modération (`core/app/public_submit/routes.py:457`) et le rollback de config (`core/app/configs/repository.py:277`) |
| V2.4.1 | conforme | Limiteur du cœur à budgets par groupe de coût (sql, llm, jobs, geocode, public-submit…) (`core/app/ratelimit/limiter.py:96`) à backend Postgres partagé ; limiteur Traefik par IP (`docker-compose.prod.yml:186`) ; preuve de travail sur la soumission anonyme (`core/app/collect/pow.py:49`) ; `core/tests/test_ratelimit_budgets.py` |

## V3 — Web Frontend Security

| Exigence | Statut | Preuve |
|---|---|---|
| V3.2.1 | conforme | Pièces jointes servies en Content-Disposition attachment avec nosniff (`core/app/attachments/routes.py:454`, en-tête construit en `core/app/attachments/routes.py:138`) ; vignettes publiques en CSP default-src 'none' et sandbox (`core/app/public/routes.py:263`) ; liens présignés S3 en ResponseContentDisposition attachment (`core/app/ingestion/storage.py:141`) |
| V3.2.2 | conforme | React échappe par défaut ; les deux seuls dangerouslySetInnerHTML (`shell/src/builder/widgets/richSection.tsx:47`, `shell/src/map/MapPopup.tsx:116`) reçoivent du HTML passé par DOMPurify (`shell/src/builder/widgets/sanitizeMarkdown.ts:20`) |
| V3.3.1 | partiel | Cookie __Host-gs_admin_session Secure, HttpOnly, SameSite=Strict (`core/app/admin_tools/routes.py:41`, `core/app/admin_tools/routes.py:88`) ; cookies Keycloak non réglés dans le dépôt (post-1.0) |
| V3.3.2 | conforme | SameSite strict sur le seul cookie posé par le cœur (`core/app/admin_tools/routes.py:83`) ; le reste de l'API s'authentifie par Bearer, sans cookie |
| V3.3.3 | conforme | Préfixe __Host- et Path=/ sur le cookie de session admin (`core/app/admin_tools/routes.py:41`, `core/app/admin_tools/routes.py:88`), l'ancien nom sans préfixe est ignoré par verify (REV-433) |
| V3.3.4 | conforme | httponly (`core/app/admin_tools/routes.py:81`) et jeton de session transmis par Set-Cookie seulement (`core/app/admin_tools/routes.py:77`), distinct du jeton de lancement de 60 s |
| V3.4.1 | conforme | HSTS un an avec stsIncludeSubdomains (`docker-compose.prod.yml:177`, `docker-compose.prod.yml:317`), routeur minio-s3 sous security-headers (`docker-compose.prod.yml:40`) ; en Helm, nginx du shell (`deploy/helm/geostudio/templates/shell-headers.yaml:23`) et le cœur lui-même derrière TLS (`core/app/bootstrap/security_headers.py:21`) (REV-432) |
| V3.4.2 | conforme | CORS complet accordé aux seules origines listées (`core/app/bootstrap/middleware.py:99`, `core/app/bootstrap/middleware.py:107`) ; * réservé aux GET et agrégats anonymes de l'export connecté, sans Authorization autorisé (`core/app/bootstrap/middleware.py:222`) ; production sans origine CORS (`docker-compose.prod.yml:140`) ; `core/tests/test_appexport_cors.py`, `core/tests/test_dev_cors.py` |
| V3.4.3 | conforme | CSP globale avec object-src 'none', base-uri 'none' et allowlist (`core/app/security/traefik_render.py:55`) ; Grafana pose sa propre CSP (`docker-compose.yml:1101`) ; CSP Helm avec base-uri 'none' (`deploy/helm/geostudio/values.yaml:239`) et imposée par défaut (`deploy/helm/geostudio/templates/shell-headers.yaml:12`) (REV-432) |
| V3.4.4 | conforme | contentTypeNosniff sur les routeurs Traefik dont minio-s3 (`docker-compose.prod.yml:40`), dans nginx (`shell/nginx-security-headers.conf:1`) et posé par le cœur lui-même pour l'Ingress Helm (`core/app/bootstrap/security_headers.py:16`) (REV-432) |
| V3.4.5 | conforme | Referrer-Policy strict-origin-when-cross-origin en compose (`docker-compose.prod.yml:172`), nginx (`shell/nginx-security-headers.conf:2`) et Helm (`deploy/helm/geostudio/templates/shell-headers.yaml:20`) |
| V3.4.6 | partiel | frame-ancestors 'self' dans csp-dynamic (`core/app/security/traefik_render.py:57`), aussi sur mcp-discovery (`docker-compose.prod.yml:173`), et 'none' en Helm (`deploy/helm/geostudio/templates/shell-headers.yaml:34`), /embed exempté volontairement ; Grafana et minio-s3 refusent l'encadrement par X-Frame-Options seulement, sans frame-ancestors (post-1.0) |
| V3.5.1 | conforme | API authentifiée par l'en-tête Authorization (`core/app/auth/dependency.py:239`), non CORS-safelisted : toute requête cross-origin authentifiée passe par un préflight ; le seul cookie est en SameSite strict (`core/app/admin_tools/routes.py:83`) |
| V3.5.2 | conforme | Sans en-tête Authorization (`core/app/auth/dependency.py:243`), aucune requête simple n'atteint une fonction authentifiée ; le préflight * n'autorise que Content-Type (`core/app/bootstrap/middleware.py:232`) |
| V3.5.3 | conforme | Écritures en POST, PUT, PATCH ou DELETE ; les GET qui écrivent se limitent à l'audit des lectures (export RGPD, `core/app/compliance/routes.py:299`) sous Bearer ; le GET de bootstrap admin exige un jeton de lancement signé de 60 s (`core/app/admin_tools/routes.py:67`) |
| V3.5.4 | partiel | En compose de production, shell, cœur (`docker-compose.prod.yml:155`), Keycloak et sa console (`docker-compose.prod.yml:86`) et Grafana (`docker-compose.prod.yml:122`) partagent un hôte, seul S3 a le sien (`docker-compose.prod.yml:36`) ; extensions isolées en iframe (ADR 0031) mais mode trusted in-DOM possible, réservé à l'opérateur (`docs/securite/modele-de-menace.md:185`) ; hôtes distincts : post-1.0 |
| V3.5.5 | conforme | Aucun écouteur message sur window dans le shell ; seul le service worker écoute (`shell/sw/sw.template.js:92`), joignable par des clients de même origine, et ignore tout type autre que SKIP_WAITING (`shell/sw/sw.template.js:93`) |
| V3.7.1 | conforme | Shell React 19 et Vite (`shell/package.json:83`), modules ES seulement (`shell/index.html:14`), aucun greffon (Flash, applet, ActiveX) |
| V3.7.2 | conforme | returnTo n'accepte qu'un chemin interne (`shell/src/auth/returnTo.ts:15`, `shell/src/auth/returnTo.test.ts`) ; la redirection admin vise des chemins figés de la passerelle (`core/app/admin_tools/routes.py:76`) ; redirectUris Keycloak explicites par hôte (`deploy/keycloak/geostudio-realm.json:708`) |

## V4 — API and Web Service

| Exigence | Statut | Preuve |
|---|---|---|
| V4.1.1 | partiel | Starlette ajoute charset utf-8 aux types text/*, mais les réponses XML partent en application/xml sans charset (`core/app/records/routes.py:195`, `core/app/public/routes.py:151`), de même que le SLD (`core/app/styles/routes.py:37`) (REV-435) |
| V4.1.2 | conforme | En mode acme, :80 ne redirige que le shell (`deploy/ingress/acme.yml:37`) ; /api (dont /mcp), /.well-known et le S3 public n'ont aucun routeur en clair (404), vérifié contre traefik v3.7.13 (REV-434) |
| V4.1.3 | conforme | Le cœur n'honore X-Forwarded-For que depuis CORE_TRUSTED_PROXIES (`core/app/bootstrap/middleware.py:253`, défaut en `core/app/settings.py:89`) ; en mode proxy, Traefik n'accepte les en-têtes transférés que depuis TRUSTED_PROXY_IPS (`deploy/ingress/proxy.yml:16`) ; en modes acme et tailscale, Traefik remplace les X-Forwarded-* du client |
| V4.2.1 | partiel | Délimitation des messages HTTP par le comportement natif de Traefik v3 (`docker-compose.yml:1263`), d'uvicorn et de nginx, sans réglage ni test de désynchronisation ; Traefik hors du job de fumée (`docs/securite/modele-de-menace.md:191`) (REV-436) |
| V4.3.1 | non applicable | Pas de GraphQL dans l'API : toutes les routes sont REST sous /v1 (`core/app/bootstrap/wiring.py:91`) |
| V4.3.2 | non applicable | Pas de GraphQL, donc pas d'introspection GraphQL à désactiver (`core/app/bootstrap/wiring.py:91`) |
| V4.4.1 | non applicable | Pas de WebSocket : le temps réel passe par SSE (`core/app/notifications/routes.py:85`) |
| V4.4.2 | non applicable | Pas de WebSocket, seulement du SSE (`core/app/notifications/routes.py:85`) |
| V4.4.3 | non applicable | Pas de WebSocket : le flux SSE utilise la session standard, Bearer et get_current_user (`core/app/notifications/routes.py:74`) |
| V4.4.4 | non applicable | Pas de WebSocket : le SSE est ouvert par fetch avec l'en-tête Authorization (`shell/src/api/domains/notifications.ts:55`) |

## V5 — File Handling

| Exigence | Statut | Preuve |
|---|---|---|
| V5.1.1 | conforme | `docs/guides/televersements.md` : formats, contrôle du type, tailles compressée et décompressée et conduite face à un fichier refusé pour l'import, les pièces jointes, la soumission publique, les vignettes, les icônes, les tilesets 3D, le raster, le terrain et XLSForm ; plafonds relus par `core/tests/test_asvs_documents.py` |
| V5.2.1 | conforme | Tailles plafonnées, signées dans l'URL présignée et revérifiées après envoi : pièces jointes 25 Mio (`core/app/attachments/routes.py:64`, `core/app/attachments/routes.py:317`), imports 512 Mio par défaut (`core/app/ingestion/routes.py:99`), vignettes 2 Mio (`core/app/items/routes.py:194`), corps de requête par route (`core/app/bootstrap/middleware.py:156`) ; archives bornées avant analyse (`core/app/ingestion/parsers/archive.py:57`) ; l'inspection d'un import copie l'objet sur disque par blocs, JSON Lines lu par une tête bornée (`core/app/ingestion/routes.py:127`, `core/app/ingestion/routes.py:131`) |
| V5.2.2 | conforme | Imports vérifiés par signature (GPKG, FGB), VRT refusé (`core/app/ingestion/parsers/archive.py:40`) ; pièces jointes typées par octets magiques (`core/app/attachments/routes.py:327`) ; un champ file non reconnu ne garde jamais un type déclaré actif (HTML, SVG, XML, script), ramené à octet-stream (`core/app/attachments/routes.py:334`, `core/app/upload_sniff.py:86`) ; vignettes typées par leurs octets (`core/app/items/routes.py:199`) |
| V5.2.3 | conforme | Tout conteneur zip d'import (zip, KMZ, XLSX) borné avant extraction ou analyse, à l'inspection comme à l'import : 10 000 membres, 2 Gio décompressés, ratio 200 au-delà de 16 Mio (`core/app/ingestion/parsers/archive.py:57`, `core/app/ingestion/parsers/archive.py:66`, correctif REV-450, `core/tests/test_ingestion_parsers.py`) ; XLSForm (`core/app/xlsform/parser.py:388`) ; tilesets 3D bornés en entrées et tailles (`core/app/tileset3d/storage.py:90`) |
| V5.3.1 | conforme | Fichiers stockés en S3 sous une clé générée (`core/app/attachments/routes.py:243`), jamais dans un répertoire web exécutable ; relus en attachment avec nosniff (`core/app/attachments/routes.py:455`) ou CSP sandbox pour les vignettes publiques (`core/app/public/routes.py:264`) |
| V5.3.2 | conforme | Clés générées (UUID + nom assaini, `core/app/attachments/routes.py:240`, `core/app/mapicons/routes.py:170`) ; clé d'import vérifiée (préfixe du tenant, pas de .., `core/app/ingestion/routes.py:83`) ; suffixe temporaire d'une liste fermée (`core/app/ingestion/parsers/archive.py:102`) ; noms d'entrée dangereux refusés dans les tilesets (`core/app/tileset3d/storage.py:97`) |
| V5.4.1 | conforme | Nom servi toujours fixé par le serveur : pièce jointe assainie avec filename* (`core/app/attachments/routes.py:456`), exports en slug ASCII horodaté (`core/app/analytics/export.py:82`), icônes nommées d'après la clé assainie (`core/app/mapicons/routes.py:285`) |
| V5.4.2 | conforme | Repli ASCII sans guillemet possible plus filename* percent-encodé selon la RFC 6266 (`core/app/attachments/routes.py:126`) ; slugs d'export en [a-z0-9-] (`core/app/analytics/export.py:84`) |
| V5.4.3 | partiel | Analyse ClamAV optionnelle (profil compose « antivirus », CORE_CLAMAV_ADDRESS, ADR 0045) des pièces jointes, soumissions publiques, vignettes, icônes, formulaires XLSForm, sources d'import, rasters et terrains avant tout parseur ou stockage (`core/app/antivirus.py:50`), fermée par défaut dès qu'elle est configurée ; éteinte par défaut (décision 2026-12-22) ; tilesets 3D non analysés (REV-598), plafond clamd rapporté comme indisponibilité (REV-599), sources distantes jamais copiées ou parsées en lignes hors analyse, exclusion décidée le 2026-12-24 (ADR 0045, « Périmètre et exclusions » ; REV-600) ; reliquat de REV-451 |

## V6 — Authentication

| Exigence | Statut | Preuve |
|---|---|---|
| V6.1.1 | conforme | `docs/securite/authentification-et-sessions.md` décrit l'articulation anti-bourrage Keycloak par compte (verrouillage temporaire plafonné, `deploy/keycloak/geostudio-realm.json:46`) et limiteur Traefik par IP (`docker-compose.prod.yml:190`), et la parade au verrouillage malveillant (déblocage automatique en 15 min au plus, seuil haut) |
| V6.1.2 | partiel | passwordBlacklist (`deploy/keycloak/password-blacklists/geostudio-passwords.txt`) dans `deploy/keycloak/geostudio-realm.json` (passwordPolicy, réappliquée par `scripts/lib/common.sh` REALM_PASSWORD_POLICY), avec quelques mots propres à GeoStudio ; Keycloak compare le mot de passe entier, pas une sous-chaîne, et le nom de l'organisation n'y est pas (REV-418, S02) |
| V6.1.3 | conforme | `docs/securite/authentification-et-sessions.md` réunit toutes les voies (OIDC, clé d'API, jeton d'export, MCP, lien de partage, session d'outils, jeton de pipeline, soumission publique) avec leur force et leur durée ; chaque schéma OpenAPI y figure (`core/tests/test_asvs_documents.py`) |
| V6.2.1 | conforme | `deploy/keycloak/geostudio-realm.json` (passwordPolicy, réappliquée par `scripts/lib/common.sh` REALM_PASSWORD_POLICY) : length(15), le minimum recommandé (S02) |
| V6.2.2 | conforme | Action requise UPDATE_PASSWORD active (`deploy/keycloak/geostudio-realm.json:2345`) et client account-console actif (`deploy/keycloak/geostudio-realm.json:532`), console de compte exposée sous /auth (`docker-compose.prod.yml:86`) |
| V6.2.3 | partiel | Changement par l'action UPDATE_PASSWORD de Keycloak (`deploy/keycloak/geostudio-realm.json:2345`) : Keycloak 26 exige une ré-authentification récente plutôt que le mot de passe actuel dans le même formulaire, non vérifié dans le dépôt (REV-418) |
| V6.2.4 | conforme | passwordBlacklist : les 10 000 mots de passe les plus courants (SecLists, MIT) dans `deploy/keycloak/password-blacklists/geostudio-passwords.txt` ; refus vérifié sur Keycloak 26.8.2 (mot de passe courant 1qaz2wsx3edc4rfv refusé, S02) |
| V6.2.5 | conforme | Plus aucune règle de composition dans `deploy/keycloak/geostudio-realm.json` (passwordPolicy, réappliquée par `scripts/lib/common.sh` REALM_PASSWORD_POLICY) ; `core/tests/test_deployability.py::test_password_policy_follows_asvs_v6_2` le garde (S02) |
| V6.2.6 | conforme | Saisie par le formulaire Keycloak auth-username-password-form (`deploy/keycloak/geostudio-realm.json:2209`), champ type=password (comportement natif de Keycloak 26) ; ni le cœur ni le shell n'ont de champ de mot de passe |
| V6.2.7 | conforme | Formulaire Keycloak natif (`deploy/keycloak/geostudio-realm.json:2209`), aucun thème de connexion personnalisé dans le dépôt : collage et gestionnaires de mots de passe permis |
| V6.2.8 | conforme | Vérification faite par Keycloak sans troncature ni changement de casse (comportement natif de Keycloak 26, non testé dans ce dépôt) ; le cœur ne voit jamais de mot de passe (`core/app/auth/dependency.py:304`) |
| V6.2.9 | conforme | maxLength(128) dans `deploy/keycloak/geostudio-realm.json` (passwordPolicy, réappliquée par `scripts/lib/common.sh` REALM_PASSWORD_POLICY) ; mot de passe de 64 caractères accepté et de 129 refusé, vérifié sur Keycloak 26.8.2 (S02) |
| V6.2.10 | conforme | Aucune rotation périodique imposée : pas de forceExpiredPasswordChange dans `deploy/keycloak/geostudio-realm.json:2451` ; passwordHistory(3) empêche seulement la réutilisation |
| V6.2.11 | partiel | Quelques mots contextuels (geostudio…) dans `deploy/keycloak/password-blacklists/geostudio-passwords.txt`, en correspondance exacte seulement (REV-418, S02) |
| V6.2.12 | partiel | Hors ligne : les 10 898 mots de passe divulgués de 15 caractères ou plus de la liste xato-net d'un million (SecLists) dans `deploy/keycloak/password-blacklists/geostudio-passwords.txt` ; pas de fournisseur HIBP (aucune sortie réseau, gratuit et fermé par défaut) (REV-418, S02) |
| V6.3.1 | conforme | bruteForceProtected avec failureFactor 30 et attente croissante jusqu'à 900 s (`deploy/keycloak/geostudio-realm.json:38`) ; limiteur Traefik sur la route Keycloak (`docker-compose.prod.yml:89`, `docker-compose.prod.yml:186`) |
| V6.3.2 | conforme | Le realm geostudio ne contient aucun compte par défaut ; alice et bob ne vivent que dans `deploy/keycloak/geostudio-users-0.json:5`, monté en développement seulement (`deploy/keycloak/README.md`) ; l'admin du realm master reçoit l'action requise CONFIGURE_TOTP (`scripts/lib/common.sh` ensure_master_admin_otp), les scripts passant par le client de service geostudio-automation (S02, REV-414) |
| V6.3.3 | partiel | OTP proposé à tous et imposé à tout porteur du rôle geostudio-mfa-required, direct, par groupe ou par rôle composite (`deploy/keycloak/geostudio-realm.json:101`, `deploy/keycloak/geostudio-realm.json:2337`), inclus dans geostudio-admin ; les autres comptes restent au mot de passe seul tant que l'exploitant n'attribue pas ce rôle (REV-419) |
| V6.3.4 | conforme | Aucun client du realm geostudio n'accepte le ROPC, admin-cli compris (`deploy/keycloak/geostudio-realm.json:600`) ; le flux navigateur (OTP admin, PKCE) est la seule voie, réimposée aux instances existantes (`scripts/lib/common.sh:272`) ; `core/tests/test_deployability.py` (REV-421 fermé) |
| V6.4.1 | partiel | Mot de passe de l'admin Keycloak généré par CSPRNG (`scripts/lib/common.sh:141`, openssl rand) ; les jetons d'action émis par un admin vivent 12 h (`deploy/keycloak/geostudio-realm.json:24`) et rien n'impose un mot de passe initial temporaire (REV-420) |
| V6.4.2 | conforme | Ni indice ni question secrète : aucune action requise ni authentificateur de ce type (`deploy/keycloak/geostudio-realm.json:2327`), Keycloak 26 n'en propose pas en natif |
| V6.4.3 | conforme | Réinitialisation en libre-service désactivée (`deploy/keycloak/geostudio-realm.json:36`) ; procédure d'administrateur (vérification d'identité hors bande, mot de passe temporaire, fermeture des sessions) écrite dans `docs/securite/authentification-et-sessions.md` |
| V6.4.4 | conforme | Procédure de perte d'OTP écrite dans `docs/securite/authentification-et-sessions.md` : vérification d'identité au niveau de l'enrôlement (comptes créés par un administrateur, inscription fermée), suppression de l'OTP, action CONFIGURE_TOTP, fermeture des sessions |
| V6.5.1 | conforme | Code TOTP utilisable une seule fois : otpPolicyCodeReusable false (`deploy/keycloak/geostudio-realm.json:433`) |
| V6.5.2 | non applicable | Aucun code de secours (lookup secret) proposé : seul le TOTP existe (`deploy/keycloak/geostudio-realm.json:2327`, aucune action requise de codes de récupération) |
| V6.5.3 | conforme | Graines TOTP générées par Keycloak avec un CSPRNG (comportement natif de Keycloak 26), politique totp configurée en `deploy/keycloak/geostudio-realm.json:427` |
| V6.5.4 | non applicable | Ni code de secours ni code hors bande : aucun OTP par SMS ou courriel dans les flux (`deploy/keycloak/geostudio-realm.json:2269`) |
| V6.5.5 | conforme | Période TOTP de 30 s (`deploy/keycloak/geostudio-realm.json:444`), sans fenêtre d'anticipation : otpPolicyLookAheadWindow 0 (`deploy/keycloak/geostudio-realm.json:443`, réappliqué par `scripts/lib/common.sh:270`) |
| V6.6.1 | non applicable | Pas d'OTP par SMS ni par téléphone : seul auth-otp-form (TOTP) figure dans les flux (`deploy/keycloak/geostudio-realm.json:2285`) |
| V6.6.2 | non applicable | Aucun mécanisme d'authentification hors bande, seul le TOTP est utilisé (`deploy/keycloak/geostudio-realm.json:427`) |
| V6.6.3 | non applicable | Aucun code hors bande, seul le TOTP est utilisé (`deploy/keycloak/geostudio-realm.json:427`) |
| V6.8.1 | non applicable | Un seul fournisseur d'identité sans courtage : identityProviders vide (`deploy/keycloak/geostudio-realm.json:1470`) et un seul émetteur accepté (`core/app/auth/dependency.py:315`) |
| V6.8.2 | conforme | Jeton OIDC rejeté si signature absente ou invalide : clé JWKS puis jwt.decode RS256 (`core/app/auth/dependency.py:305`, `core/app/auth/dependency.py:310`) ; même contrôle pour MCP (`core/app/mcp/auth.py:36`) ; `core/tests/test_mcp_auth.py` |
| V6.8.3 | non applicable | Pas de SAML : OIDC seulement, aucun fournisseur SAML (`deploy/keycloak/geostudio-realm.json:1470`) |
| V6.8.4 | conforme | Le cœur refuse un administrateur, is_admin ou porteur d'un rôle (sur mesure compris) à privilège admin.*, settings.instance.manage ou compliance.manage (`core/app/auth/dependency.py:215`), dont le jeton ne prouve pas l'OTP par amr (`core/app/auth/dependency.py:226`), sur l'API REST et sur /mcp (`core/app/mcp/tools/identity.py:85`) ; amr émis par le mappeur du scope acr (`deploy/keycloak/geostudio-realm.json:901`) |

## V7 — Session Management

| Exigence | Statut | Preuve |
|---|---|---|
| V7.1.1 | conforme | Délais d'inactivité (1800 s) et absolu (36000 s) de `deploy/keycloak/geostudio-realm.json:10` justifiés au regard de NIST SP 800-63B AAL2 dans `docs/securite/authentification-et-sessions.md`, valeurs relues par `core/tests/test_asvs_documents.py` |
| V7.1.2 | conforme | `docs/securite/authentification-et-sessions.md` fixe la règle : sessions simultanées non limitées (poste et terminal de collecte), fermeture par l'utilisateur dans la console de compte ou par l'administrateur ; aucun limiteur de sessions dans les flux (`deploy/keycloak/geostudio-realm.json:2161`) |
| V7.1.3 | conforme | Coordination documentée dans `docs/securite/authentification-et-sessions.md` : jeton d'accès de 300 s en mémoire du shell, session SSO qui borne le renouvellement, cœur sans état qui relit is_active, synchronisation des désactivations (`core/app/compliance/identity_sync.py:116`) |
| V7.2.1 | conforme | Le cœur vérifie chaque jeton côté serveur : signature JWKS, aud, iss (`core/app/auth/dependency.py:310`) ; clés d'API vérifiées par condensat en base (`core/app/apikeys/service.py:142`) |
| V7.2.2 | conforme | Sessions portées par des jetons OIDC émis à chaque connexion (`core/app/auth/dependency.py:304`) ; les clés d'API (`core/app/apikeys/service.py:58`) sont des accès de service expirables et révocables, pas des sessions interactives |
| V7.2.3 | conforme | Seul jeton de référence, la clé d'API : secrets.token_urlsafe(32), 256 bits (`core/app/apikeys/service.py:58`), préfixe unique (`core/app/apikeys/models.py:26`) |
| V7.2.4 | partiel | Chaque connexion refait un échange de code et produit de nouveaux jetons (`shell/src/auth/OidcAuthProvider.tsx:167`, response_type code) ; la déconnexion purge le stockage en mémoire et fait refuser par le cœur tout jeton émis avant elle (`core/app/auth/dependency.py:241`) ; mais une ré-authentification (prompt=login) ne met pas fin au jeton d'accès précédent, accepté jusqu'à son expiration (REV-423) ; la déconnexion faite hors du shell est vue par le cœur (back-channel logout, `core/app/auth/backchannel.py:72`) |
| V7.3.1 | conforme | Inactivité bornée à 1800 s (`deploy/keycloak/geostudio-realm.json:10`), jeton d'accès de 300 s ; décision et justification dans `docs/securite/authentification-et-sessions.md` |
| V7.3.2 | conforme | Durée absolue bornée à 36000 s par ssoSessionMaxLifespan (`deploy/keycloak/geostudio-realm.json:11`), sessions hors ligne bornées à 60 jours (`deploy/keycloak/geostudio-realm.json:16`), réglages réappliqués aux instances existantes (`scripts/lib/common.sh:264`) (REV-421 fermé) |
| V7.4.1 | conforme | La déconnexion termine la session Keycloak (signoutRedirect) après POST /v1/me/sign-out (`shell/src/auth/OidcAuthProvider.tsx:91`, `core/app/auth/routes.py:173`), qui pose users.tokens_valid_after : tout jeton dont iat est antérieur, ou sans iat, est refusé en 401 sur l'API REST (`core/app/auth/dependency.py:391`) et sur /mcp (`core/app/mcp/tools/identity.py:90`) ; `core/tests/test_auth.py` (REV-423) |
| V7.4.2 | conforme | Compte désactivé refusé partout (`core/app/users/repository.py:109`), clés, liens et webhooks révoqués (`core/app/compliance/accounts.py:131`), désactivation ou suppression Keycloak synchronisée en ≤ ~60 s (`core/app/compliance/identity_sync.py:116`) ; `core/tests/test_account_disable.py` |
| V7.4.3 | partiel | Après changement de mot de passe, Keycloak 26 propose de déconnecter les autres appareils (UPDATE_PASSWORD, `deploy/keycloak/geostudio-realm.json:2345`) ; rien n'est prouvé pour un changement d'OTP (REV-420) |
| V7.4.4 | conforme | Bouton de déconnexion dans le menu de compte (`shell/src/shell/chrome/AccountMenu.tsx:37`) présent dans la barre supérieure de chaque page authentifiée (`shell/src/shell/chrome/TopBar.tsx:85`) |
| V7.4.5 | conforme | Un administrateur GeoStudio désactive un compte, ce qui le coupe et révoque ses accès (`core/app/compliance/routes.py:103`) ; fin des sessions d'un ou de tous les utilisateurs depuis la console d'administration Keycloak (comportement natif, `docker-compose.prod.yml:86`) |
| V7.5.1 | partiel | Nom d'utilisateur non modifiable (editUsernameAllowed false, `deploy/keycloak/geostudio-realm.json:37`) ; courriel et OTP modifiables dans la console de compte avec la seule ré-authentification par âge maximal de Keycloak, non réglée ni testée (REV-420) |
| V7.5.2 | partiel | La console de compte (`deploy/keycloak/geostudio-realm.json:532`) liste et ferme les sessions, sans nouvelle authentification exigée ; le shell n'offre aucune vue des sessions (REV-420) |
| V7.6.1 | partiel | Le shell renouvelle silencieusement ses jetons tant que la session Keycloak vit (`shell/src/auth/OidcAuthProvider.tsx:55`), bornée par `deploy/keycloak/geostudio-realm.json:11` ; comportement non documenté ni testé de bout en bout (REV-420) |
| V7.6.2 | partiel | Le shell redirige automatiquement vers Keycloak (`shell/src/auth/RequireAuth.tsx:24`) : une session SSO existante crée une session applicative sans action de l'utilisateur, décision non documentée (REV-420) |

## V8 — Authorization

| Exigence | Statut | Preuve |
|---|---|---|
| V8.1.1 | conforme | Matrice `docs/securite/matrice-autorisation.md` : table de decide() rejouée contre la fonction (`core/app/sharing/authorization.py:33`, `core/tests/test_asvs_documents.py`) et privilège par route généré depuis l'OpenAPI (`docs/reference/privileges-par-route.md`, `core/tests/test_reference_docs.py`) |
| V8.1.2 | conforme | Règles de lecture et d'écriture des champs sensibles documentées dans `docs/securite/matrice-autorisation.md` : verdict unique (`core/app/collections/sensitive.py:4`), PUT masqué qui conserve les colonnes sensibles (`core/app/features/write_routes.py:83`) |
| V8.2.1 | conforme | Contrôle côté serveur par require_privilege (`core/app/roles/guards.py:26`), 403 cataloguée ; tout privilège sans garde serveur doit figurer dans une liste justifiée (`core/app/roles/privileges.py:72`) ; `core/tests/test_roles_privileges.py:20` (chaque privilège est gardé quelque part) ; chaque kind de config exige son privilège à l'écriture (`core/tests/test_configs_privilege_guard.py:215`) ; la matrice route par route reste à écrire (REV-428) |
| V8.2.2 | conforme | Porte objet unique can() (`core/app/sharing/authorization.py:101`) : propriétaire, publication ou rôle de partage relu en base et filtré par tenant_id (`core/app/sharing/authorization.py:121`) ; collections via get_collection_for_read (`core/app/collections/access.py:150`) ; `core/tests/test_sharing_decide.py` |
| V8.2.3 | conforme | Champs sensibles retirés en base : rôle gis_rls_masked avec GRANT par colonne (`core/app/collections/ddl.py:96`) choisi par rls_scope (`core/app/features/rls.py:47`) ; en écriture, colonnes masquées ni validées ni écrites (`core/app/features/writes.py:181`) ; `core/tests/test_features_masked_for_user.py` |
| V8.3.1 | conforme | Toutes les décisions sont prises dans le cœur (`core/app/sharing/authorization.py:101`, `core/app/roles/guards.py:26`) ; le shell n'affiche que ce que le cœur autorise (`docs/guides/administration-et-roles.md:25`) |
| V8.4.1 | partiel | Données de collection isolées par tenant en RLS (GUC app.tenant_id, `core/app/features/rls.py:48`), rôles de partage filtrés par tenant_id (`core/app/sharing/authorization.py:121`) ; tables de plateforme sans RLS (D1, instance dédiée par organisation), isolation applicative seulement (post-1.0) |

## V9 — Self-contained Tokens

| Exigence | Statut | Preuve |
|---|---|---|
| V9.1.1 | conforme | Signature vérifiée avant toute lecture des claims : OIDC (`core/app/auth/dependency.py:310`), MCP (`core/app/mcp/auth.py:36`), copilote (`core/app/copilot/mcp_token.py:65`), jeton d'export HMAC (`core/app/auth/export_tokens.py:83`) |
| V9.1.2 | conforme | Liste d'algorithmes fixe par contexte : RS256 pour OIDC (`core/app/auth/dependency.py:313`, `core/app/mcp/auth.py:39`), HS256 à secret dédié pour les jetons maison (`core/app/hmac_jwt.py:36`) ; none jamais accepté |
| V9.1.3 | conforme | URL JWKS issue de la configuration (émetteur ou CORE_OIDC_JWKS_URL, `core/app/auth/dependency.py:203`) via un client borné (`core/app/jwks.py:23`) ; les en-têtes jku, x5u et jwk ne sont jamais utilisés |
| V9.2.1 | conforme | PyJWT vérifie exp et nbf par défaut (`core/app/auth/dependency.py:310`) ; le jeton d'export exige en plus exp et iat (`core/app/auth/export_tokens.py:83`) |
| V9.2.2 | conforme | L'audience geostudio-core n'est posée que sur le jeton d'accès, pas sur l'ID Token (`deploy/keycloak/geostudio-realm.json:741`), donc le cœur rejette un ID Token (`core/app/auth/dependency.py:314`) ; le jeton d'export vérifie son typ (`core/app/auth/export_tokens.py:90`) |
| V9.2.3 | conforme | aud comparé à CORE_OIDC_AUDIENCE obligatoire (`core/app/auth/dependency.py:314`, `core/app/settings.py:281`) et à geostudio-mcp pour /mcp (`core/app/mcp/auth.py:40`) ; `core/tests/test_mcp_auth.py` (test_keycloak_verifier_rejects_rest_api_audience) |
| V9.2.4 | conforme | Même clé Keycloak pour tous les jetons mais audiences distinctes : geostudio-core (`deploy/keycloak/geostudio-realm.json:741`) ou geostudio-mcp (`deploy/keycloak/geostudio-realm.json:905`), séparées par le cœur (`core/app/mcp/auth.py:23`) |

## V10 — OAuth and OIDC

| Exigence | Statut | Preuve |
|---|---|---|
| V10.1.1 | partiel | Jeton gardé en mémoire (`shell/src/auth/OidcAuthProvider.tsx:91`) et envoyé à la seule origine du cœur (`shell/src/api/base.ts:43`) ; pas de backend-for-frontend, jetons d'accès et de rafraîchissement accessibles au JavaScript (post-1.0) |
| V10.1.2 | conforme | PKCE et state générés par oidc-client-ts et conservés dans le sessionStorage de l'onglet (`shell/src/auth/OidcAuthProvider.tsx:94`), réponse sans state correspondant rejetée ; flux code (`shell/src/auth/OidcAuthProvider.tsx:110`) |
| V10.2.1 | conforme | PKCE S256 exigé côté serveur pour geostudio-shell (`deploy/keycloak/geostudio-realm.json:725`), state vérifié par le client (`shell/src/auth/OidcAuthProvider.tsx:94`) |
| V10.2.2 | non applicable | Le shell ne parle qu'à un seul serveur d'autorisation, son authority configurée (`shell/src/auth/OidcAuthProvider.tsx:100`) ; aucun fournisseur tiers |
| V10.3.1 | conforme | Le cœur vérifie l'audience du jeton d'accès (`core/app/auth/dependency.py:314`, `core/app/mcp/auth.py:40`) |
| V10.3.2 | conforme | Scope délégué mcp:write exigé pour chaque outil d'écriture MCP (`core/app/mcp/tools/harness.py:71`) ; décisions REST fondées sur sub résolu vers le rôle en base (`core/app/auth/dependency.py:326`) |
| V10.3.3 | conforme | Utilisateur identifié par sub (`core/app/auth/dependency.py:329`) sous un émetteur unique vérifié (`core/app/auth/dependency.py:315`), recherché par couple tenant et oidc_sub (`core/app/users/repository.py:55`) |
| V10.3.4 | conforme | Force d'authentification vérifiée dans le jeton : amr doit contenir otp pour tout administrateur, rôles sur mesure à privilège d'administration compris (`core/app/auth/dependency.py:226`) ; acr n'est pas retenu, Keycloak le fixe à 1 ou 0 sans niveaux LoA |
| V10.4.1 | conforme | URI de redirection et de déconnexion exactes, sans joker (`deploy/keycloak/geostudio-realm.json:709`, `deploy/keycloak/geostudio-realm.json:728`) ; https://HOST/ en production (`scripts/lib/common.sh:294`) ; vérifié sur Keycloak 26.8.2 jetable : toute autre redirect_uri est refusée (400) (REV-421 fermé) |
| V10.4.2 | partiel | Keycloak n'accepte un code d'autorisation qu'une fois (comportement natif) mais ne révoque pas les jetons déjà émis quand un code est rejoué ; aucun réglage dans `deploy/keycloak/geostudio-realm.json:21` (post-1.0) |
| V10.4.3 | conforme | Code d'autorisation valable 60 s : accessCodeLifespan 60 (`deploy/keycloak/geostudio-realm.json:21`) |
| V10.4.4 | conforme | geostudio-shell n'autorise que le flux code avec PKCE, sans implicite ni ROPC (`deploy/keycloak/geostudio-realm.json:719`) ; ROPC coupé aussi sur admin-cli (`deploy/keycloak/geostudio-realm.json:600`) (REV-421 fermé) |
| V10.4.5 | conforme | Rotation des jetons de rafraîchissement à usage unique (revokeRefreshToken, refreshTokenMaxReuse 0, `deploy/keycloak/geostudio-realm.json:6`) ; vérifié sur Keycloak 26.8.2 jetable : un refresh rejoué est refusé et révoque la session du client (REV-421 fermé) |
| V10.4.6 | partiel | PKCE S256 exigé pour geostudio-shell (`deploy/keycloak/geostudio-realm.json:725`) ; aucune politique cliente n'impose PKCE aux clients MCP enregistrés dynamiquement (`deploy/keycloak/geostudio-realm.json:2448`) (REV-415) |
| V10.4.7 | conforme | Enregistrement dynamique anonyme fermé par défaut : politique Trusted Hosts sans hôte de confiance, hôte émetteur exigé (`deploy/keycloak/geostudio-realm.json:1487`), réalignée à chaque installation et montée (`scripts/lib/common.sh:295`) ; ouverture = opt-in de l'opérateur (KEYCLOAK_MCP_DCR_TRUSTED_HOSTS), risque documenté dans `deploy/keycloak/README.md` (REV-415) |
| V10.4.8 | conforme | Jetons de rafraîchissement bornés par ssoSessionMaxLifespan (`deploy/keycloak/geostudio-realm.json:11`) et, hors ligne, par offlineSessionMaxLifespan (`deploy/keycloak/geostudio-realm.json:16`) ; offline_access retiré des scopes du shell (`deploy/keycloak/geostudio-realm.json:754`) (REV-421 fermé) |
| V10.4.9 | conforme | Console de compte Keycloak active (`deploy/keycloak/geostudio-realm.json:532`) et exposée sous /auth (`docker-compose.prod.yml:86`) : l'utilisateur y ferme ses sessions et révoque l'accès d'une application (comportement natif de Keycloak 26) |
| V10.4.10 | conforme | Le client confidentiel geostudio-identity-sync s'authentifie par secret à l'endpoint de jeton (`core/app/compliance/identity_sync.py:45`), créé confidentiel (`scripts/lib/common.sh:301`) |
| V10.4.11 | conforme | fullScopeAllowed false sur les clients geostudio (`deploy/keycloak/geostudio-realm.json:731`) : aucun rôle du realm dans le jeton du shell ; scopes optionnels réduits à geostudio-mcp-audience et mcp:write (`deploy/keycloak/geostudio-realm.json:754`) (REV-421 fermé) |
| V10.5.1 | conforme | Un nonce neuf par redirection de connexion (`shell/src/auth/OidcAuthProvider.tsx:25`), vérifié par oidc-client-ts contre l'ID Token reçu ; `shell/src/auth/OidcAuthProvider.test.tsx` (REV-422) |
| V10.5.2 | conforme | Le shell identifie l'utilisateur par le sub du profil (`shell/src/auth/OidcAuthProvider.tsx:20`), le cœur par sub (`core/app/auth/dependency.py:329`) |
| V10.5.3 | conforme | authority préconfigurée ; le shell refuse un ID Token dont iss n'est pas l'autorité (`shell/src/auth/OidcAuthProvider.tsx:36`) ; le cœur vérifie iss du jeton d'accès (`core/app/auth/dependency.py:368`) (REV-422) |
| V10.5.4 | conforme | Le shell refuse un ID Token dont aud ne contient pas client_id (`shell/src/auth/OidcAuthProvider.tsx:38`) : la session n'est alors pas authentifiée (`shell/src/auth/OidcAuthProvider.tsx:73`) (REV-422) |
| V10.5.5 | conforme | Déconnexion back-channel OIDC prise en charge : Keycloak notifie `POST /v1/auth/backchannel-logout` (`deploy/keycloak/geostudio-realm.json:738`, `scripts/lib/common.sh:379`) ; le cœur vérifie signature RS256, iss, aud, events, absence de nonce, iat récent et sub avant de révoquer (`core/app/auth/backchannel.py:35`) ; `core/tests/test_backchannel_logout.py` (REV-423) |
| V10.6.1 | conforme | Flux implicite désactivé (implicitFlowEnabled false, `deploy/keycloak/geostudio-realm.json:718`), le shell n'utilise que response_type code (`shell/src/auth/OidcAuthProvider.tsx:110`) |
| V10.6.2 | conforme | oidc-client-ts envoie id_token_hint à signoutRedirect (`shell/src/auth/OidcAuthProvider.tsx:51`), redirections après déconnexion listées (`deploy/keycloak/geostudio-realm.json:728`) ; sans indice, Keycloak 26 demande confirmation |
| V10.7.1 | partiel | Consentement imposé aux clients enregistrés dynamiquement (`deploy/keycloak/geostudio-realm.json:1509`), pas au client de première partie geostudio-shell (REV-415) |
| V10.7.2 | conforme | L'écran de consentement explique le scope d'écriture (« Écrire dans GeoStudio en votre nom… », `deploy/keycloak/geostudio-realm.json:920`), Keycloak affiche le client concerné |
| V10.7.3 | conforme | Console de compte active (`deploy/keycloak/geostudio-realm.json:532`) et exposée (`docker-compose.prod.yml:86`) : voir et retirer les accès accordés aux applications (comportement natif de Keycloak 26) |

## V11 — Cryptography

| Exigence | Statut | Preuve |
|---|---|---|
| V11.1.1 | conforme | Politique de cycle de vie (génération, séparation, stockage, identification, rotation annuelle ou sur compromission, détenteurs, destruction) et procédure de rotation par clé : `docs/securite/inventaire-cryptographique.md` ; rotation outillée de la clé maître, coffre et clés d'API du copilote (`core/app/secrets/rotation.py:30`, `docs/runbooks/2026-09-06-rotation-cle-secrets.md`) |
| V11.1.2 | conforme | Inventaire cryptographique (clés, algorithmes, usages, emplacements, identifiants, rotation, détenteurs) : `docs/securite/inventaire-cryptographique.md`, gardé par `core/tests/test_key_ids.py` |
| V11.2.1 | conforme | Primitives issues de bibliothèques éprouvées : AESGCM de cryptography (`core/app/secrets/crypto.py:15`), hmac et hashlib de la bibliothèque standard (`core/app/webhook_signing.py:15`), PyJWT (`core/app/auth/dependency.py:313`) ; aucune implémentation maison |
| V11.2.2 | conforme | Chiffrés du coffre préfixés par la version du format et l'identifiant de la clé, préfixe authentifié par GCM, anciens chiffrés toujours lisibles (`core/app/secrets/crypto.py:26`, `core/app/secrets/crypto.py:63`) ; identifiant de clé sur tous les jetons HS256 maison, clé inconnue refusée (`core/app/hmac_jwt.py:25`, `core/app/hmac_jwt.py:33`) ; clé maître remplaçable avec rechiffrement de tous ses chiffrés stockés (`core/app/secrets/rotation.py:30`) ; signature des webhooks versionnée v1/v2 (`core/app/webhook_signing.py:18`) |
| V11.2.3 | conforme | AES-256 (`core/app/secrets/crypto.py:20`), HMAC-SHA256 et secrets aléatoires côté cœur ; clé de signature du realm RSA 4096 (`deploy/keycloak/geostudio-realm.json`, rsa-4096-generated), ajoutée en priorité aux instances existantes par `scripts/lib/common.sh` ensure_signing_key_4096 (S02, REV-425) |
| V11.3.1 | conforme | Ni ECB, ni CBC, ni PKCS#1 v1.5, ni DES dans core/app et shell/src ; chiffrement AES-GCM (`core/app/secrets/crypto.py:63`), clé de chiffrement du realm en RSA-OAEP (`deploy/keycloak/geostudio-realm.json:1606`) |
| V11.3.2 | conforme | Seul AES-256-GCM est utilisé pour le chiffrement applicatif, nonce aléatoire de 96 bits (`core/app/secrets/crypto.py:60`, `core/app/secrets/crypto.py:63`) |
| V11.3.3 | conforme | Chiffrement authentifié GCM : tout chiffré modifié est refusé au déchiffrement (`core/app/secrets/crypto.py:74`) |
| V11.4.1 | conforme | SHA-256 et HMAC-SHA256 pour jetons, signatures et dérivations (`core/app/apikeys/service.py:38`, `core/app/webhook_signing.py:15`, `core/app/collect/pow.py:33`) ; SHA-1 seulement pour nommer des fichiers ou des vues, sans usage cryptographique (`core/app/pipelines/checkpoints.py:144`) ; pas de MD5 |
| V11.4.2 | conforme | Aucun mot de passe stocké par le cœur : délégués à Keycloak 26 (`docker-compose.yml:1143`) ; le realm ne surcharge pas l'algorithme de hachage (`deploy/keycloak/geostudio-realm.json:2451`), comportement natif de Keycloak 26 |
| V11.4.3 | conforme | SHA-256 pour la chaîne d'audit (`core/app/audit/chain.py:50`), HMAC-SHA256 pour les webhooks (`core/app/webhook_signing.py:20`), SHA-256 pour l'empreinte des jetons (`core/app/pipelines/service.py:249`) |
| V11.4.4 | non applicable | Aucune clé n'est dérivée d'un mot de passe : la clé maître est tirée au hasard (openssl rand, `scripts/bootstrap-env.sh:32`) et les sous-clés sont dérivées par HMAC (`core/app/copilot/confirm_token.py:28`) |
| V11.5.1 | conforme | Jetons secrets par secrets.token_urlsafe(32), 256 bits : clés d'API (`core/app/apikeys/service.py:58`), jetons de pipeline (`core/app/pipelines/service.py:263`), jetons de collecte (`core/app/public_submit/service.py:137`) ; nonce os.urandom (`core/app/secrets/crypto.py:60`) ; les UUID ne sont que des identifiants protégés par can() |
| V11.6.1 | conforme | Le cœur n'accepte que RS256 (`core/app/auth/dependency.py:313`) ; clé de signature RSA 4096 (`deploy/keycloak/geostudio-realm.json`, S02, REV-425) |

## V12 — Secure Communication

| Exigence | Statut | Preuve |
|---|---|---|
| V12.1.1 | conforme | Options TLS par défaut rendues dans la conf dynamique Traefik : TLS 1.2 minimum (`core/app/security/traefik_render.py:112`) ; en modes proxy, tailscale et Helm, TLS délégué au terminateur de l'opérateur (`deploy/ingress/proxy.yml:16`, `deploy/helm/geostudio/templates/ingress.yaml:16`) (REV-434) |
| V12.1.2 | conforme | Suites TLS 1.2 limitées à ECDHE + AEAD (`core/app/security/traefik_render.py:83`), CBC refusées à la poignée de main contre traefik v3.7.13 (REV-434) |
| V12.1.3 | non applicable | Pas d'authentification par certificat client mTLS : OIDC Bearer ou clé d'API seulement (`core/app/bootstrap/openapi.py:63`) |
| V12.2.1 | conforme | En mode acme, entrée publique :443 en TLS (`deploy/ingress/acme.yml:20`) ; en mode tailscale, TLS terminé au bord du tunnel (`deploy/ingress/tailscale.yml:1`) ; realm en sslRequired external (`deploy/keycloak/geostudio-realm.json:29`) |
| V12.2.2 | conforme | Certificats Let's Encrypt via ACME (`deploy/ingress/acme.yml:26`, `deploy/ingress/acme.yml:28`), reconnus publiquement ; le mode proxy délègue à l'opérateur (`deploy/ingress/proxy.yml:1`) |
| V12.3.1 | partiel | SMTP sortant en TLS (`core/app/secrets/smtp_send.py:30`) ; connexions internes en clair : Postgres sans sslmode (`docker-compose.yml:245`), S3 en http (`docker-compose.yml:438`), JWKS en HTTP (`docker-compose.prod.yml:137`) ; la garde d'egress laisse passer http (`core/app/egress_guard.py:57`) (post-1.0) |
| V12.3.2 | conforme | Aucun verify=False ni CERT_NONE dans core/app ; SMTP par ssl.create_default_context (`core/app/secrets/smtp_send.py:22`) ; l'épinglage d'IP garde le SNI et la vérification du certificat par nom d'hôte (`core/app/net_pin.py:114`) |
| V12.3.3 | non conforme | Services HTTP internes en clair : JWKS Keycloak (`docker-compose.prod.yml:137`), MinIO (`docker-compose.yml:438`), forwardAuth vers core:8200 (`docker-compose.prod.yml:190`) ; seul le réseau Docker protège (post-1.0) |
| V12.3.4 | non conforme | Aucun TLS entre services internes, donc ni CA interne ni certificats de confiance (post-1.0) |

## V13 — Configuration

| Exigence | Statut | Preuve |
|---|---|---|
| V13.1.1 | conforme | Inventaire des flux entrants, internes et sortants avec réglages et comportement si indisponible (`docs/securite/flux-et-donnees.md:10`), complétude gardée par `core/tests/test_security_flows_inventory.py:36` |
| V13.2.1 | non conforme | Services authentifiés par mots de passe statiques : un rôle Postgres par service (`docker-compose.yml:245`, `docker-compose.yml:967`), compte root MinIO partagé par cœur, worker et CDC (`docker-compose.yml:456`) ; ni jetons courts ni certificats (post-1.0) |
| V13.2.2 | conforme | Rôles Postgres au moindre privilège (`core/scripts/db_roles.py:38`, `core/tests/test_db_roles_runtime.py`), accès Docker via un proxy limité aux conteneurs (`docker-compose.prod.yml:327`)  ; un compte MinIO par service borné par une politique, le root réservé à minio et minio-init (`deploy/minio/init-users.sh`, `core/tests/test_minio_service_accounts.py`, REV-438 fermé) |
| V13.2.3 | conforme | `scripts/bootstrap-env.sh:20` génère tous les mots de passe de service au hasard ; hors développement, démarrage refusé si une valeur d'exemple subsiste (`core/app/settings.py:307`) |
| V13.2.4 | partiel | La garde d'egress bloque les cibles internes (`core/app/egress_guard.py:72`) et offre une allowlist par domaine (`core/app/egress_guard.py:75`), vide par défaut donc tout hôte public autorisé sur les ports 80/443 ; allowlist d'instance pour fermer l'instance (`core/app/egress_guard.py:96`) (REV-437) |
| V13.2.5 | partiel | Allowlist vide = aucun filtrage par hôte (`core/app/egress_guard.py:75`) ; allowlist d'instance et ports filtrés (`core/app/egress_guard.py:93`) ; aucune règle d'egress réseau dans le compose ni le Helm (REV-437) |
| V13.3.1 | partiel | Secrets des connecteurs dans un coffre AES-256-GCM avec rotation (`core/app/secrets/crypto.py:58`, `core/app/secrets/rotation.py:30`) ; secrets du backend (Postgres, MinIO, clé maître, HMAC) en clair dans .env (`scripts/bootstrap-env.sh:20`), sans gestionnaire de secrets (post-1.0) |
| V13.3.2 | conforme | Routes du coffre gardées par privilège (`core/app/secrets/routes.py:53`)  ; chaque conteneur applicatif reçoit son propre compte MinIO (`deploy/minio/init-users.sh`), .env créé en 600 (`scripts/bootstrap-env.sh`) et ramené à 600 par install.sh et upgrade.sh (`scripts/lib/common.sh`) (REV-438 fermé) |
| V13.4.1 | conforme | Image du shell construite depuis shell/ avec seulement dist copié (`shell/Dockerfile:22`), image du cœur avec seulement app et alembic (`core/Dockerfile:67`) ; .git exclu du contexte de build racine (`.dockerignore:6`) (les contextes shell/ et core/ ne contiennent pas .git) ; nginx ne sert que ce répertoire (`shell/nginx.conf:77`) |
| V13.4.2 | conforme | FastAPI sans debug (`core/app/main.py:95`), uvicorn sans reload (`core/Dockerfile:91`), Keycloak en mode start en production (`docker-compose.prod.yml:80`), mode mock refusé hors développement (`core/app/auth/dependency.py:38`) |
| V13.4.3 | conforme | Pas d'autoindex dans nginx, try_files vers index.html ou 404 (`shell/nginx.conf:77`, `shell/nginx.conf:35`) ; StaticFiles du mini-serveur d'export sans listage (`core/app/appexport/miniserver/main.py:195`) |
| V13.4.4 | partiel | Aucun rejet explicite de TRACE dans Traefik ni nginx (`shell/nginx.conf:74`) ; le cœur répond 405 ou 404 faute de route TRACE ; non testé sur la stack réelle (REV-436) |
| V13.4.5 | partiel | Grafana derrière la passerelle admin-auth (`docker-compose.prod.yml:125`), API Traefik non activée (`docker-compose.prod.yml:319`), pas de /metrics dans le cœur ; /docs et /openapi.json publics par décision écrite (`SECURITY.md`, REV-452 fermé) ; console /auth/admin exposée (REV-414) |

## V14 — Data Protection

| Exigence | Statut | Preuve |
|---|---|---|
| V14.1.1 | conforme | Quatre niveaux (Public, Interne, Confidentiel, Secret) couvrant jetons, identité, audit, saisies hors ligne et secrets (`docs/securite/flux-et-donnees.md:55`) ; champs sensibles par collection (`core/app/collections/models.py:76`) |
| V14.1.2 | conforme | Exigences d'accès, de chiffrement, de rétention et de journalisation par niveau (`docs/securite/flux-et-donnees.md:64`) |
| V14.2.1 | conforme | Jetons OIDC et clés d'API dans l'en-tête Authorization (`core/app/auth/dependency.py:239`), SSE par fetch avec en-tête (`shell/src/api/domains/notifications.ts:55`) ; jeton de lancement admin POSTé en formulaire, hors URL (`core/app/admin_tools/routes.py:72`, `shell/src/pages/AdminInfrastructurePage.tsx:49`) ; exception documentée : liens de partage et de collecte, porteurs dans le chemin par conception, révocables, à échéance bornée (30 j `core/app/sharing/share_links.py:21`, 90 j `core/app/public_submit/service.py:34`) et jamais transmis par Referer hors origine (`shell/nginx-security-headers.conf:2`) (REV-442 fermé) |
| V14.2.2 | conforme | Aucun cache dans Traefik ; réponses dépendant de l'identité en private avec Vary Authorization (`core/app/features/tiles.py:481`, `core/app/features/tiles.py:489`) ; WMS authentifié en private, no-cache (`core/app/ows/wms_routes.py:190`) |
| V14.2.3 | conforme | Aucun traceur tiers : le shell ne charge que sa configuration et son module (`shell/index.html:13`) ; connect-src limité à 'self' et à l'allowlist calculée (`core/app/security/traefik_render.py:50`) ; fournisseur LLM choisi par l'opérateur et gardé par l'egress (`core/app/settings.py:152`) |
| V14.2.4 | conforme | Exigences par niveau (`docs/securite/flux-et-donnees.md:64`) appliquées : masquage de colonnes (`core/app/features/rls.py:14`), coffre AES-GCM (`core/app/secrets/crypto.py:58`), purge de tenant (`core/app/compliance/purge.py:198`), rétention d'audit (`core/app/compliance/jobs.py:141`) ; stockage navigateur purgé à la déconnexion (`shell/src/lib/userStorage.ts:15`, `shell/src/offline/outbox.ts:259`) (REV-440 fermé) |
| V14.3.1 | conforme | À la déconnexion, historiques SQL et copilote et éléments récents purgés (`shell/src/lib/userStorage.ts:15`, appel `shell/src/auth/OidcAuthProvider.tsx:51`), kits hors ligne purgés et saisies envoyées oubliées (`shell/src/offline/outbox.ts:259`), jetons en mémoire (`shell/src/auth/OidcAuthProvider.tsx:91`) ; file de saisies non envoyées gardée volontairement (ADR 0038), d'où l'absence de Clear-Site-Data, qui la détruirait (REV-440 fermé) |
| V14.3.2 | partiel | Cache-Control: no-store posé par le cœur sur toute réponse authentifiée sans politique explicite (`core/app/bootstrap/security_headers.py:41`) ; routes d'octets en private max-age 3600, pièces jointes comprises (`core/app/attachments/routes.py:454`) (post-1.0) |
| V14.3.3 | conforme | Jetons OIDC en mémoire (`shell/src/auth/OidcAuthProvider.tsx:132`) ; localStorage (historiques SQL, copilote, éléments récents) cloisonné par compte et purgé à la déconnexion (`shell/src/lib/userStorage.ts:15`) ; IndexedDB : kits purgés à la déconnexion, seule la file de saisies non envoyées survit (`shell/src/offline/outbox.ts:259`, ADR 0038) (REV-440 fermé) |

## V15 — Secure Coding and Architecture

| Exigence | Statut | Preuve |
|---|---|---|
| V15.1.1 | conforme | Délais de correction par sévérité pour le code et les composants tiers dans `SECURITY.md` (section Délais de correction), vérifiés par `core/tests/test_asvs_documents.py` |
| V15.1.2 | conforme | SBOM CycloneDX par image généré et attesté (`.github/workflows/_build-and-push.yml:214`, `.github/workflows/_build-and-push.yml:222`), release en échec s'il en manque un (`.github/workflows/release.yml:388`) ; dépendances figées par uv.lock (`core/Dockerfile:50`) et suivies par Dependabot (`.github/dependabot.yml:16`) |
| V15.1.3 | partiel | Inventaire des fonctions coûteuses avec groupe du limiteur, borne serveur et délai client (`docs/securite/flux-et-donnees.md:73`), complétude gardée par `core/tests/test_security_flows_inventory.py:47` ; quatre traitements synchrones dont la borne serveur dépasse le délai client de 15 s (REV-427) |
| V15.2.1 | conforme | Délais documentés (`SECURITY.md`) et portes de détection : pip-audit strict (`.github/workflows/ci.yml:309`), npm audit (`.github/workflows/ci.yml:560`), Trivy bloquant sur les CRITICAL corrigeables (`.github/workflows/_build-and-push.yml:182`), Dependabot (`.github/dependabot.yml`) |
| V15.2.2 | conforme | statement_timeout et délai de transaction inactive de l'API (`core/app/main.py:69`), plafond par requête sous RLS (`core/app/features/rls.py:61`), mémoire et threads DuckDB bornés (`core/app/analytics/duckdb_conn.py:50`), file d'agrégats saturée en 429 (`core/app/bootstrap/errors.py:107`), limiteur par groupe de routes (`core/app/bootstrap/middleware.py:190`) |
| V15.2.3 | conforme | Tests exclus de l'image (`core/.dockerignore:1`), dépendances sans le groupe dev (`core/Dockerfile:50`), scripts copiés sur liste blanche (`core/Dockerfile:70`), mode mock refusé hors développement (`core/app/auth/dependency.py:38`) ; Swagger /docs public en production par décision écrite (`SECURITY.md`, REV-452 fermé) |
| V15.3.1 | conforme | Réponses construites par des modèles explicites, par exemple ItemRead (`core/app/items/schemas.py:28`) ; colonnes sensibles retirées pour un lecteur masqué (`core/app/features/deps.py:100`) |
| V15.3.2 | conforme | Redirections désactivées sur les appels sortants : webhooks (`core/app/webhooks/delivery.py:61`), alertes (`core/app/alerts/notify.py:83`), routage (`core/app/routing/client.py:102`) ; suivi seulement à la demande dans httpCall, via une session gardée (`core/app/pipelines/http_call_runtime.py:211`), chaque saut repassant par la garde (`core/app/harvest/egress.py:10`) |
| V15.3.3 | conforme | Un schéma pydantic par action sans champ propriétaire ni tenant, par exemple ItemUpdatePatch (`core/app/items/schemas.py:81`) ; écritures d'entités validées contre les colonnes introspectées (`core/app/features/writes.py:184`) ; extra forbid sur les schémas de collection (`core/app/collections/schemas.py:84`) |
| V15.3.4 | conforme | X-Forwarded-For honoré seulement depuis les proxys de confiance (`core/app/bootstrap/middleware.py:253`, défaut loopback et RFC 1918 dans `core/app/settings.py:89`), IP ainsi obtenue utilisée par le limiteur (`core/app/bootstrap/middleware.py:200`) |
| V15.3.5 | conforme | Entrées validées par pydantic, mypy strict sur les modules sensibles (`.github/workflows/ci.yml:165`), comparaisons à temps constant (`core/app/apikeys/service.py:152`), TypeScript strict (`shell/tsconfig.json:14`) |
| V15.3.6 | conforme | Object.hasOwn pour les clés i18n (`shell/src/i18n/index.ts:121`) ; deepMerge du JSON advancedOption ignore __proto__, constructor et prototype (`shell/src/builder/widgets/chartOption.ts`, REV-431 fermé) |
| V15.3.7 | conforme | FastAPI déclare la source de chaque paramètre (Header, Query, corps typé) sans les mélanger, par exemple if_match en en-tête et payload en corps (`core/app/features/writes.py:133`) |

## V16 — Security Logging and Error Handling

| Exigence | Statut | Preuve |
|---|---|---|
| V16.1.1 | conforme | Inventaire des couches, événements, formats, stockage, accès et rétention (`docs/securite/journalisation.md:6`), rétention de l'audit réglable (`core/app/audit/retention.py:22`) (REV-429) |
| V16.2.1 | conforme | audit_log porte qui, quoi et quand (`core/app/audit/models.py:28`, `core/app/audit/models.py:35`), ainsi que le request_id et l'IP de la requête d'origine (`core/app/audit/writer.py:29`, colonnes de la migration 0334), hors hachage et effacés avec le compte (IP) ; événements de sécurité avec acteur, IP et request_id (`core/app/observability.py:54`) ; `core/tests/test_audit_request_context.py` (REV-430) |
| V16.2.2 | conforme | audit_log horodaté en UTC (`core/app/audit/models.py:12`), logs JSON en UTC ISO 8601 suffixé Z (`core/app/observability.py:138`), synchronisation NTP de l'hôte documentée (`docs/securite/journalisation.md:32`) (REV-429) |
| V16.2.3 | conforme | Destinations inventoriées (`docs/securite/journalisation.md:6`) : stdout, OTLP, audit_log, seau S3 de conformité, événements Keycloak (REV-429) |
| V16.2.4 | conforme | Une ligne JSON par log avec trace et requête (`core/app/observability.py:94`), export OTLP vers Loki (`core/app/observability.py:152`) |
| V16.2.5 | conforme | Données interdites dans les journaux (`docs/securite/journalisation.md:38`), chemin sans query string et URL d'egress réduite à l'hôte (`core/app/observability.py:95`, `core/app/egress_guard.py:65`), empreinte seule des jetons (`core/app/apikeys/service.py:65`) (REV-429) |
| V16.3.1 | conforme | Événements Keycloak de connexion et d'administration conservés 90 jours (`deploy/keycloak/geostudio-realm.json:1486`, `scripts/lib/common.sh:273`), 401 du cœur journalisés (`core/app/observability.py:86`) (REV-430) |
| V16.3.2 | conforme | Refus MCP audités (`core/app/mcp/tools/harness.py:131`), 403 REST journalisés avec acteur (`core/app/observability.py:86`, `core/app/observability.py:114`) (REV-430) |
| V16.3.3 | conforme | Écritures métier auditées (`core/app/audit/writer.py:8`), liste des événements de sécurité documentée (`docs/securite/journalisation.md:16`), 429 journalisés (`core/app/observability.py:47`) (REV-430) |
| V16.3.4 | partiel | Exceptions imprévues journalisées (`core/app/bootstrap/errors.py:145`, `core/app/webhooks/delivery.py:106`), refus des gardes d'egress journalisés (`core/app/egress_guard.py:65`) ; échecs TLS sortants sans événement dédié (REV-430) |
| V16.4.1 | conforme | json.dumps échappe sauts de ligne et caractères de contrôle des messages (`core/app/observability.py:111`), request_id amont filtré par regex (`core/app/observability.py:35`) |
| V16.4.2 | partiel | audit_log append-only par trigger (`core/alembic/versions/0120_audit_log_append_only_chain.py:37`) et chaîné (`core/app/audit/chain.py:53`) ; app.audit_maintenance positionnable par le runtime (`core/app/audit/chain.py:29`) (REV-416) |
| V16.4.3 | partiel | Export OTLP disponible (`core/app/observability.py:162`) mais le collecteur otel-lgtm fourni tourne dans la même stack (`docker-compose.yml:1027`) ; audit dans la même base et archives dans le MinIO de l'instance (post-1.0) |
| V16.5.1 | conforme | Gestionnaire global : 500 RFC 7807 générique avec seulement requestId, sans pile d'appel (`core/app/bootstrap/errors.py:141`) ; erreurs de validation sans l'entrée soumise (`core/app/bootstrap/errors.py:43`) ; `core/tests/test_error_codes.py` |
| V16.5.2 | conforme | Dégradation contrôlée : TiTiler injoignable donne une 502 cataloguée (`core/app/raster/routes.py:307`), webhook désactivé après N échecs (`core/app/webhooks/delivery.py:173`) |
| V16.5.3 | conforme | Rollback complet de la transaction sur toute exception (`core/app/db.py:124`), un RESET ROLE en échec remonte au lieu de laisser la session sous RLS (`core/app/features/rls.py:81`), gardes levées avant toute action (`core/app/roles/guards.py:27`) |

## V17 — WebRTC

| Exigence | Statut | Preuve |
|---|---|---|
| V17.1.1 | non applicable | Pas de WebRTC ni de serveur TURN : aucun RTCPeerConnection dans le shell, aucun service TURN dans le compose |
| V17.2.1 | non applicable | Pas de WebRTC, donc pas de certificat DTLS ni de serveur média dans le compose |
| V17.2.2 | non applicable | Pas de WebRTC, donc pas de DTLS-SRTP ni de serveur média dans le compose |
| V17.2.3 | non applicable | Pas de WebRTC, donc pas de SRTP ni de serveur média dans le compose |
| V17.2.4 | non applicable | Pas de WebRTC, donc pas de flux SRTP ni de serveur média dans le compose |
| V17.3.1 | non applicable | Pas de serveur de signalisation WebRTC : l'API est en HTTP et SSE, sans WebSocket |
| V17.3.2 | non applicable | Pas de serveur de signalisation WebRTC : l'API est en HTTP et SSE, sans WebSocket |

## Décompte

| Statut | Exigences |
|---|---|
| conforme | 182 |
| partiel | 37 |
| non conforme | 3 |
| non applicable | 31 |
| total | 253 |
