# SPDX-License-Identifier: Apache-2.0
import json
import time
from io import BytesIO

import geopandas as gpd
import pytest
from shapely.geometry import Point

from app.cdc.compaction import (
    TRASH_GRACE_SECONDS,
    TRASH_PREFIX,
    CompactionReport,
    compact_partition,
    group_by_partition,
    merge_geoparquet,
    purge_trash,
    run_compaction_cycle,
    select_files_to_merge,
)


class _FakeS3Client:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []
        self.delete_should_fail = False
        self.trash_put_should_fail = False
        self.delete_refused: set[str] = set()
        self.get_should_fail: set[str] = set()

    def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):  # noqa: N803
        matching = sorted(k for k in self.objects if k.startswith(Prefix))
        return {
            "Contents": [{"Key": k, "Size": len(self.objects[k])} for k in matching],
            "IsTruncated": False,
        }

    def get_object(self, Bucket, Key):  # noqa: N803
        if Key in self.get_should_fail:
            raise RuntimeError("lecture S3 transitoire en échec")
        return {"Body": BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body):  # noqa: N803
        if self.trash_put_should_fail and Key.startswith(TRASH_PREFIX):
            raise RuntimeError("simulated crash between upload and trash manifest")
        self.objects[Key] = Body

    def delete_objects(self, Bucket, Delete):  # noqa: N803
        if self.delete_should_fail:
            raise RuntimeError("simulated crash between upload and delete")
        errors = []
        for o in Delete["Objects"]:
            if o["Key"] in self.delete_refused:
                errors.append({"Key": o["Key"], "Code": "AccessDenied"})
                continue
            self.objects.pop(o["Key"], None)
            self.deleted.append(o["Key"])
        return {"Errors": errors} if errors else {}


def _geoparquet_bytes(rows: list[dict]) -> bytes:
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")
    buf = BytesIO()
    gdf.to_parquet(buf)
    return buf.getvalue()


def _read_all_current(client, keys: list[str]) -> list[tuple]:
    """Aide de test : réduction (pk, max(_lsn)) minimale, juste assez pour
    comparer un résultat de lecture avant/après compaction — la vraie
    réduction complète vit dans le module analytique (Task 6)."""
    frames = [gpd.read_parquet(BytesIO(client.objects[k])) for k in keys if k in client.objects]
    import pandas as pd

    all_rows = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if all_rows.empty:
        return []
    current = all_rows.sort_values("_lsn").groupby("id").tail(1)
    current = current[current["_op"] != "delete"]
    return sorted(zip(current["id"], current["titre"], strict=True))


PARTITION = "cdc/tenant_id=t1/collection_id=c1/dt=2026-07-18/"


def test_group_by_partition_groups_files_under_the_same_prefix():
    objects = [
        {"key": f"{PARTITION}part-a.parquet", "size": 10},
        {"key": f"{PARTITION}part-b.parquet", "size": 10},
        {"key": "cdc/tenant_id=t1/collection_id=c2/dt=2026-07-18/part-c.parquet", "size": 10},
    ]
    groups = group_by_partition(objects)
    assert set(groups.keys()) == {PARTITION, "cdc/tenant_id=t1/collection_id=c2/dt=2026-07-18/"}
    assert len(groups[PARTITION]) == 2


def test_select_files_to_merge_excludes_large_files():
    files = [{"key": "a", "size": 10}, {"key": "b", "size": 10}, {"key": "big", "size": 100}]
    selected = select_files_to_merge(files, size_threshold_bytes=50)
    assert {f["key"] for f in selected} == {"a", "b"}


def test_select_files_to_merge_returns_empty_when_at_most_one_eligible():
    files = [{"key": "a", "size": 10}, {"key": "big", "size": 100}]
    assert select_files_to_merge(files, size_threshold_bytes=50) == []


def test_merge_geoparquet_concatenates_and_preserves_crs():
    blob1 = _geoparquet_bytes(
        [{"id": 1, "titre": "a", "_op": "insert", "_lsn": 1, "_ts": 1.0, "geometry": Point(0, 0)}]
    )
    blob2 = _geoparquet_bytes(
        [{"id": 2, "titre": "b", "_op": "insert", "_lsn": 2, "_ts": 2.0, "geometry": Point(1, 1)}]
    )
    merged = merge_geoparquet([blob1, blob2])
    gdf = gpd.read_parquet(BytesIO(merged))
    assert len(gdf) == 2
    assert gdf.crs.to_epsg() == 4326
    assert sorted(gdf["id"]) == [1, 2]


def _row(i: int) -> bytes:
    row = {"id": i, "titre": str(i), "_op": "insert", "_lsn": i, "_ts": 1.0}
    return _geoparquet_bytes([{**row, "geometry": Point(i, i)}])


def test_compact_partition_keeps_originals_until_the_trash_is_purged():
    client = _FakeS3Client()
    prefix = "cdc/tenant_id=t/collection_id=c/dt=2026-12-01/"
    for i in range(3):
        client.objects[f"{prefix}part-{i}.parquet"] = _row(i)
    files = [{"key": k, "size": len(v)} for k, v in client.objects.items()]

    merged = compact_partition(
        client, bucket="b", partition_prefix=prefix, files=files, size_threshold_bytes=10**9
    )

    assert merged == 3
    assert client.deleted == []  # rien d'effacé pendant la grâce
    manifests = [k for k in client.objects if k.startswith(TRASH_PREFIX)]
    assert len(manifests) == 1
    listed = json.loads(client.objects[manifests[0]])["keys"]
    assert sorted(listed) == sorted(f["key"] for f in files)
    assert sum(k.startswith(prefix) for k in client.objects) == 4  # 3 entrées + 1 fusionné
    lake = [k for k in client.objects if k.startswith(prefix)]
    assert _read_all_current(client, lake) == [(0, "0"), (1, "1"), (2, "2")]  # doublons réduits


def test_purge_trash_deletes_only_manifests_older_than_the_grace():
    client = _FakeS3Client()
    client.objects["cdc/x/old.parquet"] = b"1"
    client.objects["cdc/x/new.parquet"] = b"2"
    client.objects[f"{TRASH_PREFIX}1000-a.json"] = json.dumps(
        {"keys": ["cdc/x/old.parquet"]}
    ).encode()
    client.objects[f"{TRASH_PREFIX}9000-b.json"] = json.dumps(
        {"keys": ["cdc/x/new.parquet"]}
    ).encode()

    removed = purge_trash(client, bucket="b", now=5000.0, grace_seconds=3600)

    assert removed == 1
    assert "cdc/x/old.parquet" not in client.objects
    assert f"{TRASH_PREFIX}1000-a.json" not in client.objects
    assert "cdc/x/new.parquet" in client.objects  # 9000 > 5000 - 3600 : encore en grâce


def test_run_compaction_cycle_purges_the_expired_trash_first():
    client = _FakeS3Client()
    client.objects["cdc/x/old.parquet"] = b"1"
    client.objects[f"{TRASH_PREFIX}1000-a.json"] = json.dumps(
        {"keys": ["cdc/x/old.parquet"]}
    ).encode()

    report = run_compaction_cycle(client, bucket="b")

    assert report.files_purged == 1
    assert client.objects == {}


def test_compact_partition_skips_when_nothing_eligible():
    client = _FakeS3Client()
    big = b"x" * 100
    client.objects[f"{PARTITION}part-big.parquet"] = big
    files = [{"key": f"{PARTITION}part-big.parquet", "size": 100}]
    merged_count = compact_partition(
        client,
        bucket="b",
        partition_prefix=PARTITION,
        files=files,
        size_threshold_bytes=50,
    )
    assert merged_count == 0
    assert list(client.objects.keys()) == [f"{PARTITION}part-big.parquet"]  # non touché


def test_compact_partition_writes_merged_file_before_deleting_originals_on_crash():
    """Sûreté à l'interruption : si l'écriture du manifeste de corbeille crashe
    APRÈS l'upload (simulé ici), le fichier fusionné doit déjà exister aux côtés
    des originaux — jamais de perte, juste des doublons inoffensifs (réduits
    par (pk, max(_lsn)) à la lecture, Task 6)."""
    client = _FakeS3Client()
    client.objects[f"{PARTITION}part-a.parquet"] = _geoparquet_bytes(
        [{"id": 1, "titre": "a", "_op": "insert", "_lsn": 1, "_ts": 1.0, "geometry": Point(0, 0)}]
    )
    client.objects[f"{PARTITION}part-b.parquet"] = _geoparquet_bytes(
        [{"id": 2, "titre": "b", "_op": "insert", "_lsn": 2, "_ts": 2.0, "geometry": Point(1, 1)}]
    )
    files = [{"key": k, "size": len(v)} for k, v in client.objects.items()]
    client.trash_put_should_fail = True

    try:
        compact_partition(
            client, bucket="b", partition_prefix=PARTITION, files=files, size_threshold_bytes=20000
        )
    except RuntimeError:
        pass

    keys = list(client.objects.keys())
    assert len(keys) == 3  # 2 originaux + 1 fusionné : rien supprimé, rien perdu
    assert _read_all_current(client, keys) == [
        (1, "a"),
        (2, "b"),
    ]  # résultat inchangé malgré le doublon


def test_run_compaction_cycle_isolates_partition_errors_and_continues():
    """Une partition dont la fusion échoue (fichier .parquet corrompu, ex.)
    ne doit pas interrompre tout le cycle — les autres partitions doivent
    quand même être compactées, et l'échec doit être compté (REV-025)."""
    client = _FakeS3Client()
    client.objects[f"{PARTITION}part-a.parquet"] = _geoparquet_bytes(
        [{"id": 1, "titre": "a", "_op": "insert", "_lsn": 1, "_ts": 1.0, "geometry": Point(0, 0)}]
    )
    client.objects[f"{PARTITION}part-b.parquet"] = _geoparquet_bytes(
        [{"id": 1, "titre": "b", "_op": "update", "_lsn": 2, "_ts": 2.0, "geometry": Point(1, 1)}]
    )
    bad_prefix = "cdc/tenant_id=t2/collection_id=c9/dt=2026-07-18/"
    client.objects[f"{bad_prefix}part-a.parquet"] = b"not a valid geoparquet file"
    client.objects[f"{bad_prefix}part-b.parquet"] = b"not a valid geoparquet file either"

    report = run_compaction_cycle(client, bucket="b", size_threshold_bytes=20000)

    assert report.partitions_scanned == 2
    assert report.partitions_compacted == 1  # la bonne partition, malgré l'échec de l'autre
    assert report.partitions_failed == 1
    assert report.files_removed == 2
    # la partition en échec garde ses fichiers originaux intacts (rien perdu)
    assert f"{bad_prefix}part-a.parquet" in client.objects
    assert f"{bad_prefix}part-b.parquet" in client.objects


def test_run_compaction_cycle_reports_across_partitions():
    client = _FakeS3Client()
    client.objects[f"{PARTITION}part-a.parquet"] = _geoparquet_bytes(
        [{"id": 1, "titre": "a", "_op": "insert", "_lsn": 1, "_ts": 1.0, "geometry": Point(0, 0)}]
    )
    client.objects[f"{PARTITION}part-b.parquet"] = _geoparquet_bytes(
        [{"id": 1, "titre": "b", "_op": "update", "_lsn": 2, "_ts": 2.0, "geometry": Point(1, 1)}]
    )
    other_prefix = "cdc/tenant_id=t2/collection_id=c9/dt=2026-07-18/"
    client.objects[f"{other_prefix}part-only.parquet"] = b"x" * 100  # seul, jamais éligible

    report = run_compaction_cycle(client, bucket="b", size_threshold_bytes=20000)

    assert report == CompactionReport(
        partitions_scanned=2, partitions_compacted=1, files_removed=2, partitions_failed=0
    )


def test_select_files_to_merge_never_rewrites_a_file_near_the_threshold():
    """P25.03 : un fichier à 90 % du seuil n'est pas réécrit pour absorber un petit."""
    files = [{"key": "big", "size": 900}, {"key": "tiny", "size": 10}]
    assert select_files_to_merge(files, size_threshold_bytes=1000) == []


def test_select_files_to_merge_caps_a_batch_at_the_threshold():
    """P25.03 : plafond mémoire par fusion — jamais plus du seuil en octets."""
    files = [{"key": f"f{i}", "size": 400} for i in range(5)]
    batch = select_files_to_merge(files, size_threshold_bytes=1000)
    assert len(batch) == 2 and sum(f["size"] for f in batch) <= 1000


def test_recent_cycle_lists_only_recent_partitions():
    from datetime import UTC, datetime

    class _Client(_FakeS3Client):
        def list_objects_v2(self, Bucket, Prefix, Delimiter=None, ContinuationToken=None):  # noqa: N803
            if Delimiter is None:
                return super().list_objects_v2(Bucket, Prefix)
            subs = sorted(
                {k[len(Prefix) :].split("/")[0] for k in self.objects if k.startswith(Prefix)}
            )
            return {
                "CommonPrefixes": [{"Prefix": f"{Prefix}{s}/"} for s in subs],
                "IsTruncated": False,
            }

    client = _Client()
    today = datetime.now(UTC).date().isoformat()
    recent = f"cdc/tenant_id=t1/collection_id=c1/dt={today}/"
    for name in ("a", "b"):
        client.objects[f"{recent}p-{name}.parquet"] = _geoparquet_bytes(
            [
                {
                    "id": 1,
                    "titre": name,
                    "_op": "insert",
                    "_lsn": 1,
                    "_ts": 1.0,
                    "geometry": Point(0, 0),
                }
            ]
        )
    client.objects[f"{PARTITION}old-a.parquet"] = b"x"  # dt=2026-07-18, hors fenêtre
    client.objects[f"{PARTITION}old-b.parquet"] = b"x"

    report = run_compaction_cycle(client, bucket="b", size_threshold_bytes=20000, recent_days=3)

    assert report.partitions_scanned == 1 and report.files_removed == 2
    assert f"{PARTITION}old-a.parquet" in client.objects


def _total_rows(client, prefix: str) -> int:
    """Lignes brutes (sans dédoublonnage) de tous les fichiers sous `prefix`."""
    return sum(
        len(gpd.read_parquet(BytesIO(v))) for k, v in client.objects.items() if k.startswith(prefix)
    )


def test_successive_cycles_never_remerge_trashed_entries():
    """Suivi revue t2 : une entrée à la corbeille reste sous `cdc/` pendant la grâce ; un
    cycle suivant ne doit jamais la refusionner (le volume doublait à chaque passage)."""
    import time

    client = _FakeS3Client()
    prefix = "cdc/tenant_id=t/collection_id=c/dt=2026-12-01/"
    for i in range(3):
        client.objects[f"{prefix}part-{i}.parquet"] = _row(i)
    for cycle in range(4):
        if cycle == 2:  # une écriture CDC arrive entre deux cycles
            client.objects[f"{prefix}part-new.parquet"] = _row(9)
        run_compaction_cycle(client, bucket="b", size_threshold_bytes=10**9)

    purge_trash(client, bucket="b", now=time.time() + 10 * TRASH_GRACE_SECONDS)

    assert _total_rows(client, prefix) == 4
    assert not [k for k in client.objects if k.startswith(TRASH_PREFIX)]


def test_purge_keeps_refused_keys_in_the_manifest_for_the_next_cycle():
    client = _FakeS3Client()
    client.objects["cdc/x/a.parquet"] = b"1"
    client.objects["cdc/x/b.parquet"] = b"2"
    manifest = f"{TRASH_PREFIX}1000-a.json"
    client.objects[manifest] = json.dumps({"keys": ["cdc/x/a.parquet", "cdc/x/b.parquet"]}).encode()
    client.delete_refused = {"cdc/x/b.parquet"}

    pending: set[str] = set()
    assert purge_trash(client, bucket="b", now=5000.0, grace_seconds=3600, pending=pending) == 1
    assert json.loads(client.objects[manifest])["keys"] == ["cdc/x/b.parquet"]
    assert pending == {"cdc/x/b.parquet"}

    client.delete_refused = set()
    assert purge_trash(client, bucket="b", now=5000.0, grace_seconds=3600) == 1
    assert client.objects == {}


def test_an_unreadable_manifest_is_logged_once_and_set_aside(caplog):
    client = _FakeS3Client()
    client.objects[f"{TRASH_PREFIX}1000-a.json"] = b"{pas du json"

    for _ in range(2):
        assert purge_trash(client, bucket="b", now=5000.0, grace_seconds=3600) == 0

    assert sum("illisible" in r.getMessage() for r in caplog.records) == 1
    assert list(client.objects) == [f"{TRASH_PREFIX}unreadable/1000-a.json"]


def test_cycle_is_skipped_when_a_trash_manifest_cannot_be_read():
    """Suivi revue t3 : sans les clés d'un manifeste en grâce, compacter refusionnerait
    ses entrées ; le cycle est sauté, rejoué au suivant."""
    client = _FakeS3Client()
    prefix = "cdc/tenant_id=t/collection_id=c/dt=2026-12-01/"
    for i in range(3):
        client.objects[f"{prefix}part-{i}.parquet"] = _row(i)
    manifest = f"{TRASH_PREFIX}{int(time.time())}-a.json"
    client.objects[manifest] = json.dumps({"keys": [f"{prefix}part-0.parquet"]}).encode()
    client.get_should_fail = {manifest}
    before = dict(client.objects)

    report = run_compaction_cycle(client, bucket="b", size_threshold_bytes=10**9)

    assert report.partitions_scanned == 0 and report.partitions_compacted == 0
    assert client.objects == before


def test_a_manifest_unread_for_more_than_a_day_is_set_aside_and_the_cycle_resumes(caplog):
    """Suivi revue t4 : un échec de lecture durable ne saute plus la compaction à vie."""
    client = _FakeS3Client()
    old = int(time.time()) - 24 * 3600 - 1
    manifest = f"{TRASH_PREFIX}{old}-a.json"
    client.objects[manifest] = b'{"keys": []}'
    client.get_should_fail = {manifest}

    run_compaction_cycle(client, bucket="b")

    assert manifest not in client.objects
    assert f"{TRASH_PREFIX}unreadable/{old}-a.json" in client.objects
    assert any(r.levelname == "ERROR" and "24 h" in r.getMessage() for r in caplog.records)


def test_a_skipped_cycle_still_reports_what_the_purge_removed():
    client = _FakeS3Client()
    client.objects["cdc/x/old.parquet"] = b"1"
    client.objects[f"{TRASH_PREFIX}1000-a.json"] = json.dumps(
        {"keys": ["cdc/x/old.parquet"]}
    ).encode()
    unread = f"{TRASH_PREFIX}{int(time.time())}-b.json"
    client.objects[unread] = b'{"keys": []}'
    client.get_should_fail = {unread}

    report = run_compaction_cycle(client, bucket="b")

    assert report.partitions_scanned == 0 and report.files_purged == 1
    assert "cdc/x/old.parquet" not in client.objects and unread in client.objects


@pytest.mark.parametrize("keys", ["cdc/x/a.parquet", {"cdc/x/a.parquet": 1}, [1]])
def test_a_manifest_whose_keys_are_not_a_list_of_strings_is_unreadable(keys):
    client = _FakeS3Client()
    client.objects["cdc/x/a.parquet"] = b"1"
    client.objects[f"{TRASH_PREFIX}1000-a.json"] = json.dumps({"keys": keys}).encode()

    assert purge_trash(client, bucket="b", now=5000.0, grace_seconds=3600) == 0
    assert set(client.objects) == {"cdc/x/a.parquet", f"{TRASH_PREFIX}unreadable/1000-a.json"}
