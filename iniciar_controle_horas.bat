@echo off
cd /d "C:\Users\tg186031\Downloads\VSStudio\LancamentoHoras"
call .venv\Scripts\activate.bat
rem Abre o navegador apontando para a aplicação Flask
start "" http://127.0.0.1:5000/
python app.py
pause
