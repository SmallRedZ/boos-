from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QThread, Signal

from .capture import capture_region
from .config import AppConfig
from .detector import find_unread_rows
from .models import RecognitionResult
from .ocr import build_provider
from .parser import parse_records
from .word_writer import upsert_records


class RecognitionWorker(QThread):
    result_ready = Signal(object)
    status_changed = Signal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config
        self._running = True

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        try:
            provider = build_provider(self.config)
        except Exception as exc:
            self.result_ready.emit(RecognitionResult(records=[], raw_text="", error=f"识别初始化失败: {exc}"))
            return
        interval_ms = max(1, int(self.config.interval_seconds)) * 1000
        while self._running:
            try:
                result = self.recognize_once(provider)
                self.result_ready.emit(result)
            except Exception as exc:
                self.result_ready.emit(RecognitionResult(records=[], raw_text="", error=f"识别循环失败: {exc}"))
            self.msleep(interval_ms)

    def recognize_once(self, provider) -> RecognitionResult:
        if not self.config.region:
            return RecognitionResult(records=[], raw_text="", error="未选择识别区域")
        if not self.config.word_path:
            return RecognitionResult(records=[], raw_text="", error="未选择 Word 输出位置")

        try:
            image = capture_region(self.config.region)
            rows = find_unread_rows(image)
            if not rows:
                return RecognitionResult(records=[], raw_text="", duplicate_count=0)

            all_records = []
            raw_parts = []
            seen_at = datetime.now()
            errors = []
            for row in rows:
                ocr_result = provider.recognize(row.image)
                if ocr_result.error:
                    errors.append(ocr_result.error)
                    continue
                raw_parts.append(ocr_result.text)
                all_records.extend(parse_records(ocr_result.text, seen_at=seen_at))

            written_count, updated_count, duplicate_count, changed_records = upsert_records(
                self.config.word_path,
                all_records,
                self.config.document_format,
                self.config.time_mode,
            )
            return RecognitionResult(
                records=changed_records,
                raw_text="\n".join(raw_parts),
                written_count=written_count,
                updated_count=updated_count,
                duplicate_count=duplicate_count,
                error="; ".join(errors) if errors else None,
            )
        except Exception as exc:
            return RecognitionResult(records=[], raw_text="", error=str(exc))
