@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  GitHub Trending Widget - Build EXE
echo ============================================
echo.

:: Check if PyInstaller is installed
pip show pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Installing PyInstaller...
    pip install pyinstaller
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install PyInstaller.
        pause
        exit /b 1
    )
)

:: Check if PySide6 is installed
pip show PySide6 >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Installing PySide6...
    pip install PySide6
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install PySide6.
        pause
        exit /b 1
    )
)

echo [INFO] Building executable...
echo.

:: Clean previous builds
if exist "build" rmdir /s /q "build"
if exist "dist"  rmdir /s /q "dist"
if exist "*.spec" del /q "*.spec"

:: Build with PyInstaller
pyinstaller ^
    --onefile ^
    --noconsole ^
    --name "GitHubTrendingWidget" ^
    --clean ^
    "github_trending_widget.py"

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Build failed.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build complete!
echo  EXE location: dist\GitHubTrendingWidget.exe
echo ============================================
echo.

:: Ask to run
set /p RUN="Run the exe now? (y/n): "
if /i "%RUN%"=="y" (
    start "" "dist\GitHubTrendingWidget.exe"
)

pause
