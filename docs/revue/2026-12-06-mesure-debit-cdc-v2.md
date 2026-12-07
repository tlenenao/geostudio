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

## Après correction

(rempli en tâche 17)
