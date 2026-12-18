"""Canary analysis: compare canary against baseline."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Window:
    requests: int
    errors: int
    p95_ms: float


def analyze(baseline: Window, canary: Window, min_requests: int = 500, max_error_delta: float = 0.005,
            max_latency_ratio: float = 1.25, warmup: bool = False) -> tuple[str, str]:
    if warmup:
        return "hold", "warm-up window ignored"
    if canary.requests < min_requests:
        return "hold", "not enough canary traffic"
    b_rate = baseline.errors / max(1, baseline.requests)
    c_rate = canary.errors / canary.requests
    if c_rate - b_rate > max_error_delta:
        return "rollback", f"error rate {c_rate:.3%} vs baseline {b_rate:.3%}"
    if baseline.p95_ms > 0 and canary.p95_ms / baseline.p95_ms > max_latency_ratio:
        return "rollback", f"p95 {canary.p95_ms}ms vs baseline {baseline.p95_ms}ms"
    return "promote", "canary within thresholds"
