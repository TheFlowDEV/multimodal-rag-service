from enum import StrEnum


class FilePreprocessingStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ChatStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DELETING = "DELETING"


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class VectorModality(StrEnum):
    TEXT = "text"
    IMAGE = "image"
