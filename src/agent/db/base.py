"""Abstract repository base class."""

from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel


class ConversationRecord(BaseModel):
    """Conversation record."""

    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    model_config_json: str | None = None


class MessageRecord(BaseModel):
    """Message record."""

    id: int | None = None
    conversation_id: str
    role: str
    content: str
    tool_calls_json: str | None = None
    tool_results_json: str | None = None
    model: str | None = None
    created_at: datetime | None = None


class AbstractRepository(ABC):
    """
    Abstract repository base class.

    All database operations are defined here.
    SQLite and MySQL both implement this interface.
    """

    @abstractmethod
    def init_db(self) -> None:
        """Initialize database (create tables, etc.)."""
        ...

    @abstractmethod
    def create_conversation(
        self, title: str, model_config: str | None = None
    ) -> ConversationRecord:
        """Create a new conversation."""
        ...

    @abstractmethod
    def get_conversation(self, conversation_id: str) -> ConversationRecord | None:
        """Get a conversation by ID."""
        ...

    @abstractmethod
    def list_conversations(self, limit: int = 50) -> list[ConversationRecord]:
        """List recent conversations."""
        ...

    @abstractmethod
    def update_conversation(
        self, conversation_id: str, title: str | None = None
    ) -> None:
        """Update conversation title."""
        ...

    @abstractmethod
    def delete_conversation(self, conversation_id: str) -> None:
        """Delete a conversation and all its messages."""
        ...

    @abstractmethod
    def add_message(self, message: MessageRecord) -> MessageRecord:
        """Add a message, return record with id."""
        ...

    @abstractmethod
    def get_messages(
        self, conversation_id: str, limit: int | None = None
    ) -> list[MessageRecord]:
        """Get messages for a conversation."""
        ...

    @abstractmethod
    def delete_messages(self, conversation_id: str) -> None:
        """Delete all messages for a conversation."""
        ...

    @abstractmethod
    def close(self) -> None:
        """Close database connection."""
        ...
