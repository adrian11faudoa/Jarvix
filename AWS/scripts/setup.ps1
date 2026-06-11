# ══════════════════════════════════════════════════════════════
# JARVIX — PowerShell Setup Script
# Run with: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# ══════════════════════════════════════════════════════════════

$ErrorActionPreference = "Continue"
$Host.UI.RawUI.WindowTitle = "JARVIX Setup"

# Colors
function Write-Step { param($msg) Write-Host "[STEP] $msg" -ForegroundColor Cyan }
function Write-OK   { param($msg) Write-Host "  [✓] $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "  [!] $msg" -ForegroundColor Yellow }
function Write-Err  { param($msg) Write-Host "  [✗] $msg" -ForegroundColor Red }

Clear-Host
Write-Host ""
Write-Host "  ╔══════════════════════════════════════════╗" -ForegroundColor Blue
Write-Host "  ║        JARVIX AI ASSISTANT               ║" -ForegroundColor Cyan
Write-Host "  ║      Advanced Setup & Configuration      ║" -ForegroundColor Cyan
Write-Host "  ╚══════════════════════════════════════════╝" -ForegroundColor Blue
Write-Host ""

# ── Python Check ─────────────────────────────────────────────
Write-Step "Checking Python..."
try {
    $pyVer = python --version 2>&1
    Write-OK "Found: $pyVer"
} catch {
    Write-Err "Python not found. Install from https://python.org (3.10+)"
    exit 1
}

# ── Virtual Environment ───────────────────────────────────────
Write-Step "Setting up virtual environment..."
if (-not (Test-Path "venv")) {
    python -m venv venv
    Write-OK "Created venv"
} else {
    Write-OK "venv already exists"
}

# ── Activate ─────────────────────────────────────────────────
& ".\venv\Scripts\Activate.ps1"
Write-OK "venv activated"

# ── Dependencies ─────────────────────────────────────────────
Write-Step "Installing Python dependencies..."
pip install --upgrade pip setuptools wheel --quiet
pip install -r requirements.txt

if ($LASTEXITCODE -ne 0) {
    Write-Warn "Some packages failed. Installing core packages..."
    pip install fastapi uvicorn[standard] websockets sqlalchemy aiosqlite pydantic pydantic-settings aiohttp loguru python-multipart aiofiles pillow
}
Write-OK "Dependencies installed"

# ── Tesseract OCR ─────────────────────────────────────────────
Write-Step "Checking Tesseract OCR..."
try {
    tesseract --version 2>&1 | Out-Null
    Write-OK "Tesseract found"
} catch {
    Write-Warn "Tesseract not found. OCR features disabled."
    Write-Warn "Install from: https://github.com/UB-Mannheim/tesseract/wiki"
}

# ── GPU Check ─────────────────────────────────────────────────
Write-Step "Checking GPU support..."
try {
    $gpu = (Get-WmiObject Win32_VideoController | Select-Object Name -First 1).Name
    Write-OK "GPU: $gpu"
    
    # Check CUDA
    python -c "import torch; print(torch.cuda.is_available())" 2>&1 | Out-Null
    Write-OK "PyTorch CUDA check complete"
} catch {
    Write-Warn "Could not detect GPU details"
}

# ── Directories ───────────────────────────────────────────────
Write-Step "Creating required directories..."
$dirs = @(
    "data\memory", "data\memory\chroma",
    "data\models\whisper", "data\models\piper",
    "data\documents", "data\screenshots", "data\logs",
    "plugins", "agents", "config"
)
foreach ($d in $dirs) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
}
Write-OK "Directories ready"

# ── Environment Config ────────────────────────────────────────
Write-Step "Creating .env configuration..."
if (-not (Test-Path ".env")) {
    @"
# JARVIX Configuration File
# Edit these settings to customize your installation

APP_NAME=JARVIX
VERSION=1.0.0
DEBUG=false
HOST=127.0.0.1
PORT=8765

# Ollama Settings
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_DEFAULT_MODEL=llama3
OLLAMA_TIMEOUT=120

# AI Parameters
DEFAULT_TEMPERATURE=0.7
DEFAULT_TOP_P=0.9
DEFAULT_MAX_TOKENS=4096

# Voice - Speech to Text
WHISPER_MODEL=base
WHISPER_DEVICE=auto
WHISPER_LANGUAGE=en

# Wake Word
WAKE_WORD=jarvix
WAKE_WORD_ENABLED=true
WAKE_WORD_SENSITIVITY=0.5

# Voice - Text to Speech
TTS_ENGINE=piper
TTS_VOICE=en_US-lessac-medium
TTS_SPEED=1.0

# Memory
EMBEDDING_MODEL=all-MiniLM-L6-v2
MEMORY_MAX_RESULTS=10

# Automation
AUTOMATION_ENABLED=true
SCREENSHOT_ON_ACTION=true

# Assistant
ASSISTANT_NAME=Jarvix
ASSISTANT_PERSONALITY=professional

# Security - CHANGE THIS!
SECRET_KEY=jarvix_change_this_secret_key_$(Get-Random)

# Optional API Keys (leave blank for offline-only mode)
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GOOGLE_API_KEY=
"@ | Set-Content ".env"
    Write-OK "Created .env file"
} else {
    Write-OK ".env already exists (skipping)"
}

# ── Ollama Setup ─────────────────────────────────────────────
Write-Step "Checking Ollama..."
try {
    $ollamaVer = ollama --version 2>&1
    Write-OK "Ollama found: $ollamaVer"
    
    $choice = Read-Host "  Pull recommended models? (y/n)"
    if ($choice -eq "y") {
        Write-Host "  Pulling llama3 (~4.7GB)..." -ForegroundColor Yellow
        ollama pull llama3
        Write-OK "llama3 ready"
        
        $choice2 = Read-Host "  Pull deepseek-coder for coding? (~3.8GB) (y/n)"
        if ($choice2 -eq "y") {
            ollama pull deepseek-coder
            Write-OK "deepseek-coder ready"
        }
    }
} catch {
    Write-Warn "Ollama not installed."
    Write-Warn "Download from https://ollama.ai and install before running JARVIX"
}

# ── Voice Model Download ───────────────────────────────────────
Write-Step "Voice model setup..."
$voiceDir = "data\models\piper"
$voiceModel = "$voiceDir\en_US-lessac-medium.onnx"
if (-not (Test-Path $voiceModel)) {
    $choice = Read-Host "  Download Piper TTS voice model? (~60MB) (y/n)"
    if ($choice -eq "y") {
        $url = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx"
        $jsonUrl = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json"
        try {
            Invoke-WebRequest -Uri $url -OutFile $voiceModel -ShowProgress
            Invoke-WebRequest -Uri $jsonUrl -OutFile "$voiceModel.json"
            Write-OK "Piper voice model downloaded"
        } catch {
            Write-Warn "Download failed. You can manually download from: $url"
        }
    }
} else {
    Write-OK "Piper voice model already exists"
}

# ── Create Launch Scripts ─────────────────────────────────────
Write-Step "Creating launch scripts..."

@"
@echo off
title JARVIX AI Assistant
cd /d "%~dp0"
call venv\Scripts\activate.bat
echo.
echo  ╔══════════════════════════════╗
echo  ║       JARVIX STARTING        ║
echo  ╚══════════════════════════════╝
echo.
echo  Open browser at: http://localhost:8765
echo  Press Ctrl+C to stop
echo.
python main.py
pause
"@ | Set-Content "start_jarvix.bat"

@"
# JARVIX PowerShell Launcher
Set-Location $PSScriptRoot
& ".\venv\Scripts\Activate.ps1"
Write-Host "Starting JARVIX..." -ForegroundColor Cyan
Write-Host "Open http://localhost:8765 in your browser" -ForegroundColor Green
python main.py
"@ | Set-Content "start_jarvix.ps1"

Write-OK "Launch scripts created"

# ── Windows Startup Registration (Optional) ────────────────────
Write-Step "Optional: Add to Windows startup..."
$choice = Read-Host "  Start JARVIX automatically with Windows? (y/n)"
if ($choice -eq "y") {
    $startupPath = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup"
    $scriptPath = (Resolve-Path "start_jarvix.bat").Path
    $shortcutPath = "$startupPath\JARVIX.lnk"
    
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $scriptPath
    $shortcut.WorkingDirectory = (Get-Location).Path
    $shortcut.Description = "JARVIX AI Assistant"
    $shortcut.WindowStyle = 7  # Minimized
    $shortcut.Save()
    
    Write-OK "Added to startup"
}

# ── Complete ─────────────────────────────────────────────────
Write-Host ""
Write-Host "════════════════════════════════════════════" -ForegroundColor Blue
Write-Host " ✓  JARVIX Setup Complete!" -ForegroundColor Green
Write-Host "════════════════════════════════════════════" -ForegroundColor Blue
Write-Host ""
Write-Host " To start JARVIX:" -ForegroundColor Cyan
Write-Host "   .\start_jarvix.bat" -ForegroundColor White
Write-Host ""
Write-Host " Then open: http://localhost:8765" -ForegroundColor Green
Write-Host ""

$start = Read-Host "Start JARVIX now? (y/n)"
if ($start -eq "y") {
    Start-Process "cmd" -ArgumentList "/c start_jarvix.bat"
}
