from sros_agent.kb.commands import Resolution, list_children, lookup_command, resolve_mdcli


def test_resolve_full_context_line(mini_db):
    r = resolve_mdcli(mini_db, 'configure router "Base" isis 0 loopfree-alternate ti-lfa max-sr-frr-labels 2')
    assert r == Resolution("configure router isis loopfree-alternate ti-lfa max-sr-frr-labels", None)


def test_resolve_reports_bad_token(mini_db):
    r = resolve_mdcli(mini_db, '/configure router "Base" isis 0 loopfree-alternat')
    assert r == Resolution("configure router isis", "loopfree-alternat")


def test_lookup_by_keywords(mini_db):
    hits = lookup_command(mini_db, "ti-lfa labels")
    assert hits[0].schema_path.endswith("ti-lfa max-sr-frr-labels")


def test_lookup_by_path_returns_node_then_children(mini_db):
    hits = lookup_command(mini_db, 'configure router "Base" isis 0 loopfree-alternate')
    assert hits[0].schema_path == "configure router isis loopfree-alternate"
    assert "configure router isis loopfree-alternate ti-lfa" in [h.schema_path for h in hits[1:]]


def test_list_children(mini_db):
    names = [n.name for n in list_children(mini_db, "configure router isis")]
    assert {"isis-instance", "admin-state", "loopfree-alternate", "level-1-only", "export-policy"} <= set(names)


def test_resolve_multi_key_list_with_named_second_key(mini_db):
    line = 'configure router "Base" static-routes route 0.0.0.0/0 route-type unicast next-hop 10.0.0.1 admin-state enable'
    assert resolve_mdcli(mini_db, line) == Resolution("configure router static-routes route next-hop admin-state", None)


def test_resolve_first_key_may_be_named(mini_db):
    line = 'configure router router-name "Base" isis 0 admin-state enable'
    assert resolve_mdcli(mini_db, line) == Resolution("configure router isis admin-state", None)


def test_lookup_path_with_bad_token_falls_back_to_keywords(mini_db):
    hits = lookup_command(mini_db, "configure loopfree-alternate ti-lfa")
    assert hits and hits[0].schema_path != "configure"
    assert "ti-lfa" in hits[0].schema_path
