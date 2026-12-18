@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem V19 portable AWS deployment launcher. The path is resolved from this file,
rem not from the current directory or a hardcoded project name.
cd /d "%~dp0" || (echo RED - Cannot open Terraform directory.& exit /b 1)
rem One interactive entry point. Python handles JSON, subprocess exit codes,
rem secure stdin, validation and timestamped evidence without fragile CMD parsing.
rem Usage: Deploy_AWS.cmd [deploy^|plan^|verify^|destroy^|credentials^|tunnel]
rem The default mode asks for deployment consent. No auto-approve is used without
rem explicit saved-plan approval. Destroy is separately confirmed.
where py.exe >nul 2>&1 || (echo RED - Python launcher not found. Install Python 3.12.& exit /b 1)
py -3.12 -u "%~dp0cloud_deploy.py" %*
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" (echo GREEN - Requested operation completed.) else (echo RED - Requested operation failed, was blocked, or was cancelled.)
exit /b %RC%
