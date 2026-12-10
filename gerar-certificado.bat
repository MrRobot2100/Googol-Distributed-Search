@echo off
REM Gera um certificado autoassinado para o servidor Web correr em HTTPS (Meta 2).
REM Cria certs\googol.key (chave privada) e certs\googol.crt (certificado), validos 1 ano,
REM para "localhost" e 127.0.0.1. A pasta certs\ nao vai para o git (a chave e privada).
REM Precisa do openssl: vem com o Git para Windows.
setlocal
cd /d "%~dp0"
set "OPENSSL=openssl"
where openssl >nul 2>nul || set "OPENSSL=C:\Program Files\Git\usr\bin\openssl.exe"
if not exist certs mkdir certs
"%OPENSSL%" req -x509 -newkey rsa:2048 -nodes -days 365 ^
  -keyout certs\googol.key -out certs\googol.crt ^
  -subj "/CN=localhost" ^
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
if errorlevel 1 (
  echo Falhou. Instalar o Git para Windows ^(traz o openssl^) ou correr o comando acima noutro sitio.
  exit /b 1
)
echo Certificado criado em certs\. Arrancar a web outra vez: passa a https://localhost:8000
