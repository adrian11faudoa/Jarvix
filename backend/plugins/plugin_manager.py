"""
JARVIX Plugin System
Modular plugin architecture with hot reload support
"""

import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable
from loguru import logger

from backend.core.config import settings


class PluginMetadata:
    def __init__(self, data: Dict):
        self.id = data.get("id", "unknown")
        self.name = data.get("name", "Unknown Plugin")
        self.version = data.get("version", "1.0.0")
        self.description = data.get("description", "")
        self.author = data.get("author", "")
        self.commands: List[str] = data.get("commands", [])
        self.ui_panels: List[str] = data.get("ui_panels", [])
        self.enabled = data.get("enabled", True)


class BasePlugin:
    """Base class all plugins must inherit from"""

    metadata: PluginMetadata = None

    def __init__(self):
        self.app = None  # FastAPI app reference
        self.jarvix = None  # Jarvix API reference

    async def on_load(self):
        """Called when plugin is loaded"""
        pass

    async def on_unload(self):
        """Called when plugin is unloaded"""
        pass

    async def on_message(self, message: str, context: Dict) -> Optional[str]:
        """Called on every chat message - return str to intercept, None to pass through"""
        return None

    async def on_voice(self, text: str) -> Optional[str]:
        """Called on voice input"""
        return None

    def get_commands(self) -> Dict[str, Callable]:
        """Return dict of {command_name: handler_fn}"""
        return {}

    def get_tools(self) -> List[Dict]:
        """Return list of tool definitions for agents"""
        return []


class PluginManager:
    def __init__(self):
        self.plugins: Dict[str, BasePlugin] = {}
        self.plugin_meta: Dict[str, PluginMetadata] = {}
        self.commands: Dict[str, Callable] = {}
        self.plugins_dir = Path(settings.PLUGINS_DIR)
        self.plugins_dir.mkdir(parents=True, exist_ok=True)

    async def load_all_plugins(self):
        """Discover and load all plugins from plugins directory"""
        for plugin_dir in self.plugins_dir.iterdir():
            if plugin_dir.is_dir() and not plugin_dir.name.startswith("_"):
                await self.load_plugin(plugin_dir)

    async def load_plugin(self, plugin_path: Path) -> bool:
        """Load a single plugin from directory"""
        manifest_path = plugin_path / "plugin.json"
        main_path = plugin_path / "main.py"

        if not manifest_path.exists() or not main_path.exists():
            return False

        try:
            # Load manifest
            with open(manifest_path) as f:
                manifest_data = json.load(f)

            meta = PluginMetadata(manifest_data)
            if not meta.enabled:
                logger.info(f"Plugin '{meta.name}' is disabled, skipping")
                return False

            # Load module
            spec = importlib.util.spec_from_file_location(
                f"jarvix_plugin_{meta.id}",
                main_path,
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)

            # Instantiate plugin
            if not hasattr(module, "Plugin"):
                logger.error(f"Plugin '{meta.id}' has no Plugin class")
                return False

            plugin_instance: BasePlugin = module.Plugin()
            plugin_instance.metadata = meta

            # Load
            await plugin_instance.on_load()

            self.plugins[meta.id] = plugin_instance
            self.plugin_meta[meta.id] = meta

            # Register commands
            for cmd_name, handler in plugin_instance.get_commands().items():
                self.commands[cmd_name] = handler
                logger.debug(f"Registered command: /{cmd_name}")

            logger.info(f"✅ Loaded plugin: {meta.name} v{meta.version}")
            return True

        except Exception as e:
            logger.error(f"Failed to load plugin from {plugin_path}: {e}")
            return False

    async def unload_plugin(self, plugin_id: str) -> bool:
        """Unload a plugin"""
        if plugin_id not in self.plugins:
            return False

        try:
            plugin = self.plugins[plugin_id]
            await plugin.on_unload()

            # Remove commands
            meta = self.plugin_meta.get(plugin_id)
            if meta:
                for cmd in meta.commands:
                    self.commands.pop(cmd, None)

            del self.plugins[plugin_id]
            del self.plugin_meta[plugin_id]

            logger.info(f"Unloaded plugin: {plugin_id}")
            return True
        except Exception as e:
            logger.error(f"Error unloading plugin {plugin_id}: {e}")
            return False

    async def reload_plugin(self, plugin_id: str) -> bool:
        """Hot reload a plugin"""
        meta = self.plugin_meta.get(plugin_id)
        if not meta:
            return False

        plugin_path = self.plugins_dir / plugin_id
        await self.unload_plugin(plugin_id)
        return await self.load_plugin(plugin_path)

    async def dispatch_message(self, message: str, context: Dict) -> Optional[str]:
        """Pass message through all plugins"""
        for plugin in self.plugins.values():
            try:
                result = await plugin.on_message(message, context)
                if result is not None:
                    return result
            except Exception as e:
                logger.error(f"Plugin message error ({plugin.metadata.id}): {e}")
        return None

    async def execute_command(self, command: str, args: str = "", context: Dict = None) -> Optional[str]:
        """Execute a plugin command"""
        handler = self.commands.get(command)
        if not handler:
            return None

        try:
            if asyncio.iscoroutinefunction(handler):
                return await handler(args, context or {})
            else:
                return handler(args, context or {})
        except Exception as e:
            logger.error(f"Command error ({command}): {e}")
            return f"Error executing /{command}: {e}"

    def list_plugins(self) -> List[Dict]:
        return [
            {
                "id": mid,
                "name": meta.name,
                "version": meta.version,
                "description": meta.description,
                "author": meta.author,
                "commands": meta.commands,
                "enabled": True,
            }
            for mid, meta in self.plugin_meta.items()
        ]
