@echo off
cd /d "%~dp0"
py -m pip install flask pyinstaller || goto fail
py -m PyInstaller --onefile --name SmartShop --add-data "static;static" --add-data "schema.sql;." app.py || goto fail
echo Done. Your program is dist\SmartShop.exe
pause
exit /b
:fail
echo Build failed. Copy the messages above and send them for help.
pause
