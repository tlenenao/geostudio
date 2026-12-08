# SPDX-License-Identifier: Apache-2.0
"""DATA-17 : un fichier importé est lu depuis le disque, jamais chargé en mémoire."""

import io
import json
import tracemalloc
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.ingestion import parsers
from app.ingestion.parsers import GeometryMode
from app.ingestion.storage import ObjectTooLarge, download_object_to_file


def _csv(path: Path, rows: int) -> Path:
    with path.open("w", encoding="utf-8") as f:
        f.write("lat,lon,name\n")
        for i in range(rows):
            f.write(f"45.{i % 1000:03d},4.{i % 1000:03d},{'x' * 40}{i}\n")
    return path


def _peak_while(gen) -> tuple[int, int]:
    tracemalloc.start()
    n = sum(1 for _ in gen)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return n, peak


def test_csv_from_path_streams(tmp_path):
    path = _csv(tmp_path / "big.csv", 200_000)  # ~12 Mo
    n, peak = _peak_while(parsers.parse_csv_latlon(path, GeometryMode(kind="latlon")))
    assert n == 200_000
    assert peak < path.stat().st_size / 4  # un fichier en mémoire dépasserait sa taille


def test_jsonlines_from_path_streams(tmp_path):
    path = tmp_path / "big.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for i in range(100_000):
            f.write(json.dumps({"lat": 45.0, "lon": 4.0, "name": "y" * 60, "i": i}) + "\n")
    n, peak = _peak_while(parsers.parse_jsonlines(path, GeometryMode(kind="latlon")))
    assert n == 100_000
    assert peak < path.stat().st_size / 4


def test_bytes_and_path_give_the_same_rows(tmp_path):
    path = _csv(tmp_path / "small.csv", 10)
    mode = GeometryMode(kind="latlon")
    as_bytes = [p for _, p in parsers.parse_csv_latlon(path.read_bytes(), mode)]
    as_path = [p for _, p in parsers.parse_csv_latlon(path, mode)]
    assert as_bytes == as_path


def test_csv_bad_encoding_from_path_is_a_parse_error(tmp_path):
    path = tmp_path / "latin1.csv"
    path.write_bytes(b"lat,lon,name\n45.0,4.0,caf\xe9\n")
    with pytest.raises(parsers.IngestionParseError, match="encodage invalide"):
        list(parsers.parse_csv_latlon(path, GeometryMode(kind="latlon")))


def test_gpkg_signature_still_checked_from_path(tmp_path):
    fake = tmp_path / "x.gpkg"
    fake.write_bytes(b"<OGRVRTDataSource>")
    try:
        list(parsers.parse_gpkg(fake))
    except parsers.IngestionParseError as exc:
        assert "VRT" in str(exc)
    else:
        raise AssertionError("VRT accepté depuis un chemin")


def test_zip_bomb_refused_from_path(tmp_path):
    """REV-450 : la garde de ratio s'applique au fichier sur disque (taille réelle)."""
    path = tmp_path / "bomb.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a.shp", b"\0" * (64 * 1024**2))
    with pytest.raises(parsers.IngestionParseError, match="trop volumineuse"):
        list(parsers.parse_shapefile_zip(path))


def test_vrt_member_refused_from_path(tmp_path):
    path = tmp_path / "x.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("evil.vrt", b"<OGRVRTDataSource/>")
    with pytest.raises(parsers.IngestionParseError, match="VRT"):
        list(parsers.parse_shapefile_zip(path))


def test_xlsx_and_kml_from_path(tmp_path):
    wb = Workbook()
    wb.active.append(["lat", "lon", "nom"])
    wb.active.append([45.0, 4.0, "a"])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx = tmp_path / "source"
    xlsx.write_bytes(buf.getvalue())
    rows = list(parsers.parse_xlsx_sheet(xlsx, None, GeometryMode(kind="latlon")))
    assert rows[0][1] == {"nom": "a"}

    kml = tmp_path / "k"
    kml.write_bytes(
        b'<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        b"<Placemark><name>A</name><Point><coordinates>4,45</coordinates></Point></Placemark>"
        b"</Document></kml>"
    )
    ((geom, props),) = list(parsers.parse_kml(kml))
    assert (geom.x, geom.y) == (4.0, 45.0)


def test_parquet_and_xml_from_path(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    pqf = tmp_path / "source"
    pq.write_table(pa.table({"lat": [45.0], "lon": [4.0], "n": ["a"]}), pqf)
    assert not parsers._is_geoparquet_from_bytes(pqf)
    assert [p for _, p in parsers.parse_parquet_tabular(pqf, GeometryMode(kind="latlon"))] == [
        {"n": "a"}
    ]

    xml = tmp_path / "x"
    xml.write_bytes(b"<r><p><lat>45</lat><lon>4</lon></p><p><lat>46</lat><lon>5</lon></p></r>")
    assert len(list(parsers.parse_xml_generic(xml, GeometryMode(kind="latlon")))) == 2


class _Body:
    def __init__(self, data: bytes):
        self._data, self._pos = data, 0

    def read(self, n=-1):
        chunk = self._data[self._pos :] if n < 0 else self._data[self._pos : self._pos + n]
        self._pos += len(chunk)
        return chunk


class _S3:
    def __init__(self, data: bytes, declared: int | None = None):
        self.data = data
        self.declared = len(data) if declared is None else declared

    def head_object(self, Bucket, Key):  # noqa: N803
        return {"ContentLength": self.declared}

    def get_object(self, Bucket, Key):  # noqa: N803
        return {"Body": _Body(self.data)}


def test_download_object_to_file_copies_by_chunks(tmp_path):
    dest = download_object_to_file(
        _S3(b"a" * 3_000_000), bucket="b", key="k", dest=tmp_path / "f.csv"
    )
    assert dest.stat().st_size == 3_000_000


def test_download_object_to_file_refuses_oversize(tmp_path):
    with pytest.raises(ObjectTooLarge):
        download_object_to_file(
            _S3(b"a" * 10), bucket="b", key="k", dest=tmp_path / "f", max_bytes=5
        )
    # objet remplacé entre HEAD et GET : le flux reste borné par max_bytes
    with pytest.raises(ObjectTooLarge):
        download_object_to_file(
            _S3(b"a" * 10, declared=3), bucket="b", key="k", dest=tmp_path / "g", max_bytes=5
        )
