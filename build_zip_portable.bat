@echo off
setlocal

REM Diretorio da aplicacao (esta pasta)
set "APP_DIR=%~dp0"
set "DIST_DIR=%APP_DIR%dist_zip"
set "TARGET_DIR=%DIST_DIR%\LancamentoHoras"

REM Limpa pasta de destino
if exist "%TARGET_DIR%" rmdir /S /Q "%TARGET_DIR%"
if not exist "%DIST_DIR%" mkdir "%DIST_DIR%"
mkdir "%TARGET_DIR%"

echo Copiando arquivos da aplicacao para pacote portable...

REM Arquivos Python e auxiliares principais
copy "%APP_DIR%app.py" "%TARGET_DIR%" >nul
if exist "%APP_DIR%main.py" copy "%APP_DIR%main.py" "%TARGET_DIR%" >nul
if exist "%APP_DIR%README.md" copy "%APP_DIR%README.md" "%TARGET_DIR%" >nul
if exist "%APP_DIR%requirements.txt" copy "%APP_DIR%requirements.txt" "%TARGET_DIR%" >nul

REM Script de inicializacao portable
copy "%APP_DIR%iniciar_controle_horas_portable.bat" "%TARGET_DIR%" >nul

REM Templates Flask
if exist "%APP_DIR%templates" (
    xcopy "%APP_DIR%templates" "%TARGET_DIR%\templates" /E /I /Y >nul
)

REM Banco de dados inicial (se existir); o usuario pode sobrescrever depois
if exist "%APP_DIR%horas.db" copy "%APP_DIR%horas.db" "%TARGET_DIR%" >nul

REM Pasta de uploads (vazia ou existente)
if exist "%APP_DIR%uploads" (
    xcopy "%APP_DIR%uploads" "%TARGET_DIR%\uploads" /E /I /Y >nul
) else (
    mkdir "%TARGET_DIR%\uploads"
)

REM Copia o ambiente virtual (.venv) para dentro do pacote
echo Copiando ambiente virtual (.venv) - isso pode demorar alguns instantes...
if exist "%APP_DIR%.venv" (
    xcopy "%APP_DIR%.venv" "%TARGET_DIR%\.venv" /E /I /Y >nul
) else (
    echo ATENCAO: pasta .venv nao encontrada. Crie o ambiente virtual e instale os requisitos antes de gerar o ZIP.
)

echo.
echo Compactando pacote em ZIP portable...

REM Usa PowerShell Compress-Archive para gerar o ZIP
set "ZIP_PATH=%DIST_DIR%\LancamentoHoras-portable.zip"
if exist "%ZIP_PATH%" del "%ZIP_PATH%"

powershell -NoLogo -NoProfile -Command "Compress-Archive -Path '%TARGET_DIR%\*' -DestinationPath '%ZIP_PATH%' -Force" 2>nul

if exist "%ZIP_PATH%" (
    echo Pacote gerado com sucesso em:
    echo   %ZIP_PATH%
) else (
    echo ERRO ao gerar o ZIP. Verifique se o PowerShell esta disponível.
)

endlocal
