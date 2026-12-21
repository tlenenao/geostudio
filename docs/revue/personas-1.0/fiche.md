# Fiche de notation des parcours personas (porte V11)

Réussite : moyenne des étapes ≥ 7/10 **et** aucune étape < 5. Barème : `docs/revue/personas-1.0/protocole.md`.

## Administrateur système (`admin-systeme`, compte `administrateur créé par install.sh`, poste de travail)

| Étape | Attendu | Preuve automatique | Note /10 | Commentaire |
|---|---|---|---|---|
| `adm-1` Installation sur machine vierge | install.sh (entrée ACME ou reverse-proxy existant) sur images publiées ; instance joignable en HTTPS en moins de 15 min, sans commande hors installeur | .github/workflows/cold-install.yml |  |  |
| `adm-2` Première connexion administrateur | connexion OIDC avec OTP, realm durci, aucun compte de démonstration | shell/e2e-oidc/ |  |  |
| `adm-3` État de l'instance et utilisation | version affichée = tag, état PostgreSQL/S3/CDC/jobs, jauges d'utilisation |  |  |  |
| `adm-4` Sauvegarde active par défaut | dernière archive chiffrée visible, échec notifié au webhook configuré | .github/workflows/restore-drill.yml |  |  |
| `adm-5` Restauration | restore.sh sur une instance jetable puis reconnexion OIDC, sans étape non documentée |  |  |  |
| `adm-6` Montée de version | scripts/upgrade.sh N-1 → N en suivant le guide, données intactes, version affichée à jour | .github/workflows/upgrade-test.yml |  |  |
| `adm-7` Quotas et plafonds | plafonds modifiés depuis l'UI, valeur invalide refusée proprement |  |  |  |
| `adm-8` Rotation de la clé maître des secrets | guide suivi à la lettre, pipelines à secret fonctionnels ensuite |  |  |  |
| `adm-9` Désactiver un compte | clés, liens et planifications du compte révoqués en moins d'une minute | core/tests/test_account_disable.py |  |  |

## Analyste SIG (`analyste-sig`, compte `Créateur`, poste de travail)

| Étape | Attendu | Preuve automatique | Note /10 | Commentaire |
|---|---|---|---|---|
| `ana-1` Connexion | OIDC, retour sur l'Accueil |  |  |  |
| `ana-2` Import d'un GeoPackage de 50 000 entités | depuis l'espace Données, progression visible, erreurs lisibles, carte prête |  |  |  |
| `ana-3` Symbologie | symbologie catégorielle ou classée, persistée au rechargement |  |  |  |
| `ana-4` Popups | titre et champs choisis, persistés |  |  |  |
| `ana-5` Publication | carte publiée lisible par un visiteur anonyme |  |  |  |
| `ana-6` Partage à un groupe | un membre du groupe ouvre la carte et ses données |  |  |  |
| `ana-7` Export PDF de la carte | PDF conforme à la vue, en moins d'une minute |  |  |  |
| `ana-8` Atlas d'impression | atlas configuré dans l'UI et produit |  |  |  |
| `ana-9` Mesures en mètres | distance et surface mesurées en unités explicites, chiffres justes (V1) |  |  |  |

## Data engineer (`data-engineer`, compte `Créateur`, poste de travail)

| Étape | Attendu | Preuve automatique | Note /10 | Commentaire |
|---|---|---|---|---|
| `de-1` Connexion | OIDC fluide |  |  |  |
| `de-2` Créer un pipeline | depuis « Nouveau », titre conservé, canevas ouvert |  |  |  |
| `de-3` Préparer la collection cible | collection vide créée depuis l'UI, sans import imposé |  |  |  |
| `de-4` Poser lecteur REST, transformations et writer.collection | palette « Essentiels », inspecteur en libellés lisibles, nœuds non superposés |  |  |  |
| `de-5` Prévisualiser | aperçu par nœud, erreurs d'expression lisibles (pas de 500) |  |  |  |
| `de-6` Exécuter et diagnostiquer | écart de schéma détecté avant l'écriture, message actionnable |  |  |  |
| `de-7` Secret de connexion | secret créé dans l'inspecteur, lié au baseUrl |  |  |  |
| `de-8` Planifier | cron accepté, prochaine échéance exacte, tir réel conforme |  |  |  |
| `de-9` Reprendre après échec | reprendre ou relancer un run échoué depuis l'UI |  |  |  |
| `de-10` Lineage | vue d'impact et de lignage d'un item |  |  |  |
| `de-11` Webhook entrant | jeton affiché une fois, déclenchement accepté (202) |  |  |  |

## Élu / décideur (`decideur`, compte `Lecteur (rôle par défaut)`, mobile 360×740 (Chromium) et un téléphone réel)

| Étape | Attendu | Preuve automatique | Note /10 | Commentaire |
|---|---|---|---|---|
| `dec-1` Connexion mobile | rôle Lecteur, accueil orienté consultation, cibles ≥ 24 px |  |  |  |
| `dec-2` Ouvrir le tableau de bord partagé | trouvé depuis l'Accueil en moins de 3 gestes, ouvert sans erreur de données | shell/e2e/journeys/j14/wow.spec.ts |  |  |
| `dec-3` Lire le tableau de bord | chiffres justes, badge si agrégat partiel, libellés et légendes lisibles |  |  |  |
| `dec-4` Filtrer par période | plages prédéfinies, effet sur tous les widgets |  |  |  |
| `dec-5` Filtrer par emprise | filtre déclenché par un geste explicite, appliqué à tous les widgets concernés |  |  |  |
| `dec-6` Exporter les données (CSV) | respecte période et emprise, menu adapté au mobile |  |  |  |
| `dec-7` Exporter la vue (PDF/PNG) | export réussi avec période et emprise |  |  |  |
| `dec-8` Enregistrer et partager la vue | signet avec emprise, lien partageable |  |  |  |
| `dec-9` Recevoir une alerte | le décideur abonné reçoit l'alerte |  |  |  |
| `dec-10` Cloche de notifications | panneau dans l'écran, messages compréhensibles |  |  |  |
| `dec-11` Poser une question au copilote | réponse fondée sur les données visibles, sans écriture |  |  |  |

## Développeur tiers (`dev-tiers`, compte `Créateur + clé de service`, poste de travail)

| Étape | Attendu | Preuve automatique | Note /10 | Commentaire |
|---|---|---|---|---|
| `dev-1` Obtenir un jeton | procédure d'authentification documentée et suivie sans aide |  |  |  |
| `dev-2` Découvrir l'API | OpenAPI complète avec securitySchemes et descriptions, Swagger fonctionnel derrière le proxy |  |  |  |
| `dev-3` Hello world REST | créer un item avec le JSON Schema publié du kind, au plus une erreur 422 lisible |  |  |  |
| `dev-4` Clé de service | clé à portée limitée, utilisable en REST |  |  |  |
| `dev-5` Agent MCP externe | découverte OAuth, lecture puis écriture avec le scope mcp:write |  |  |  |
| `dev-6` Embedding | lien de partage affiché en iframe sur un site tiers |  |  |  |
| `dev-7` Extension widget | extension chargée en sandbox iframe en suivant le guide SDK |  |  |  |
| `dev-8` Contribuer | devcontainer ou make test opérationnel en moins de 30 min | .github/workflows/contributor-cold-start.yml |  |  |

## Auditeur sécurité (`auditeur-securite`, compte `Lecteur, Créateur et Administrateur`, poste de travail)

| Étape | Attendu | Preuve automatique | Note /10 | Commentaire |
|---|---|---|---|---|
| `aud-1` Authentification | jetons forgés (alg=none, HS256, sub altéré, expiré, clé bidon) refusés en 401 |  |  |  |
| `aud-2` Escalade de privilèges | routes admin refusées, actions destructives re-confirmées |  |  |  |
| `aud-3` Cloisonnement entre utilisateurs | 404 uniforme, aucun oracle d'existence |  |  |  |
| `aud-4` SSRF | variantes d'encodage et d'hôte bloquées par la garde unique |  |  |  |
| `aud-5` Fichiers piégés | XXE, SVG, formules CSV neutralisés, aucune fuite SQL dans les erreurs |  |  |  |
| `aud-6` XSS | aucun HTML actif conservé dans popups, gabarits, widgets ; extensions isolées en sandbox |  |  |  |
| `aud-7` Fuites MCP, STAC, tuiles, masquage | masquage appliqué sur toutes les surfaces de lecture |  |  |  |
| `aud-8` Limites et en-têtes HTTP | par l'entrée de production : limiteur non contournable, en-têtes de sécurité présents |  |  |  |
| `aud-9` Auto-évaluation | modèle de menace, ASVS et écarts connus cohérents avec ce qui est observé | docs/securite/auto-evaluation-1.0.md |  |  |

