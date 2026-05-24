#!/usr/bin/env python3
"""
JARVIX — Ollama Setup Script
Checks Ollama installation and helps pull recommended models

Usage:
    python scripts/setup_ollama.py
    python scripts/setup_ollama.py --model llama3
    python scripts/setup_ollama.py --pull-all
"""

import asyncio
import argparse
import sys
import subprocess
from pathlib import Path
import httpx

OLLAMA_URL = "http://localhost:11434"

RECOMMENDED_MODELS = {
    "llama3": {
        "size": "4.7GB",
        "use": "General purpose assistant (recommended)",
        "category": "General",
    },
    "llama3:8b-instruct-q4_0": {
        "size": "4.7GB",
        "use": "Llama 3 optimized for instructions",
        "category": "General",
    },
    "deepseek-coder:6.7b": {
        "size": "3.8GB",
        "use": "Code generation and debugging",
        "category": "Coding",
    },
    "deepseek-coder-v2": {
        "size": "8.9GB",
        "use": "Advanced coding, math, reasoning",
        "category": "Coding",
    },
    "qwen2:7b": {
        "size": "4.4GB",
        "use": "Multilingual, fast, efficient",
        "category": "General",
    },
    "phi3:mini": {
        "size": "2.3GB",
        "use": "Fast, lightweight, efficient",
        "category": "Fast",
    },
    "phi3:medium": {
        "size": "7.9GB",
        "use": "Powerful Microsoft model",
        "category": "General",
    },
    "mistral:7b": {
        "size": "4.1GB",
        "use": "Strong European model",
        "category": "General",
    },
    "gemma2:9b": {
        "size": "5.4GB",
        "use": "Google Gemma 2, excellent reasoning",
        "category": "General",
    },
    "llava:7b": {
        "size": "4.5GB",
        "use": "Vision + language (required for screen analysis)",
        "category": "Vision",
    },
    "llava:13b": {
        "size": "8.0GB",
        "use": "Better vision capabilities",
        "category": "Vision",
    },
    "nomic-embed-text": {
        "size": "274MB",
        "use": "Text embeddings for memory/RAG (small but essential)",
        "category": "Embeddings",
    },
    "all-minilm": {
        "size": "46MB",
        "use": "Tiny embeddings model",
        "category": "Embeddings",
    },
}


def print_header():
    print("\n" + "="*60)
    print("  JARVIX — Ollama Model Setup")
    print("="*60)


async def check_ollama() -> bool:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            return r.status_code == 200
    except Exception:
        return False


async def get_installed_models() -> list:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            data = r.json()
            return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


async def pull_model(model_name: str):
    print(f"\n📥 Pulling {model_name}...")
    info = RECOMMENDED_MODELS.get(model_name, {})
    if info.get("size"):
        print(f"   Size: {info['size']}")

    result = subprocess.run(
        ["ollama", "pull", model_name],
        capture_output=False,
    )
    if result.returncode == 0:
        print(f"✅ {model_name} ready")
    else:
        print(f"❌ Failed to pull {model_name}")


def print_model_table(installed: list):
    print("\nRecommended Models:")
    print("-"*70)
    print(f"{'Model':<35} {'Size':<8} {'Status':<10} {'Use'}")
    print("-"*70)

    categories = {}
    for name, info in RECOMMENDED_MODELS.items():
        cat = info.get("category", "Other")
        categories.setdefault(cat, []).append((name, info))

    for cat in ["General", "Coding", "Vision", "Fast", "Embeddings"]:
        if cat not in categories:
            continue
        print(f"\n  [{cat}]")
        for name, info in categories[cat]:
            is_installed = any(name in m for m in installed)
            status = "✅ Installed" if is_installed else "⬜ Not installed"
            print(f"  {name:<33} {info['size']:<8} {status:<12} {info['use']}")

    print()


async def interactive_setup():
    print_header()

    # Check Ollama
    print("\n🔍 Checking Ollama...")
    if not await check_ollama():
        print("❌ Ollama is not running or not installed.")
        print("\nInstall Ollama from: https://ollama.ai")
        print("Then start it with: ollama serve")
        print("\nOr run JARVIX and Ollama will be checked automatically.")
        sys.exit(1)

    print("✅ Ollama is running")

    # Get installed models
    installed = await get_installed_models()
    print(f"📦 Installed models: {len(installed)}")
    if installed:
        for m in installed:
            print(f"   • {m}")

    # Show recommendations
    print_model_table(installed)

    # Interactive selection
    print("Which models would you like to install?")
    print("  1. Essential only (llama3 + nomic-embed-text) ~5GB")
    print("  2. Recommended pack (llama3 + deepseek-coder + llava) ~14GB")
    print("  3. Vision pack (llama3 + llava) ~9.2GB")
    print("  4. Coding pack (llama3 + deepseek-coder-v2) ~14GB")
    print("  5. Minimal (phi3:mini + nomic-embed-text) ~2.4GB")
    print("  6. Custom selection")
    print("  0. Skip")

    choice = input("\nEnter choice (0-6): ").strip()

    packs = {
        "1": ["llama3", "nomic-embed-text"],
        "2": ["llama3", "deepseek-coder:6.7b", "llava:7b"],
        "3": ["llama3", "llava:7b"],
        "4": ["llama3", "deepseek-coder-v2"],
        "5": ["phi3:mini", "nomic-embed-text"],
    }

    to_pull = []

    if choice in packs:
        to_pull = [m for m in packs[choice] if not any(m in inst for inst in installed)]
    elif choice == "6":
        all_models = list(RECOMMENDED_MODELS.keys())
        for i, m in enumerate(all_models, 1):
            info = RECOMMENDED_MODELS[m]
            is_inst = any(m in inst for inst in installed)
            status = "✅" if is_inst else "  "
            print(f"  {i:2}. {status} {m:<35} {info['size']}")

        selected = input("\nEnter model numbers separated by commas (e.g. 1,3,5): ")
        try:
            indices = [int(x.strip()) - 1 for x in selected.split(",")]
            to_pull = [
                all_models[i] for i in indices
                if 0 <= i < len(all_models)
                and not any(all_models[i] in inst for inst in installed)
            ]
        except Exception:
            print("Invalid selection")
            return
    elif choice == "0":
        print("Skipping model download")
        return

    if not to_pull:
        print("✅ All selected models are already installed!")
        return

    print(f"\nWill pull: {', '.join(to_pull)}")
    confirm = input("Proceed? (y/n): ").strip().lower()
    if confirm != "y":
        print("Cancelled")
        return

    for model in to_pull:
        await pull_model(model)

    print("\n✅ All done! JARVIX is ready to use.")
    print("   Start JARVIX: python main.py")


async def main():
    parser = argparse.ArgumentParser(description="JARVIX Ollama Setup")
    parser.add_argument("--model", help="Pull a specific model")
    parser.add_argument("--pull-all", action="store_true", help="Pull all recommended models")
    parser.add_argument("--list", action="store_true", help="List installed models")
    args = parser.parse_args()

    if args.list:
        installed = await get_installed_models()
        print_header()
        print_model_table(installed)
        return

    if args.model:
        if not await check_ollama():
            print("❌ Ollama not running")
            sys.exit(1)
        await pull_model(args.model)
        return

    if args.pull_all:
        if not await check_ollama():
            print("❌ Ollama not running")
            sys.exit(1)
        installed = await get_installed_models()
        for model in RECOMMENDED_MODELS:
            if not any(model in m for m in installed):
                await pull_model(model)
        return

    await interactive_setup()


if __name__ == "__main__":
    asyncio.run(main())
