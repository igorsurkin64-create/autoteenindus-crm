@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Uuendame programmi GitHubist (andmebaas jääb alles)...
git pull --ff-only
if errorlevel 1 (
    echo.
    echo Viga uuendamisel! Kontrolli internetiühendust või Git seadeid.
) else (
    echo.
    echo Valmis! Võite programmi käivitada failist start.bat
)
pause
