# Troubleshooting

## V01: Django web exits with permission denied for django_migrations
Observed on owner Windows Docker runtime. Migration succeeded as p06_migrator, but p06_runtime lacked SELECT on migration history. Option 1 now grants only SELECT on public.django_migrations after migration, on fresh and existing volumes. It then waits for HTTP health, checks migration history and pings the worker. No native PostgreSQL changes or data deletion. Other runtime table permissions, RLS and full acceptance remain pending. Option 8 captures container status, web/worker logs and the migration privilege check in evidence/diagnostics.txt. Review logs before sharing. Fix not yet runtime-tested.

## Redis authentication failure (Repair 2)
Observed: web health HTTP 200, migration read access true, worker repeatedly rejected by Redis. Redis container predates worker; stale container credential configuration is suspected, not proven. Option 9 recreates Redis and its clients without deleting volumes or rotating credentials and checks authenticated broker/backend connectivity and worker ping. If it fails, run option 8 and inspect diagnostics. Windows runtime verification pending.

## Repair 3: Option 9 exits immediately after Docker verification
Observed on owner PC. Previous launcher had a silent exit if .venv/Scripts/python.exe did not exist; actual condition on owner PC not verified. Option 9 now uses host py -3.12, checks required files, and captures all step output in evidence/redis_repair.txt. No database resets or credential rotation. If RED, review the report before further changes.

## Repair 4 — Celery validation
- Validation log showed default AMQP transport despite successful Redis authentication. Explicitly initialise Django and use the configured ERP Celery app to send the registered addition task. Assert Redis transport and actual result. Rebuild tools before validation; run one-off tools with --no-deps to avoid recreating healthy database and Redis services. Windows runtime verification pending.

## Repair 5 — pytest cache warning
The non-root tools container could not create /app/.pytest_cache. Set cache_dir in pytest.ini to /tmp/erp-pytest-cache. Option 2 rebuilds tools and reruns tests. No permissions relaxed. Runtime verification pending.

### Beat validation boundary
The old `celery beat --help` only verified CLI availability. Option 2 now runs an isolated scheduler with a temporary schedule database and checks the actual worker result. It terminates the temporary scheduler even on failure; no permanent schedule or database reset is required.

## V04 repeated submission
Observed: employee_probe.py line 55 assertion failed after first successful submission. Likely cause: PostgreSQL SELECT FOR UPDATE applies draft-only UPDATE RLS, hiding a submitted row even when readable. Repair: inspect status before locking; re-read on lock miss; keep tenant and draft-only write policies unchanged. Run Option 11 to rebuild web, then Option 2. Actual HTTP status and repair runtime remain unverified.

## V11 sales customer provisioning
Observed: Customer must start in draft (erp_crm_initial). Correct seed_sales and sales_probe to insert DRAFT then update ACTIVE; existing demo records are not reactivated. No migration or trigger changes. Merge patch, rerun Option 11 then Option 2. Runtime pending.
