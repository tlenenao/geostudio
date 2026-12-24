# Mesure du débit CDC v2 (REV-368, DATA-04)

Script rejouable : `core/scripts/measure_cdc_consumer_throughput.py` (slot dédié, jamais le
slot de production `geostudio_cdc_slot`, refusé explicitement).

## Environnement

- Machine : AMD Ryzen 7 7435HS, `nproc` = 8, `free -g` = 15 Gio total (12 disponibles), WSL2
  (noyau `6.6.114.1-microsoft-standard-WSL2`).
- PostgreSQL : `PostgreSQL 16.16 (Debian 16.16-1.pgdg12+1) on x86_64-pc-linux-gnu, compiled by gcc
  (Debian 12.2.0-14+deb12u1) 12.2.0, 64-bit` (conteneur de test `gs-v1-test`, port 5433),
  `wal_level` = `logical`, `wal2json.so` présent dans `pg_config --pkglibdir`.
- psycopg2 2.9.12.
- Base dédiée `gs_v1_cdc_measure` créée pour la mesure puis supprimée ; slot dédié
  `gs_v1_data_t16_measure_slot` (supprimé par le script en fin de run, vérifié :
  `pg_replication_slots` vide après coup).
- Date : 2026-12-07.

## Avant correction (commit b7f643c2)

Ce que le script mesure : les N lignes sont **écrites puis** consommées (vidange d'un arriéré
déjà présent dans le WAL). « Temps consommation » inclut la connexion de réplication et
`start_replication`.

### Mode `bulk` (une transaction), N = 2000 — 3 runs

Commande :

```
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_cdc_measure \
    uv run python scripts/measure_cdc_consumer_throughput.py 2000 --mode bulk --slot gs_v1_data_t16_measure_slot
```

```
=== REPORT ===
mode                : bulk
N messages          : 2000
Temps écriture      : 0.764s
Temps consommation  : 0.048s
Débit mesuré        : 41831.9 messages/s
Aucune perte, aucun doublon de contenu : OK
```

```
=== REPORT ===
mode                : bulk
N messages          : 2000
Temps écriture      : 0.740s
Temps consommation  : 0.087s
Débit mesuré        : 23088.2 messages/s
Aucune perte, aucun doublon de contenu : OK
```

```
=== REPORT ===
mode                : bulk
N messages          : 2000
Temps écriture      : 0.750s
Temps consommation  : 0.028s
Débit mesuré        : 70570.4 messages/s
Aucune perte, aucun doublon de contenu : OK
```

Médiane : 41831.9 messages/s.

### Mode `bulk`, N = 20000 — 2 runs

Commande : la même avec `20000` au lieu de `2000`.

```
=== REPORT ===
mode                : bulk
N messages          : 20000
Temps écriture      : 7.813s
Temps consommation  : 0.669s
Débit mesuré        : 29889.1 messages/s
Aucune perte, aucun doublon de contenu : OK
```

```
=== REPORT ===
mode                : bulk
N messages          : 20000
Temps écriture      : 7.877s
Temps consommation  : 0.403s
Débit mesuré        : 49607.3 messages/s
Aucune perte, aucun doublon de contenu : OK
```

### Mode `individual` (un commit par ligne), N = 300 — 3 runs

Commande :

```
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_cdc_measure \
    uv run python scripts/measure_cdc_consumer_throughput.py 300 --mode individual --slot gs_v1_data_t16_measure_slot
```

```
=== REPORT ===
mode                : individual
N messages          : 300
Temps écriture      : 0.461s
Temps consommation  : 0.014s
Débit mesuré        : 21497.1 messages/s
Aucune perte, aucun doublon de contenu : OK
```

```
=== REPORT ===
mode                : individual
N messages          : 300
Temps écriture      : 0.454s
Temps consommation  : 0.115s
Débit mesuré        : 2619.2 messages/s
Aucune perte, aucun doublon de contenu : OK
```

```
=== REPORT ===
mode                : individual
N messages          : 300
Temps écriture      : 0.477s
Temps consommation  : 0.418s
Débit mesuré        : 717.7 messages/s
Aucune perte, aucun doublon de contenu : OK
```

Médiane : 2619.2 messages/s.

### Constat

L'hypothèse du plan (le mode `bulk` plafonnerait vers ~20 messages/s, « 2 messages par settle de
100 ms ») est **réfutée** sur cette machine : le settle est un `select.select([conn], …, 0.1)`
qui rend la main dès que la socket devient lisible ; sur un arriéré, il ne dort pas. Le settle
borne la **latence** d'un message isolé (≤ 100 ms), pas le débit d'un lot. La dispersion des
runs (facteur 3 à 30) vient de la connexion/`start_replication`, du même ordre que la
consommation elle-même à ces N.

Ce script ne mesure pas le cas « écrivain concurrent » (consommateur démarré avant les
écritures) ; une sonde ponctuelle de ce cas figure dans le rapport de la tâche 16 du couloir
data (non rejouable telle quelle, non commitée).

### Portée et limites de la mesure

- **Débit du consommateur seul, pas de bout en bout** : le script passe
  `is_flush_due=lambda: False`, `do_flush=lambda: None` et un `on_message` qui ne fait que
  collecter les charges utiles. Il exclut donc le vrai `_on_message` de `app/cdc/main.py`
  (décodage, tampon, backfill paresseux) et surtout `do_flush` (écriture GeoParquet + envoi S3,
  synchrones dans la boucle). Le débit de bout en bout jusqu'au lac n'est **pas** mesuré.
- **Variance forte** (individuel : 21 497 / 2 619 / 717 msg/s ; lot : 23 k à 70 k msg/s) : la
  médiane sur 3 runs est fragile. Seule la conclusion qualitative est robuste : le
  consommateur dépasse de deux à trois ordres de grandeur le plafond supposé de ~20 msg/s.

## Décision (tâche 17)

**Drain borné non implémenté : réfuté par la mesure.** Le plan prévoyait de lire jusqu'à
`_DRAIN_MAX = 500` messages par passe avec un seul settle par lot (DATA-04). La mesure
ci-dessus montre qu'il n'y a pas de goulot à lever au niveau du consommateur : le `select` de
100 ms ne plafonne pas le débit d'un arriéré. Le reformuler n'aurait de sens qu'après une
mesure incluant le vrai `do_flush` (Parquet/S3), qui est le candidat goulot restant.

**Acquittement à vide implémenté (DATA-03)** : `stream_changes(..., has_pending=…)` acquitte
`cur.wal_end` (au plus une fois par `_IDLE_ACK_S = 1.0` s) quand aucune ligne reçue n'attend
d'écriture dans le lac (`CdcBufferManager.has_pending()`), si bien que `confirmed_flush_lsn`
avance sur une instance sans écriture de table suivie. Vérifié contre psycopg2 2.9.12
(`pqpath.c`) : `cur.wal_end` prend la valeur `walEnd` du dernier paquet XLogData **ou**
keepalive lu, et le flux étant ordonné, aucun message antérieur n'est encore non rendu par
`read_message` ; psycopg2 ne fait avancer `flush_lsn` de lui-même sur keepalive que si le
dernier XLogData a été acquitté explicitement, ce qui n'arrive jamais quand ce message visait
une table non suivie. Preuve sur flux réel :
`test_cdc_consumer_postgis.py::test_idle_ack_advances_the_slot_past_an_untracked_write`
(rouge si la branche d'acquittement est désactivée).

## Bout en bout jusqu'au lac (O05, 2026-12-23)

Mode `e2e` du même script : le vrai chemin du worker (`CdcBufferManager`, seuil de flush
`FLUSH_MAX_ROWS = 500`, `app.cdc.main._write_and_upload` = GeoParquet puis envoi S3, flush
final comme `run()`), sur une table `(id integer PK, v text, geom geometry(Point,4326))`. Le lac
est **relu** après coup (téléchargement de chaque objet, lecture Parquet) : le script échoue si
une ligne manque ou est en double. Test : `core/tests/test_measure_cdc_e2e.py` (1 200 lignes,
3 fichiers attendus ; rouge si le flush final est retiré).

- Machine : la même (Ryzen 7 7435HS, 8 cœurs, 15 Gio, WSL2), sous charge d'autres couloirs.
- PostgreSQL 16.16 (`geostudio-postgis-ci:latest`, conteneur jetable `gs-plan-J-pg`,
  `wal_level=logical`) ; MinIO `ghcr.io/tlenenao/geostudio-minio:edge` jetable (`gs-plan-J-minio`),
  bucket créé puis vidé et supprimé par le script ; slot dédié supprimé en fin de run
  (`pg_replication_slots` vide vérifié).

Commande :

```
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5460/gis_test \
  CORE_ENV=development CORE_SECRETS_MASTER_KEY=<clé de test de ci.yml> DATABASE_URL=<idem> \
  S3_ENDPOINT_URL=http://localhost:5461 S3_ACCESS_KEY=… S3_SECRET_KEY=… \
  uv run python scripts/measure_cdc_consumer_throughput.py 100000 --mode e2e --slot gs_plan_j_o05_slot
```

| N | run | consommation | dont flush (Parquet + S3) | fichiers | débit bout en bout |
|---|---|---|---|---|---|
| 10^5 | 1 | 6,332 s | 4,397 s | 200 | 15 794 lignes/s |
| 10^5 | 2 | 7,478 s | 5,683 s | 200 | 13 373 lignes/s |
| 10^5 | 3 | 7,482 s | 5,925 s | 200 | 13 366 lignes/s |
| 10^6 | 1 | 82,670 s | 64,943 s | 2 000 | 12 096 lignes/s |

Lac relu à chaque run : aucune perte, aucun doublon.

### Constat

- Médiane 10^5 : **13 373 lignes/s** de bout en bout ; linéaire jusqu'à 10^6 (12 096 lignes/s).
  Un arriéré de 10^5 lignes (gros import) est versé au lac en ~7 s.
- Le flush synchrone (GeoParquet + envoi S3) prend **~75 %** du temps : c'est le goulot, pas le
  settle de 100 ms. Un flush de 500 lignes coûte ~25-30 ms.
- Effet de bord mesuré : **un fichier Parquet par tranche de 500 lignes** (200 fichiers pour
  10^5 lignes). Sans conséquence sur la justesse (la compaction les fusionne), mais c'est le
  premier levier si le débit devenait insuffisant : relever `FLUSH_MAX_ROWS` pour un arriéré
  (moins de fichiers, moins d'allers-retours S3). Non fait : rien ne l'exige à ce débit.

### Limites

- Arriéré vidangé (écritures puis consommation), pas un écrivain concurrent.
- MinIO local (latence réseau quasi nulle) : un S3 distant allongera surtout la part du flush.
- Pas mesuré dans le conteneur `cdc-worker` de la stack compose complète : même code et même
  chemin (`_write_and_upload`), mais process hors conteneur.
