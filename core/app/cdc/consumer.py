# SPDX-License-Identifier: Apache-2.0
"""Consommateur du flux de réplication logique (SP-11a) : décode les messages
wal2json et pilote le feedback (confirmed_flush_lsn), borné par
CdcBufferManager.safe_ack_lsn côté appelant — jamais après un simple insert,
seulement après un flush GeoParquet réussi (app.cdc.main, Task 9).

AUD-012 : `format-version 2` — un message par LIGNE modifiée (plus par transaction).
Une grosse transaction n'est plus assemblée en un seul JSON (v1 : limite ~1 Gio
d'un StringInfo côté walsender, puis tout en mémoire ici). L'ack peut donc tomber au
milieu d'une transaction : au redémarrage, Postgres renvoie la transaction entière
(son commit est après confirmed_flush_lsn) ; les doublons sont absorbés par la
réduction par PK (`_lsn`, puis `_seq` = ordre d'ajout) côté lecteur du lac.
Rejeu réel vérifié (spike SP-L1b, slot dédié, vraie boucle stream_changes +
safe_ack_lsn, coupure après le premier flush de 500 lignes d'une transaction de
1 200 / 20 000 lignes) : ack < LSN de commit, transaction entière renvoyée au
redémarrage, 0 ligne perdue, copies rejouées étiquetées des mêmes LSN.

Boucle manuelle (read_message + select), pas consume_stream() : il faut
pouvoir déclencher un flush sur seuil de TEMPS même en l'absence de nouveau
message, ce que consume_stream() (bloquant, un seul callback par message
reçu) ne permet pas.

Contrat psycopg2 validé empiriquement par le spike
(core/scripts/spike_cdc_replication.py, Task 1) — DEUX déviations du contrat
présumé, documentées en détail dans le rapport de spike (Task 1, section
« Déviation 1 »), reprises ici :

1. La LSN à passer à `cur.send_feedback(flush_lsn=...)` doit être
   `cur.wal_end` — une propriété du CURSEUR, lue après avoir lu tous les
   messages disponibles — et PAS `msg.data_start`/`msg.wal_end` (attributs du
   MESSAGE, identiques entre eux, qui pointent le DÉBUT de l'enregistrement
   WAL). Confirmer un flush à la position `data_start` ne fait PAS avancer
   `confirmed_flush_lsn` côté serveur (vérifié empiriquement contre
   `pg_replication_slots` par le spike) : le message serait rejoué au drain
   suivant même après un `send_feedback` "réussi" (pas d'exception levée,
   mais aucun effet). `cur.wal_end` pointe réellement au-delà du dernier
   message lu et fait avancer la position de façon vérifiable.
2. Reconnecter immédiatement sur le même slot juste après avoir fermé la
   connexion de réplication précédente peut lever
   `psycopg2.errors.ObjectInUse` ("replication slot ... is active for PID
   ...") — la fermeture du socket côté client ne garantit pas que le
   walsender serveur a déjà relâché le slot au moment où le
   `start_replication` suivant est tenté. Retry borné (10 tentatives, 0.3s de
   backoff), avec réouverture complète de la connexion à chaque tentative.

DÉVIATION SUPPLÉMENTAIRE trouvée pendant Task 7, pas anticipée par le spike
(dont le script draine toujours une fenêtre de plusieurs secondes avant de
lire `cur.wal_end`, masquant ce cas) : lire `cur.wal_end` IMMÉDIATEMENT après
le `read_message()` qui vient de retourner un message peut donner une valeur
encore égale à `data_start` de CE message (wal2json ne fait pas avancer
`walEnd` au sein d'un même paquet XLogData) — auquel cas `send_feedback` de
cette valeur précise n'avance PAS `confirmed_flush_lsn`, exactement le même
symptôme que la déviation 1 ci-dessus, vérifié empiriquement (reproduit et
confirmé sur ~10 essais indépendants, toujours 0 avancement à délai nul).
Un court settle (poll `select()` + un `read_message()` supplémentaire,
`_SETTLE_S = 0.1s`) après réception d'un message, AVANT de lire `cur.wal_end`
pour le tagger, laisse le temps au trafic keepalive du walsender déjà en vol
d'être absorbé et pousse `cur.wal_end` à une valeur qui avance réellement
`confirmed_flush_lsn` — vérifié fiable sur 5 essais indépendants avec un
délai aussi court que 50ms (`_SETTLE_S` prend une marge à 100ms). Compromis
assumé : ce settle ajoute ~100ms de latence par message reçu (acceptable
pour ce produit, pas un système haute fréquence) ; un message supplémentaire
capté pendant ce settle est traité lui aussi, jamais perdu.

INVARIANT INTER-MESSAGES (important pour Task 8, backfill/dedup — pas
encore écrite) : quand le settle capte un message "extra" (un deuxième
changement — en v2, de la même transaction ou d'une autre — arrivé dans la
fenêtre de ~100ms), `msg` ET `extra` sont tous deux tagués avec la MÊME valeur de
`lsn` (`cur.wal_end`, lue une seule fois — cf. `stream_changes` ci-dessous).
Deux transactions réellement différentes peuvent donc porter un
`ChangeRow.lsn` identique. L'ORDRE D'AJOUT est préservé (`msg` est toujours
traité/bufferisé avant `extra` — cf. `on_message(msg...)` puis
`on_message(extra...)` dans `stream_changes`) : c'est cet ordre, PAS la
valeur numérique de `_lsn`, qui fait foi pour départager deux lignes de
même LSN. Toute logique future de dédoublonnage/backfill qui réduit par
`(pk, max(_lsn))` DOIT traiter les ex-aequo comme "dernier écrit gagne par
ordre d'ajout" et non prendre un maximum arbitraire — une réduction naïve
façon `groupby(pk)['_lsn'].idxmax()` résout les ex-aequo à la PREMIÈRE
occurrence rencontrée, ce qui garderait silencieusement une ligne PÉRIMÉE
au lieu de la plus récente pour deux modifications rapprochées du même
enregistrement tombées dans la même fenêtre de settle.

DÉBIT MESURÉ (review Task 7, Finding 2 — l'estimation a priori de
"10-20 messages/s" au design n'avait jamais été mesurée réellement ; mesure
empirique faite après coup avec `core/scripts/measure_cdc_consumer_throughput.py`,
contre un PostGIS jetable réel, rafales de N INSERT individuels — 1 commit
chacun, simulant N écritures OGC API Features séparées) : le débit réel est
NETTEMENT PLUS ÉLEVÉ que l'estimation a priori, parce que celle-ci supposait
un settle plein (~100ms) payé pour CHAQUE message, alors qu'en pratique
`select.select(..., _SETTLE_S)` retourne dès que le socket a déjà des
octets en attente (ce qui est le cas en continu pendant une rafale déjà
écrite) — le coût du settle n'est réellement payé en entier que lorsque le
flux redevient calme entre deux messages. Mesuré : rafale de 100 messages
(5 runs indépendants) → 61 à 70 messages/s (médiane ~65/s, ~1.4-1.6s de lag
total pour consommer toute la rafale) ; rafale de 300 messages → ~210
messages/s (le coût du settle s'amortit encore mieux sur une rafale plus
large et continue). Aucune perte de données observée sur aucun run (contenu
intégral vérifié). Verdict : ces chiffres sont ACCEPTABLES pour la portée
affichée de ce produit (pas un système haute fréquence — cf. arbitrages
CLAUDE.md) ; un burst de 100 écritures individuelles absorbé en ~1.5s est
largement sous tout seuil de rafale réaliste pour ce produit. Mitigation
déjà en place si le débit réel devait un jour dépasser ce qui est mesuré
ici : `geostudio.cdc.lag_seconds` (Task 3, déjà mergée) rend le retard
observable en production — un consommateur qui prend du retard le fait
VISIBLEMENT (gauge qui grimpe), pas silencieusement, et ne perd aucune
donnée dans l'intervalle (le slot de réplication retient tout jusqu'à
l'ack, le buffer en mémoire n'est jamais vidé avant un flush réussi)."""

import json
import logging
import select
import time
from dataclasses import dataclass

import psycopg2
import psycopg2.errors
import psycopg2.extras

from app.cdc.parquet_writer import ChangeRow

SLOT_NAME = "geostudio_cdc_slot"
OUTPUT_PLUGIN = "wal2json"

_RECONNECT_ATTEMPTS = 10
_RECONNECT_BACKOFF_S = 0.3
_SETTLE_S = 0.1
# DATA-03 : cadence maximale de l'acquittement à vide (aucune ligne en attente).
_IDLE_ACK_S = 1.0

logger = logging.getLogger(__name__)


def _connect(raw_dsn: str):
    """Connexion de réplication logique forcée en UTC (REV-301) : PGTZ/rôle ne
    doivent pas décaler les horodatages que wal2json formate côté walsender.
    `options=-c timezone=UTC` est inopérant (PGTZ prime) : SET explicite."""
    conn = psycopg2.connect(
        raw_dsn, connection_factory=psycopg2.extras.LogicalReplicationConnection
    )
    cur = conn.cursor()
    cur.execute("SET TIME ZONE 'UTC'")
    return conn, cur


def slot_wal_status(raw_dsn: str) -> str | None:
    """`wal_status` du slot CDC (reserved/extended/unreserved/lost), None s'il n'existe
    pas. Connexion ordinaire (pas de réplication) : simple lecture de catalogue."""
    conn = psycopg2.connect(raw_dsn)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT wal_status FROM pg_replication_slots WHERE slot_name = %s", (SLOT_NAME,)
            )
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        conn.close()


def _drop_slot(raw_dsn: str) -> None:
    conn = psycopg2.connect(raw_dsn)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_drop_replication_slot(%s)", (SLOT_NAME,))
    finally:
        conn.close()


def ensure_replication_slot(raw_dsn: str) -> bool:
    """Idempotent. Retourne True si le slot vient d'être (re)créé. Le lac doit avoir été
    reconstruit AVANT (AUD-012 — un slot perdu ou absent n'a pas vu les DELETE de
    l'intervalle ; cf. app.cdc.main._rebuild_lake_if_slot_unusable). Un slot `lost` (WAL
    retenu au-delà de `max_slot_wal_keep_size`) ne peut plus être lu : il est supprimé
    puis recréé. Retry avec backoff sur ObjectInUse
    (cf. docstring module, déviation 2)."""
    status = slot_wal_status(raw_dsn)
    if status == "lost":
        logger.warning("slot CDC %s perdu (WAL au-delà de la borne) : recréation", SLOT_NAME)
        _drop_slot(raw_dsn)
    elif status is not None:
        return False
    for attempt in range(_RECONNECT_ATTEMPTS):
        conn, cur = _connect(raw_dsn)
        try:
            cur.create_replication_slot(SLOT_NAME, output_plugin=OUTPUT_PLUGIN)
            return True
        except psycopg2.errors.DuplicateObject:
            return False
        except psycopg2.errors.ObjectInUse:
            if attempt == _RECONNECT_ATTEMPTS - 1:
                raise
            time.sleep(_RECONNECT_BACKOFF_S)
        finally:
            cur.close()
            conn.close()
    raise AssertionError("unreachable")  # pragma: no cover


@dataclass
class DecodedChange:
    table_name: str
    row: ChangeRow


_V2_OPS = {"I": "insert", "U": "update", "D": "delete"}


def decode_wal2json_message(
    payload: str | dict,
    *,
    lsn: int,
    collection_meta: dict,
) -> list:
    """wal2json `format-version 2` (AUD-012) : UN message par changement — plus de
    transaction entière assemblée en un seul JSON (v1 : échec au-delà d'~1 Gio, tout
    en mémoire du walsender puis du worker). `B`/`C` (bornes de transaction, coupées
    par `include-transaction=0`), `M` (message logique), `T` (truncate) : ignorés.
    collection_meta : {table_name: (pk_column, geometry_column)} ; une table publiée
    mais absente est ignorée (app.cdc.main la backfille au premier changement vu)."""
    # REV-364 h : l'appelant qui a déjà décodé le message le passe tel quel.
    data = payload if isinstance(payload, dict) else json.loads(payload)
    op = _V2_OPS.get(data.get("action", ""))
    if op is None:
        return []
    table_name = data["table"]
    meta = collection_meta.get(table_name)
    if meta is None:
        return []
    pk_column, geometry_column = meta
    if op == "delete":
        identity = {c["name"]: c["value"] for c in data.get("identity", [])}
        pk_value = identity.get(pk_column)
        row = ChangeRow(
            op="delete",
            lsn=lsn,
            ts=0.0,
            pk_column=pk_column,
            pk_value=pk_value,
            columns={pk_column: pk_value},
            geometry_column=geometry_column,
            geometry_wkb_hex=None,
        )
    else:
        record = {c["name"]: c["value"] for c in data.get("columns", [])}
        geom_hex = record.pop(geometry_column, None) if geometry_column else None
        row = ChangeRow(
            op=op,
            lsn=lsn,
            ts=0.0,
            pk_column=pk_column,
            pk_value=record.get(pk_column),
            columns=record,
            geometry_column=geometry_column,
            geometry_wkb_hex=geom_hex,
        )
    return [DecodedChange(table_name=table_name, row=row)]


def _start_replication_with_retry(raw_dsn: str, slot_name: str = SLOT_NAME):
    """Connexion + start_replication avec retry sur ObjectInUse (cf. docstring
    module, déviation 2). Réouvre la connexion en entier à chaque tentative —
    une connexion ayant essuyé un ObjectInUse peut être dans un état
    invalide, pas seulement retenter start_replication dessus."""
    conn = None
    cur = None
    for attempt in range(_RECONNECT_ATTEMPTS):
        conn, cur = _connect(raw_dsn)
        try:
            cur.start_replication(
                slot_name=slot_name,
                options={"format-version": "2", "include-transaction": "0"},
            )
            return conn, cur
        except psycopg2.errors.ObjectInUse:
            cur.close()
            conn.close()
            if attempt == _RECONNECT_ATTEMPTS - 1:
                raise
            time.sleep(_RECONNECT_BACKOFF_S)
    raise AssertionError("unreachable")  # pragma: no cover


def stream_changes(
    raw_dsn: str,
    *,
    on_message,
    is_flush_due,
    do_flush,
    should_stop=lambda: False,
    poll_timeout_s: float = 1.0,
    slot_name: str | None = None,
    has_pending=lambda: True,
    clock=time.monotonic,
) -> None:
    """Boucle jusqu'à should_stop() (par défaut : jamais — le process
    cdc-worker tourne indéfiniment). `on_message(payload, lsn)` décode et
    bufferise ; `is_flush_due()`/`do_flush()` sont rappelés à CHAQUE
    itération, message reçu ou non — c'est ce qui permet le flush par âge
    (30s) sur un flux calme. `do_flush()` retourne la LSN à confirmer (ou
    None si rien à confirmer).

    `lsn` passé à `on_message` est `cur.wal_end` (propriété du CURSEUR), lue
    APRÈS un court settle suivant la réception d'un message — PAS
    `msg.data_start`/`msg.wal_end` (attributs du message), et PAS non plus
    `cur.wal_end` lu au tout premier instant (cf. docstring module,
    déviation supplémentaire). C'est cette valeur qui, propagée jusqu'à
    ChangeRow.lsn puis CdcBufferManager.safe_ack_lsn(), est envoyée à
    `send_feedback` plus bas — toute la chaîne doit rester dans l'espace
    d'adresses LSN que le serveur reconnaît réellement pour ce mécanisme.

    `slot_name` : slot de production par défaut ; un slot dédié pour les mesures
    (scripts/measure_cdc_consumer_throughput.py).

    DATA-03 : quand `has_pending()` est faux (aucune ligne reçue en attente
    d'écriture dans le lac), tout le flux lu jusqu'à `cur.wal_end` est traité :
    on l'acquitte, au plus une fois par `_IDLE_ACK_S`. Sinon, sur une instance
    sans écriture de table suivie (ou dont le dernier message visait une table
    non suivie), `confirmed_flush_lsn` reste figé et `lake_lag_bytes` croît sans
    fin. Sûr parce que `on_message` bufferise de façon synchrone et que
    `cur.wal_end` (XLogData ou keepalive) ne dépasse jamais un message pas encore
    rendu par `read_message` (flux ordonné). Défaut `True` : pas d'acquittement
    à vide (comportement antérieur)."""
    # Lu à l'appel, pas à la définition : SLOT_NAME est surchargé par les tests PostGIS.
    conn, cur = _start_replication_with_retry(raw_dsn, slot_name or SLOT_NAME)
    last_idle_ack = float("-inf")
    try:
        while not should_stop():
            msg = cur.read_message()
            if msg:
                # Settle avant de figer la LSN de ce message (cf. docstring
                # module) : sans ce délai, cur.wal_end peut encore valoir
                # data_start du message qu'on vient de lire, et le
                # send_feedback ultérieur basé dessus n'avancerait pas
                # confirmed_flush_lsn. Un message supplémentaire capté
                # pendant le settle est traité aussi, jamais perdu.
                select.select([conn], [], [], _SETTLE_S)
                extra = cur.read_message()
                lsn = cur.wal_end
                on_message(msg.payload, lsn)
                if extra:
                    on_message(extra.payload, lsn)
            if is_flush_due():
                ack_lsn = do_flush()
                if ack_lsn is not None:
                    cur.send_feedback(flush_lsn=ack_lsn, reply=True, force=True)
            elif not has_pending():
                now = clock()
                if now - last_idle_ack >= _IDLE_ACK_S:
                    cur.send_feedback(flush_lsn=cur.wal_end, reply=True, force=True)
                    last_idle_ack = now
            if not msg:
                select.select([conn], [], [], poll_timeout_s)
    finally:
        cur.close()
        conn.close()
