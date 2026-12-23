# Runbook — collecte de terrain hors-ligne (L8)

Pour l'exploitation et le support : ce qui est stocké sur l'appareil, comment
diagnostiquer une saisie « bloquée », et ce que le service worker peut casser.
Décision : [ADR 0029](../adr/0029-collecte-terrain-hors-ligne.md).

## Ce qui vit sur l'appareil

Inventaire relevé dans le code (`shell/src/offline/`, `shell/sw/sw.template.js`) le
2026-12-22 (ADR 0038, option 1). Tout est stocké **en clair** dans le profil du
navigateur ; les classes renvoient à la section suivante. Le test
`core/tests/test_offline_data_inventory.py` refuse un store, une clé `localStorage`
ou un cache absent de ce tableau.

| Où | Quoi | Classe | Effacé par |
|---|---|---|---|
| IndexedDB `gs-collect-v1`, store `outbox` | une saisie : `properties` (toutes les valeurs du formulaire), `geometry` (position relevée), `collectionId`, horodatages, état, `lastDetail` (message brut du serveur, peut reprendre une valeur saisie), `fieldErrors` ; clé `ownerKey` = `<tenant>:<sub>` ou `public:<jeton>` | celle de la collection (C0 à C2 admis, C3 exclu) | envoi réussi puis 7 j (`SENT_KEEP_MS`, purge au passage de la synchro **du même propriétaire**), toute saisie en attente d'envoi 30 j après sa création, toute saisie refusée (à corriger, en échec) 30 j après son refus — elle reste visible au moins 30 j même si elle avait déjà plus de 30 j (`PENDING_MAX_AGE_MS`, ADR 0038 option 3, même passage de synchro, **après** la tentative d'envoi et seulement si le passage est allé au bout, sans saisie en attente de réessai : une saisie expirée encore envoyable part au lieu d'être purgée ; nombre purgé dans `SyncSummary.purged`), déconnexion si plus rien n'attend d'envoi (`purgeOnSignOut`), abandon dans l'écran, « Effacer les données du site » |
| IndexedDB `gs-collect-v1`, store `blobs` | pièces jointes en `Blob` (photo, audio, vidéo, fichier), nom de fichier d'origine, type, taille. Une photo de plus de 2 Mo est réencodée (métadonnées EXIF perdues) ; en deçà, et pour tout autre média, le fichier est gardé **tel quel, EXIF compris** (position GPS, modèle d'appareil, date) | celle de la collection, au moins C2 si une personne peut y figurer | avec la saisie qui les porte |
| IndexedDB `gs-collect-v1`, store `kits` | kit du formulaire : titre, schéma (noms, libellés et listes de choix des champs), règles, `etag` ; clé `<tenant>:<sub>:<collection>` ou `public:<jeton>` | C1 ; le jeton public est un secret (C2) | déconnexion OIDC (tous les kits du poste, `purgeOnSignOut`) ; marqué « expiré » après 14 j (`KIT_MAX_AGE_MS`) mais conservé jusque-là ; « Effacer les données du site » |
| IndexedDB `gs-collect-v1`, store `meta` | créé par la migration, jamais écrit | C0 | « Effacer les données du site » |
| `localStorage` `gs-collect-owner` | dernier propriétaire connecté `<tenant>:<sub>` (rechargement hors-ligne) | C1 (identifiant pseudonyme) | retiré à la déconnexion OIDC (`purgeOfflineOnSignOut`), écrasé à la connexion suivante ; « Effacer les données du site » |
| `localStorage` `gs-collect-consent` | accusés de l'avertissement hors ligne (ADR 0038 option 4) : objet JSON `{ <condensat>: [<empreinte>, …] }` ; condensat = SHA-256 tronqué (96 bits) du propriétaire (`<tenant>:<sub>` ou `public:<jeton>`, jamais stocké en clair), empreinte = noms et types des champs du formulaire et présence d'une géométrie. Affiché avant la première mise en file, rejoué pour une empreinte jamais acceptée par ce propriétaire, un refus ne mémorise rien ; si `localStorage` refuse l'écriture, l'accord ne tient qu'en mémoire, le temps de la page | C1 (noms de champs ; condensat pseudonyme, ne redonne ni l'identifiant ni le jeton) | jamais à la déconnexion (avertissement unique, décision 2026-12-22) ; « Effacer les données du site » |
| Cache Storage `gs-shell-<build>` / `gs-assets-<build>` | coquille du shell et chunks (aucune réponse d'API, aucune réponse authentifiée) | C0 | purge des anciens `gs-*` à l'activation d'un nouveau SW |

Vider les données du site **perd les saisies non envoyées** : l'écran
« Saisies hors-ligne » propose l'export JSON de chaque saisie avant abandon.
Révoquer la session Keycloak (appareil perdu) **ne vide pas** IndexedDB : elle
empêche l'envoi, pas la lecture locale. La purge locale n'a lieu qu'à une
déconnexion faite **sur l'appareil** (bouton « Déconnexion ») : kits effacés,
`gs-collect-owner` oublié, file effacée si plus rien n'attend d'envoi — sinon
gardée, après confirmation (« Se déconnecter avec des saisies non envoyées ? »,
menu de compte). L'écran « Saisies hors-ligne » propose aussi « Effacer les
données locales » (saisies listées et leurs fichiers, après confirmation). Une
déconnexion bornée à 2 s : une base IndexedDB bloquée ne retient pas
l'utilisateur. Une session ouverte par lien public n'a pas de déconnexion : seul
le TTL de 30 j s'applique.

## Classes de données et hors ligne

Le hors-ligne ne chiffre rien (ADR 0038 : une clé lisible par la page n'apporte
aucune garantie). Quiconque accède au profil navigateur déverrouillé lit la file.
Le propriétaire d'une collection la classe avant d'en publier le formulaire de
collecte ; seule la classe décide si le hors-ligne convient.

| Classe | Exemples | Hors ligne |
|---|---|---|
| C0 public | relevés destinés à l'open data, inventaires de mobilier urbain | oui |
| C1 interne | observations techniques, état d'ouvrages, identifiant pseudonyme de l'agent | oui |
| C2 personnel ordinaire | nom ou téléphone d'un riverain, photo où une personne est reconnaissable, position d'un domicile | oui, sur appareil professionnel verrouillé, file vidée en fin de mission ; signaler la perte de l'appareil |
| C3 sensible | santé, données de l'article 9 RGPD, infractions, mineurs, personnes vulnérables localisées, espèces protégées localisées, secrets d'exploitation | **non**. Poser `offlineEnabled: false` sur la collection (`PATCH /v1/collections/{id}`, ADR 0038 option 5) : schéma et kits portent alors `offline: false`, la page publique et le formulaire d'app ne mettent rien en file et le kit n'est pas gardé sur l'appareil. Limite : un formulaire d'app dont le schéma n'a pas pu être chargé met encore en file. Pas encore de case dans l'écran d'administration |

## Diagnostiquer une saisie qui ne part pas

1. Écran de la saisie (sous le formulaire) : l'état dit pourquoi.
   - « En attente d'envoi » + raison réseau : attendre ou « Synchroniser maintenant ».
   - « À corriger » : refus de validation (422), détail champ par champ ; corriger
     depuis la liste, la même clé est renvoyée.
   - Alerte « session expirée » : un 401 a suspendu la synchro, la file est intacte ;
     se reconnecter puis « Reprendre ».
2. Côté cœur : un second envoi de la même `Idempotency-Key` renvoie la
   ressource déjà créée avec l'en-tête `Idempotent-Replay: true` (jamais un
   doublon) ; 409 « operation in progress » = le premier envoi n'est pas fini,
   le client réessaie seul.
3. Soumission publique : 429 = budget du limiteur public (20/min, partagé avec le
   kit et le challenge) ; 400 « preuve de travail » = défi expiré ou déjà utilisé
   (le client en redemande un seul).

## Service worker

- Désactiver en urgence : retirer le bloc `location = /sw.js` ne suffit pas ;
  publier un `sw.js` qui se désenregistre (`self.registration.unregister()`) et
  vide les caches `gs-*`.
- Vérifier la fraîcheur : `curl -sI https://<hôte>/sw.js` doit montrer
  `Cache-Control: no-cache`. `test_shell_service_worker_is_never_cached_and_allowed_by_the_csp`
  garde cette propriété.
- Une nouvelle version est proposée par la bannière « mise à jour disponible » ;
  elle n'est appliquée qu'au clic (aucune perte de formulaire en cours).

## Limites connues

- Registre des preuves de travail utilisées : par processus du cœur. Avec
  plusieurs réplicas, un même défi peut être rejoué une fois par réplica
  (borné par le limiteur et l'idempotence `clientOpId`).
- Les règles `calculation` du formulaire ne sont pas évaluées côté client
  hors-ligne ; le kit public ne porte ni `visibleWhen` ni aide de champ.
- Pas de dessin de géométrie dans le formulaire, ni de code QR.
