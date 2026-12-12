from pathlib import Path

import pytest

from sros_agent.kb.db import create_schema, insert_yang_nodes, open_db
from sros_agent.kb.yang_tree import iter_nodes

FIXTURES = Path(__file__).parent / "fixtures"
YANG_FIXTURE = FIXTURES / "yang"


@pytest.fixture
def mini_db(tmp_path):
    conn = open_db(tmp_path / "mini.sqlite")
    create_schema(conn)
    insert_yang_nodes(
        conn, iter_nodes(YANG_FIXTURE / "YANG" / "nokia-combined" / "nokia-conf.yang", [YANG_FIXTURE / "YANG"])
    )
    yield conn
    conn.close()
