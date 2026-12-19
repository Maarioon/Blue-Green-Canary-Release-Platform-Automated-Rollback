# Blue/Green & Canary Release Platform With Automated Rollback

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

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

Full detail, with Windows and macOS/Linux commands, expected output and troubleshooting, is in the [step-by-step guide](docs/STEP-BY-STEP.md). The short version:

1. Install Git and Python 3.11+ (add Docker Desktop and Terraform if the guide's prerequisites list them).
2. Clone and enter the repo: `git clone https://github.com/Maarioon/Blue-Green-Canary-Release-Platform-Automated-Rollback.git` then `cd` into it.
3. Create and activate a virtual environment: `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS/Linux).
4. Install and test:

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

5. Continue with *Build and understand it, step by step* in the guide to run the stack, deploy and adapt it.

## How to prove it works

- `pytest` covers promote/hold/rollback decisions, migration rules and health classification.
- `terraform validate`.

## Layout

Every tracked file and what it is for (the step-by-step guide explains each one in depth):

| Path | What it is |
|---|---|
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `release/canary.py` | Canary analysis: compare canary against baseline. |
| `release/health.py` | Health evaluation: only shallow checks may gate traffic or trigger rollback. |
| `release/migrations.py` | Expand/contract checker. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/main.tf` | Terraform configuration (4 resources) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/test_core.py` | Unit tests (3 test functions) |

## License

MIT
