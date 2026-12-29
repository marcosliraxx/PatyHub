@echo off
setlocal
cd /d "%~dp0"
echo A opcao instala Playwright e baixa Chromium para navegacao assistida.
echo Pode usar internet e espaco em disco. Nao altera seu navegador pessoal.
choice /M "Deseja instalar agora"
if errorlevel 2 exit /b 0
where py >nul 2>nul
if %errorlevel% == 0 (
  py -3 -m pip install playwright
  if errorlevel 1 goto falha
  py -3 -m playwright install chromium
  if errorlevel 1 goto falha
  goto sucesso
)
python -m pip install playwright
if errorlevel 1 goto falha
python -m playwright install chromium
if errorlevel 1 goto falha
:sucesso
echo Instalacao concluida. Reinicie a Central.
pause
exit /b 0
:falha
echo A instalacao nao foi concluida. Confira Python e conexao.
pause
exit /b 1
