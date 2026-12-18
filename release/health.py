"""Health evaluation: only shallow checks may gate traffic or trigger rollback."""
from __future__ import annotations


def evaluate(checks: dict[str, bool], shallow: set[str]) -> dict:
    gate_ok = all(v for k, v in checks.items() if k in shallow)
    degraded = [k for k, v in checks.items() if k not in shallow and not v]
    return {"serve_traffic": gate_ok, "degraded_dependencies": sorted(degraded), "rollback": not gate_ok}
