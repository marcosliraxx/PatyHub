@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
title PatyHub Premium 1.1.0
set "PYEXE="
set "PYARGS="
if not exist "%~dp0app.py" goto incomplete
call :findpython
if defined PYEXE goto run
echo.
echo Python 3.11 ou superior nao encontrado.
echo [I] Instalar Python 3.12 oficial pelo winget (se disponivel)
echo [O] Abrir pagina oficial de download
echo [S] Sair
choice /C IOS /N /M "Escolha: "
if errorlevel 3 goto ending
if errorlevel 2 goto official
where winget.exe >nul 2>nul
if errorlevel 1 goto official
echo Instalacao no perfil atual. Leia as solicitacoes do instalador.
winget install --id Python.Python.3.12 --exact --source winget --scope user
if errorlevel 1 goto official
call :findpython
if defined PYEXE goto run
echo Python instalado ou aguardando atualizacao do ambiente. Feche e abra Iniciar.cmd novamente.
goto ending
:official
start "" "https://www.python.org/downloads/windows/"
echo Instale Python 3.11 ou superior e execute Iniciar.cmd novamente.
goto ending
:incomplete
echo ERRO: arquivos ausentes. Extraia o ZIP inteiro antes de abrir Iniciar.cmd.
goto ending
:run
echo Python compativel encontrado.
"%PYEXE%" %PYARGS% -u "%~dp0app.py" %*
set "EXITCODE=%errorlevel%"
if not "%EXITCODE%"=="0" echo Codigo de saida: %EXITCODE%.
goto ending
:findpython
where py.exe >nul 2>nul
if not errorlevel 1 call :probe py.exe "-3"
if defined PYEXE exit /b
for %%V in (315 314 313 312 311) do if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" call :probe "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" ""
if defined PYEXE exit /b
for %%V in (315 314 313 312 311) do if not defined PYEXE if exist "%ProgramFiles%\Python%%V\python.exe" call :probe "%ProgramFiles%\Python%%V\python.exe" ""
if defined PYEXE exit /b
where python.exe >nul 2>nul
if not errorlevel 1 call :probe python.exe ""
exit /b
:probe
"%~1" %~2 -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if errorlevel 1 exit /b
set "PYEXE=%~1"
set "PYARGS=%~2"
exit /b
:ending
echo.
echo Pressione qualquer tecla para fechar.
pause >nul
