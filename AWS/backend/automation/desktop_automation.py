"""
JARVIX Desktop Automation Engine
Controls mouse, keyboard, windows, files, and applications
"""

import asyncio
import subprocess
import os
import shutil
import time
from pathlib import Path
from typing import Optional, List, Dict, Tuple, Any
from loguru import logger

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.5
except ImportError:
    pyautogui = None

try:
    import pygetwindow as gw
except ImportError:
    gw = None

try:
    import keyboard
except ImportError:
    keyboard = None

try:
    import psutil
except ImportError:
    psutil = None

try:
    from mss import mss
except ImportError:
    mss = None

from backend.core.config import settings


class AutomationResult:
    def __init__(self, success: bool, message: str, data: Any = None):
        self.success = success
        self.message = message
        self.data = data

    def __bool__(self):
        return self.success

    def to_dict(self):
        return {"success": self.success, "message": self.message, "data": self.data}


class DesktopAutomation:
    """Full desktop control and automation"""

    def __init__(self):
        self.screenshot_dir = Path(settings.SCREENSHOT_DIR)
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        self._check_deps()

    def _check_deps(self):
        if not pyautogui:
            logger.warning("pyautogui not installed - mouse/keyboard control disabled")
        if not gw:
            logger.warning("pygetwindow not installed - window management limited")

    # ─────────────────────────────────────────────
    # Applications
    # ─────────────────────────────────────────────

    async def open_application(self, app_name: str) -> AutomationResult:
        """Open an application by name"""
        app_map = {
            "chrome": ["chrome", "google chrome", "chromium"],
            "firefox": ["firefox"],
            "edge": ["msedge", "microsoft edge"],
            "notepad": ["notepad"],
            "calculator": ["calc"],
            "explorer": ["explorer"],
            "cmd": ["cmd", "command prompt"],
            "powershell": ["powershell"],
            "code": ["code", "vscode", "visual studio code"],
            "spotify": ["spotify"],
            "discord": ["discord"],
            "teams": ["teams", "microsoft teams"],
            "word": ["winword", "word"],
            "excel": ["excel"],
            "outlook": ["outlook"],
        }
        
        app_lower = app_name.lower()
        executable = None
        
        # Check our map
        for key, names in app_map.items():
            if app_lower in names or key == app_lower:
                executable = key
                break
        
        if not executable:
            executable = app_lower
        
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda: subprocess.Popen(executable, shell=True)
            )
            await asyncio.sleep(1)  # Give app time to launch
            return AutomationResult(True, f"Opened {app_name}")
        except FileNotFoundError:
            # Try Windows search
            try:
                os.startfile(app_name)
                return AutomationResult(True, f"Opened {app_name}")
            except Exception as e:
                return AutomationResult(False, f"Could not open '{app_name}': {e}")
        except Exception as e:
            return AutomationResult(False, f"Error opening {app_name}: {e}")

    async def close_application(self, app_name: str) -> AutomationResult:
        """Close an application by name"""
        if not psutil:
            return AutomationResult(False, "psutil not installed")
        
        closed = []
        for proc in psutil.process_iter(['pid', 'name']):
            if app_name.lower() in proc.info['name'].lower():
                proc.terminate()
                closed.append(proc.info['name'])
        
        if closed:
            return AutomationResult(True, f"Closed: {', '.join(closed)}")
        return AutomationResult(False, f"No running process found for '{app_name}'")

    # ─────────────────────────────────────────────
    # Mouse & Keyboard
    # ─────────────────────────────────────────────

    async def type_text(self, text: str, interval: float = 0.05) -> AutomationResult:
        """Type text at current cursor position"""
        if not pyautogui:
            return AutomationResult(False, "pyautogui not available")
        
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: pyautogui.typewrite(text, interval=interval))
        return AutomationResult(True, f"Typed: {text[:50]}...")

    async def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> AutomationResult:
        """Click at screen coordinates"""
        if not pyautogui:
            return AutomationResult(False, "pyautogui not available")
        
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: pyautogui.click(x, y, button=button, clicks=clicks)
        )
        return AutomationResult(True, f"Clicked {button} at ({x}, {y})")

    async def move_mouse(self, x: int, y: int, duration: float = 0.5) -> AutomationResult:
        """Move mouse to coordinates"""
        if not pyautogui:
            return AutomationResult(False, "pyautogui not available")
        
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: pyautogui.moveTo(x, y, duration=duration))
        return AutomationResult(True, f"Moved mouse to ({x}, {y})")

    async def press_key(self, key: str) -> AutomationResult:
        """Press a keyboard key"""
        if not pyautogui:
            return AutomationResult(False, "pyautogui not available")
        
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: pyautogui.press(key))
        return AutomationResult(True, f"Pressed key: {key}")

    async def hotkey(self, *keys: str) -> AutomationResult:
        """Press keyboard hotkey combination"""
        if not pyautogui:
            return AutomationResult(False, "pyautogui not available")
        
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: pyautogui.hotkey(*keys))
        return AutomationResult(True, f"Hotkey: {'+'.join(keys)}")

    async def scroll(self, amount: int, x: int = None, y: int = None) -> AutomationResult:
        """Scroll the mouse wheel"""
        if not pyautogui:
            return AutomationResult(False, "pyautogui not available")
        
        loop = asyncio.get_event_loop()
        if x and y:
            await loop.run_in_executor(None, lambda: pyautogui.scroll(amount, x, y))
        else:
            await loop.run_in_executor(None, lambda: pyautogui.scroll(amount))
        return AutomationResult(True, f"Scrolled {amount}")

    # ─────────────────────────────────────────────
    # Screenshots & Screen Reading
    # ─────────────────────────────────────────────

    async def take_screenshot(self, region: Optional[Tuple[int, int, int, int]] = None, save: bool = True) -> Dict:
        """Take a screenshot, optionally of a specific region"""
        try:
            import PIL.ImageGrab as ImageGrab
            import PIL.Image as Image
            
            loop = asyncio.get_event_loop()
            
            if region:
                img = await loop.run_in_executor(None, lambda: ImageGrab.grab(bbox=region))
            else:
                img = await loop.run_in_executor(None, ImageGrab.grab)
            
            import io
            import base64
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            img_bytes = buffer.getvalue()
            img_b64 = base64.b64encode(img_bytes).decode()
            
            filepath = None
            if save:
                from datetime import datetime
                filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                filepath = str(self.screenshot_dir / filename)
                img.save(filepath)
            
            return {
                "success": True,
                "filepath": filepath,
                "base64": img_b64,
                "size": {"width": img.width, "height": img.height}
            }
        except Exception as e:
            logger.error(f"Screenshot error: {e}")
            return {"success": False, "error": str(e)}

    async def find_on_screen(self, image_path: str, confidence: float = 0.9) -> Optional[Tuple[int, int]]:
        """Find an image on screen and return its coordinates"""
        if not pyautogui:
            return None
        
        try:
            loop = asyncio.get_event_loop()
            location = await loop.run_in_executor(
                None,
                lambda: pyautogui.locateCenterOnScreen(image_path, confidence=confidence)
            )
            return location
        except Exception:
            return None

    async def read_screen_text(self, region: Optional[Tuple] = None) -> str:
        """OCR the screen or a region"""
        try:
            screenshot = await self.take_screenshot(region=region, save=False)
            if not screenshot["success"]:
                return ""
            
            import base64
            import io
            from PIL import Image
            img_data = base64.b64decode(screenshot["base64"])
            img = Image.open(io.BytesIO(img_data))
            
            try:
                import pytesseract
                loop = asyncio.get_event_loop()
                text = await loop.run_in_executor(None, lambda: pytesseract.image_to_string(img))
                return text.strip()
            except Exception:
                return ""
        except Exception as e:
            logger.error(f"OCR error: {e}")
            return ""

    # ─────────────────────────────────────────────
    # Window Management
    # ─────────────────────────────────────────────

    async def get_windows(self) -> List[Dict]:
        """List all open windows"""
        if not gw:
            return []
        
        windows = []
        for win in gw.getAllWindows():
            if win.title:
                windows.append({
                    "title": win.title,
                    "left": win.left,
                    "top": win.top,
                    "width": win.width,
                    "height": win.height,
                    "is_active": win.isActive,
                })
        return windows

    async def focus_window(self, title_contains: str) -> AutomationResult:
        """Focus a window by title substring"""
        if not gw:
            return AutomationResult(False, "pygetwindow not available")
        
        windows = gw.getWindowsWithTitle(title_contains)
        if windows:
            windows[0].activate()
            return AutomationResult(True, f"Focused: {windows[0].title}")
        return AutomationResult(False, f"Window not found: {title_contains}")

    async def minimize_window(self, title_contains: str) -> AutomationResult:
        """Minimize a window"""
        if not gw:
            return AutomationResult(False, "pygetwindow not available")
        
        windows = gw.getWindowsWithTitle(title_contains)
        if windows:
            windows[0].minimize()
            return AutomationResult(True, f"Minimized: {windows[0].title}")
        return AutomationResult(False, f"Window not found: {title_contains}")

    async def maximize_window(self, title_contains: str) -> AutomationResult:
        """Maximize a window"""
        if not gw:
            return AutomationResult(False, "pygetwindow not available")
        
        windows = gw.getWindowsWithTitle(title_contains)
        if windows:
            windows[0].maximize()
            return AutomationResult(True, f"Maximized: {windows[0].title}")
        return AutomationResult(False, f"Window not found: {title_contains}")

    # ─────────────────────────────────────────────
    # File Operations
    # ─────────────────────────────────────────────

    async def list_files(self, directory: str, pattern: str = "*") -> List[Dict]:
        """List files in a directory"""
        path = Path(directory)
        if not path.exists():
            return []
        
        files = []
        for item in path.glob(pattern):
            stat = item.stat()
            files.append({
                "name": item.name,
                "path": str(item),
                "is_dir": item.is_dir(),
                "size": stat.st_size,
                "modified": stat.st_mtime,
            })
        return files

    async def copy_file(self, src: str, dst: str) -> AutomationResult:
        try:
            shutil.copy2(src, dst)
            return AutomationResult(True, f"Copied {src} → {dst}")
        except Exception as e:
            return AutomationResult(False, str(e))

    async def move_file(self, src: str, dst: str) -> AutomationResult:
        try:
            shutil.move(src, dst)
            return AutomationResult(True, f"Moved {src} → {dst}")
        except Exception as e:
            return AutomationResult(False, str(e))

    async def delete_file(self, path: str) -> AutomationResult:
        try:
            p = Path(path)
            if p.is_dir():
                shutil.rmtree(path)
            else:
                p.unlink()
            return AutomationResult(True, f"Deleted {path}")
        except Exception as e:
            return AutomationResult(False, str(e))

    async def search_files(self, directory: str, query: str) -> List[str]:
        """Search for files by name"""
        results = []
        path = Path(directory)
        try:
            for item in path.rglob(f"*{query}*"):
                results.append(str(item))
        except Exception as e:
            logger.error(f"File search error: {e}")
        return results[:50]

    async def read_file(self, path: str) -> AutomationResult:
        """Read text content of a file"""
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            return AutomationResult(True, "File read", content)
        except Exception as e:
            return AutomationResult(False, str(e))

    async def write_file(self, path: str, content: str) -> AutomationResult:
        """Write content to a file"""
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            return AutomationResult(True, f"Written to {path}")
        except Exception as e:
            return AutomationResult(False, str(e))

    # ─────────────────────────────────────────────
    # Clipboard
    # ─────────────────────────────────────────────

    async def get_clipboard(self) -> str:
        """Get current clipboard content"""
        try:
            import pyperclip
            return pyperclip.paste()
        except Exception:
            return ""

    async def set_clipboard(self, text: str) -> AutomationResult:
        """Set clipboard content"""
        try:
            import pyperclip
            pyperclip.copy(text)
            return AutomationResult(True, "Clipboard updated")
        except Exception as e:
            return AutomationResult(False, str(e))

    # ─────────────────────────────────────────────
    # System
    # ─────────────────────────────────────────────

    async def run_command(self, command: str, shell: bool = True, timeout: int = 30) -> AutomationResult:
        """Execute a shell command"""
        try:
            result = await asyncio.wait_for(
                asyncio.create_subprocess_shell(
                    command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                ),
                timeout=timeout
            )
            stdout, stderr = await result.communicate()
            output = stdout.decode('utf-8', errors='ignore')
            errors = stderr.decode('utf-8', errors='ignore')
            
            return AutomationResult(
                result.returncode == 0,
                f"Command executed (code {result.returncode})",
                {"stdout": output, "stderr": errors}
            )
        except asyncio.TimeoutError:
            return AutomationResult(False, f"Command timed out after {timeout}s")
        except Exception as e:
            return AutomationResult(False, str(e))

    async def get_system_info(self) -> Dict:
        """Get system resource information"""
        if not psutil:
            return {}
        
        return {
            "cpu_percent": psutil.cpu_percent(interval=1),
            "memory": {
                "total": psutil.virtual_memory().total,
                "available": psutil.virtual_memory().available,
                "percent": psutil.virtual_memory().percent,
            },
            "disk": {
                "total": psutil.disk_usage('/').total,
                "free": psutil.disk_usage('/').free,
                "percent": psutil.disk_usage('/').percent,
            },
            "processes": len(psutil.pids()),
        }
