"""
JARVIX Weather Plugin
Fetches current weather for any location using wttr.in (no API key needed)
"""

import httpx
from backend.plugins.plugin_manager import BasePlugin


class Plugin(BasePlugin):

    async def on_load(self):
        print("[WeatherPlugin] Loaded")

    async def on_message(self, message: str, context: dict):
        """Intercept messages asking about weather"""
        lower = message.lower()
        if "weather" in lower or "temperature" in lower or "forecast" in lower:
            # Extract location — simple heuristic
            words = message.split()
            location = "London"  # default
            for i, w in enumerate(words):
                if w.lower() in ("in", "for", "at") and i + 1 < len(words):
                    location = " ".join(words[i+1:])
                    break
            return await self._get_weather(location)
        return None

    async def on_voice(self, text: str):
        return await self.on_message(text, {})

    def get_commands(self):
        return {"weather": self._weather_command}

    async def _weather_command(self, args: str, context: dict) -> str:
        location = args.strip() or "London"
        return await self._get_weather(location)

    async def _get_weather(self, location: str) -> str:
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    f"https://wttr.in/{location}?format=3",
                    timeout=5,
                    headers={"User-Agent": "JARVIX/1.0"},
                )
                if r.status_code == 200:
                    return f"🌤 Weather for {location}: {r.text.strip()}"
                return f"Could not fetch weather for {location}"
        except Exception as e:
            return f"Weather service unavailable: {e}"
