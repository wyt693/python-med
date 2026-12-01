@echo off
chcp 65001 >nul
cd /d "%~dp0"
python cli.py train --data "%USERPROFILE%\Desktop\ddxplus-raw" --output models\diagnosis_model.json --max-depth 6 --min-leaf 20
if errorlevel 1 pause
