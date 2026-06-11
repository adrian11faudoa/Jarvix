"""
JARVIX Automation Examples
Ready-to-use automation routines and macros
Run these via: python -m automations.examples
Or invoke them through the Agent system
"""

import asyncio
import sys
import os

# Add parent to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.automation.desktop_automation import DesktopAutomation


auto = DesktopAutomation()


# ─────────────────────────────────────────────
# ROUTINE: Morning Setup
# Opens browser, VS Code, and Spotify
# ─────────────────────────────────────────────

async def morning_setup():
    """Open your morning applications"""
    print("🌅 Starting morning setup...")

    print("  Opening Chrome...")
    r = await auto.open_application("chrome")
    print(f"  {r.message}")
    await asyncio.sleep(2)

    print("  Opening VS Code...")
    r = await auto.open_application("code")
    print(f"  {r.message}")
    await asyncio.sleep(1)

    print("  Opening Spotify...")
    r = await auto.open_application("spotify")
    print(f"  {r.message}")

    print("✅ Morning setup complete!")


# ─────────────────────────────────────────────
# ROUTINE: Organize Downloads Folder
# Sorts files by type into subfolders
# ─────────────────────────────────────────────

async def organize_downloads(downloads_path: str = None):
    """Organize the Downloads folder by file type"""
    import os
    from pathlib import Path

    downloads = Path(downloads_path or os.path.expanduser("~/Downloads"))
    if not downloads.exists():
        print(f"Directory not found: {downloads}")
        return

    # File type → subfolder mapping
    categories = {
        "Images": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".ico"],
        "Videos": [".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm"],
        "Audio": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"],
        "Documents": [".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".md"],
        "Archives": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"],
        "Code": [".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".java", ".cpp", ".c", ".go", ".rs"],
        "Executables": [".exe", ".msi", ".dmg", ".deb", ".rpm"],
    }

    # Build reverse lookup
    ext_map = {}
    for folder, exts in categories.items():
        for ext in exts:
            ext_map[ext.lower()] = folder

    moved = 0
    skipped = 0

    print(f"📂 Organizing: {downloads}")

    for item in downloads.iterdir():
        if item.is_file():
            ext = item.suffix.lower()
            target_folder = ext_map.get(ext, "Other")
            target_dir = downloads / target_folder
            target_dir.mkdir(exist_ok=True)
            target_path = target_dir / item.name

            # Avoid overwriting
            if target_path.exists():
                base = item.stem
                counter = 1
                while target_path.exists():
                    target_path = target_dir / f"{base}_{counter}{item.suffix}"
                    counter += 1

            r = await auto.move_file(str(item), str(target_path))
            if r.success:
                print(f"  ✓ {item.name} → {target_folder}/")
                moved += 1
            else:
                print(f"  ✗ {item.name}: {r.message}")
                skipped += 1

    print(f"\n✅ Organization complete: {moved} moved, {skipped} skipped")


# ─────────────────────────────────────────────
# ROUTINE: Screenshot + OCR to clipboard
# Takes screenshot, runs OCR, copies text
# ─────────────────────────────────────────────

async def screenshot_to_text():
    """Take screenshot, extract text, copy to clipboard"""
    print("📸 Taking screenshot...")
    ss = await auto.take_screenshot()

    if not ss["success"]:
        print("❌ Screenshot failed")
        return

    print("🔍 Running OCR...")
    text = await auto.read_screen_text()

    if text:
        r = await auto.set_clipboard(text)
        print(f"✅ Text extracted and copied to clipboard ({len(text)} chars):")
        print("-" * 40)
        print(text[:500])
        if len(text) > 500:
            print(f"... ({len(text) - 500} more chars)")
    else:
        print("❌ No text found on screen")


# ─────────────────────────────────────────────
# ROUTINE: Bulk File Rename
# Renames files in a folder with a pattern
# ─────────────────────────────────────────────

async def bulk_rename(directory: str, prefix: str = "file", start_num: int = 1):
    """Rename all files in directory with a numbered prefix"""
    from pathlib import Path

    path = Path(directory)
    if not path.exists():
        print(f"❌ Directory not found: {directory}")
        return

    files = [f for f in sorted(path.iterdir()) if f.is_file()]
    print(f"📝 Renaming {len(files)} files in {directory}")

    for i, f in enumerate(files, start=start_num):
        new_name = f"{prefix}_{i:04d}{f.suffix}"
        new_path = path / new_name
        r = await auto.move_file(str(f), str(new_path))
        print(f"  {'✓' if r.success else '✗'} {f.name} → {new_name}")

    print("✅ Bulk rename complete")


# ─────────────────────────────────────────────
# ROUTINE: Find Large Files
# Scans a directory for large files
# ─────────────────────────────────────────────

async def find_large_files(directory: str, min_size_mb: float = 100):
    """Find files larger than min_size_mb"""
    from pathlib import Path

    path = Path(directory)
    min_bytes = min_size_mb * 1024 * 1024
    large_files = []

    print(f"🔍 Scanning {directory} for files > {min_size_mb}MB...")

    for item in path.rglob("*"):
        if item.is_file():
            try:
                size = item.stat().st_size
                if size >= min_bytes:
                    large_files.append((size, item))
            except Exception:
                pass

    large_files.sort(reverse=True)

    if not large_files:
        print("✅ No large files found")
        return

    print(f"\n📊 Found {len(large_files)} large files:")
    total = sum(s for s, _ in large_files)
    for size, f in large_files[:20]:
        print(f"  {size/1024**2:8.1f}MB  {f}")

    print(f"\nTotal: {total/1024**3:.2f}GB in {len(large_files)} files")


# ─────────────────────────────────────────────
# ROUTINE: Type from clipboard (with delay)
# ─────────────────────────────────────────────

async def type_from_clipboard(delay_seconds: int = 3):
    """Wait, then type clipboard content"""
    text = await auto.get_clipboard()
    if not text:
        print("❌ Clipboard is empty")
        return

    print(f"⏳ Typing in {delay_seconds} seconds... (focus your target window)")
    await asyncio.sleep(delay_seconds)

    r = await auto.type_text(text)
    print(f"✅ {r.message}")


# ─────────────────────────────────────────────
# ROUTINE: System Health Check
# ─────────────────────────────────────────────

async def system_health_check():
    """Complete system health report"""
    info = await auto.get_system_info()
    windows = await auto.get_windows()

    print("🖥️  JARVIX System Health Check")
    print("=" * 40)

    if info:
        print(f"\n📊 Resources:")
        print(f"  CPU Usage:    {info.get('cpu_percent', 'N/A')}%")
        mem = info.get('memory', {})
        print(f"  RAM:          {mem.get('percent', 'N/A')}% used")
        print(f"                {mem.get('available', 0)//1024**3}GB available")
        disk = info.get('disk', {})
        print(f"  Disk:         {disk.get('percent', 'N/A')}% used")
        print(f"                {disk.get('free', 0)//1024**3}GB free")
        print(f"  Processes:    {info.get('processes', 'N/A')}")

    if windows:
        print(f"\n🪟 Open Windows ({len(windows)}):")
        for w in windows[:10]:
            print(f"  • {w['title'][:60]}")

    print("\n✅ Health check complete")


# ─────────────────────────────────────────────
# CLI Runner
# ─────────────────────────────────────────────

async def main():
    import argparse
    parser = argparse.ArgumentParser(description="JARVIX Automation Routines")
    parser.add_argument("routine", choices=[
        "morning", "organize", "screenshot_ocr",
        "health", "large_files", "rename"
    ])
    parser.add_argument("--path", help="Directory path")
    parser.add_argument("--prefix", default="file", help="Rename prefix")
    parser.add_argument("--min-mb", type=float, default=100, help="Min size in MB")
    args = parser.parse_args()

    if args.routine == "morning":
        await morning_setup()
    elif args.routine == "organize":
        await organize_downloads(args.path)
    elif args.routine == "screenshot_ocr":
        await screenshot_to_text()
    elif args.routine == "health":
        await system_health_check()
    elif args.routine == "large_files":
        await find_large_files(args.path or "C:/Users", args.min_mb)
    elif args.routine == "rename":
        await bulk_rename(args.path or ".", args.prefix)


if __name__ == "__main__":
    asyncio.run(main())
