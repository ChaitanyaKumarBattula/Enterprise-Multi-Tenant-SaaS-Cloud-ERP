# Changelog

## V01 foundation repair 1
- Consolidated CMD launcher.
- Added migration history read permission and startup checks.
- Added diagnostics option and troubleshooting record.
- Runtime confirmation pending.

## Repair 2
- Recreate Redis and its clients using existing secret files; preserve named volumes. Add option 9 and authenticated broker/backend probe plus bounded worker readiness retries.

## Repair 3
- Remove unnecessary virtual-environment dependency from option 9; invoke the already verified host Python 3.12 directly.
- Add explicit step labels and capture stdout/stderr in evidence/redis_repair.txt. Redis authentication resolution remains unverified.

## Repair 4 — Celery validation
- Validation log showed default AMQP transport despite successful Redis authentication. Explicitly initialise Django and use the configured ERP Celery app to send the registered addition task. Assert Redis transport and actual result. Rebuild tools before validation; run one-off tools with --no-deps to avoid recreating healthy database and Redis services. Windows runtime verification pending.

## Repair 5 — pytest cache
- Redirect pytest cache to /tmp/erp-pytest-cache; retain non-root container execution. Owner validation previously confirmed 3 tests and actual Celery task execution. Cache fix runtime verification pending.

## Repair 6 — scheduled task validation
- Owner evidence confirms pytest cache warning eliminated, three tests passed, Redis and direct Celery task passed.
- Replace Beat CLI help check with bounded isolated scheduler smoke test; verify a real scheduled task result through existing worker. Target runtime test pending.

## Batch 1 environment/security audit
- Owner confirmed personal non-commercial use; E03 eligibility is owner-declared.
- Option 10 captures host venv, lock hash structure, image identities, Git exclusion, Kubernetes status and package audit. Repeat-build and vulnerability dispositions remain pending.
- Owner evidence confirmed direct and scheduled Celery task tests and three tests without warnings.

## V02 initial candidate
- Owner authorised accelerated S02 development without V01 lock; deferred controls remain open.
- Add non-destructive tenant migration, operator registration/review/provisioning/lifecycle, scoped read-only workspace, login/logout, PostgreSQL RLS, synthetic company fixtures and validation probes.
- Single launcher Option 11 upgrades existing installation; Option 2 validates foundation and tenant controls; Option 7 explicitly seeds demo companies.
- No original M01 requirement wording reconstructed or acceptance claimed. Runtime pending.

## V03 initial security candidate
- V02 Owner runtime evidence: migration/provisioning, all foundation tests, tenant isolation, cross-tenant FK denial, CSRF, login/switch/logout passed. Lifecycle rollback-only test passed. S02 partial, not locked.
- Added membership roles, scoped audit, account session epoch, local session/frame settings and security probes; S03 runtime verification pending. No full S03 or M12 acceptance claimed.

## V04 candidate
- Employee registration/draft edit/submission, directory, immutable registration events, composite tenant foreign keys and admin-only runtime RLS.
- Login password eye toggle.
- Owner V03 upgrade and validation reports passed; V04 runtime pending.

## V04 repair 1
- Owner upgrade successful; foundation and V02–V03 regressions passed. Repeated employee submission expected 403 but assertion failed; actual status not recorded.
- Read non-draft employee before requesting a draft-only row lock, preserve RLS, and log actual response status on failure. Runtime confirmation pending.

## V05 initial candidate
- Leave administration, reservations and ledger; responsive filter bar. V04 owner regression passed; V05 runtime pending.

## V06 — Workflow and approval candidate
V05 runtime report verified (leave ledger, reservations, role and tenant denials); manual HR login reported. Add M10 versioned standalone workflow requests, independent approvals, revision guard, rejection/withdrawal, RLS and automatic history; seed checker accounts. Existing HR remains separate. S06 is partial; runtime and remaining requirements pending.

## V07 candidate
V06 owner validation passed. Added initial CRM customer, lead and opportunity pipeline, tenant policies, demo seed and HTTP regression probe. Quotation and sales integration deferred.

## V08 candidate
V07 owner validation passed. Added inventory items, balance and immutable movement ledger, atomic posting trigger, seed and HTTP/SQL probe. Financial valuation deferred.

## V09 candidate
Added finance accounts, two-account balanced journals, trial balance, tenant RLS and runtime probe. V08 runtime verified. V09 runtime pending.

## V10 candidate
Supplier registry, purchase orders, independent decision and atomic inventory receipt, RLS and runtime probe. V09 runtime verified. V10 runtime pending.

## V11 — Sales candidate
- V10 runtime validation confirmed by Owner. Add active-customer sales orders, independent approval, inventory dispatch, protected history and regression probe.
- Runtime pending; quotation, stock reservation, invoice and financial integration deferred.

## V11 repair 1
- Owner upgrade log confirms migration 0011 succeeded; sales seed failed CRM draft-only insert trigger. Create new demo customers in DRAFT and activate by permitted transition; preserve existing customers. Apply same sequence to both disposable sales probe customers. Runtime pending.


## V12 candidate — Projects and Tasks
Project registration, employee assignment, task deadlines and lifecycle, progress and history. Integrated validation menu grouped across lines. See docs/S12_CANDIDATE.md; runtime pending.

## V13 candidate
Monthly accounting periods and closures, multi-line immutable journals and exact reversals, combined trial balance, order-linked AR/AP invoice postings and associated runtime probe. V12 runtime report passed. V13 runtime pending.

### V14 reporting candidate
Tenant-admin read-only dashboard and CSV, with integrated reporting probe. V13 runtime confirmed by owner; V14 runtime pending. See docs/S14_CANDIDATE.md.

### V15 security and audit candidate
V14 runtime confirmed. Searchable paginated security events, bounded safe CSV export, browser privacy headers and cumulative audit probe. Runtime pending; see docs/S15_CANDIDATE.md.

### V16 consolidated integration candidate
V15 runtime validated by Owner. Extend the advanced finance HTTP probe with end-to-end purchase receipt, sales dispatch, source invoice, stock and management CSV reconciliation, including report access restrictions. No schema or production business logic change. V16 runtime pending.

## V17.1 candidate
Restricted read-only SaaS owner directory, dedicated local owner account, narrow metadata function and audit append, runtime probe. Target validation pending.
