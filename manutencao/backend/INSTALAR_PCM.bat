@echo off
setlocal EnableExtensions
title PSTEC - Instalacao PCM
set "ROOT=C:\api-dados"
set "DEST=%ROOT%\pcm"
set "BASE=https://raw.githubusercontent.com/richardfinardi/pstec/main/manutencao/backend"

echo ===================================================
echo  PSTEC - PCM - Instalacao inicial
echo ===================================================
if not exist "%ROOT%\" (
  echo ERRO: Pasta %ROOT% nao encontrada.
  exit /b 1
)
if not exist "%DEST%\" mkdir "%DEST%"
if not exist "%DEST%\" exit /b 1

where python >nul 2>&1
if errorlevel 1 (
  echo ERRO: Python nao encontrado no PATH.
  exit /b 1
)
python -c "import fastapi, pydantic"
if errorlevel 1 (
  echo ERRO: Execute no ambiente Python utilizado pela API PSTEC.
  exit /b 1
)
python -c "import psycopg" >nul 2>&1
if errorlevel 1 (
  python -m pip install "psycopg[binary]>=3.1,<4"
  if errorlevel 1 exit /b 1
)
python -c "import psycopg; from psycopg.rows import dict_row"
if errorlevel 1 exit /b 1

for %%F in (pcm_backend.py cps_maquinas.sql cps_solicitacoes_pcm.sql cps_compras_pcm.sql) do (
  echo Baixando %%F ...
  curl.exe -fLsS "%BASE%/%%F" -o "%DEST%\%%F.tmp"
  if errorlevel 1 (
    echo ERRO no download de %%F.
    exit /b 1
  )
  move /Y "%DEST%\%%F.tmp" "%DEST%\%%F" >nul
  if errorlevel 1 exit /b 1
)
cd /d "%DEST%"
python -m py_compile pcm_backend.py
if errorlevel 1 exit /b 1

echo.
echo Configure o banco pstec_pcm e o primeiro gestor.
echo A senha digitada nao aparece na tela.
echo.
python pcm_backend.py setup
if errorlevel 1 (
  echo ERRO na configuracao PCM. Nenhum arquivo da API principal foi alterado.
  exit /b 1
)
echo.
echo ===================================================
echo PCM configurado. A API principal permanece intacta.
echo Proxima etapa: registrar o router PCM na API PSTEC.
echo ===================================================
exit /b 0
