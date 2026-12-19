# Blue/Green & Canary Release Platform With Automated Rollback: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

Ship many times a day without fleet-wide outages: statistical canary analysis, expand/contract migration checks and health-check hygiene.

**The problem it solves.** A new image, config or schema migration can introduce latency or leaks. Safe delivery needs a build scan, gradual traffic shift, telemetry-driven rollback, and migrations that tolerate old and new code running together.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2 |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** The unit tests pass (3 tests on the last run). `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/Blue-Green-Canary-Release-Platform-Automated-Rollback.git
cd Blue-Green-Canary-Release-Platform-Automated-Rollback
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `release/__init__.py` | Package marker |
| `release/canary.py` | Canary analysis: compare canary against baseline. |
| `release/health.py` | Health evaluation: only shallow checks may gate traffic or trigger rollback. |
| `release/migrations.py` | Expand/contract checker. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/main.tf` | Terraform configuration (4 resources) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/__init__.py` | Package marker |
| `tests/test_core.py` | Unit tests (3 test functions) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install -r requirements-dev.txt
```
`requirements-dev.txt` lists exactly what is needed:

```text
pytest>=8
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
3 passed, 1 warning in 0.05s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. Images are built, pushed to ECR and scanned (Inspector/ECR scanning) before they can...

**What and why.** Images are built, pushed to ECR and scanned (Inspector/ECR scanning) before they can be deployed.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_ecr_repository` | `app` | Container image registry |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 1.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 2. ECS blue/green (or Argo Rollouts) shifts traffic through weighted target groups;...

**What and why.** ECS blue/green (or Argo Rollouts) shifts traffic through weighted target groups; CloudWatch/Prometheus metrics feed the canary analyzer.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_cloudwatch_metric_alarm` | `errors` | CloudWatch alarm on a metric |
| `aws_cloudwatch_metric_alarm` | `latency` | CloudWatch alarm on a metric |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 2.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 3. The analyzer compares canary vs baseline error rate and p95 latency and returns...

**What and why.** The analyzer compares canary vs baseline error rate and p95 latency and returns `promote`, `hold` or `rollback`.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 4. Schema changes must follow expand/contract; the migration checker rejects destructive...

**What and why.** Schema changes must follow expand/contract; the migration checker rejects destructive statements that old tasks still depend on.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 5. Health checks must be shallow (no slow external dependencies) to avoid false rollbacks.

**What and why.** Health checks must be shallow (no slow external dependencies) to avoid false rollbacks.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 6. Supporting files that wire the pieces together

**What and why.** Supporting files that wire the pieces together

**Files for this step:** `release/canary.py`, `release/health.py`, `release/migrations.py`

`release/canary.py` explained: Canary analysis: compare canary against baseline.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `Window` | class | `` | see source |
| `analyze` | def | `(baseline: Window, canary: Window, min_requests: int=500, max_error_delta: float=0.005, max_latency_ratio: flo` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `analyze` (line 14)
  - **Takes** `baseline` (`Window`), `canary` (`Window`), `min_requests` (`int`), `max_error_delta` (`float`), `max_latency_ratio` (`float`), `warmup` (`bool`)
  - **Decides on** `warmup`; `canary.requests < min_requests`; `c_rate - b_rate > max_error_delta`; `baseline.p95_ms > 0 and canary.p95_ms / baseline.p95_ms > max_latency_ratio`
  - **Returns** `('promote', 'canary within thresholds')`; `('hold', 'warm-up window ignored')`; `('hold', 'not enough canary traffic')`

<details>
<summary><code>release/canary.py</code> (26 lines) &mdash; click to read the full file</summary>

```python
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
```

</details>

`release/health.py` explained: Health evaluation: only shallow checks may gate traffic or trigger rollback.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `evaluate` | def | `(checks: dict[str, bool], shallow: set[str]) -> dict` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `evaluate` (line 5)
  - **Takes** `checks` (`dict[str, bool]`), `shallow` (`set[str]`)
  - **Calls** `all`
  - **Returns** `{'serve_traffic': gate_ok, 'degraded_dependencies': sorted(degraded), `

<details>
<summary><code>release/health.py</code> (8 lines) &mdash; click to read the full file</summary>

```python
"""Health evaluation: only shallow checks may gate traffic or trigger rollback."""
from __future__ import annotations


def evaluate(checks: dict[str, bool], shallow: set[str]) -> dict:
    gate_ok = all(v for k, v in checks.items() if k in shallow)
    degraded = [k for k, v in checks.items() if k not in shallow and not v]
    return {"serve_traffic": gate_ok, "degraded_dependencies": sorted(degraded), "rollback": not gate_ok}
```

</details>

`release/migrations.py` explained: Expand/contract checker. Destructive changes must ship in a later release than the code change.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `check` | def | `(sql: str, contract_release: bool=False) -> list[str]` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `check` (line 14)
  - **Takes** `sql` (`str`), `contract_release` (`bool`)
  - **Decides on** `contract_release`
  - **Calls** `search`
  - **Returns** `[msg for rx, msg in RULES if rx.search(sql)]`; `[]`

<details>
<summary><code>release/migrations.py</code> (17 lines) &mdash; click to read the full file</summary>

```python
"""Expand/contract checker. Destructive changes must ship in a later release than the code change."""
from __future__ import annotations

import re

RULES = [
    (re.compile(r"\bDROP\s+(TABLE|COLUMN)\b", re.I), "DROP removes data old tasks may still read; do it in the contract release"),
    (re.compile(r"\bRENAME\s+(COLUMN|TO)\b", re.I), "RENAME breaks old code; add the new column, dual-write, then drop the old one later"),
    (re.compile(r"\bALTER\s+COLUMN\s+\w+\s+SET\s+NOT\s+NULL\b", re.I), "SET NOT NULL fails for old code that omits the column"),
    (re.compile(r"\bADD\s+COLUMN\s+\w+\s+\w+(?:\([^)]*\))?\s+NOT\s+NULL(?!\s+DEFAULT)", re.I), "NOT NULL column needs a DEFAULT for old writers"),
]


def check(sql: str, contract_release: bool = False) -> list[str]:
    if contract_release:
        return []
    return [msg for rx, msg in RULES if rx.search(sql)]
```

</details>

**Checkpoint 6.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `main.tf`, `versions.tf`. Providers: aws.

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_ecr_repository` | `app` | Container image registry |
| `aws_sns_topic` | `release` | SNS topic for fan-out notifications |
| `aws_cloudwatch_metric_alarm` | `errors` | CloudWatch alarm on a metric |
| `aws_cloudwatch_metric_alarm` | `latency` | CloudWatch alarm on a metric |

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
# no variables to set
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/main.tf</code> (41 lines) &mdash; click to read the full file</summary>

```hcl
provider "aws" {
  region = "us-east-1"
}

resource "aws_ecr_repository" "app" {
  name                 = "release-demo"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_sns_topic" "release" {
  name = "release-alerts"
}

resource "aws_cloudwatch_metric_alarm" "errors" {
  alarm_name          = "green-5xx-rate"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HTTPCode_Target_5XX_Count"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 10
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.release.arn]
}

resource "aws_cloudwatch_metric_alarm" "latency" {
  alarm_name          = "green-p95-latency"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "TargetResponseTime"
  extended_statistic  = "p95"
  period              = 60
  evaluation_periods  = 3
  threshold           = 0.5
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.release.arn]
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (9 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_core.py` | `test_promote_hold_rollback` | Promote hold rollback. |
| `tests/test_core.py` | `test_destructive_migrations_blocked_until_contract_release` | Destructive migrations blocked until contract release. |
| `tests/test_core.py` | `test_slow_dependency_does_not_trigger_rollback` | Slow dependency does not trigger rollback. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

**Further checks suggested by the project:**

- `pytest` covers promote/hold/rollback decisions, migration rules and health classification.
- `terraform validate`.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (28 lines) &mdash; click to read the full file</summary>

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python -m pytest -q

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: 1.9.8 }
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false -input=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

### Design decisions you should understand before changing anything

| Challenge | Approach |
|---|---|
| Backward-incompatible migrations | Checker blocks DROP/RENAME/NOT NULL-without-default in the same release as code that reads the column |
| Warm-up and drain | Analyzer ignores the first window after a shift; deregistration delay documented |
| Flaky health checks | Only the shallow endpoint gates traffic; deep checks alert but never roll back |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [Argo CD and Argo Rollouts docs](https://argo-rollouts.readthedocs.io/)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

