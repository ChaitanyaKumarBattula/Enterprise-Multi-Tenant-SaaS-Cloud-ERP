@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || (echo ERROR: Cannot enter project root. & pause & exit /b 1)
cls
:menu
echo.
echo ====================================================
echo ENTERPRISE MULTI-TENANT SaaS ERP
echo V18.4 - Engineering Console
echo ====================================================
echo 1 Fresh setup and start ERP
echo 2 Integrated System Validation
echo    [ Infrastructure ^| Tenants ^| Security ^| Employees ^| HR ]
echo    [ Workflows ^| CRM ^| Inventory ^| Finance ^| Procurement ^| Sales ]
echo    [ Projects and Tasks ^| Advanced Finance ^| Reporting ^| Security Audit ]
echo    [ End-to-end reconciliation ^| SaaS Owner Portal ^| Subscription Plans ]
echo.
echo 3 Launch ERP application
echo 4 Stop ERP containers (preserve data)
echo 5 Generate static knowledge base
echo 6 Verify static knowledge base
echo 7 Seed three synthetic demo companies
echo 8 Diagnostics and save report
echo 9 Repair Redis authentication and verify worker
echo 11 Upgrade existing ERP to V18.4 and seed demo companies
echo 0 Exit
echo ====================================================
set "OPT="
set /p "OPT=Select option: "
if "%OPT%"=="11" (call :upgrade_v18_4 & goto result)
if "%OPT%"=="0" exit /b 0
if "%OPT%"=="1" (call :setup & goto result)
if "%OPT%"=="2" (call :validate & goto result)
if "%OPT%"=="3" (start "" http://127.0.0.1:8000/ & goto menu)
if "%OPT%"=="4" (call :stop & goto result)
if "%OPT%"=="5" (py -3.12 CODES\Generate_Knowledge_Base.py --mode static & goto result)
if "%OPT%"=="6" (py -3.12 CODES\Verify_Knowledge_Base.py & goto result)
if "%OPT%"=="9" (call :repair_redis & goto result)
if "%OPT%"=="8" (call :diagnostics & goto result)
if "%OPT%"=="7" (call :seed_demo & goto result)
pause
goto menu
:result
if errorlevel 1 (echo RED - operation failed or blocked) else (echo GREEN - selected operation completed)
pause
goto menu

:setup
call :docker_check || exit /b 1
if not exist .venv\Scripts\python.exe (
 py -3.12 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe CODES\setup_local.py || exit /b 1
if not exist evidence (
 mkdir evidence || exit /b 1
)
if not exist .git (
 git init || exit /b 1
)
if not exist locks\dev.txt (
 docker run --rm -v "%CD%:/work" -w /work python:3.12-slim-bookworm sh -c "pip install pip-tools && pip-compile --generate-hashes -o locks/base.txt requirements/base.in && pip-compile --generate-hashes -c locks/base.txt -o locks/dev.txt requirements/dev.in" || exit /b 1
)
docker compose config --quiet || exit /b 1
docker compose pull db redis || exit /b 1
docker compose build || exit /b 1
docker compose up -d --wait db || exit /b 1
docker compose up -d --wait --force-recreate --no-deps redis || exit /b 1
docker compose run --rm migrate || exit /b 1
rem Grant only read access to migration history; no schema ownership or DDL.
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d p06_erp -c "GRANT SELECT ON TABLE public.django_migrations TO p06_runtime;" || exit /b 1
docker compose up -d --force-recreate --no-deps web worker || exit /b 1
call :redis_probe || exit /b 1
rem Confirm actual HTTP readiness before reporting GREEN.
call :wait_web || exit /b 1
docker compose exec -T web python manage.py showmigrations --plan || exit /b 1
call :wait_worker || exit /b 1
call :seed_demo || exit /b 1
exit /b 0

:repair_redis
if not exist evidence mkdir evidence
if not exist evidence (
 echo ERROR: Cannot create evidence directory.
 exit /b 1
)
call :repair_steps > evidence\redis_repair.txt 2>&1
set "REPAIR_RC=%errorlevel%"
type evidence\redis_repair.txt
echo Repair report: evidence\redis_repair.txt
exit /b %REPAIR_RC%

:repair_steps
call :docker_check || exit /b 1
echo [1/6] Checking project directory and Python 3.12
if not exist compose.yaml (
 echo ERROR: compose.yaml missing from project root.
 exit /b 1
)
if not exist CODES\setup_local.py (
 echo ERROR: CODES\setup_local.py missing.
 exit /b 1
)
py -3.12 --version || exit /b 1
echo [2/6] Preparing existing local credentials without rotation
py -3.12 CODES\setup_local.py || exit /b 1
echo [3/6] Validating Compose configuration
docker compose config --quiet || exit /b 1
echo [4/6] Recreating Redis and clients, preserving named volumes
docker compose up -d --wait --force-recreate --no-deps redis || exit /b 1
docker compose up -d --force-recreate --no-deps web worker || exit /b 1
echo [5/6] Checking authenticated broker and result backend
call :redis_probe || exit /b 1
echo [6/6] Checking web and Celery readiness
call :wait_web || exit /b 1
call :wait_worker || exit /b 1
exit /b 0

:redis_probe
docker compose exec -T worker python -c "import redis; from django.conf import settings; assert redis.Redis.from_url(settings.CELERY_BROKER_URL).ping(); assert redis.Redis.from_url(settings.CELERY_RESULT_BACKEND).ping(); print('Redis broker and result backend authentication PASS')" || exit /b 1
exit /b 0

:wait_worker
for /l %%N in (1,1,6) do (
 docker compose exec -T worker celery -A config inspect ping --timeout=5 && exit /b 0
 timeout /t 2 /nobreak >nul
)
echo Celery worker not responding. Run option 8.
exit /b 1

:validate
call :docker_check || exit /b 1
if not exist evidence (
 mkdir evidence || exit /b 1
)
echo Running cumulative V01-V18.4 checks. Output is saved to evidence\foundation_validation.txt.
echo Each module is checked in sequence. Do not start another validation.
call :checks > evidence\foundation_validation.txt 2>&1
set "RC=%errorlevel%"
type evidence\foundation_validation.txt
echo.
echo Validation report: evidence\foundation_validation.txt
echo Validation exit code: %RC%
exit /b %RC%
:checks
docker compose ps || exit /b 1
docker compose exec -T web python --version || exit /b 1
docker compose exec -T web python -m django --version || exit /b 1
docker compose exec -T web python -m pip check || exit /b 1
docker compose exec -T web python manage.py check || exit /b 1
rem Rebuild only the tools image so validation uses the current probe.
docker compose build tools || exit /b 1
docker compose run --rm --no-deps tools python manage.py makemigrations --check --dry-run || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.runtime_probe || exit /b 1
docker compose run --rm --no-deps tools pytest -q || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.beat_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.tenant_probe || exit /b 1
docker compose exec -T web python -m CODES.tenant_web_probe || exit /b 1
docker compose exec -T web python -m CODES.security_web_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.security_lifecycle_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.employee_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.hr_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.workflow_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.crm_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.inventory_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.finance_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.procurement_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.sales_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.project_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.advanced_finance_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.reporting_probe || exit /b 1
docker compose exec -T web python -m CODES.audit_completion_probe || exit /b 1
docker compose exec -T web python -m CODES.owner_portal_probe || exit /b 1
docker compose exec -T web python -m CODES.owner_onboarding_probe || exit /b 1
docker compose exec -T web python -m CODES.owner_controls_probe || exit /b 1
docker compose run --rm --no-deps tools python -m CODES.owner_controls_http_probe || exit /b 1
docker compose exec -T web python -m CODES.owner_audit_probe || exit /b 1
docker compose exec -T web python -m CODES.subscription_plan_probe || exit /b 1
docker compose exec -T web python -m CODES.subscription_invoice_probe || exit /b 1
docker compose exec -T web python -m CODES.subscription_renewal_probe || exit /b 1
docker compose exec -T web python -m CODES.billing_history_probe || exit /b 1
echo V01-V18.4 cumulative validation completed successfully.
exit /b 0

:stop
call :docker_check || exit /b 1
docker compose stop
exit /b %errorlevel%

:docker_check
setlocal EnableExtensions
where docker.exe >nul 2>&1
if errorlevel 1 (
    echo Docker CLI not found on PATH.
    exit /b 1
)
set "ERP_DOCKER_OS="
for /f "delims=" %%I in ('docker.exe info --format "{{.OSType}}"') do set "ERP_DOCKER_OS=%%I"
if /i "%ERP_DOCKER_OS%"=="linux" (
    echo Docker Linux engine verified.
    exit /b 0
)
echo Docker Linux engine could not be verified. Detected OS: [%ERP_DOCKER_OS%]
echo Run docker info to inspect the engine, and retry.
exit /b 1

:diagnostics
call :docker_check || exit /b 1
if not exist evidence mkdir evidence
(
 echo ==== Container status ====
 docker compose ps -a
 echo ==== Web logs ====
 docker compose logs --tail=100 web
 echo ==== Worker logs ====
 docker compose logs --tail=50 worker
 echo ==== Redis authentication from worker ====
 call :redis_probe
 echo ==== Redis logs ====
 docker compose logs --tail=30 redis
 echo ==== Migration history access ====
 docker compose exec -T db psql -X -U postgres -d p06_erp -c "SELECT has_table_privilege('p06_runtime','public.django_migrations','SELECT') AS runtime_can_read_migrations;"
) > evidence\diagnostics.txt 2>&1
type evidence\diagnostics.txt
echo Diagnostic report saved to evidence\diagnostics.txt
exit /b 0

:wait_web
for /l %%N in (1,1,30) do (
 py -3.12 -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/health/',timeout=2); assert r.status==200" >nul 2>&1 && exit /b 0
 timeout /t 2 /nobreak >nul
)
echo Web health check failed. Run option 8.
exit /b 1


:seed_demo
call :docker_check || exit /b 1
docker compose run --rm --no-deps migrate python manage.py tenant_operator seed-demo || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_employees || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_hr || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_workflows || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_crm || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_inventory || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_finance || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_procurement || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_sales || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_projects || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_advanced_finance || exit /b 1
docker compose run --rm --no-deps migrate python manage.py seed_platform_owner || exit /b 1
exit /b 0

:upgrade_v18_4
call :docker_check || exit /b 1
if not exist evidence mkdir evidence
if not exist evidence exit /b 1
call :upgrade_steps > evidence\v18_4_upgrade.txt 2>&1
set "UPGRADE_RC=%errorlevel%"
type evidence\v18_4_upgrade.txt
echo Report: evidence\v18_4_upgrade.txt
exit /b %UPGRADE_RC%

:upgrade_steps
if not exist .env (
 echo Existing environment missing. Use option 1 instead.
 exit /b 1
)
if not exist apps\core\migrations\0021_billing_history.py (
 echo V18.4 security files missing. Extract the patch into the ERP root.
 exit /b 1
)
rem Preserve existing volumes, credentials and unrelated containers.
docker compose config --quiet || exit /b 1
docker compose build migrate web worker tools || exit /b 1
docker compose run --rm --no-deps migrate || exit /b 1
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d p06_erp -c "GRANT SELECT ON TABLE public.django_migrations TO p06_runtime;" || exit /b 1
docker compose up -d --force-recreate --no-deps web worker || exit /b 1
call :wait_web || exit /b 1
call :wait_worker || exit /b 1
call :seed_demo || exit /b 1
echo V18.4 upgrade and synthetic tenant provisioning completed.
exit /b 0
