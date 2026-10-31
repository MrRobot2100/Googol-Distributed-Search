@echo off
REM Apaga os dados do Googol: indices dos Barrels (data\*.log) e a Fila (data\queue.json).
REM Parar TODOS os processos antes (Fila, Barrels, Gateway, Downloaders).
cd /d "%~dp0"
echo Isto apaga os indices dos Barrels (data\*.log) e a Fila (data\queue.json).
choice /m "Todos os processos estao parados e queres continuar"
if errorlevel 2 exit /b 0
del /q data\*.log 2>nul
del /q data\queue.json 2>nul
del /q data\queue.tmp 2>nul
echo Feito: Barrels e Fila vazios.
