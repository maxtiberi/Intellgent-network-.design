from pathlib import Path

import pytest

from sros_agent.kb.yang_tree import iter_nodes

FIXTURE = Path(__file__).parent / "fixtures" / "yang"


@pytest.fixture(scope="module")
def nodes():
    module = FIXTURE / "YANG" / "nokia-combined" / "nokia-conf.yang"
    return {n.schema_path: n for n in iter_nodes(module, [FIXTURE / "YANG"])}


def test_groups_subtree_excluded(nodes):
    assert not any(p.startswith("configure groups") for p in nodes)


def test_leaf_with_range_and_default(nodes):
    n = nodes["configure router isis loopfree-alternate ti-lfa max-sr-frr-labels"]
    assert (n.kind, n.base_type, n.range, n.default) == ("leaf", "uint32", "0..3", "2")
    assert n.mdcli_path == (
        "configure router <router-name> isis <isis-instance> loopfree-alternate ti-lfa max-sr-frr-labels"
    )
    assert n.yang_path == "/nokia-conf:configure/router/isis/loopfree-alternate/ti-lfa/max-sr-frr-labels"
    assert n.parent_schema_path == "configure router isis loopfree-alternate ti-lfa"


def test_typedef_enum_resolved(nodes):
    n = nodes["configure router isis admin-state"]
    assert (n.type_name, n.base_type, n.enums, n.default) == (
        "admin-state",
        "enumeration",
        ("enable", "disable"),
        "disable",
    )


def test_kinds_keys_and_choice_transparency(nodes):
    assert nodes["configure router isis loopfree-alternate"].kind == "presence-container"
    assert nodes["configure router"].keys == ("router-name",)
    assert nodes["configure router router-name"].is_key is True
    assert nodes["configure router isis export-policy"].kind == "leaf-list"
    assert "configure router isis level-1-only" in nodes
    assert nodes["configure"].parent_schema_path == ""


def test_multi_key_list_rendered_with_named_secondary_keys(nodes):
    n = nodes["configure router static-routes route next-hop"]
    assert n.mdcli_path == (
        "configure router <router-name> static-routes route <ip-prefix> route-type <route-type> next-hop"
    )


def test_union_members_and_enums(nodes):
    n = nodes["configure router bgp med-out"]
    assert n.base_type == "union"
    assert n.enums == ("igp-cost",)
    assert n.member_types == ("uint32:0..4294967295", "enumeration")


def test_leafref_path_kept(nodes):
    assert nodes["configure router bgp rr-router"].leafref_path == "../../router-name"
