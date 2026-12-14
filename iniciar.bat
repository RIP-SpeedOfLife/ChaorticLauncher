@echo off
chcp 65001 >nul
title Chaortic Launcher
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3" && set "PYW=pyw -3"
if not defined PY (
  for /f "delims=" %%i in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PY (set "PY=python" & set "PYW=pythonw")
)

if not defined PY (
  echo O Python nao esta instalado. Vou instalar o Python 3.12 pelo winget...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  echo.
  echo Pronto! Feche esta janela e abra o iniciar.bat de novo.
  pause
  exit /b
)

if not exist "dados\.deps_ok2" (
  echo Instalando componentes da interface (so na primeira vez^)...
  %PY% -m pip install --upgrade --quiet -r requirements.txt || (echo Falha ao instalar. & pause & exit /b)
  if not exist dados mkdir dados
  echo ok> "dados\.deps_ok2"
)

start "" %PYW% main.py
