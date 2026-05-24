"""
JARVIX API Routers
All FastAPI route handlers
"""

import asyncio
import base64
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import (
    APIRouter, WebSocket, WebSocketDisconnect,
    UploadFile, File, Form, Depends, HTTPException, Request
)
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from loguru import logger

from backend.core.config import settings
from backend.core.database import get_db, Conversation, Message, AsyncSessionLocal
from sqlalchemy import select, desc


# ─────────────────────────────────────────────
# Pydantic Models
# ─────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    model: Optional[str] = None
    mode: str = "assistant"
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    images: Optional[List[str]] = None  # base64 images


class VoiceRequest(BaseModel):
    text: str
    interrupt: bool = True


class AgentRunRequest(BaseModel):
    agent_id: str
    task: str


class MemoryAddRequest(BaseModel):
    content: str
    category: str = "general"
    tags: Optional[List[str]] = None
    importance: float = 0.5


class AutomationRequest(BaseModel):
    action: str
    params: Dict[str, Any] = {}


class SettingsUpdateRequest(BaseModel):
    key: str
    value: Any


# ─────────────────────────────────────────────
# Chat Router
# ─────────────────────────────────────────────

chat_router = APIRouter()


@chat_router.post("/stream")
async def chat_stream(request: ChatRequest, req: Request):
    """Streaming chat endpoint"""
    ollama = req.app.state.ollama
    memory = req.app.state.memory

    # Get or create conversation
    conv_id = request.conversation_id or str(uuid.uuid4())

    # Load conversation history
    history = []
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Message)
            .where(Message.conversation_id == conv_id)
            .order_by(Message.created_at)
            .limit(40)
        )
        msgs = result.scalars().all()
        for m in msgs:
            history.append({"role": m.role, "content": m.content})

    # Get relevant memories
    mem_context = await memory.get_context_for_query(request.message)

    # Enhance message with memory context
    full_message = request.message
    if mem_context:
        full_message = f"{mem_context}\n\nUser: {request.message}"

    async def generate():
        full_response = []
        try:
            async for token in ollama.generate_stream(
                prompt=full_message,
                model=request.model,
                mode=request.mode,
                conversation_history=history,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                images=request.images,
            ):
                full_response.append(token)
                yield f"data: {json.dumps({'token': token, 'conv_id': conv_id})}\n\n"

            # Save messages to DB
            complete = "".join(full_response)
            async with AsyncSessionLocal() as session:
                # Ensure conversation exists
                conv = await session.get(Conversation, conv_id)
                if not conv:
                    conv = Conversation(
                        id=conv_id,
                        model=request.model or ollama.current_model,
                        mode=request.mode,
                        title=request.message[:50],
                    )
                    session.add(conv)

                # Save user message
                user_msg = Message(
                    conversation_id=conv_id,
                    role="user",
                    content=request.message,
                )
                session.add(user_msg)

                # Save assistant message
                ai_msg = Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=complete,
                    model=request.model or ollama.current_model,
                )
                session.add(ai_msg)
                await session.commit()

            yield f"data: {json.dumps({'done': True, 'conv_id': conv_id})}\n\n"

        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )


@chat_router.get("/conversations")
async def get_conversations():
    """List all conversations"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Conversation)
            .where(Conversation.is_archived == False)
            .order_by(desc(Conversation.updated_at))
            .limit(50)
        )
        convs = result.scalars().all()
        return [
            {
                "id": c.id,
                "title": c.title,
                "model": c.model,
                "mode": c.mode,
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
            }
            for c in convs
        ]


@chat_router.get("/conversations/{conv_id}/messages")
async def get_messages(conv_id: str):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Message)
            .where(Message.conversation_id == conv_id)
            .order_by(Message.created_at)
        )
        msgs = result.scalars().all()
        return [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "model": m.model,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ]


@chat_router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str):
    async with AsyncSessionLocal() as session:
        conv = await session.get(Conversation, conv_id)
        if conv:
            await session.delete(conv)
            await session.commit()
    return {"success": True}


# ─────────────────────────────────────────────
# Voice Router
# ─────────────────────────────────────────────

voice_router = APIRouter()


@voice_router.post("/speak")
async def text_to_speech(request: VoiceRequest, req: Request):
    """Convert text to speech and return audio"""
    voice = req.app.state.voice
    audio = await voice.speak(request.text, interrupt=request.interrupt)

    if audio:
        return StreamingResponse(
            iter([audio]),
            media_type="audio/wav",
            headers={"Content-Disposition": "attachment; filename=speech.wav"}
        )
    return JSONResponse({"success": True, "message": "Spoken (no audio data)"})


@voice_router.post("/transcribe")
async def transcribe_audio(audio: UploadFile = File(...), req: Request = None):
    """Transcribe uploaded audio to text"""
    voice = req.app.state.voice
    audio_bytes = await audio.read()
    text = await voice.transcribe(audio_bytes)
    return {"text": text, "success": bool(text)}


@voice_router.post("/start_listening")
async def start_listening(mode: str = "push_to_talk", req: Request = None):
    return {"status": "listening", "mode": mode}


@voice_router.post("/stop_listening")
async def stop_listening(req: Request):
    await req.app.state.voice.stop_listening()
    return {"status": "stopped"}


# ─────────────────────────────────────────────
# Agents Router
# ─────────────────────────────────────────────

agents_router = APIRouter()


@agents_router.get("/")
async def list_agents(req: Request):
    from backend.agents.agent_manager import AgentManager
    from backend.automation.desktop_automation import DesktopAutomation

    automation = DesktopAutomation()
    manager = AgentManager(automation=automation, ollama_manager=req.app.state.ollama)
    return manager.list_agents()


@agents_router.post("/run")
async def run_agent(request: AgentRunRequest, req: Request):
    """Run an agent on a task - streaming response"""
    from backend.agents.agent_manager import AgentManager
    from backend.automation.desktop_automation import DesktopAutomation

    automation = DesktopAutomation()
    manager = AgentManager(automation=automation, ollama_manager=req.app.state.ollama)

    steps_buffer = []

    async def on_step(step):
        steps_buffer.append(step)

    async def generate():
        yield f"data: {json.dumps({'status': 'running', 'agent': request.agent_id})}\n\n"
        try:
            result = await manager.run_agent(request.agent_id, request.task, on_step=on_step)
            for step in steps_buffer:
                yield f"data: {json.dumps({'type': 'step', 'data': step})}\n\n"
            yield f"data: {json.dumps({'type': 'complete', 'result': result})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


# ─────────────────────────────────────────────
# Automation Router
# ─────────────────────────────────────────────

automation_router = APIRouter()


@automation_router.post("/execute")
async def execute_automation(request: AutomationRequest):
    """Execute a desktop automation action"""
    from backend.automation.desktop_automation import DesktopAutomation
    auto = DesktopAutomation()

    action_map = {
        "open_app": auto.open_application,
        "close_app": auto.close_application,
        "type_text": auto.type_text,
        "click": auto.click,
        "press_key": auto.press_key,
        "hotkey": auto.hotkey,
        "take_screenshot": auto.take_screenshot,
        "read_screen": auto.read_screen_text,
        "list_files": auto.list_files,
        "run_command": auto.run_command,
        "get_windows": auto.get_windows,
        "focus_window": auto.focus_window,
        "get_clipboard": auto.get_clipboard,
        "set_clipboard": auto.set_clipboard,
        "get_system_info": auto.get_system_info,
    }

    handler = action_map.get(request.action)
    if not handler:
        raise HTTPException(404, f"Unknown action: {request.action}")

    try:
        result = await handler(**request.params)
        if hasattr(result, 'to_dict'):
            return result.to_dict()
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@automation_router.get("/screenshot")
async def take_screenshot():
    auto_module = __import__('backend.automation.desktop_automation', fromlist=['DesktopAutomation'])
    auto = auto_module.DesktopAutomation()
    result = await auto.take_screenshot()
    return result


# ─────────────────────────────────────────────
# Memory Router
# ─────────────────────────────────────────────

memory_router = APIRouter()


@memory_router.get("/")
async def get_memories(req: Request, category: Optional[str] = None, limit: int = 50):
    return await req.app.state.memory.get_all_memories(category=category, limit=limit)


@memory_router.post("/")
async def add_memory(request: MemoryAddRequest, req: Request):
    mid = await req.app.state.memory.add_memory(
        content=request.content,
        category=request.category,
        tags=request.tags,
        importance=request.importance,
    )
    return {"success": True, "id": mid}


@memory_router.post("/search")
async def search_memories(query: str, req: Request):
    results = await req.app.state.memory.search_memories(query)
    return results


@memory_router.delete("/{memory_id}")
async def delete_memory(memory_id: str, req: Request):
    await req.app.state.memory.delete_memory(memory_id)
    return {"success": True}


# ─────────────────────────────────────────────
# Vision Router
# ─────────────────────────────────────────────

vision_router = APIRouter()


@vision_router.post("/analyze")
async def analyze_image(req: Request, image: UploadFile = File(None), prompt: str = Form("Describe this image")):
    """Analyze an image with vision model"""
    ollama = req.app.state.ollama

    images = []
    if image:
        img_bytes = await image.read()
        images = [base64.b64encode(img_bytes).decode()]
    else:
        # Take screenshot
        from backend.automation.desktop_automation import DesktopAutomation
        auto = DesktopAutomation()
        ss = await auto.take_screenshot()
        if ss.get("base64"):
            images = [ss["base64"]]

    if not images:
        return {"error": "No image provided"}

    response = await ollama.generate(
        prompt=prompt,
        images=images,
        mode="assistant",
        model="llava" if "llava" in [m.get("name", "") for m in ollama.available_models] else ollama.current_model,
    )
    return {"analysis": response}


@vision_router.get("/screenshot")
async def screenshot_and_analyze(req: Request, analyze: bool = False):
    from backend.automation.desktop_automation import DesktopAutomation
    auto = DesktopAutomation()
    ss = await auto.take_screenshot()

    if analyze and ss.get("base64") and req.app.state.ollama:
        analysis = await req.app.state.ollama.generate(
            prompt="Describe what you see on this screen. What applications are open? What content is visible?",
            images=[ss["base64"]],
            mode="assistant",
        )
        ss["analysis"] = analysis

    return ss


# ─────────────────────────────────────────────
# Documents Router
# ─────────────────────────────────────────────

documents_router = APIRouter()


@documents_router.get("/")
async def list_documents(req: Request):
    from backend.core.document_processor import DocumentProcessor
    proc = DocumentProcessor(
        memory_store=req.app.state.memory,
        ollama_manager=req.app.state.ollama
    )
    return await proc.list_documents()


@documents_router.post("/upload")
async def upload_document(req: Request, file: UploadFile = File(...)):
    from backend.core.document_processor import DocumentProcessor

    # Save file
    doc_dir = Path(settings.DOCUMENTS_DIR)
    filepath = doc_dir / file.filename
    content = await file.read()
    with open(filepath, 'wb') as f:
        f.write(content)

    proc = DocumentProcessor(
        memory_store=req.app.state.memory,
        ollama_manager=req.app.state.ollama
    )
    result = await proc.index_document(str(filepath))
    return result


@documents_router.post("/ask")
async def ask_document(req: Request, question: str = Form(...), doc_id: Optional[str] = Form(None)):
    from backend.core.document_processor import DocumentProcessor
    proc = DocumentProcessor(
        memory_store=req.app.state.memory,
        ollama_manager=req.app.state.ollama
    )

    async def generate():
        async for token in proc.answer_from_documents(question, doc_id=doc_id):
            yield f"data: {json.dumps({'token': token})}\n\n"
        yield f"data: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@documents_router.delete("/{doc_id}")
async def delete_document(doc_id: str, req: Request):
    from backend.core.document_processor import DocumentProcessor
    proc = DocumentProcessor()
    success = await proc.delete_document(doc_id)
    return {"success": success}


# ─────────────────────────────────────────────
# Models Router
# ─────────────────────────────────────────────

models_router = APIRouter()


@models_router.get("/")
async def list_models(req: Request):
    models = await req.app.state.ollama.refresh_models()
    return {"models": models, "current": req.app.state.ollama.current_model}


@models_router.post("/pull/{model_name}")
async def pull_model(model_name: str, req: Request):
    async def generate():
        async for chunk in req.app.state.ollama.pull_model(model_name):
            yield f"data: {chunk}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@models_router.delete("/{model_name}")
async def delete_model(model_name: str, req: Request):
    success = await req.app.state.ollama.delete_model(model_name)
    return {"success": success}


@models_router.post("/switch/{model_name}")
async def switch_model(model_name: str, req: Request):
    req.app.state.ollama.set_model(model_name)
    return {"success": True, "model": model_name}


@models_router.get("/{model_name}/info")
async def model_info(model_name: str, req: Request):
    return await req.app.state.ollama.model_info(model_name)


# ─────────────────────────────────────────────
# Plugins Router
# ─────────────────────────────────────────────

plugins_router = APIRouter()


@plugins_router.get("/")
async def list_plugins(req: Request):
    return req.app.state.plugins.list_plugins()


@plugins_router.post("/{plugin_id}/reload")
async def reload_plugin(plugin_id: str, req: Request):
    success = await req.app.state.plugins.reload_plugin(plugin_id)
    return {"success": success}


@plugins_router.delete("/{plugin_id}")
async def unload_plugin(plugin_id: str, req: Request):
    success = await req.app.state.plugins.unload_plugin(plugin_id)
    return {"success": success}


# ─────────────────────────────────────────────
# Settings Router
# ─────────────────────────────────────────────

settings_router = APIRouter()


@settings_router.get("/")
async def get_settings(req: Request):
    prefs = await req.app.state.memory.get_all_preferences()
    return {
        "system": {
            "ollama_url": settings.OLLAMA_BASE_URL,
            "default_model": settings.OLLAMA_DEFAULT_MODEL,
            "wake_word": settings.WAKE_WORD,
            "tts_engine": settings.TTS_ENGINE,
            "whisper_model": settings.WHISPER_MODEL,
            "assistant_name": settings.ASSISTANT_NAME,
        },
        "preferences": prefs,
    }


@settings_router.post("/")
async def update_setting(request: SettingsUpdateRequest, req: Request):
    await req.app.state.memory.set_preference(request.key, str(request.value))
    return {"success": True}


# ─────────────────────────────────────────────
# WebSocket Router
# ─────────────────────────────────────────────

websocket_router = APIRouter()

active_connections: Dict[str, WebSocket] = {}


@websocket_router.websocket("/chat/{client_id}")
async def websocket_chat(websocket: WebSocket, client_id: str):
    await websocket.accept()
    active_connections[client_id] = websocket
    logger.info(f"WebSocket connected: {client_id}")

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type", "chat")

            app = websocket.app if hasattr(websocket, 'app') else None

            if msg_type == "chat":
                await websocket.send_json({"type": "status", "message": "thinking"})

                full_response = []
                # Simplified streaming - in production would use app state
                await websocket.send_json({
                    "type": "message",
                    "role": "assistant",
                    "content": "WebSocket chat connected. Use the REST API for full functionality.",
                    "done": True,
                })

            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        active_connections.pop(client_id, None)
        logger.info(f"WebSocket disconnected: {client_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        active_connections.pop(client_id, None)


async def broadcast(message: Dict):
    """Send message to all connected clients"""
    disconnected = []
    for cid, ws in active_connections.items():
        try:
            await ws.send_json(message)
        except Exception:
            disconnected.append(cid)
    for cid in disconnected:
        active_connections.pop(cid, None)


# Export all routers
__all__ = [
    "chat_router", "voice_router", "agents_router",
    "automation_router", "memory_router", "vision_router",
    "documents_router", "plugins_router", "models_router",
    "settings_router", "websocket_router",
]
