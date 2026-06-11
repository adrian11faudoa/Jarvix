"""
JARVIX Document Processor
PDF, DOCX, TXT, Markdown with RAG pipeline and semantic search
"""

import asyncio
import io
import json
import uuid
from pathlib import Path
from typing import List, Dict, Optional, AsyncGenerator
from loguru import logger

from backend.core.config import settings


class DocumentChunk:
    def __init__(self, doc_id: str, chunk_id: str, content: str, page: int = 0, metadata: Dict = None):
        self.doc_id = doc_id
        self.chunk_id = chunk_id
        self.content = content
        self.page = page
        self.metadata = metadata or {}


class DocumentProcessor:
    def __init__(self, memory_store=None, ollama_manager=None):
        self.memory = memory_store
        self.ollama = ollama_manager
        self.docs_dir = settings.DOCUMENTS_DIR
        self.chroma_collection = None
        self._init_doc_store()

    def _init_doc_store(self):
        """Initialize separate ChromaDB collection for documents"""
        try:
            import chromadb
            from chromadb.utils import embedding_functions

            client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)
            ef = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=settings.EMBEDDING_MODEL
            )
            self.chroma_collection = client.get_or_create_collection(
                name="jarvix_documents",
                embedding_function=ef,
                metadata={"hnsw:space": "cosine"}
            )
            logger.info("✅ Document vector store ready")
        except Exception as e:
            logger.warning(f"Document vector store not available: {e}")

    # ─────────────────────────────────────────────
    # Text Extraction
    # ─────────────────────────────────────────────

    async def extract_text(self, file_path: str) -> str:
        """Extract text from any supported file type"""
        path = Path(file_path)
        suffix = path.suffix.lower()

        loop = asyncio.get_event_loop()

        if suffix == ".pdf":
            return await loop.run_in_executor(None, self._extract_pdf, file_path)
        elif suffix in (".docx", ".doc"):
            return await loop.run_in_executor(None, self._extract_docx, file_path)
        elif suffix in (".txt", ".md", ".markdown", ".rst"):
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                return f.read()
        elif suffix in (".py", ".js", ".ts", ".java", ".cpp", ".c", ".cs", ".go", ".rs"):
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                return f.read()
        elif suffix in (".html", ".htm"):
            return await loop.run_in_executor(None, self._extract_html, file_path)
        elif suffix == ".csv":
            return await loop.run_in_executor(None, self._extract_csv, file_path)
        else:
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
            except Exception:
                return ""

    def _extract_pdf(self, file_path: str) -> str:
        try:
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            pages = []
            for i, page in enumerate(reader.pages):
                text = page.extract_text()
                if text:
                    pages.append(f"[Page {i+1}]\n{text}")
            return "\n\n".join(pages)
        except Exception as e:
            logger.error(f"PDF extraction error: {e}")
            return ""

    def _extract_docx(self, file_path: str) -> str:
        try:
            from docx import Document
            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n\n".join(paragraphs)
        except Exception as e:
            logger.error(f"DOCX extraction error: {e}")
            return ""

    def _extract_html(self, file_path: str) -> str:
        try:
            from bs4 import BeautifulSoup
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                soup = BeautifulSoup(f.read(), 'html.parser')
            for tag in soup(["script", "style"]):
                tag.decompose()
            return soup.get_text(separator='\n', strip=True)
        except Exception as e:
            return ""

    def _extract_csv(self, file_path: str) -> str:
        try:
            import csv
            rows = []
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                reader = csv.reader(f)
                for i, row in enumerate(reader):
                    rows.append(", ".join(row))
                    if i > 100:
                        rows.append("... (truncated)")
                        break
            return "\n".join(rows)
        except Exception as e:
            return ""

    # ─────────────────────────────────────────────
    # Chunking
    # ─────────────────────────────────────────────

    def chunk_text(
        self,
        text: str,
        doc_id: str,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
    ) -> List[DocumentChunk]:
        """Split text into overlapping chunks"""
        words = text.split()
        chunks = []
        i = 0
        chunk_num = 0

        while i < len(words):
            chunk_words = words[i:i + chunk_size]
            chunk_content = " ".join(chunk_words)

            chunks.append(DocumentChunk(
                doc_id=doc_id,
                chunk_id=f"{doc_id}_chunk_{chunk_num}",
                content=chunk_content,
                page=chunk_num,
            ))

            chunk_num += 1
            i += chunk_size - chunk_overlap

        return chunks

    # ─────────────────────────────────────────────
    # Indexing
    # ─────────────────────────────────────────────

    async def index_document(self, file_path: str, doc_id: str = None) -> Dict:
        """Extract, chunk, and index a document for RAG"""
        path = Path(file_path)
        doc_id = doc_id or str(uuid.uuid4())

        logger.info(f"Indexing document: {path.name}")

        # Extract text
        text = await self.extract_text(file_path)
        if not text.strip():
            return {"success": False, "error": "No text extracted from document"}

        # Chunk
        chunks = self.chunk_text(text, doc_id)
        logger.info(f"Created {len(chunks)} chunks from {path.name}")

        # Store in vector DB
        chunk_ids = []
        if self.chroma_collection and chunks:
            loop = asyncio.get_event_loop()
            try:
                await loop.run_in_executor(
                    None,
                    lambda: self.chroma_collection.add(
                        ids=[c.chunk_id for c in chunks],
                        documents=[c.content for c in chunks],
                        metadatas=[{
                            "doc_id": doc_id,
                            "filename": path.name,
                            "chunk_index": c.page,
                        } for c in chunks],
                    )
                )
                chunk_ids = [c.chunk_id for c in chunks]
            except Exception as e:
                logger.error(f"Vector indexing error: {e}")

        # Generate summary
        summary = await self._generate_summary(text[:3000])

        # Save to DB
        from backend.core.database import AsyncSessionLocal, Document
        async with AsyncSessionLocal() as session:
            doc = Document(
                id=doc_id,
                filename=path.name,
                filepath=str(path),
                filetype=path.suffix.lower(),
                filesize=path.stat().st_size,
                content=text[:10000],  # Store first 10k chars
                summary=summary,
                chunk_ids={"ids": chunk_ids},
                is_indexed=bool(chunk_ids),
            )
            session.add(doc)
            await session.commit()

        return {
            "success": True,
            "doc_id": doc_id,
            "filename": path.name,
            "chunks": len(chunks),
            "summary": summary,
        }

    async def _generate_summary(self, text: str) -> str:
        """Generate a document summary using AI"""
        if not self.ollama:
            return text[:300] + "..."

        try:
            prompt = f"Summarize this document in 2-3 sentences:\n\n{text[:2000]}"
            return await self.ollama.generate(prompt, mode="assistant", max_tokens=200)
        except Exception:
            return text[:300] + "..."

    # ─────────────────────────────────────────────
    # RAG Search
    # ─────────────────────────────────────────────

    async def search_documents(
        self,
        query: str,
        n_results: int = 5,
        doc_id: Optional[str] = None,
    ) -> List[Dict]:
        """Semantic search across indexed documents"""
        if not self.chroma_collection:
            return []

        where = {}
        if doc_id:
            where["doc_id"] = doc_id

        try:
            loop = asyncio.get_event_loop()
            results = await loop.run_in_executor(
                None,
                lambda: self.chroma_collection.query(
                    query_texts=[query],
                    n_results=min(n_results, self.chroma_collection.count() or 1),
                    where=where if where else None,
                    include=["documents", "metadatas", "distances"],
                )
            )

            chunks = []
            if results and results["ids"]:
                for i, cid in enumerate(results["ids"][0]):
                    distance = results["distances"][0][i]
                    chunks.append({
                        "chunk_id": cid,
                        "content": results["documents"][0][i],
                        "metadata": results["metadatas"][0][i],
                        "similarity": round(1 - distance, 3),
                    })
            return chunks
        except Exception as e:
            logger.error(f"Document search error: {e}")
            return []

    async def answer_from_documents(
        self,
        question: str,
        doc_id: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """RAG: answer a question using document context"""
        # Search relevant chunks
        chunks = await self.search_documents(question, n_results=5, doc_id=doc_id)

        if not chunks:
            yield "No relevant documents found. Please upload and index documents first."
            return

        # Build context
        context_parts = []
        for chunk in chunks:
            filename = chunk["metadata"].get("filename", "Unknown")
            context_parts.append(f"[From: {filename}]\n{chunk['content']}")

        context = "\n\n---\n\n".join(context_parts)

        system = f"""You are Jarvix document assistant. Answer questions using ONLY the provided document context.
If the answer isn't in the context, say so clearly. Cite the source document when possible.

Document Context:
{context}"""

        if self.ollama:
            async for token in self.ollama.generate_stream(question, system=system, mode="assistant"):
                yield token
        else:
            yield "Ollama not available for document Q&A."

    # ─────────────────────────────────────────────
    # Document Management
    # ─────────────────────────────────────────────

    async def list_documents(self) -> List[Dict]:
        from backend.core.database import AsyncSessionLocal, Document
        from sqlalchemy import select, desc

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Document).order_by(desc(Document.created_at))
            )
            docs = result.scalars().all()
            return [
                {
                    "id": d.id,
                    "filename": d.filename,
                    "filetype": d.filetype,
                    "filesize": d.filesize,
                    "summary": d.summary,
                    "is_indexed": d.is_indexed,
                    "created_at": d.created_at.isoformat(),
                }
                for d in docs
            ]

    async def delete_document(self, doc_id: str) -> bool:
        from backend.core.database import AsyncSessionLocal, Document

        async with AsyncSessionLocal() as session:
            doc = await session.get(Document, doc_id)
            if doc:
                await session.delete(doc)
                await session.commit()

        # Remove from vector store
        if self.chroma_collection:
            try:
                loop = asyncio.get_event_loop()
                results = await loop.run_in_executor(
                    None,
                    lambda: self.chroma_collection.get(where={"doc_id": doc_id})
                )
                if results and results["ids"]:
                    await loop.run_in_executor(
                        None,
                        lambda: self.chroma_collection.delete(ids=results["ids"])
                    )
            except Exception as e:
                logger.error(f"Error removing document chunks: {e}")
        return True
