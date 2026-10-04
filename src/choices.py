from enum import StrEnum


class FilePreprocessingStatus(StrEnum):
    STARTED = "STARTED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
