# ADR 0026 — Temps réel : une seule voie, SSE en lecture seule

- Statut : **acceptée** (2026-12-23, décision de Tanguy du 2026-12-22 : « Z07 : temps réel par SSE »).
- Source : REV-114 (Q10, fermé par décision le 2026-10-10 : `If-Match`/412, dernier écrit gagne) ; ARC-35
  (comparatif FME/ArcGIS § 6.1.2 : « push SSE/WebSocket pour widgets et alertes », latence < 2 s) ; tâche
  Z07 du plan post-nuit. Le numéro 0026 était réservé à ARC-35 (ADR 0028).

## Contexte

Le shell ne savait rafraîchir un widget que par sondage (`refreshSeconds`, AUD-131, plancher 5 s). Deux
flux SSE existaient déjà, tous deux par `fetch` + en-tête `Authorization` (un `EventSource` ne peut pas en
porter) : le copilote (`POST /copilot/turn/stream`) et la cloche (`GET /notifications/stream`, sondage de
la base à chaque tick, sans état de process, ADR 0019). La base sait déjà dire si une collection a changé :
le journal append-only `collection_tile_versions` (GEO-06, migration 0280) que remplit un trigger
statement-level sur **toute** écriture validée, quel que soit le rôle (OGC API, ETL, SQL direct).

## Décision

1. **Une seule voie : SSE** sur `fetch`, la voie du copilote et de la cloche. Pas de WebSocket, pas de
   broker, pas de LISTEN/NOTIFY (inutilisable derrière PgBouncer en mode transaction).
2. **Lecture seule.** Le flux ne transporte aucune donnée métier ni aucune écriture : il signale qu'un état
   a changé, et le client relit par ses requêtes habituelles (RLS, masquage, limites géographiques,
   filtres). L'édition collaborative (REV-114) reste fermée : `If-Match`/412, dernier écrit gagne.
3. **Socle partagé `app/sse.py`** : `poll_stream` (tick en session éphémère, événement au premier tick puis
   à chaque changement, `: ping` sinon, fin du flux après ~55 s) et `Leases` (baux datés par process, par
   utilisateur et par tenant). Les deux flux de lecture (notifications, collections) l'utilisent ; côté
   shell, `readSse` et `keepStreaming` (`shell/src/api/sse.ts`) lisent le corps et reconnectent.
4. **Premier cas : la mise à jour live d'un widget.** `GET /v1/live/collections?ids=…` (1 à 20 collections,
   authentifié) pousse `event: changes` avec la version de chaque collection (`data_version`, en chaîne :
   elle dépasse 2^53). Droit de lecture (`get_collection_for_read`) vérifié **à l'ouverture**, avant le
   bail ; la reconnexion (≤ 55 s) le revérifie. Tick de 2 s (critère ARC-35). 3 flux par utilisateur,
   200 par tenant, 429 `too_many_live_streams` au-delà.
5. **Configuration déclarative** : `DataSource.live` (booléen, AppConfig). Le panneau de sources propose
   « En direct » pour une source du cœur. Le shell ouvre **un seul flux par app** pour toutes ses
   collections en direct et invalide les requêtes des sources concernées (source, page serveur du
   tableau, agrégat exact). Une source en direct garde un sondage de repli de 60 s.

## Conséquences

- Latence d'un widget en direct : ≤ tick (2 s) + relecture, sans charge tant que rien ne change (une
  requête indexée par collection et par tick, par flux ouvert).
- **Canal auxiliaire assumé** : un lecteur autorisé de la collection apprend qu'une écriture a eu lieu,
  même sur une ligne que la RLS lui cache (la version compte toutes les écritures). Il n'en apprend ni le
  contenu ni la ligne. Acceptable pour un lecteur déjà autorisé de la collection ; à revoir si une
  collection devait cacher jusqu'à l'existence d'écritures.
- Hors périmètre de ce premier cas : invités par lien de partage et apps publiques anonymes (le flux exige
  un utilisateur authentifié ; ils gardent `refreshSeconds`), clients partiels (export statique, desktop :
  méthode optionnelle absente), alertes poussées, présence et édition collaborative.
- Les baux sont par process (même borne que la cloche, ADR 0019) : plafond effectif = réplicas x limite.
- Tout nouveau flux temps réel passe par `app/sse.py` ; une autre voie exige un nouvel ADR.
