"""
JARVIX System Monitor Plugin
Reports CPU, RAM, disk usage and top processes
"""

from backend.plugins.plugin_manager import BasePlugin


class Plugin(BasePlugin):

    async def on_load(self):
        print("[SysMonPlugin] Loaded")

    async def on_message(self, message: str, context: dict):
        lower = message.lower()
        if any(k in lower for k in ("cpu", "memory", "ram", "disk space", "system status")):
            return await self._sysinfo_command("", context)
        return None

    def get_commands(self):
        return {
            "sysinfo": self._sysinfo_command,
            "processes": self._processes_command,
            "disk": self._disk_command,
        }

    async def _sysinfo_command(self, args: str, context: dict) -> str:
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=0.5)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage("/")
            return (
                f"📊 System Status:\n"
                f"• CPU: {cpu:.1f}%\n"
                f"• RAM: {mem.percent:.1f}% ({mem.used//1024**2}MB / {mem.total//1024**2}MB)\n"
                f"• Disk: {disk.percent:.1f}% ({disk.free//1024**3}GB free of {disk.total//1024**3}GB)\n"
                f"• Processes: {len(psutil.pids())}"
            )
        except ImportError:
            return "psutil not installed. Run: pip install psutil"

    async def _processes_command(self, args: str, context: dict) -> str:
        try:
            import psutil
            procs = []
            for p in sorted(
                psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]),
                key=lambda x: x.info.get("memory_percent", 0) or 0,
                reverse=True,
            )[:10]:
                procs.append(
                    f"• [{p.info['pid']}] {p.info['name'][:25]:<25} "
                    f"CPU:{p.info.get('cpu_percent',0):.1f}%  "
                    f"MEM:{p.info.get('memory_percent',0):.1f}%"
                )
            return "🔄 Top Processes (by memory):\n" + "\n".join(procs)
        except ImportError:
            return "psutil not installed"

    async def _disk_command(self, args: str, context: dict) -> str:
        try:
            import psutil
            lines = ["💾 Disk Partitions:"]
            for part in psutil.disk_partitions():
                try:
                    usage = psutil.disk_usage(part.mountpoint)
                    lines.append(
                        f"• {part.device} → {part.mountpoint}  "
                        f"{usage.percent:.1f}% used  "
                        f"({usage.free//1024**3}GB free)"
                    )
                except Exception:
                    pass
            return "\n".join(lines)
        except ImportError:
            return "psutil not installed"
