@echo off
REM Gera o executável standalone da aplicação usando PyInstaller
cd /d "%~dp0"

call .venv\Scripts\activate.bat

REM Instale o pyinstaller uma vez, se ainda não estiver instalado:
REM   pip install pyinstaller

pyinstaller --onefile --noconsole --name "IniciarLancamentoHoras" --add-data "templates;templates" app.py

pause
