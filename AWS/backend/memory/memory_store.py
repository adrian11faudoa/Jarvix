"""
JARVIX Memory Store
Persistent long-term memory using ChromaDB + SQLite
Semantic search, conversation history, user preferences
"""

import asyncio
import json
import uuid
from datetime import datetime
from typing import List, Dict, Optional, Any
from loguru import logger

from backend.core.config import settings


class MemoryStore:
    def __init__(self):
        self.chroma_client = None
        self.collection = None
        self.embedding_fn = None

    async def initialize(self):
        """Initialize ChromaDB and embedding model"""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._init_chroma)

    def _init_chroma(self):
        try:
            import chromadb
            from chromadb.utils import embedding_functions

            self.chroma_client = chromadb.PersistentClient(
                path=settings.CHROMA_PERSIST_DIR
            )

            self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=settings.EMBEDDING_MODEL
            )

            self.collection = self.chroma_client.get_or_create_collection(
                name="jarvix_memory",
                embedding_function=self.embedding_fn,
                metadata={"hnsw:space": "cosine"}
            )
            logger.info(f"✅ ChromaDB initialized ({self.collection.count()} memories)")
        except ImportError:
            logger.warning("ChromaDB not installed - memory search disabled")
        except Exception as e:
            logger.error(f"ChromaDB init error: {e}")

    async def add_memory(
        self,
        content: str,
        category: str = "general",
        tags: List[str] = None,
        importance: float = 0.5,
        metadata: Dict = None,
    ) -> str:
        """Add a memory to the store"""
        memory_id = str(uuid.uuid4())

        # Save to SQLite
        from backend.core.database import AsyncSessionLocal, Memory
        async with AsyncSessionLocal() as session:
            mem = Memory(
                id=memory_id,
                content=content,
                category=category,
                tags={"tags": tags or []},
                importance=importance,
                meta=metadata,
            )
            session.add(mem)
            await session.commit()

        # Index in ChromaDB for semantic search
        if self.collection:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.collection.add(
                    ids=[memory_id],
                    documents=[content],
                    metadatas=[{
                        "category": category,
                        "importance": importance,
                        "tags": json.dumps(tags or []),
                        "created_at": datetime.utcnow().isoformat(),
                    }]
                )
            )

        logger.debug(f"Memory stored: {memory_id} [{category}]")
        return memory_id

    async def search_memories(
        self,
        query: str,
        n_results: int = None,
        category: Optional[str] = None,
        min_importance: float = 0.0,
    ) -> List[Dict]:
        """Semantic search through memories"""
        if not self.collection:
            return []

        n_results = n_results or settings.MEMORY_MAX_RESULTS

        where = {}
        if category:
            where["category"] = category
        if min_importance > 0:
            where["importance"] = {"$gte": min_importance}

        try:
            loop = asyncio.get_event_loop()
            results = await loop.run_in_executor(
                None,
                lambda: self.collection.query(
                    query_texts=[query],
                    n_results=min(n_results, self.collection.count() or 1),
                    where=where if where else None,
                    include=["documents", "metadatas", "distances"]
                )
            )

            memories = []
            if results and results["ids"]:
                for i, mid in enumerate(results["ids"][0]):
                    distance = results["distances"][0][i]
                    similarity = 1 - distance
                    if similarity >= settings.MEMORY_SIMILARITY_THRESHOLD:
                        memories.append({
                            "id": mid,
                            "content": results["documents"][0][i],
                            "metadata": results["metadatas"][0][i],
                            "similarity": round(similarity, 3),
                        })
            return memories
        except Exception as e:
            logger.error(f"Memory search error: {e}")
            return []

    async def get_all_memories(
        self,
        category: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict]:
        """Get all memories from SQLite"""
        from backend.core.database import AsyncSessionLocal, Memory
        from sqlalchemy import select, desc

        async with AsyncSessionLocal() as session:
            query = select(Memory).order_by(desc(Memory.importance), desc(Memory.created_at))
            if category:
                query = query.where(Memory.category == category)
            query = query.offset(offset).limit(limit)
            result = await session.execute(query)
            mems = result.scalars().all()
            return [
                {
                    "id": m.id,
                    "content": m.content,
                    "category": m.category,
                    "tags": m.tags,
                    "importance": m.importance,
                    "created_at": m.created_at.isoformat(),
                    "is_pinned": m.is_pinned,
                }
                for m in mems
            ]

    async def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory by ID"""
        from backend.core.database import AsyncSessionLocal, Memory

        async with AsyncSessionLocal() as session:
            mem = await session.get(Memory, memory_id)
            if mem:
                await session.delete(mem)
                await session.commit()

        if self.collection:
            loop = asyncio.get_event_loop()
            try:
                await loop.run_in_executor(
                    None,
                    lambda: self.collection.delete(ids=[memory_id])
                )
            except Exception:
                pass
        return True

    async def get_context_for_query(self, query: str, max_tokens: int = 2000) -> str:
        """Get relevant memory context for a query"""
        memories = await self.search_memories(query, n_results=5)
        if not memories:
            return ""

        context_parts = ["[Relevant Memories]"]
        total_chars = 0
        char_limit = max_tokens * 4  # rough token estimate

        for mem in memories:
            entry = f"- {mem['content'][:300]}"
            if total_chars + len(entry) > char_limit:
                break
            context_parts.append(entry)
            total_chars += len(entry)

        return "\n".join(context_parts)

    async def extract_and_store_memories(self, conversation_text: str, ollama_manager):
        """Use AI to extract important facts from a conversation and store them"""
        prompt = f"""Extract important facts, preferences, and information about the user from this conversation.
Return ONLY a JSON array of strings, each string being a concise memory to store.
Focus on: user preferences, important facts, tasks completed, decisions made.
Ignore small talk. Return [] if nothing important.

Conversation:
{conversation_text[-2000:]}

Return JSON array only:"""

        try:
            response = await ollama_manager.generate(prompt, mode="assistant")
            # Clean response
            response = response.strip()
            if response.startswith("```"):
                response = response.split("```")[1]
                if response.startswith("json"):
                    response = response[4:]

            memories = json.loads(response)
            if isinstance(memories, list):
                for mem in memories[:5]:  # Max 5 memories per conversation
                    if isinstance(mem, str) and len(mem) > 10:
                        await self.add_memory(
                            content=mem,
                            category="conversation",
                            importance=0.6,
                        )
                logger.info(f"Extracted and stored {len(memories)} memories")
        except Exception as e:
            logger.debug(f"Memory extraction skipped: {e}")

    # ─── User Preferences ───────────────────────────────────────────

    async def set_preference(self, key: str, value: str, category: str = "general"):
        from backend.core.database import AsyncSessionLocal, UserPreferences
        from sqlalchemy import select

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(UserPreferences).where(UserPreferences.key == key)
            )
            pref = result.scalar_one_or_none()

            if pref:
                pref.value = value
                pref.category = category
            else:
                pref = UserPreferences(key=key, value=value, category=category)
                session.add(pref)
            await session.commit()

    async def get_preference(self, key: str, default: str = None) -> Optional[str]:
        from backend.core.database import AsyncSessionLocal, UserPreferences
        from sqlalchemy import select

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(UserPreferences).where(UserPreferences.key == key)
            )
            pref = result.scalar_one_or_none()
            return pref.value if pref else default

    async def get_all_preferences(self) -> Dict[str, str]:
        from backend.core.database import AsyncSessionLocal, UserPreferences
        from sqlalchemy import select

        async with AsyncSessionLocal() as session:
            result = await session.execute(select(UserPreferences))
            prefs = result.scalars().all()
            return {p.key: p.value for p in prefs}
