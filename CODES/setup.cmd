@echo off
cd /d "%~dp0.."
call CODES\docker_check.cmd || exit /b 1
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv || exit /b 1
.venv\Scripts\python.exe CODES\setup_local.py || exit /b 1
if not exist evidence mkdir evidence
if not exist .git git init || exit /b 1
if not exist locks\dev.txt (
 docker run --rm -v "%CD%:/work" -w /work python:3.12-slim-bookworm sh -c "pip install pip-tools && pip-compile --generate-hashes -o locks/base.txt requirements/base.in && pip-compile --generate-hashes -c locks/base.txt -o locks/dev.txt requirements/dev.in" || exit /b 1
)
docker compose config --quiet || exit /b 1
docker compose pull db redis || exit /b 1
docker compose build || exit /b 1
docker compose up -d --wait db redis || exit /b 1
docker compose run --rm migrate || exit /b 1
docker compose up -d web worker || exit /b 1
exit /b 0
