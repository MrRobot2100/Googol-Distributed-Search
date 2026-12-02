@echo off
REM Arranca componentes do Googol, cada um na sua janela (com a .venv ativa e dentro de src).
REM Uso, na raiz do repositorio:
REM   arrancar.bat                      tudo: fila b1 b2 gateway downloader cliente
REM   arrancar.bat fila b1 gateway      so os indicados (ex.: num dos PCs, na defesa)
REM Para usar outro config (2 PCs), antes:  set GOOGOL_CONFIG=%CD%\config.2pcs.json
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo Falta a .venv. Ver o README, seccao "Instalar".
  exit /b 1
)
call .venv\Scripts\activate.bat
if not exist "src\googol_pb2.py" call gen-proto.bat
set "COMPONENTES=%*"
if "%COMPONENTES%"=="" set "COMPONENTES=fila b1 b2 gateway downloader cliente web"
for %%c in (%COMPONENTES%) do call :arranca %%c
exit /b 0

:arranca
set "CMD="
if /i "%~1"=="fila"       set "CMD=python -m queue_server"
if /i "%~1"=="b1"         set "CMD=python -m barrel --id b1"
if /i "%~1"=="b2"         set "CMD=python -m barrel --id b2"
if /i "%~1"=="b3"         set "CMD=python -m barrel --id b3"
if /i "%~1"=="gateway"    set "CMD=python -m gateway"
if /i "%~1"=="downloader" set "CMD=python -m downloader"
if /i "%~1"=="cliente"    set "CMD=python -m client"
if /i "%~1"=="web"        set "CMD=python -m web"
if not defined CMD (
  echo Componente desconhecido: %~1
  exit /b 0
)
start "Googol %~1" cmd /k "call .venv\Scripts\activate.bat && cd src && %CMD%"
timeout /t 2 /nobreak >nul
exit /b 0
