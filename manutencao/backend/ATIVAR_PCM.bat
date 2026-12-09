@echo off
setlocal EnableExtensions
title PSTEC - Ativar router PCM
cd /d C:\api-dados
if errorlevel 1 exit /b 1
if not exist "pcm\pcm_backend.py" (
  echo ERRO: instale o PCM primeiro.
  exit /b 1
)
python -c "from pcm.pcm_backend import router, health; print(health())"
if errorlevel 1 (
  echo ERRO: falha no teste do banco ou importacao PCM. API intacta.
  exit /b 1
)
curl.exe -fLsS "https://raw.githubusercontent.com/richardfinardi/pstec/main/manutencao/backend/ativar_router_pcm.py" -o "pcm\ativar_router_pcm.py.tmp"
if errorlevel 1 exit /b 1
move /Y "pcm\ativar_router_pcm.py.tmp" "pcm\ativar_router_pcm.py" >nul
if errorlevel 1 exit /b 1
python "pcm\ativar_router_pcm.py"
if errorlevel 1 exit /b 1
echo.
echo Reinicie a API PSTEC pelo procedimento habitual.
exit /b 0
