import pytest

from sros_agent.kb.config import release_paths
from sros_agent.kb.yang_fetch import fetch_yang
from sros_agent.kb.yang_tree import iter_nodes


@pytest.mark.network
@pytest.mark.slow
def test_real_nokia_conf_25_10_r1(tmp_path):
    paths = release_paths("25.10.r1", tmp_path)
    nodes = {n.schema_path: n for n in iter_nodes(fetch_yang(paths), paths.search_dirs)}
    ti = nodes["configure router isis loopfree-alternate ti-lfa max-sr-frr-labels"]
    assert (ti.range, ti.default, ti.base_type) == ("0..3", "2", "uint32")
    assert nodes["configure router"].keys == ("router-name",)
    assert len(nodes) > 20000
    assert not any(p.startswith("configure groups") for p in nodes)
