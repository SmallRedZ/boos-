from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class OcrMode(str, Enum):
    OFFLINE = "offline"
    BAIDU = "baidu"
    TENCENT = "tencent"
    ALIYUN = "aliyun"
    QWEN = "qwen"


class DocumentFormat(str, Enum):
    TABLE = "table"
    PLAIN_LINES = "plain_lines"
    BATCH_LIST = "batch_list"


class TimeMode(str, Enum):
    PER_ITEM = "per_item"
    NONE = "none"
    BATCH = "batch"


@dataclass(frozen=True)
class CaptureRegion:
    left: int
    top: int
    width: int
    height: int

    def normalized(self) -> "CaptureRegion":
        left = self.left
        top = self.top
        width = self.width
        height = self.height
        if width < 0:
            left += width
            width = abs(width)
        if height < 0:
            top += height
            height = abs(height)
        return CaptureRegion(left, top, width, height)

    def is_valid(self) -> bool:
        region = self.normalized()
        return region.width >= 20 and region.height >= 20


@dataclass
class MessageRecord:
    name: str
    job: str
    message: str
    seen_at: datetime

    @property
    def dedupe_key(self) -> str:
        return "|".join(
            part.strip().lower()
            for part in (self.name, self.job, self.message)
        )

    @property
    def identity_key(self) -> str:
        return "|".join(
            part.strip().lower()
            for part in (self.name, self.job)
        )

    def as_line(self) -> str:
        return f"{self.name}-{self.job}: {self.message}"


@dataclass
class RecognitionResult:
    records: list[MessageRecord]
    raw_text: str
    written_count: int = 0
    updated_count: int = 0
    duplicate_count: int = 0
    error: str | None = None
