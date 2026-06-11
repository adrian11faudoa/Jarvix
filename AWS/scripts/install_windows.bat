@echo off
:: ══════════════════════════════════════════════════════════════
:: JARVIX — Windows Setup & Installation Script
:: Run as Administrator for best results
:: ══════════════════════════════════════════════════════════════

title JARVIX Installer
color 0B

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║           JARVIX AI ASSISTANT            ║
echo  ║         Windows Installation             ║
echo  ╚══════════════════════════════════════════╝
echo.

:: ── Check Python ──────────────────────────────────────────────
echo [1/8] Checking Python installation...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found!
    echo Please install Python 3.10+ from https://python.org
    echo Make sure to check "Add Python to PATH" during installation
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [OK] Python %PYVER% found

:: ── Check pip ─────────────────────────────────────────────────
echo [2/8] Checking pip...
pip --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pip not found. Installing...
    python -m ensurepip --upgrade
)
echo [OK] pip ready

:: ── Create virtual environment ────────────────────────────────
echo [3/8] Creating virtual environment...
if not exist "venv" (
    python -m venv venv
    echo [OK] Virtual environment created
) else (
    echo [OK] Virtual environment already exists
)

:: ── Activate venv ─────────────────────────────────────────────
call venv\Scripts\activate.bat
echo [OK] Virtual environment activated

:: ── Upgrade pip ───────────────────────────────────────────────
echo [4/8] Upgrading pip...
python -m pip install --upgrade pip setuptools wheel >nul 2>&1
echo [OK] pip upgraded

:: ── Install dependencies ──────────────────────────────────────
echo [5/8] Installing Python dependencies...
echo       This may take several minutes...
echo.
pip install -r requirements.txt
if errorlevel 1 (
    echo [WARNING] Some packages failed. Trying core packages only...
    pip install fastapi uvicorn websockets sqlalchemy aiosqlite pydantic pydantic-settings aiohttp loguru python-multipart aiofiles
)
echo [OK] Dependencies installed

:: ── Install Playwright browsers ───────────────────────────────
echo [6/8] Installing browser automation...
python -m playwright install chromium >nul 2>&1
echo [OK] Playwright ready

:: ── Create required directories ───────────────────────────────
echo [7/8] Creating directories...
if not exist "data\memory" mkdir "data\memory"
if not exist "data\models\whisper" mkdir "data\models\whisper"
if not exist "data\models\piper" mkdir "data\models\piper"
if not exist "data\documents" mkdir "data\documents"
if not exist "data\screenshots" mkdir "data\screenshots"
if not exist "data\logs" mkdir "data\logs"
if not exist "plugins" mkdir "plugins"
if not exist "agents" mkdir "agents"
if not exist "config" mkdir "config"
echo [OK] Directories created

:: ── Create .env file ──────────────────────────────────────────
echo [8/8] Creating configuration...
if not exist ".env" (
    (
        echo # JARVIX Configuration
        echo APP_NAME=JARVIX
        echo DEBUG=false
        echo HOST=127.0.0.1
        echo PORT=8765
        echo.
        echo # Ollama
        echo OLLAMA_BASE_URL=http://localhost:11434
        echo OLLAMA_DEFAULT_MODEL=llama3
        echo.
        echo # Voice
        echo WHISPER_MODEL=base
        echo WHISPER_DEVICE=auto
        echo TTS_ENGINE=piper
        echo WAKE_WORD=jarvix
        echo.
        echo # Security
        echo SECRET_KEY=change_this_to_a_random_string_in_production
    ) > .env
    echo [OK] Configuration file created (.env)
) else (
    echo [OK] Configuration file already exists
)

:: ── Check Ollama ──────────────────────────────────────────────
echo.
echo ════════════════════════════════════════════
echo Checking Ollama installation...
ollama --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo [!] Ollama not found. JARVIX requires Ollama for AI functionality.
    echo     Download from: https://ollama.ai
    echo     After installing, run: ollama pull llama3
    echo.
) else (
    echo [OK] Ollama is installed
    echo.
    echo Pulling default model (llama3)...
    echo This will download ~4.7GB. Press Ctrl+C to skip.
    ollama pull llama3
)

:: ── Done ──────────────────────────────────────────────────────
echo.
echo ════════════════════════════════════════════
echo  ✓  JARVIX Installation Complete!
echo ════════════════════════════════════════════
echo.
echo  To start JARVIX:
echo    Option 1: Double-click start_jarvix.bat
echo    Option 2: Run 'python main.py' in this directory
echo    Option 3: Run start_jarvix.ps1 in PowerShell
echo.
echo  Then open your browser to:
echo    http://localhost:8765
echo.

:: ── Create start script ───────────────────────────────────────
(
    echo @echo off
    echo title JARVIX
    echo call venv\Scripts\activate.bat
    echo echo Starting JARVIX...
    echo echo Open http://localhost:8765 in your browser
    echo python main.py
    echo pause
) > start_jarvix.bat

echo [OK] Created start_jarvix.bat

pause
