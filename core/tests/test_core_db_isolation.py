# SPDX-License-Identifier: Apache-2.0
"""REV-577 : une table créée par un test sous `core_db` ne survit pas au test."""

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.postgis


@pytest.mark.parametrize("_passage", [1, 2])
def test_a_table_left_behind_is_gone_for_the_next_test(session, _passage):
    # Sans IF NOT EXISTS : le second passage échoue si le premier a laissé la table.
    session.execute(text("CREATE TABLE rev577_leak (id int)"))
    session.commit()
