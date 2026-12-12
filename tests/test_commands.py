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
