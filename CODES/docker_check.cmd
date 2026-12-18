@echo off
docker info --format "{{.OSType}}" 2>nul | findstr /x linux >nul
if errorlevel 1 (
 echo Start Docker Desktop, wait until the Linux engine is running, then retry.
 exit /b 1
)
exit /b 0
