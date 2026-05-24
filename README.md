# JARVIX — Local AI Assistant

> *"I am at your disposal, sir."*

A fully local, Iron Man–inspired AI operating layer for Windows. JARVIX combines local LLMs via Ollama, voice recognition, text-to-speech, desktop automation, persistent memory, document intelligence, and an autonomous agent system — all running offline on your PC.

---

## 📋 Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Quick Start](#quick-start)
- [Full Installation](#full-installation)
- [Configuration](#configuration)
- [Voice Setup](#voice-setup)
- [Ollama & Models](#ollama--models)
- [Agent System](#agent-system)
- [Plugin System](#plugin-system)
- [Automation](#automation)
- [Building an Executable](#building-an-executable)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## ✨ Features

| Module | Capabilities |
|--------|-------------|
| **AI Chat** | Streaming chat, conversation history, multiple modes, context-aware |
| **Voice** | Whisper STT, Piper/Coqui TTS, wake word, continuous listening, VAD |
| **Desktop Automation** | Open apps, click, type, screenshot, OCR, file management, shell |
| **Agents** | Coding, Research, Automation, File Organizer — with multi-step reasoning |
| **Memory** | ChromaDB semantic memory, conversation extraction, user preferences |
| **Documents** | PDF/DOCX/TXT RAG pipeline, vector search, Q&A with citations |
| **Vision** | Screenshot analysis, OCR, multimodal models (LLaVA), screen reading |
| **Models** | Pull/switch/delete Ollama models dynamically |
| **Plugins** | Python plugins with hot reload, commands, UI panels |
| **UI** | Iron Man HUD aesthetic, dark mode, streaming, glassmorphism |

---

## 💻 Requirements

### System
- **OS:** Windows 10 or Windows 11 (64-bit)
- **RAM:** 8GB minimum, 16GB recommended
- **GPU:** NVIDIA GPU with 4GB+ VRAM recommended (CPU works but slower)
- **Storage:** 10GB+ for models

### Software
- **Python 3.10+** — [python.org](https://python.org)
- **Ollama** — [ollama.ai](https://ollama.ai)
- **Tesseract OCR** (optional, for OCR) — [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki)
- **Git** (optional)

---

## ⚡ Quick Start

```bash
# 1. Clone or download JARVIX
git clone https://github.com/yourname/jarvix
cd jarvix

# 2. Run the installer (Windows)
scripts\install_windows.bat

# 3. Start JARVIX
start_jarvix.bat

# 4. Open browser
# http://localhost:8765
```

That's it. JARVIX will open in your browser with the Iron Man HUD interface.

---

## 🔧 Full Installation

### Step 1 — Python Environment

```bash
python -m venv venv
venv\Scripts\activate

pip install -r requirements.txt
```

### Step 2 — Ollama

1. Download from [ollama.ai](https://ollama.ai) and install
2. Open a terminal and run:

```bash
# Start Ollama service
ollama serve

# Pull a model (in another terminal)
ollama pull llama3           # General assistant (4.7GB)
ollama pull nomic-embed-text # Memory embeddings (274MB)

# Optional: Vision model for screen analysis
ollama pull llava            # Vision + language (4.5GB)

# Optional: Coding model
ollama pull deepseek-coder   # Code specialist (3.8GB)
```

Or use the interactive setup:

```bash
python scripts/setup_ollama.py
```

### Step 3 — Voice (Optional)

```bash
python scripts/setup_voice.py
```

This will help you download:
- **Whisper** model for speech recognition
- **Piper TTS** voice model for text-to-speech

### Step 4 — Start JARVIX

```bash
python main.py
```

Open **http://localhost:8765** in any browser.

---

## ⚙️ Configuration

Edit `.env` to customize JARVIX:

```env
# Core
HOST=127.0.0.1
PORT=8765

# Ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_DEFAULT_MODEL=llama3

# AI Parameters
DEFAULT_TEMPERATURE=0.7
DEFAULT_MAX_TOKENS=4096

# Voice
WHISPER_MODEL=base          # tiny, base, small, medium, large
WHISPER_DEVICE=auto         # auto, cpu, cuda
WAKE_WORD=jarvix
TTS_ENGINE=piper            # piper, coqui, system
TTS_VOICE=en_US-lessac-medium

# Assistant
ASSISTANT_NAME=Jarvix
ASSISTANT_PERSONALITY=professional

# Optional APIs (for online features)
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
```

---

## 🎙️ Voice Setup

### Speech Recognition (Whisper)

JARVIX uses [faster-whisper](https://github.com/guillaumekln/faster-whisper) for local, offline speech recognition.

| Model | Size | Speed | Accuracy |
|-------|------|-------|----------|
| tiny  | 75MB | Fastest | Basic |
| **base** | **145MB** | **Fast** | **Good** ← Default |
| small | 483MB | Medium | Better |
| medium | 1.5GB | Slow | Great |
| large | 3GB | Slowest | Best |

### Text-to-Speech (Piper)

[Piper TTS](https://github.com/rhasspy/piper) provides fast, high-quality local voice synthesis.

**Recommended voices:**
- `en_GB-alan-medium` — British male (closest to JARVIS!)
- `en_US-ryan-high` — American male, high quality
- `en_US-lessac-medium` — American neutral

```bash
python scripts/setup_voice.py --tts-voice en_GB-alan-medium
```

### Wake Word

Say **"Jarvix"** to activate voice mode when continuous listening is enabled.

Customize in Settings or `.env`:
```env
WAKE_WORD=computer
```

---

## 🧬 Ollama & Models

### Supported Models

Any Ollama-compatible model works. Recommended:

| Model | Size | Best For |
|-------|------|---------|
| `llama3` | 4.7GB | General assistant |
| `deepseek-coder` | 3.8GB | Code generation |
| `qwen2:7b` | 4.4GB | Multilingual |
| `phi3:mini` | 2.3GB | Fast responses |
| `llava:7b` | 4.5GB | Vision + text |
| `mistral:7b` | 4.1GB | Strong reasoning |
| `gemma2:9b` | 5.4GB | Advanced reasoning |

### Switch Models at Runtime

Use the Model Manager panel, or via API:
```bash
curl -X POST http://localhost:8765/api/v1/models/switch/deepseek-coder
```

### Chat Modes

| Mode | System Prompt Focus |
|------|-------------------|
| `assistant` | General helpful assistant |
| `coding` | Expert software engineer |
| `research` | Meticulous researcher |
| `automation` | Desktop task executor |
| `voice` | Concise voice responses |

---

## 🤖 Agent System

JARVIX agents use ReAct-style reasoning (Think → Act → Observe → Repeat).

### Built-in Agents

**Coding Agent**
```
Task: "Write a Python script that monitors CPU usage and alerts when it exceeds 90%"
→ Plans approach → Writes code → Tests it → Saves file
```

**Research Agent**
```
Task: "Research the latest developments in local AI models"
→ Searches web → Fetches articles → Synthesizes findings
```

**Automation Agent**
```
Task: "Open Chrome, go to GitHub, and take a screenshot"
→ Opens Chrome → Types URL → Takes screenshot → Reports
```

**File Organizer Agent**
```
Task: "Organize my Downloads folder by file type"
→ Lists files → Creates subfolders → Moves files → Reports
```

### Create Custom Agents

```python
from backend.agents.agent_manager import BaseAgent, Tool

class MyAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            agent_id="my_agent",
            name="MyAgent", 
            description="My custom agent",
        )
    
    def _register_tools(self):
        self.add_tool(Tool(
            name="my_tool",
            description="Does something useful",
            fn=self._my_tool,
            params={"input": "string"},
        ))
    
    async def _my_tool(self, input: str) -> str:
        return f"Result for: {input}"
```

---

## 🔌 Plugin System

Plugins extend JARVIX with new commands, tools, and functionality.

### Plugin Structure

```
plugins/
└── my_plugin/
    ├── plugin.json    # Metadata
    └── main.py        # Plugin code
```

**plugin.json:**
```json
{
  "id": "my_plugin",
  "name": "My Plugin",
  "version": "1.0.0",
  "description": "Does something cool",
  "commands": ["mycommand"],
  "enabled": true
}
```

**main.py:**
```python
from backend.plugins.plugin_manager import BasePlugin

class Plugin(BasePlugin):
    async def on_load(self):
        print("Plugin loaded!")
    
    async def on_message(self, message: str, context: dict):
        if "hello" in message.lower():
            return "Hello from my plugin!"
        return None  # Pass through
    
    def get_commands(self):
        return {"mycommand": self._handle_command}
    
    async def _handle_command(self, args: str, context: dict) -> str:
        return f"Command executed with args: {args}"
```

### Included Plugins

- **Weather** — Get weather for any location (no API key needed)
- **System Monitor** — CPU, RAM, disk, process monitoring

---

## ⚡ Automation

### Built-in Commands

Control JARVIX through chat using natural language:

```
"Open Chrome"
"Take a screenshot"
"What's on my screen?"
"Run command: dir C:\Users"
"List files in my Downloads folder"
"Close Notepad"
"Type 'Hello World'"
"Press Ctrl+C"
```

### Automation Routines

Pre-built automation scripts:

```bash
# Morning setup (open Chrome, VS Code, Spotify)
python agents/examples/automation_routines.py morning

# Organize Downloads folder
python agents/examples/automation_routines.py organize

# Screenshot + OCR to clipboard
python agents/examples/automation_routines.py screenshot_ocr

# System health check
python agents/examples/automation_routines.py health

# Find large files
python agents/examples/automation_routines.py large_files --path "C:\Users" --min-mb 500
```

### REST API

Full REST API at `http://localhost:8765`:

```bash
# Chat
curl -X POST http://localhost:8765/api/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello Jarvix!", "mode": "assistant"}'

# Take screenshot
curl http://localhost:8765/api/v1/automation/screenshot

# Run agent
curl -X POST http://localhost:8765/api/v1/agents/run \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "coding", "task": "Write a hello world in Python"}'

# Add memory
curl -X POST http://localhost:8765/api/v1/memory/ \
  -H "Content-Type: application/json" \
  -d '{"content": "User prefers dark mode", "category": "preferences"}'

# Upload document
curl -X POST http://localhost:8765/api/v1/documents/upload \
  -F "file=@report.pdf"
```

Full API docs at: **http://localhost:8765/docs**

---

## 📦 Building an Executable

Create a standalone Windows `.exe`:

```bash
# Install PyInstaller
pip install pyinstaller

# Build directory (recommended)
python scripts/build_exe.py

# Build single file
python scripts/build_exe.py --onefile

# Debug build (shows console)
python scripts/build_exe.py --debug
```

Output: `dist/JARVIX/` or `dist/JARVIX.exe`

> **Note:** Ollama must still be installed separately by end users.

---

## 📁 Project Structure

```
jarvix/
├── main.py                    # FastAPI application entry point
├── requirements.txt           # Python dependencies
├── .env                       # Configuration (auto-created)
├── start_jarvix.bat           # Windows launcher (auto-created)
│
├── backend/
│   ├── api/
│   │   └── __init__.py        # All API routers (chat, voice, agents, etc.)
│   ├── core/
│   │   ├── config.py          # Settings & configuration
│   │   ├── database.py        # SQLAlchemy models & init
│   │   ├── ollama_manager.py  # Ollama LLM interface
│   │   └── document_processor.py  # RAG pipeline
│   ├── voice/
│   │   └── voice_engine.py    # Whisper STT + Piper TTS
│   ├── automation/
│   │   └── desktop_automation.py  # Desktop control
│   ├── agents/
│   │   └── agent_manager.py   # Agent system & built-in agents
│   ├── memory/
│   │   └── memory_store.py    # ChromaDB + SQLite memory
│   └── plugins/
│       └── plugin_manager.py  # Plugin loading & execution
│
├── frontend/
│   └── index.html             # Iron Man HUD UI (single file)
│
├── scripts/
│   ├── install_windows.bat    # One-click Windows installer
│   ├── setup.ps1              # PowerShell advanced setup
│   ├── setup_ollama.py        # Interactive Ollama model setup
│   ├── setup_voice.py         # Voice model download & setup
│   └── build_exe.py           # PyInstaller packaging
│
├── plugins/
│   └── examples/
│       ├── weather/           # Weather plugin
│       └── sysmon/            # System monitor plugin
│
├── agents/
│   └── examples/
│       ├── automation_routines.py  # Desktop automation scripts
│       └── coding_agent_example.py # Coding agent CLI
│
└── data/                      # Runtime data (auto-created)
    ├── jarvix.db              # SQLite database
    ├── memory/chroma/         # ChromaDB vector store
    ├── models/whisper/        # Whisper STT models
    ├── models/piper/          # Piper TTS models
    ├── documents/             # Uploaded documents
    ├── screenshots/           # Saved screenshots
    └── logs/                  # Log files
```

---

## 🔧 Troubleshooting

### Ollama not connecting
```bash
# Check if Ollama is running
curl http://localhost:11434/api/tags

# Start Ollama
ollama serve
```

### Voice not working
```bash
# Check audio devices
python scripts/setup_voice.py --check-audio

# Install audio packages
pip install sounddevice soundfile pyaudio
```

### GPU not being used
- Install CUDA-compatible PyTorch: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118`
- Set `WHISPER_DEVICE=cuda` in `.env`

### Import errors
```bash
pip install -r requirements.txt --upgrade
```

### Port already in use
```env
PORT=8766
```

### OCR not working
- Install Tesseract from [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki)
- Add to PATH or set `TESSDATA_PREFIX` environment variable

---

## 🛡️ Privacy

JARVIX is designed for **100% local operation**:

- No telemetry, no analytics, no external calls
- All AI runs through local Ollama models
- All data stored locally in SQLite + ChromaDB
- No accounts required
- API keys for optional online services are stored encrypted locally

---

## 📄 License

MIT License — use freely for personal and commercial projects.

---

*Built with ❤️ for those who want a real Jarvis.*
