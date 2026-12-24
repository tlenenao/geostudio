# Inventaire cryptographique et politique de gestion des clés

- **Ferme** : REV-424 (ASVS 5.0.0 V11.1.1, V11.1.2, V11.2.2).
- **Portée** : toute clé, tout secret et tout algorithme cryptographique employés par le cœur, le realm
  Keycloak livré, les sauvegardes et la chaîne de publication. Une instance dédiée par organisation
  (P22) : chaque instance a ses propres clés, aucune n'est partagée entre instances.
- **Garde** : `core/tests/test_key_ids.py` vérifie le `kid` des jetons maison et l'en-tête des chiffrés
  du coffre ; ce document est relu à chaque ajout de clé ou d'algorithme (revue de branche).

## Politique

1. **Génération** : toute clé est tirée par un générateur cryptographique (`openssl rand`,
   `secrets`, `os.urandom`) au déploiement (`scripts/bootstrap-env.sh`) ou par le produit qui la
   détient (Keycloak, age). Aucune clé n'est dérivée d'un mot de passe, aucune n'est committée.
2. **Séparation** : une clé par usage. Les sous-clés tirées de la clé maître sont séparées par une
   étiquette de domaine HMAC (`copilot-confirm-write-v1`, `gs-collect-pow-v1`).
3. **Stockage** : secrets du backend dans `.env` ou dans les Secrets Kubernetes (Helm) ;
   secrets des connecteurs chiffrés dans le coffre ; jamais dans un journal, un message d'erreur, un
   span OTel ni `audit_log`.
4. **Identification** : chaque chiffré du coffre porte la version de son format et l'identifiant de sa
   clé ; chaque jeton HS256 maison porte un `kid`. Ces identifiants sont des empreintes SHA-256
   séparées par domaine, tronquées (64 bits) : ils nomment la clé sans la révéler.
5. **Rotation** : au moins une fois par an, immédiatement en cas de soupçon de compromission ou de
   départ d'un détenteur. Procédure par clé dans le tableau ci-dessous.
6. **Détenteurs** : l'administrateur de l'instance (accès à l'hôte ou au namespace) détient tous les
   secrets du backend ; le propriétaire d'un webhook détient sa clé de signature (secret du coffre) ;
   le détenteur de la clé privée age des sauvegardes la conserve hors de l'hôte.
7. **Destruction** : une clé remplacée n'est conservée que le temps de la bascule (rechiffrement ou
   expiration des jetons) puis supprimée de `.env`, des Secrets et des gestionnaires de mots de passe.

## Inventaire

| Clé ou secret | Algorithme | Usage | Où (code) | Identifiant | Rotation |
| --- | --- | --- | --- | --- | --- |
| `CORE_SECRETS_MASTER_KEY` (256 bits) | AES-256-GCM, nonce aléatoire de 96 bits, en-tête authentifié | coffre des secrets connecteurs, clé d'API du copilote | `core/app/secrets/crypto.py` | en-tête `GSv1` + 8 octets d'empreinte de clé en tête du chiffré | `core/scripts/rotate_secrets_master_key.py`, `docs/runbooks/2026-09-06-rotation-cle-secrets.md` ; rechiffre le coffre (`connector_secrets`) et les clés d'API du copilote (`tenant_llm_settings`), y compris les chiffrés antérieurs sans en-tête (`core/app/secrets/rotation.py:30`) |
| sous-clé de confirmation du copilote | HMAC-SHA256 dérivé de la clé maître | jeton de confirmation d'écriture (10 min) | `core/app/copilot/confirm_token.py` | étiquette `copilot-confirm-write-v1` | suit la clé maître |
| sous-clé de preuve de travail | HMAC-SHA256 dérivé de la clé maître | défi anti-robot de la collecte publique | `core/app/collect/pow.py` | étiquette `gs-collect-pow-v1` | suit la clé maître |
| `CORE_EXPORT_TOKEN_SECRET` | JWT HS256 | jeton d'export du worker (budget de rendu + 60 s) | `core/app/auth/export_tokens.py` | `kid` d'en-tête (`core/app/hmac_jwt.py`) | remplacer dans `.env`, redémarrer `core` et `export-worker` ; les jetons en vol expirent en quelques minutes |
| `CORE_SHARE_LINK_TOKEN_SECRET` | JWT HS256 | liens de partage à échéance (30 jours au plus) | `core/app/sharing/share_links.py` | `kid` d'en-tête | remplacer et redémarrer `core` : tous les liens émis sont refusés (clé inconnue), à réémettre ; révocation unitaire par la ligne `share_link` |
| `CORE_ADMIN_TOOLS_TOKEN_SECRET` | JWT HS256 | lancement (60 s) et session (30 min) des outils d'administration | `core/app/admin_tools/tokens.py` | `kid` d'en-tête | remplacer et redémarrer `core` ; les sessions ouvertes sont fermées |
| clé de signature d'un webhook | HMAC-SHA256 (v1 corps seul, v2 horodatée) | signature des webhooks sortants | `core/app/webhook_signing.py` | nom du secret du coffre ; version dans l'en-tête (`sha256=`, `v2=`) | mettre à jour le secret du coffre (`PUT /secrets/{secret_id}`) puis le récepteur |
| clé d'API (256 bits) | empreinte SHA-256 en base | authentification des clients | `core/app/apikeys/service.py` | préfixe public de la clé | expiration obligatoire ; révoquer et réémettre |
| clé de signature du realm | RS256 (`rsa-generated`) | jetons OIDC vérifiés par le cœur via JWKS | `deploy/keycloak/geostudio-realm.json`, `core/app/auth/dependency.py` | `kid` JWKS géré par Keycloak | ajouter un fournisseur de priorité supérieure, attendre l'expiration des jetons, désactiver puis supprimer l'ancien (REV-425 : taille de clé) |
| clé de chiffrement du realm | RSA-OAEP (`rsa-enc-generated`) | chiffrement de jetons par Keycloak | `deploy/keycloak/geostudio-realm.json` | `kid` JWKS | même procédure que la clé de signature |
| identité age des sauvegardes | X25519 + ChaCha20-Poly1305 (age) | chiffrement des archives de sauvegarde | `deploy/backup/backup.sh` | destinataire public `BACKUP_AGE_RECIPIENT` | nouvelle paire, changer le destinataire ; garder l'ancienne clé privée tant que des archives chiffrées pour elle sont conservées |
| mots de passe des services (`PG_*`, `MINIO_PASSWORD`, `KC_*`, `GRAFANA_ADMIN_PASSWORD`) | aléatoires, 32 caractères | comptes techniques | `scripts/bootstrap-env.sh` | nom de variable | changer dans le service puis dans `.env`, redémarrer les consommateurs |
| signature des images | cosign keyless (Fulcio, Rekor) | chaîne d'approvisionnement | `docs/adr/0014-supply-chain-cosign-digests.md` | identité OIDC du workflow | sans clé longue durée : certificat éphémère par publication |

## Agilité

Changer d'algorithme ou de clé ne casse rien de silencieux : un chiffré du coffre sans en-tête reste
lisible et passe au format courant à la rotation suivante ; un jeton HS256 dont le `kid` ne nomme pas la
clé courante est refusé avant toute vérification de signature (`jwt.InvalidKeyError`), un jeton sans
`kid` émis avant REV-424 reste vérifié comme avant ; les webhooks versionnent leur signature (`v1`, `v2`).
