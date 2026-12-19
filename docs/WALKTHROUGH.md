# Hands-on walkthrough: release software so a bad version never reaches everyone

Three decisions make or break a release, and each is a small tested module here:

1. **Is the canary healthy compared to the current version?** (`release/canary.py`) promote, hold or roll back.
2. **Is it a real failure or just a dependency having a bad day?** (`release/health.py`) a health check that gates traffic only on *shallow* checks.
3. **Can old and new code share the database during the rollout?** (`release/migrations.py`) the expand/contract rule for schema changes.

The Terraform provides the image registry (immutable tags) and the alarms that watch the new ("green") version.

Time: about 75 minutes. Python 3.11+ locally; Terraform 1.6+ and a lab AWS account for the cloud part.

---

## The release model

```
blue  = the version users have now            green = the new version
canary: send a small share of traffic to green, compare green to blue
promote -> green takes everything     rollback -> blue keeps everything (nothing was lost)
```

During the rollout **both versions run against the same database**, which is why the migration rules matter.

---

## Step 1. Tests

```powershell
git clone https://github.com/Maarioon/Blue-Green-Canary-Release-Platform-Automated-Rollback.git
cd Blue-Green-Canary-Release-Platform-Automated-Rollback
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```

## Step 2. Canary analysis (`release/canary.py`)

`analyze(baseline, canary, min_requests=500, max_error_delta=0.005, max_latency_ratio=1.25, warmup=False)` compares the two `Window(requests, errors, p95_ms)` records and returns `(decision, reason)`:

1. **Warm-up** window: `hold`. A cold start always looks slow; do not judge it.
2. Fewer than **500** canary requests: `hold`. Not enough evidence.
3. Canary error rate more than **0.5 percentage points** above baseline: `rollback`. (It is a *delta against the baseline*, so a naturally noisy service is not punished for noise that blue also has.)
4. Canary p95 latency more than **1.25x** baseline: `rollback`.
5. Otherwise `promote`.

Real runs against a baseline of 10,000 requests, 20 errors (0.2 %), p95 120 ms:

| Canary (requests, errors, p95) | Decision |
|---|---|
| 1000, 3, 125 ms | `promote`: canary within thresholds |
| 100, 0, 100 ms | `hold`: not enough canary traffic |
| 1000, 20, 120 ms | `rollback`: error rate 2.000% vs baseline 0.200% |
| 1000, 10, 170 ms | `rollback`: error rate 1.000% vs baseline 0.200% (errors are checked first) |
| any, with `warmup=True` | `hold`: warm-up window ignored |

A latency-only regression (for example 1000 requests, 2 errors, p95 170 ms against 120 ms, a ratio of 1.42) fails the latency rule and rolls back with `p95 170ms vs baseline 120ms` (by the code's logic; the run above covered the error cases).

## Step 3. Shallow versus deep health (`release/health.py`)

A health endpoint that also checks the database, the cache and three partner APIs will fail the **whole fleet** when one dependency hiccups, and an automatic rollback or load balancer would then remove every healthy server: a self-inflicted outage. `evaluate(checks, shallow)` separates the two kinds:

- **Shallow** checks (the process is up and can serve) gate traffic and trigger rollback.
- **Deep** checks (dependencies) are only reported as `degraded_dependencies`.

Real runs:

```text
http ok; db and cache failing, shallow = {http}
  -> {'serve_traffic': True,  'degraded_dependencies': ['cache', 'db'], 'rollback': False}
http failing; shallow = {http}
  -> {'serve_traffic': False, 'degraded_dependencies': [], 'rollback': True}
```

So a database blip pages a human but does not cascade; a broken process is removed and rolled back. Give the ALB target group the shallow path and expose the deep one on a different path for dashboards.

## Step 4. Safe database changes (`release/migrations.py`)

If green's migration drops a column, **blue is still running and will crash on it**. The fix is the **expand/contract** pattern: *expand* (add new things, ship code that handles both), and only in a **later release**, *contract* (remove old things). `check(sql, contract_release=False)` flags statements that are unsafe to ship together with code:

| Statement | Result |
|---|---|
| `ADD COLUMN a text` | clean |
| `ADD COLUMN a int NOT NULL DEFAULT 0` | clean |
| `ADD COLUMN a int NOT NULL` | flagged: needs a DEFAULT for old code that does not supply it |
| `DROP COLUMN a` / `DROP TABLE x` | flagged: removes data old tasks may still read |
| `RENAME COLUMN a TO b` | flagged: add the new column, dual-write, then drop later |
| `ALTER COLUMN a SET NOT NULL` | flagged: fails for old code that omits it |

With `contract_release=True` (the deliberate clean-up release, after nothing old runs any more) the checker lets everything through. Run `check` in CI over new migration files.

## Step 5. The infrastructure (`terraform/main.tf`)

- `aws_ecr_repository.app` named `release-demo`: **immutable tags**, so a tag always means the same bytes (what you canaried is what you promote) and scan on push.
- `aws_sns_topic.release`: where release alerts go (add a subscription for your channel).
- Alarm `green-5xx-rate`: more than 10 target 5xx per minute for 2 minutes.
- Alarm `green-p95-latency`: p95 `TargetResponseTime` above 0.5 s for 3 minutes.

Both alarms publish to the topic. Wire them to your deployment tool (CodeDeploy, Argo Rollouts or a pipeline step that calls `analyze`) as the rollback trigger. The file does not create the load balancer or the blue/green services; it is the registry and the watch-dog.

```powershell
aws sso login
cd terraform
terraform init
terraform validate
terraform plan -out tfplan
```

## Step 6. Practise a release

1. Push image tag `v1`, then `v2` (a tag cannot be reused: that is the point).
2. Send 5 % of traffic to green; collect `Window` data for both versions for 10 minutes.
3. Feed both into `analyze` and act on the answer. Try a deliberately broken `v2` (return 500 on 3 % of requests) and watch it roll back.
4. Write a migration for `v2` and run `check` on it first.

## Exercises

1. Add a statistical test (a two-proportion z-test) to `analyze` so small differences on big traffic count and noise on small traffic does not.
2. Add an `auto_promote_after` step ladder (5, 25, 50, 100 %) using `analyze` at each step (see the legacy migration project's `ShiftController`).
3. Add `ADD INDEX` (non-concurrent, locks the table) to the migration rules.
4. Page only if the rollback itself fails.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `tag invalid: immutable` on push | Tag already exists | Use a new tag (commit SHA) |
| Canary always `hold` | Too little traffic | Lower `min_requests` or lengthen the window |
| Everything rolls back on a dependency blip | Deep checks gating traffic | Move them out of the gate (`shallow` set) |

## Clean up

Delete images, then `terraform destroy`.
