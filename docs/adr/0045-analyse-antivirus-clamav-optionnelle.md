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

## Conséquences

- Une instance par défaut n'analyse rien : V5.4.3 reste « partiel » tant que l'opérateur n'active pas le profil.
- Rasters, terrains et tilesets 3D (jusqu'à 2 Gio, convertis par GDAL ou servis en tuiles) ne sont pas analysés.
- clamd charge ~1 Go de signatures en mémoire ; premier démarrage de plusieurs minutes (téléchargement initial).
- Un fichier plus gros que les plafonds de clamd (512 Mio, alignés sur `CORE_UPLOAD_MAX_BYTES`) est refusé : relever les deux ensemble. Rasters et terrains (`CORE_RASTER_MAX_UPLOAD_BYTES`, `CORE_TERRAIN3D_MAX_UPLOAD_BYTES` : 2 Gio) dépassent ce plafond : au-delà de 512 Mio, le job échoue tant que clamd n'est pas relevé (limite technique ClamAV : 2 Gio par fichier) ; REV-599.
