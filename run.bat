@echo off
cd /d "%~dp0"

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.11+
    pause
    exit /b 1
)

:: Check PySide6
python -c "import PySide6" >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Installing PySide6...
    pip install PySide6
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install PySide6
        pause
        exit /b 1
    )
)

start "" pythonw "%~dp0github_trending_widget.py"
