from release.canary import Window, analyze
from release.health import evaluate
from release.migrations import check

BASE = Window(10000, 20, 120)


def test_promote_hold_rollback():
    assert analyze(BASE, Window(1000, 2, 130))[0] == "promote"
    assert analyze(BASE, Window(100, 0, 100))[0] == "hold"
    assert analyze(BASE, Window(1000, 30, 130))[0] == "rollback"
    assert analyze(BASE, Window(1000, 2, 200))[0] == "rollback"
    assert analyze(BASE, Window(1000, 500, 900), warmup=True)[0] == "hold"


def test_destructive_migrations_blocked_until_contract_release():
    assert check("ALTER TABLE t DROP COLUMN legacy_id;")
    assert check("ALTER TABLE t RENAME COLUMN a TO b;")
    assert check("ALTER TABLE t ADD COLUMN c int NOT NULL;")
    assert check("ALTER TABLE t ADD COLUMN c int NOT NULL DEFAULT 0;") == []
    assert check("ALTER TABLE t ADD COLUMN c int;") == []
    assert check("ALTER TABLE t DROP COLUMN legacy_id;", contract_release=True) == []


def test_slow_dependency_does_not_trigger_rollback():
    r = evaluate({"process": True, "db": False}, shallow={"process"})
    assert r == {"serve_traffic": True, "degraded_dependencies": ["db"], "rollback": False}
    assert evaluate({"process": False}, {"process"})["rollback"]
