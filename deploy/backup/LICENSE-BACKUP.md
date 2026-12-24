# Licences des composants de cette image

Cette image est publiée par le projet GeoStudio (Apache-2.0) et **contient
un logiciel sous GNU Affero GPL** (le client MinIO `mc`), aux côtés de
composants permissifs et d'un interpréteur système sous GPL non applicatif.

## Composant copyleft

- **`mc` (client MinIO)** — compilé dans l'image depuis les sources du tag
  `RELEASE.2025-08-13T08-35-41Z` (commit épinglé dans le `Dockerfile`) de
  <https://github.com/minio/mc>, avec le seul module `google.golang.org/grpc`
  relevé en 1.79.3 (correctif de sécurité, SEC-11) (le paquet Alpine
  `mc` est Midnight Commander, un gestionnaire de fichiers terminal sans
  rapport, cf. commentaire du `Dockerfile`) — **AGPL-3.0-or-later**, licence
  du projet MinIO (serveur et client) depuis son passage intégral sous
  cette licence en 2021. Vérifié sur l'en-tête de licence d'un fichier
  source réel du dépôt amont
  (<https://github.com/minio/mc/blob/master/cmd/access-perms.go> : « GNU
  Affero General Public License [...] either version 3 of the License, or
  (at your option) any later version ») et sur le `LICENSE` du dépôt
  (<https://github.com/minio/mc>, dépôt aujourd'hui archivé mais dont la
  licence du binaire déjà téléchargé n'en est pas affectée).

  **Ce binaire n'est modifié que par ce relèvement de dépendance (le code de `mc` est celui du tag amont) ; il est invoqué en
  sous-processus par `backup.sh` pour piloter des transferts vers S3/MinIO
  — il n'est jamais servi par GeoStudio comme service réseau, et GeoStudio
  n'expose aucune de ses fonctionnalités à travers un réseau.** La clause
  réseau de l'AGPL (§13 — obligation de proposer le code source aux
  utilisateurs distants d'un programme AGPL modifié et exploité comme
  service réseau) **ne s'applique donc pas à cet usage** : GeoStudio ne
  modifie pas `mc` et ne l'expose pas comme service. L'obligation qui
  s'applique bien ici, comme pour tout binaire copyleft redistribué sans
  modification, est l'offre d'accès aux sources correspondantes — satisfaite
  par référence au dépôt amont ci-dessus, pratique usuelle, non revue par un
  juriste. **Cette analyse est spécifique à ce déploiement précis** (binaire
  non modifié, invoqué en sous-processus, jamais servi sur le réseau) : elle
  ne doit pas être lue comme une affirmation générale qu'une offre de
  source suffirait à décharger l'AGPL §13 dans une situation où `mc` (ou un
  logiciel AGPL modifié) serait lui-même exposé comme service réseau.

  **Offre de source** : le tag et le commit amont sont épinglés dans
  `deploy/backup/Dockerfile`, qui contient aussi l'unique modification
  (`go get google.golang.org/grpc@v1.79.3`) : sources correspondantes =
  ce tag + cette ligne.

## Composants permissifs (paquets Alpine ajoutés explicitement)

| Composant | Licence (SPDX) | Source vérifiée |
|---|---|---|
| `postgresql16-client` | `PostgreSQL` (permissive de type BSD/MIT) | <https://www.postgresql.org/about/licence/> |
| `age` (FiloSottile/age) | `BSD-3-Clause` | <https://github.com/FiloSottile/age/blob/main/LICENSE> |
| `curl` | `curl` (identifiant SPDX propre, permissive de type MIT/ISC) | <https://curl.se/docs/copyright.html> ; <https://spdx.org/licenses/curl.html> |
| `jq` | `MIT` | <https://github.com/jqlang/jq/blob/master/COPYING> |
| `tzdata` (base de données de fuseaux horaires IANA) | domaine public — aucun identifiant SPDX canonique ne couvre ce cas à ce jour (SPDX n'a pas encore standardisé de licence « domaine public » générique) | <https://github.com/eggert/tz/blob/main/LICENSE> : « Unless specified below, all files in the tz code and data [...] are in the public domain. » |
| `python3` (CPython) | `PSF-2.0` | <https://docs.python.org/3/license.html> ; <https://spdx.org/licenses/PSF-2.0.html> |

## Interpréteur système (hors périmètre de redistribution applicative)

- **`bash`** — `GPL-3.0-or-later` (confirmé par le champ licence du paquet
  Alpine). Traité, comme dans le reste de ce document
  (`docs/ops/redistribution-images.md`), comme un utilitaire système
  invoqué pour exécuter `backup.sh` — pas comme un composant applicatif
  redistribué par GeoStudio comme partie de son produit, au même titre que
  `coreutils`/`busybox` dans toute image Debian/Alpine.

## Code GeoStudio

`backup.sh`, `retention.py`, `entrypoint.sh` — Apache-2.0, publiés dans le
dépôt GeoStudio (<https://github.com/tlenenao/geostudio>,
`deploy/backup/`).

## Ce que cela ne change pas

Le cœur GeoStudio (`core/`) reste sous Apache-2.0 : ce conteneur est un
utilitaire de sauvegarde autonome, il n'est pas lié à `mc` — il l'invoque
en sous-processus pour transférer des sauvegardes vers S3/MinIO.
