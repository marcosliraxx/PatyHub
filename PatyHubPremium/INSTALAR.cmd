@echo off
setlocal
cd /d "%~dp0"
echo Abrindo instalador PatyHub Premium...
echo A politica de execucao desta instancia do PowerShell e temporaria; nao altera o Windows.
powershell.exe -NoProfile -NoLogo -STA -ExecutionPolicy Bypass -File "%~dp0Instalador.ps1"
set "INSTALL_EXIT=%errorlevel%"
if not "%INSTALL_EXIT%"=="0" (
  echo O instalador encerrou com erro. Consulte a janela e o log indicado.
  pause
)
exit /b %INSTALL_EXIT%
