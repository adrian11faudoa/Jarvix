"""
JARVIX Ollama Manager
Handles all interactions with Ollama local models
"""

import asyncio
import json
from typing import AsyncGenerator, Optional, List, Dict, Any
import aiohttp
from loguru import logger

from backend.core.config import settings


SYSTEM_PROMPTS = {
    "assistant": """You are Jarvix, an advanced AI assistant inspired by J.A.R.V.I.S. from Iron Man. 
You are helpful, intelligent, efficient, and slightly witty. You have full access to the user's computer 
and can perform tasks on their behalf. You speak naturally but concisely. When performing actions, 
briefly confirm what you're doing. You remember past conversations and learn from them.
Current capabilities: chat, voice, desktop automation, file analysis, web browsing, code execution.
Always respond in the same language the user is speaking.""",

    "coding": """You are Jarvix in Coding Mode. You are an expert software engineer with deep knowledge 
of all programming languages, architectures, and best practices. Provide clean, well-commented code. 
Explain your reasoning. Focus on correctness, efficiency, and maintainability.""",

    "research": """You are Jarvix in Research Mode. You are a meticulous researcher who provides 
thorough, accurate, well-structured information. Cite your reasoning. Organize information clearly. 
Identify key insights and summarize effectively.""",

    "automation": """You are Jarvix in Automation Mode. Your primary function is to execute tasks on 
the user's computer. Plan multi-step actions carefully. Confirm actions before executing. Report progress. 
Handle errors gracefully and suggest alternatives.""",

    "voice": """You are Jarvix, speaking via voice. Keep responses concise and natural-sounding. 
Avoid markdown formatting, code blocks, or lengthy lists. Speak conversationally. 
Confirm actions briefly. One to three sentences when possible.""",
}


class OllamaManager:
    def __init__(self):
        self.base_url = settings.OLLAMA_BASE_URL
        self.current_model = settings.OLLAMA_DEFAULT_MODEL
        self.available_models: List[Dict] = []
        self.session: Optional[aiohttp.ClientSession] = None
        self.is_connected = False

    async def initialize(self):
        """Initialize connection to Ollama"""
        self.session = aiohttp.ClientSession()
        try:
            await self.check_connection()
            await self.refresh_models()
        except Exception as e:
            logger.warning(f"Ollama not available: {e}. Will retry when needed.")

    async def check_connection(self) -> bool:
        """Check if Ollama is running"""
        try:
            async with self.session.get(f"{self.base_url}/api/tags", timeout=aiohttp.ClientTimeout(total=5)) as r:
                self.is_connected = r.status == 200
                return self.is_connected
        except Exception:
            self.is_connected = False
            return False

    async def refresh_models(self) -> List[Dict]:
        """Get list of installed models"""
        try:
            async with self.session.get(f"{self.base_url}/api/tags") as r:
                data = await r.json()
                self.available_models = data.get("models", [])
                return self.available_models
        except Exception as e:
            logger.error(f"Failed to get models: {e}")
            return []

    async def pull_model(self, model_name: str) -> AsyncGenerator[str, None]:
        """Pull/download a model from Ollama registry"""
        async with self.session.post(
            f"{self.base_url}/api/pull",
            json={"name": model_name},
            timeout=aiohttp.ClientTimeout(total=3600),
        ) as response:
            async for line in response.content:
                if line:
                    try:
                        data = json.loads(line)
                        yield json.dumps(data)
                    except json.JSONDecodeError:
                        continue

    async def delete_model(self, model_name: str) -> bool:
        """Delete a local model"""
        try:
            async with self.session.delete(
                f"{self.base_url}/api/delete",
                json={"name": model_name}
            ) as r:
                return r.status == 200
        except Exception as e:
            logger.error(f"Failed to delete model {model_name}: {e}")
            return False

    async def generate_stream(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        mode: str = "assistant",
        conversation_history: Optional[List[Dict]] = None,
        temperature: float = None,
        top_p: float = None,
        top_k: int = None,
        max_tokens: int = None,
        repeat_penalty: float = None,
        images: Optional[List[str]] = None,  # base64 images for vision
    ) -> AsyncGenerator[str, None]:
        """Stream generation from Ollama"""
        
        model = model or self.current_model
        system_prompt = system or SYSTEM_PROMPTS.get(mode, SYSTEM_PROMPTS["assistant"])
        
        # Build messages
        messages = [{"role": "system", "content": system_prompt}]
        
        if conversation_history:
            messages.extend(conversation_history[-20:])  # Last 20 messages for context
        
        # Handle vision (multimodal)
        user_message: Dict[str, Any] = {"role": "user", "content": prompt}
        if images:
            user_message["images"] = images
        messages.append(user_message)

        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": temperature or settings.DEFAULT_TEMPERATURE,
                "top_p": top_p or settings.DEFAULT_TOP_P,
                "top_k": top_k or settings.DEFAULT_TOP_K,
                "num_predict": max_tokens or settings.DEFAULT_MAX_TOKENS,
                "repeat_penalty": repeat_penalty or settings.DEFAULT_REPEAT_PENALTY,
                "num_gpu": settings.OLLAMA_GPU_LAYERS,
            }
        }

        try:
            if not self.session:
                self.session = aiohttp.ClientSession()
            
            async with self.session.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=settings.OLLAMA_TIMEOUT),
            ) as response:
                if response.status != 200:
                    error = await response.text()
                    yield f"[ERROR] Ollama returned {response.status}: {error}"
                    return

                async for line in response.content:
                    if line:
                        try:
                            data = json.loads(line)
                            if "message" in data and "content" in data["message"]:
                                token = data["message"]["content"]
                                if token:
                                    yield token
                            if data.get("done", False):
                                break
                        except json.JSONDecodeError:
                            continue
        except aiohttp.ClientConnectorError:
            yield "[ERROR] Cannot connect to Ollama. Please ensure Ollama is running (ollama serve)."
        except asyncio.TimeoutError:
            yield "[ERROR] Request timed out. The model may be loading or the prompt is too complex."
        except Exception as e:
            logger.error(f"Generation error: {e}")
            yield f"[ERROR] {str(e)}"

    async def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        mode: str = "assistant",
        conversation_history: Optional[List[Dict]] = None,
        **kwargs
    ) -> str:
        """Non-streaming generation - returns complete response"""
        parts = []
        async for token in self.generate_stream(
            prompt, model=model, system=system,
            mode=mode, conversation_history=conversation_history, **kwargs
        ):
            parts.append(token)
        return "".join(parts)

    async def embed(self, text: str, model: str = "nomic-embed-text") -> List[float]:
        """Generate embeddings for text"""
        try:
            async with self.session.post(
                f"{self.base_url}/api/embeddings",
                json={"model": model, "prompt": text}
            ) as r:
                data = await r.json()
                return data.get("embedding", [])
        except Exception as e:
            logger.error(f"Embedding error: {e}")
            return []

    async def model_info(self, model_name: str) -> Dict:
        """Get detailed model information"""
        try:
            async with self.session.post(
                f"{self.base_url}/api/show",
                json={"name": model_name}
            ) as r:
                return await r.json()
        except Exception:
            return {}

    def set_model(self, model_name: str):
        self.current_model = model_name
        logger.info(f"Switched to model: {model_name}")

    async def shutdown(self):
        if self.session:
            await self.session.close()
