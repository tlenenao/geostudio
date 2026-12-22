# SPDX-License-Identifier: Apache-2.0
from app.collections.introspection import ColumnInfo, TableInfo
from app.collections.schema_json import table_info_to_schema


def _info(columns):
    return TableInfo(
        table_name="incidents",
        pk_column="id",
        geometry_column="geom",
        geometry_type="Point",
        srid=4326,
        columns=columns,
    )


def test_schema_shape():
    schema = table_info_to_schema(
        _info(
            [
                ColumnInfo(name="titre", type="string", required=True, max_length=200),
                ColumnInfo(
                    name="gravite",
                    type="enum",
                    required=False,
                    enum_values=["faible", "moyenne", "haute"],
                ),
            ]
        )
    )
    assert schema == {
        "collection": "incidents",
        "pk": "id",
        "geometry": {"column": "geom", "type": "Point", "srid": 4326},
        "fields": [
            {"name": "titre", "type": "string", "required": True, "maxLength": 200},
            {
                "name": "gravite",
                "type": "enum",
                "required": False,
                "values": ["faible", "moyenne", "haute"],
            },
        ],
    }


def test_pk_and_tenant_id_excluded():
    schema = table_info_to_schema(
        _info(
            [
                ColumnInfo(name="id", type="integer", required=False),
                ColumnInfo(name="tenant_id", type="string", required=True),
                ColumnInfo(name="titre", type="string", required=True),
            ]
        )
    )
    assert [f["name"] for f in schema["fields"]] == ["titre"]


def test_no_geometry():
    info = TableInfo(
        table_name="notes",
        pk_column="id",
        geometry_column=None,
        geometry_type=None,
        srid=None,
        columns=[ColumnInfo(name="txt", type="string", required=False)],
    )
    assert table_info_to_schema(info)["geometry"] is None


def test_table_info_to_schema_without_attachment_fields_is_unchanged():
    schema = table_info_to_schema(
        _info(
            [
                ColumnInfo(name="id", type="integer", required=True),
                ColumnInfo(name="geom", type="string", required=False),
                ColumnInfo(name="nom", type="string", required=False),
            ]
        )
    )
    assert [f["name"] for f in schema["fields"]] == ["nom"]


def test_table_info_to_schema_appends_declared_attachment_fields():
    schema = table_info_to_schema(
        _info(
            [
                ColumnInfo(name="id", type="integer", required=True),
                ColumnInfo(name="geom", type="string", required=False),
                ColumnInfo(name="nom", type="string", required=False),
            ]
        ),
        attachment_fields=[{"key": "photos", "label": "Photos"}],
    )
    names = [f["name"] for f in schema["fields"]]
    assert names == ["nom", "photos"]
    attachment_entry = schema["fields"][-1]
    assert attachment_entry == {
        "name": "photos",
        "type": "attachment",
        "required": False,
        "label": "Photos",
    }


def test_list_field_exposes_item_type():
    schema = table_info_to_schema(
        _info(
            [
                ColumnInfo(name="tags", type="list", list_item_type="string", required=False),
            ]
        )
    )
    assert schema["fields"] == [
        {"name": "tags", "type": "list", "required": False, "itemType": "string"},
    ]


def test_geometry_required_is_exposed_only_when_set():
    import dataclasses

    info = _info([])
    assert "required" not in table_info_to_schema(info)["geometry"]
    required = dataclasses.replace(info, geometry_required=True)
    assert table_info_to_schema(required)["geometry"]["required"] is True


def test_offline_flag_is_exposed_only_when_offline_is_disabled():
    """ADR 0038 option 5 : `offline: false` seulement quand la collection l'interdit."""
    import dataclasses

    info = _info([])
    assert "offline" not in table_info_to_schema(info)
    off = dataclasses.replace(info, offline_enabled=False)
    assert table_info_to_schema(off)["offline"] is False
