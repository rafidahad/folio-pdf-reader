@echo off
rem Launch Folio from this folder, optionally opening a PDF.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Run install.ps1 from the Folio folder first. 1>&2
    exit /b 1
)
if "%~1"=="" (
    start "" ".venv\Scripts\pythonw.exe" folio.pyw
) else (
    start "" ".venv\Scripts\pythonw.exe" folio.pyw "%~f1"
)
