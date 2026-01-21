@echo off
setlocal
cd /d "%~dp0"

echo Iniciando servidor Flask local (LancamentoHoras)...
echo Certifique-se de extrair todo o .zip antes de executar este arquivo.

REM Abre o navegador apontando para a aplicacao
start "" "http://127.0.0.1:5000/"

REM Usa o Python da pasta .venv incluida no pacote
"%~dp0.venv\Scripts\python.exe" app.py

endlocal
