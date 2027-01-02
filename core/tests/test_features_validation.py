# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace

from app.collections.introspection import ColumnInfo, TableInfo
from app.features.validation import validate_feature, write_blockers

INFO = TableInfo(
    table_name="incidents",
    pk_column="id",
    geometry_column="geom",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="titre", type="string", required=True, max_length=200),
        ColumnInfo(
            name="gravite", type="enum", required=False, enum_values=["faible", "moyenne", "haute"]
        ),
        ColumnInfo(name="nb", type="integer", required=False),
        ColumnInfo(name="date_incident", type="date", required=False),
        ColumnInfo(name="resolu", type="boolean", required=False),
        ColumnInfo(name="payload", type="unsupported", required=False),
        ColumnInfo(name="tags", type="list", list_item_type="string", required=False),
    ],
)


def _f(props, geometry=None):
    return {"type": "Feature", "properties": props, "geometry": geometry}


def _codes(errors):
    return {(e["field"], e["code"]) for e in errors}


def test_valid_feature_passes():
    errors = validate_feature(
        INFO,
        _f(
            {
                "titre": "Nid de poule",
                "gravite": "haute",
                "nb": 3,
                "date_incident": "2026-07-10",
                "resolu": False,
            },
            {"type": "Point", "coordinates": [1.5, 45.2]},
        ),
    )
    assert errors == []


def test_not_a_feature():
    assert _codes(validate_feature(INFO, {"type": "Polygon"})) == {("", "invalid_feature")}


def test_unknown_property_and_pk_and_tenant_refused():
    errors = validate_feature(INFO, _f({"titre": "x", "inconnu": 1, "id": 9, "tenant_id": "y"}))
    assert ("inconnu", "unknown_property") in _codes(errors)
    assert ("id", "unknown_property") in _codes(errors)
    assert ("tenant_id", "unknown_property") in _codes(errors)


def test_missing_required():
    assert ("titre", "missing_required") in _codes(validate_feature(INFO, _f({"nb": 1})))


def test_type_checks():
    errors = validate_feature(
        INFO, _f({"titre": "x", "nb": "trois", "resolu": "oui", "date_incident": "pas-une-date"})
    )
    codes = _codes(errors)
    assert ("nb", "invalid_type") in codes
    assert ("resolu", "invalid_type") in codes
    assert ("date_incident", "invalid_type") in codes


def test_bool_is_not_an_integer():
    assert ("nb", "invalid_type") in _codes(validate_feature(INFO, _f({"titre": "x", "nb": True})))


def test_enum_and_unsupported():
    errors = validate_feature(INFO, _f({"titre": "x", "gravite": "extreme", "payload": {}}))
    assert ("gravite", "invalid_enum") in _codes(errors)
    assert ("payload", "unsupported_type") in _codes(errors)


def test_geometry_type_mismatch_and_unexpected():
    assert ("geometry", "geometry_mismatch") in _codes(
        validate_feature(INFO, _f({"titre": "x"}, {"type": "Polygon", "coordinates": []}))
    )
    no_geom = TableInfo(
        table_name="notes",
        pk_column="id",
        geometry_column=None,
        geometry_type=None,
        srid=None,
        columns=[ColumnInfo(name="titre", type="string", required=True)],
    )
    assert ("geometry", "unexpected_geometry") in _codes(
        validate_feature(no_geom, _f({"titre": "x"}, {"type": "Point", "coordinates": [0, 0]}))
    )


def test_geometry_is_optional():
    assert validate_feature(INFO, _f({"titre": "x"})) == []


def test_non_dict_geometry_is_error_not_crash():
    errors = validate_feature(INFO, _f({"titre": "x"}, "POINT(1 2)"))
    assert ("geometry", "geometry_mismatch") in _codes(errors)
    errors = validate_feature(INFO, _f({"titre": "x"}, []))
    assert ("geometry", "geometry_mismatch") in _codes(errors)


def test_null_properties_is_valid_rfc7946():
    errors = validate_feature(INFO, {"type": "Feature", "properties": None, "geometry": None})
    # properties:null = {} → seule l'exigence required s'applique
    assert _codes(errors) == {("titre", "missing_required")}


def test_valid_list_value_passes():
    errors = validate_feature(INFO, _f({"titre": "x", "tags": ["a", "b"]}))
    assert errors == []


def test_list_value_with_wrong_element_type_is_rejected():
    errors = validate_feature(INFO, _f({"titre": "x", "tags": ["a", 1]}))
    assert ("tags", "invalid_type") in _codes(errors)


def test_list_value_that_is_not_a_list_is_rejected():
    errors = validate_feature(INFO, _f({"titre": "x", "tags": "not-a-list"}))
    assert ("tags", "invalid_type") in _codes(errors)


def test_list_value_none_is_valid():
    errors = validate_feature(INFO, _f({"titre": "x", "tags": None}))
    assert errors == []


def test_reserved_not_null_columns_are_never_required():
    # P10.04 : tenant_id est NOT NULL sans défaut mais rempli par le dépôt.
    cols = [*INFO.columns, ColumnInfo(name="tenant_id", type="string", required=True)]
    info = replace(INFO, columns=cols)
    assert ("tenant_id", "missing_required") not in _codes(
        validate_feature(info, _f({"titre": "x"}))
    )


# geostudio#434 : PK naturelle / colonne unsupported NOT NULL sans défaut.
def _info_434(pk_required=True, unsupported_required=True):
    return TableInfo(
        table_name="parcelles",
        pk_column="code",
        geometry_column="geom",
        geometry_type="Point",
        srid=4326,
        columns=[
            ColumnInfo(name="code", type="string", required=pk_required),
            ColumnInfo(name="titre", type="string", required=True),
            ColumnInfo(name="payload", type="unsupported", required=unsupported_required),
        ],
    )


def test_434_natural_pk_and_unsupported_required_named_on_create():
    errors = validate_feature(_info_434(), _f({"titre": "x"}))
    assert ("code", "unwritable_required") in _codes(errors)
    assert ("payload", "unwritable_required") in _codes(errors)
    # Jamais un missing_required impossible à satisfaire pour l'unsupported.
    assert ("payload", "missing_required") not in _codes(errors)


def test_434_update_not_blocked_by_pk_or_unsupported_required():
    # PUT : la PK identifie la ligne, l'unsupported est préservée en base.
    assert validate_feature(_info_434(), _f({"titre": "x"}), update=True) == []


def test_434_identity_pk_and_optional_unsupported_unchanged():
    info = _info_434(pk_required=False, unsupported_required=False)
    assert validate_feature(info, _f({"titre": "x"})) == []
    # Une colonne requise ordinaire reste missing_required.
    assert ("titre", "missing_required") in _codes(validate_feature(info, _f({})))


def test_434_insert_trigger_leaves_the_decision_to_the_database():
    info = replace(_info_434(), insert_trigger=True)
    assert write_blockers(info) == []
