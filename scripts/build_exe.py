"""
JARVIX — PyInstaller Build Script
Creates a standalone Windows executable

Usage:
    python scripts/build_exe.py
    python scripts/build_exe.py --onefile
    python scripts/build_exe.py --debug
"""

import os
import sys
import shutil
import subprocess
import argparse
from pathlib import Path

ROOT = Path(__file__).parent.parent


def build(onefile: bool = False, debug: bool = False):
    print("\n╔══════════════════════════════════════╗")
    print("║      JARVIX Windows Build Tool       ║")
    print("╚══════════════════════════════════════╝\n")

    dist_dir = ROOT / "dist"
    build_dir = ROOT / "build"

    # Clean previous builds
    print("[1/5] Cleaning previous builds...")
    for d in [dist_dir, build_dir]:
        if d.exists():
            shutil.rmtree(d)
            print(f"  Removed {d}")

    # Hidden imports needed for dynamic loading
    hidden_imports = [
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "asyncio",
        "aiosqlite",
        "sqlalchemy.dialects.sqlite",
        "PIL",
        "PIL._tkinter_finder",
        "pydantic",
        "fastapi",
        "starlette",
        "multipart",
    ]

    # Data files to include
    datas = [
        ("frontend/index.html", "frontend"),
        ("config", "config"),
        ("plugins", "plugins"),
        ("agents", "agents"),
    ]

    # Build PyInstaller command
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "JARVIX",
        "--icon", "assets/jarvix.ico" if (ROOT / "assets/jarvix.ico").exists() else "NONE",
        "--noconsole" if not debug else "--console",
        "--clean",
        "--noconfirm",
    ]

    if onefile:
        cmd.append("--onefile")
    else:
        cmd.append("--onedir")

    for hi in hidden_imports:
        cmd.extend(["--hidden-import", hi])

    for src, dst in datas:
        src_path = ROOT / src
        if src_path.exists():
            cmd.extend(["--add-data", f"{src_path};{dst}"])

    # Collect all packages
    collect_packages = [
        "fastapi", "uvicorn", "starlette", "pydantic",
        "sqlalchemy", "aiosqlite", "aiohttp", "aiofiles",
    ]
    for pkg in collect_packages:
        cmd.extend(["--collect-all", pkg])

    cmd.append(str(ROOT / "main.py"))

    print("[2/5] Building with PyInstaller...")
    print(f"  Command: {' '.join(cmd[:5])} ...")
    result = subprocess.run(cmd, cwd=ROOT)

    if result.returncode != 0:
        print("\n[ERROR] Build failed!")
        sys.exit(1)

    print("\n[3/5] Copying runtime files...")
    if onefile:
        output = dist_dir / "JARVIX.exe"
    else:
        output_dir = dist_dir / "JARVIX"

        # Copy required directories
        for dirname in ["config", "plugins", "agents"]:
            src = ROOT / dirname
            dst = output_dir / dirname
            if src.exists():
                shutil.copytree(src, dst, dirs_exist_ok=True)
                print(f"  Copied {dirname}/")

        # Copy frontend
        fe_src = ROOT / "frontend" / "index.html"
        fe_dst = output_dir / "frontend"
        fe_dst.mkdir(exist_ok=True)
        if fe_src.exists():
            shutil.copy(fe_src, fe_dst)
            print("  Copied frontend/")

        # Copy .env template
        env_src = ROOT / ".env"
        if env_src.exists():
            shutil.copy(env_src, output_dir / ".env")
            print("  Copied .env")

        # Create data directories
        for d in ["data/memory", "data/documents", "data/screenshots", "data/logs",
                  "data/models/whisper", "data/models/piper"]:
            (output_dir / d).mkdir(parents=True, exist_ok=True)
        print("  Created data directories")

        output = output_dir

    print("\n[4/5] Creating launch wrapper...")
    if not onefile:
        launcher = dist_dir / "Start JARVIX.bat"
        with open(launcher, "w") as f:
            f.write('@echo off\n')
            f.write('title JARVIX AI Assistant\n')
            f.write('cd /d "%~dp0"\n')
            f.write('echo Starting JARVIX...\n')
            f.write('echo.\n')
            f.write('echo Open your browser to: http://localhost:8765\n')
            f.write('echo.\n')
            f.write('JARVIX\\JARVIX.exe\n')
            f.write('pause\n')
        print(f"  Created launcher: {launcher}")

    print("\n[5/5] Build complete!")
    print(f"\n✅ Output: {output}")

    if onefile:
        size = os.path.getsize(output) / 1024**2
        print(f"   Size: {size:.1f}MB")
    else:
        size = sum(f.stat().st_size for f in output.rglob('*') if f.is_file()) / 1024**2
        print(f"   Size: {size:.1f}MB")

    print(f"\n   Distribute the {'JARVIX.exe file' if onefile else 'JARVIX/ folder'}")
    print("   Users still need Ollama installed separately.")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build JARVIX executable")
    parser.add_argument("--onefile", action="store_true", help="Single .exe file")
    parser.add_argument("--debug", action="store_true", help="Show console window")
    args = parser.parse_args()
    build(onefile=args.onefile, debug=args.debug)
