@echo off
rem Abre el tablero del Centro sin instalar el plugin (doble clic).
setlocal
set "APP=%~dp0plugins\centro\app\servidor.py"
set "DATOS=%USERPROFILE%\.centro-claude"
if not exist "%DATOS%" mkdir "%DATOS%"
where pyw >nul 2>&1 && (start "" pyw -3 "%APP%" --datos "%DATOS%" & exit /b)
where pythonw >nul 2>&1 && (start "" pythonw "%APP%" --datos "%DATOS%" & exit /b)
echo Hace falta Python 3.9 o mas nuevo: https://www.python.org/downloads/
pause
