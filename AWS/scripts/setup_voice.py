#!/usr/bin/env python3
"""
JARVIX — Voice Model Setup
Downloads and configures Whisper STT and Piper TTS models

Usage:
    python scripts/setup_voice.py
    python scripts/setup_voice.py --whisper medium
    python scripts/setup_voice.py --tts-voice en_US-amy-medium
"""

import asyncio
import argparse
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
MODELS_DIR = ROOT / "data" / "models"
WHISPER_DIR = MODELS_DIR / "whisper"
PIPER_DIR = MODELS_DIR / "piper"


PIPER_VOICES = {
    "en_US-lessac-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "json": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
        "size": "~63MB",
        "quality": "Medium",
        "language": "English (US)",
    },
    "en_US-amy-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx",
        "json": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx.json",
        "size": "~63MB",
        "quality": "Medium",
        "language": "English (US) - Female",
    },
    "en_GB-alan-medium": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/medium/en_GB-alan-medium.onnx",
        "json": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json",
        "size": "~63MB",
        "quality": "Medium",
        "language": "English (British) - JARVIS-like",
    },
    "en_US-ryan-high": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/high/en_US-ryan-high.onnx",
        "json": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/high/en_US-ryan-high.onnx.json",
        "size": "~130MB",
        "quality": "High",
        "language": "English (US) - Male",
    },
    "es_ES-mls_10246-low": {
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/mls_10246/low/es_ES-mls_10246-low.onnx",
        "json": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_ES/mls_10246/low/es_ES-mls_10246-low.onnx.json",
        "size": "~28MB",
        "quality": "Low",
        "language": "Spanish",
    },
}

WHISPER_SIZES = ["tiny", "base", "small", "medium", "large", "large-v2", "large-v3"]
WHISPER_APPROX_SIZES = {
    "tiny": "~75MB", "base": "~145MB", "small": "~483MB",
    "medium": "~1.5GB", "large": "~3GB", "large-v2": "~3GB", "large-v3": "~3GB"
}


def print_header():
    print("\n" + "="*60)
    print("  JARVIX Voice Model Setup")
    print("="*60)


def download_file(url: str, dest: Path, desc: str = ""):
    """Download a file with progress indicator"""
    print(f"\n  Downloading {desc}...")
    print(f"  URL: {url}")
    print(f"  Dest: {dest}")

    def progress(block_count, block_size, total_size):
        if total_size > 0:
            pct = min(block_count * block_size / total_size * 100, 100)
            bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
            print(f"\r  [{bar}] {pct:.0f}%", end="", flush=True)

    try:
        urllib.request.urlretrieve(url, dest, reporthook=progress)
        print(f"\r  ✅ Downloaded successfully!{' '*20}")
        return True
    except Exception as e:
        print(f"\r  ❌ Download failed: {e}{' '*20}")
        return False


def setup_whisper(size: str = None):
    """Setup Whisper STT model"""
    print("\n📢 Whisper STT Setup")
    print("-"*40)

    print("\nAvailable model sizes:")
    for s in WHISPER_SIZES:
        approx = WHISPER_APPROX_SIZES.get(s, "")
        recommend = " ← Recommended for most users" if s == "base" else ""
        print(f"  • {s:<12} {approx}{recommend}")

    if not size:
        size = input("\nSelect Whisper model size [base]: ").strip() or "base"

    if size not in WHISPER_SIZES:
        print(f"❌ Invalid size: {size}")
        return

    print(f"\n🔄 Setting up Whisper '{size}' model...")
    print("   Note: faster-whisper will auto-download the model on first use.")
    print("   Or pre-download now for offline use:")

    try:
        from faster_whisper import WhisperModel
        WHISPER_DIR.mkdir(parents=True, exist_ok=True)
        print(f"\n  Downloading to {WHISPER_DIR}...")
        model = WhisperModel(size, download_root=str(WHISPER_DIR), device="cpu", compute_type="int8")
        print(f"  ✅ Whisper '{size}' model ready!")

        # Quick test
        print("  Testing transcription... ", end="", flush=True)
        import numpy as np
        silence = np.zeros(16000, dtype=np.float32)
        segs, _ = model.transcribe(silence)
        list(segs)  # consume generator
        print("✅ OK")

    except ImportError:
        print("  ⚠️  faster-whisper not installed.")
        print("  Install with: pip install faster-whisper")
    except Exception as e:
        print(f"  ❌ Error: {e}")


def setup_piper(voice: str = None):
    """Setup Piper TTS model"""
    print("\n🔊 Piper TTS Setup")
    print("-"*40)

    print("\nAvailable voice models:")
    for name, info in PIPER_VOICES.items():
        print(f"  • {name:<35} {info['size']:<8} {info['language']}")

    print(f"\n  💡 Tip: 'en_GB-alan-medium' sounds closest to JARVIS!")

    if not voice:
        voice = input("\nSelect voice [en_US-lessac-medium]: ").strip() or "en_US-lessac-medium"

    if voice not in PIPER_VOICES:
        print(f"❌ Unknown voice: {voice}")
        print(f"   Available: {', '.join(PIPER_VOICES.keys())}")
        return

    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    info = PIPER_VOICES[voice]

    onnx_path = PIPER_DIR / f"{voice}.onnx"
    json_path = PIPER_DIR / f"{voice}.onnx.json"

    if onnx_path.exists() and json_path.exists():
        print(f"\n  ✅ Voice '{voice}' already downloaded!")
    else:
        ok1 = download_file(info["url"], onnx_path, f"{voice}.onnx ({info['size']})")
        ok2 = download_file(info["json"], json_path, f"{voice}.onnx.json")

        if ok1 and ok2:
            print(f"\n  ✅ Voice '{voice}' ready!")
        else:
            print(f"\n  ❌ Download incomplete. Check your internet connection.")
            return

    # Update .env
    env_path = ROOT / ".env"
    if env_path.exists():
        content = env_path.read_text()
        if "TTS_VOICE=" in content:
            lines = content.split("\n")
            lines = [f"TTS_VOICE={voice}" if l.startswith("TTS_VOICE=") else l for l in lines]
            env_path.write_text("\n".join(lines))
        else:
            with open(env_path, "a") as f:
                f.write(f"\nTTS_VOICE={voice}\n")
        print(f"  📝 Updated .env: TTS_VOICE={voice}")

    # Test
    print("\n  Testing voice synthesis...")
    try:
        import piper
        v = piper.PiperVoice.load(str(onnx_path))
        import io, wave
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            v.synthesize("Jarvix voice system initialized.", wf)
        print("  ✅ Synthesis test passed!")
    except ImportError:
        print("  ⚠️  piper-tts not installed: pip install piper-tts")
    except Exception as e:
        print(f"  ⚠️  Test failed: {e}")
        print("     The model file was downloaded but piper-tts may need to be installed")


def check_audio_system():
    """Check audio input/output"""
    print("\n🎤 Audio System Check")
    print("-"*40)

    try:
        import sounddevice as sd
        devices = sd.query_devices()
        print(f"\n  Found {len(devices)} audio devices:")

        input_devices = [d for d in devices if d['max_input_channels'] > 0]
        output_devices = [d for d in devices if d['max_output_channels'] > 0]

        print(f"\n  Input devices ({len(input_devices)}):")
        for d in input_devices[:5]:
            print(f"    [{d['index']}] {d['name']}")

        print(f"\n  Output devices ({len(output_devices)}):")
        for d in output_devices[:5]:
            print(f"    [{d['index']}] {d['name']}")

        default_in = sd.query_devices(kind='input')
        default_out = sd.query_devices(kind='output')
        print(f"\n  ✅ Default input:  {default_in['name']}")
        print(f"  ✅ Default output: {default_out['name']}")

    except ImportError:
        print("  ⚠️  sounddevice not installed: pip install sounddevice")
    except Exception as e:
        print(f"  ❌ Audio error: {e}")


def interactive_setup():
    print_header()
    print("\nThis script will help you set up voice capabilities for JARVIX.")

    print("\nWhat would you like to configure?")
    print("  1. Setup Whisper STT (speech recognition)")
    print("  2. Setup Piper TTS (text-to-speech)")
    print("  3. Both (recommended)")
    print("  4. Check audio devices")
    print("  0. Exit")

    choice = input("\nEnter choice (0-4): ").strip()

    if choice == "1":
        setup_whisper()
    elif choice == "2":
        setup_piper()
    elif choice == "3":
        setup_whisper()
        setup_piper()
    elif choice == "4":
        check_audio_system()
    else:
        print("Exiting")
        return

    check_audio_system()

    print("\n" + "="*60)
    print("  Voice setup complete!")
    print("  Start JARVIX and use the Voice panel to test")
    print("="*60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="JARVIX Voice Model Setup")
    parser.add_argument("--whisper", choices=WHISPER_SIZES, help="Whisper model size")
    parser.add_argument("--tts-voice", choices=list(PIPER_VOICES.keys()), help="Piper TTS voice")
    parser.add_argument("--check-audio", action="store_true", help="Check audio devices only")
    args = parser.parse_args()

    if args.check_audio:
        check_audio_system()
    elif args.whisper or args.tts_voice:
        if args.whisper:
            setup_whisper(args.whisper)
        if args.tts_voice:
            setup_piper(args.tts_voice)
    else:
        interactive_setup()
