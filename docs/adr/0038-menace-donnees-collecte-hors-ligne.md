# ADR 0038 — Menace sur les données de collecte hors ligne (proposition)

- Statut : **acceptée** (2026-12-22, Tanguy) : options 1+3+4+5 retenues, chiffrement (2) non livré en 1.0 ; à réexaminer si un client exige la protection d'un terminal perdu.
- Source : issue #278 ; ADR 0029 ; `SECURITY.md:98` (limite assumée).
- Cette proposition ne ferme pas l'issue : référence `Refs #278`.

## Contexte vérifié

- La file est dans IndexedDB `gs-collect-v1` (`shell/src/offline/db.ts`), une file par propriétaire
  (`<tenant>:<utilisateur>` ou `public:<token>`). Champs et photos y sont stockés **en clair**
  (`shell/src/offline/outbox.ts`, enregistrements `entries` et `blobs`).
- Rétention actuelle : saisies `sent` purgées après 7 j (`SENT_KEEP_MS`, outbox.ts:12, `purgeExpired`
  l. 191) ; kits de formulaire expirés à 14 j (`KIT_MAX_AGE_MS`, l. 11) ; plafonds 100 saisies, 5 photos
  par saisie, 200 Mo (l. 8-10). Les saisies **en attente** n'expirent jamais.
- À la déconnexion, seuls les kits sont purgés : « la file reste (perdre des saisies de terrain est
  pire) » (`purgeKits`, outbox.ts:234) ; or `grep purgeKits shell/src` ne trouve **aucun appelant hors
  tests** : même cette purge n'est pas câblée à la déconnexion (suivi à ouvrir). Aucune purge de la file à la déconnexion ni d'avertissement UX
  recensés dans le code.
- Le service worker ne met jamais en cache d'API ni de réponse authentifiée (ADR 0029 § 5).

## Menaces

| Menace | Réalité | Un chiffrement WebCrypto aide-t-il ? |
|---|---|---|
| T1 appareil perdu/volé, profil déverrouillé | lecture directe d'IndexedDB | **Non** si la clé est lisible par la page (même profil) ; **oui** seulement si la clé dépend d'un secret saisi (code PIN) ou d'un jeton éphémère |
| T2 appareil partagé (autre compte OS/navigateur) | profils navigateur séparés, donc isolé | sans objet |
| T3 appareil partagé, même profil, autre utilisateur GeoStudio | la clé de file est par propriétaire, mais pas secrète | partiel |
| T4 script injecté dans le shell (XSS) | lit IndexedDB et la clé | **Non** |
| T5 sauvegarde/synchronisation du profil | copie du stockage | oui avec clé non synchronisée |

Limite navigateur : une `CryptoKey` non extractible stockée dans IndexedDB protège contre l'exfiltration
de la clé, pas contre son **usage** par un script de la même origine. Seule une clé dérivée d'un secret
que le navigateur ne conserve pas (PIN, ou jeton OIDC) apporte une protection réelle, au prix d'un
déverrouillage à l'usage et d'une perte de données si le secret est oublié.

## Options

1. **Acceptation documentée renforcée** : garder le clair, mais borner et informer (voir 3 et 4) ;
   consigner la classe de données pour laquelle le hors-ligne convient.
2. **Chiffrement WebCrypto (AES-GCM) avec clé dérivée d'un PIN** (PBKDF2/Argon2 via WebCrypto) : réel
   contre T1/T5, inutile contre T4 ; coûte un parcours de déverrouillage, la gestion de l'oubli, la
   rotation, et des tests (stockage, rechargement hors ligne, sync, rotation, suppression).
3. **Rétention et purge** : TTL des saisies en attente (ex. 30 j, configurable par collection), bouton
   « Effacer les données locales » visible dans la bannière de file, purge de la file à la déconnexion
   **si elle est vide de saisies en attente**, sinon demande de confirmation.
4. **Avertissement UX** avant la première saisie hors ligne : ce qui est stocké, où, comment purger.
5. **Interdiction par formulaire** : drapeau `offline: false` sur une collection contenant des champs
   sensibles (le kit n'est alors pas servi).

## Recommandation

Combiner **1 + 3 + 4 + 5** (faible coût, sans fausse promesse) et **ne pas** livrer le chiffrement (2)
en 1.0 : une clé que la page peut lire n'ajoute pas de garantie, et une clé dérivée d'un PIN impose un
coût d'usage et de support disproportionné pour un projet sans SLA. Réexaminer 2 si un client public
exige explicitement la protection d'un terminal perdu (T1), avec un PIN obligatoire.

## Conséquences

- Mise à jour de `SECURITY.md` (ligne « Offline field collection ») et de
  `docs/runbooks/2026-10-18-collecte-hors-ligne.md` : classes de données, consigne appareil perdu
  (révoquer la session Keycloak ne vide pas IndexedDB), procédure de purge.
- Travail shell : bouton de purge, TTL des saisies en attente, avertissement, drapeau `offline` du schéma
  de collection (OpenAPI et types à régénérer, piège n°1).

## Critère de clôture de #278

Tanguy arbitre les options 1-5 (statut « acceptée »). L'issue est fermée quand : menaces et limites
navigateur sont documentées (ce document + SECURITY.md), l'utilisateur est informé du stockage local et
de la purge (UX livrée), et, si le chiffrement est retenu, les tests listés dans l'issue existent.
