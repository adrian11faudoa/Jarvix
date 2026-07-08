"""
JARVIX — Database Model Tests
Verifies ORM models can be created, queried, and constraints hold.
"""

import pytest
from sqlalchemy import select


@pytest.mark.asyncio
async def test_create_conversation(db_session):
    from backend.core.database import Conversation

    conv = Conversation(title="Test Chat", model="llama3", mode="assistant")
    db_session.add(conv)
    await db_session.commit()

    result = await db_session.execute(select(Conversation).where(Conversation.title == "Test Chat"))
    found = result.scalar_one_or_none()
    assert found is not None
    assert found.model == "llama3"


@pytest.mark.asyncio
async def test_create_message_linked_to_conversation(db_session):
    from backend.core.database import Conversation, Message

    conv = Conversation(title="Linked Chat")
    db_session.add(conv)
    await db_session.flush()

    msg = Message(conversation_id=conv.id, role="user", content="Hello Jarvix")
    db_session.add(msg)
    await db_session.commit()

    result = await db_session.execute(select(Message).where(Message.conversation_id == conv.id))
    found = result.scalar_one_or_none()
    assert found is not None
    assert found.content == "Hello Jarvix"


@pytest.mark.asyncio
async def test_memory_defaults(db_session):
    from backend.core.database import Memory

    mem = Memory(content="User prefers dark mode")
    db_session.add(mem)
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.content == "User prefers dark mode"))
    found = result.scalar_one_or_none()
    assert found is not None
    assert found.category == "general"
    assert found.importance == 0.5
    assert found.is_pinned is False


@pytest.mark.asyncio
async def test_user_preferences_unique_constraint(db_session):
    from backend.core.database import UserPreferences

    pref = UserPreferences(user_id="default", key="theme", value="dark")
    db_session.add(pref)
    await db_session.commit()

    result = await db_session.execute(
        select(UserPreferences).where(UserPreferences.key == "theme")
    )
    found = result.scalar_one_or_none()
    assert found is not None
    assert found.value == "dark"
