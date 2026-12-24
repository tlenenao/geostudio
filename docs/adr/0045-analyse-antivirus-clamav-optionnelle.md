# 0045 — Analyse antivirus des téléversements : ClamAV optionnel en service séparé

Statut: acceptée
Source : REV-451 (ASVS V5.4.3) ; décision de Tanguy du 2026-12-22 (S13 : « ClamAV en profil Docker optionnel, éteint par défaut ») ; précédent ADR 0025 (Valhalla en service externe).

## Contexte

Les fichiers téléversés (pièces jointes, soumissions publiques anonymes, vignettes, icônes, formulaires XLSForm, sources d'import ; rasters et terrains ajoutés le 2026-12-24) étaient contrôlés en taille et en type, jamais analysés par un antivirus. ClamAV est le seul moteur libre et gratuit ; il est GPL-2.0 (précédent QGIS : pas de code GPL embarqué dans le cœur).

## Décision

- **clamd (ClamAV) en service séparé**, image officielle multi-architecture `clamav/clamav-debian` épinglée par digest, profil compose optionnel `antivirus`, **éteint par défaut** ; jamais publié, signatures dans le volume `clamav-db` mises à jour par freshclam (accès sortant à `database.clamav.net`).
- Le cœur parle le protocole INSTREAM de clamd avec la bibliothèque standard (`core/app/antivirus.py`) : **aucune dépendance Python nouvelle**, aucun code GPL lié.
- `CORE_CLAMAV_ADDRESS` (`hôte:port`) vide = aucune analyse. Posée = **fermée par défaut** : clamd injoignable, en erreur (dont flux au-delà de `StreamMaxLength`) ou réponse illisible = refus 503 `antivirus_unavailable`, jamais un fichier accepté sans analyse.
- Points d'analyse : confirmation d'une pièce jointe présignée (objet entier relu depuis S3), soumission publique, vignette, icône, XLSForm, inspection d'un import puis import par le worker, toujours **avant** tout parseur ou stockage. Fichier détecté = objet supprimé (la quarantaine est la suppression), 422 `file_infected`, événement de sécurité `upload.infected`.
- `scripts/install.sh` propose le profil et pose l'adresse `clamav:3310` ; le chart Helm expose `CORE_CLAMAV_ADDRESS` (clamd fourni par l'opérateur, pas de sous-chart).

## Périmètre et exclusions

Décision de Tanguy du 2026-12-24 (REV-600) : l'analyse vise les **fichiers téléversés** (ASVS V5.4.3).
Ne sont **pas** analysés :

- les COG référencés sans copie (`create_raster_reference` : l'utilisateur est redirigé vers la source
  publique) ;
- les copies de moissonnage (`harvest/service.py`, `_upsert_copy`) ;
- les référentiels IGN (`referentiels/service.py`, `load_communes`) ;
- les lecteurs de pipeline : FTP, WFS, connecteurs, fichiers locaux (`pipelines/ops/`).

Pourquoi : le contenu distant n'est jamais stocké comme fichier servi (référence) ou est parsé en lignes
puis écrit en base ; il n'est ni rendu à un navigateur ni rouvert par un outil tiers. Le risque visé par
V5.4.3 (un fichier malveillant restitué tel quel à d'autres utilisateurs) n'existe pas sur ces chemins.

Pour les couvrir il faudrait télécharger chaque source en entier avant lecture (ce qui supprime le flux
et la référence sans copie), la faire passer par `core/app/antivirus.py` et accepter les plafonds clamd
(REV-599). Suivi des écarts : REV-598 (tilesets 3D), REV-599 (plafond clamd), REV-600 (sources distantes).

## Conséquences

- Une instance par défaut n'analyse rien : V5.4.3 reste « partiel » tant que l'opérateur n'active pas le profil.
- Les tilesets 3D (jusqu'à 20 Gio, servis en tuiles) ne sont pas analysés (REV-598) ; rasters et terrains le sont depuis le 2026-12-24.
- clamd charge ~1 Go de signatures en mémoire ; premier démarrage de plusieurs minutes (téléchargement initial).
- Un fichier plus gros que les plafonds de clamd (512 Mio, alignés sur `CORE_UPLOAD_MAX_BYTES`) est refusé : relever les deux ensemble. Rasters et terrains (`CORE_RASTER_MAX_UPLOAD_BYTES`, `CORE_TERRAIN3D_MAX_UPLOAD_BYTES` : 2 Gio) dépassent ce plafond : au-delà de 512 Mio, le job échoue tant que clamd n'est pas relevé (limite technique ClamAV : 2 Gio par fichier) ; REV-599.
