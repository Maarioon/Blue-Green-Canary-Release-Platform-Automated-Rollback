# Blue/Green & Canary Release Platform With Automated Rollback

Ship many times a day without fleet-wide outages: statistical canary analysis, expand/contract migration checks and health-check hygiene.

![Architecture](docs/architecture.svg)

## Problem

A new image, config or schema migration can introduce latency or leaks. Safe delivery needs a build scan, gradual traffic shift, telemetry-driven rollback, and migrations that tolerate old and new code running together.

## Architecture

- Images are built, pushed to ECR and scanned (Inspector/ECR scanning) before they can be deployed.
- ECS blue/green (or Argo Rollouts) shifts traffic through weighted target groups; CloudWatch/Prometheus metrics feed the canary analyzer.
- The analyzer compares canary vs baseline error rate and p95 latency and returns `promote`, `hold` or `rollback`.
- Schema changes must follow expand/contract; the migration checker rejects destructive statements that old tasks still depend on.
- Health checks must be shallow (no slow external dependencies) to avoid false rollbacks.

| Component | Role |
|---|---|
| `release/canary.py` | Canary vs baseline analysis with minimum sample sizes |
| `release/migrations.py` | Expand/contract checker for SQL migrations |
| `release/health.py` | Health endpoint evaluation: separates liveness from dependency checks |
| `terraform/` | ECR with scanning, rollback alarm, SNS |

## Operational challenges and how this design handles them

| Challenge | Approach |
|---|---|
| Backward-incompatible migrations | Checker blocks DROP/RENAME/NOT NULL-without-default in the same release as code that reads the column |
| Warm-up and drain | Analyzer ignores the first window after a shift; deregistration delay documented |
| Flaky health checks | Only the shallow endpoint gates traffic; deep checks alert but never roll back |

## Getting started

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

## How to prove it works

- `pytest` covers promote/hold/rollback decisions, migration rules and health classification.
- `terraform validate`.

## Layout

```
src dirs   release
terraform/  infrastructure
tests/      unit tests
```

## License

MIT
