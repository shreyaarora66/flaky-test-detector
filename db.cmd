@echo off
rem Control the local Postgres. Run "db" on its own for the commands.
setlocal
set "PG=%USERPROFILE%\postgres-portable"
set "BIN=%PG%\pgsql\bin"
set "PSQL="%BIN%\psql" -h localhost -U postgres -v ON_ERROR_STOP=1"
if "%~1"=="start" goto start
if "%~1"=="stop" goto stop
if "%~1"=="status" goto status
if "%~1"=="setup" goto setup
if "%~1"=="shell" goto shell
echo Usage: db start ^| stop ^| status ^| setup ^| shell
exit /b 1

:start
"%BIN%\pg_ctl" -D "%PG%\data" -l "%PG%\server.log" -w start
exit /b

:stop
"%BIN%\pg_ctl" -D "%PG%\data" -m fast -w stop
exit /b

:status
"%BIN%\pg_ctl" -D "%PG%\data" status
exit /b

:setup
rem Create the database only if it doesn't exist yet.
%PSQL% -tAc "SELECT 1 FROM pg_database WHERE datname = 'flaky'" | findstr 1 >nul || "%BIN%\createdb" -h localhost -U postgres flaky || exit /b 1
%PSQL% -q -1 -d flaky -f "%~dp0schema.sql"
exit /b

:shell
%PSQL% -d flaky
exit /b
