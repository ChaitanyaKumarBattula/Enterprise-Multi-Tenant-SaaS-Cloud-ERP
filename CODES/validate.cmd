@echo off
cd /d "%~dp0.."
call CODES\docker_check.cmd || exit /b 1
if not exist evidence mkdir evidence
call :checks > evidence\foundation_validation.txt 2>&1
set "RC=%errorlevel%"
type evidence\foundation_validation.txt
exit /b %RC%
:checks
docker compose ps || exit /b 1
docker compose exec -T web python --version || exit /b 1
docker compose exec -T web python -m django --version || exit /b 1
docker compose exec -T web python -m pip check || exit /b 1
docker compose exec -T web python manage.py check || exit /b 1
docker compose run --rm tools python manage.py makemigrations --check --dry-run || exit /b 1
docker compose run --rm tools python -m CODES.runtime_probe || exit /b 1
docker compose run --rm tools pytest -q || exit /b 1
docker compose exec -T web celery beat --help || exit /b 1
exit /b 0
