from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QThread, Signal

from .capture import capture_region
from .config import AppConfig
from .detector import find_unread_rows
from .models import RecognitionResult
from .ocr import build_provider
from .parser import parse_records
from .state import DedupeStore
from .word_writer import append_records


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
            store = DedupeStore()
        except Exception as exc:
            self.result_ready.emit(RecognitionResult(records=[], raw_text="", error=f"识别初始化失败: {exc}"))
            return
        interval_ms = max(1, int(self.config.interval_seconds)) * 1000
        while self._running:
            try:
                result = self.recognize_once(provider, store)
                self.result_ready.emit(result)
            except Exception as exc:
                self.result_ready.emit(RecognitionResult(records=[], raw_text="", error=f"识别循环失败: {exc}"))
            self.msleep(interval_ms)

    def recognize_once(self, provider, store: DedupeStore) -> RecognitionResult:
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

            new_records = []
            duplicate_count = 0
            new_keys = []
            for record in all_records:
                if store.contains(record.dedupe_key) or record.dedupe_key in new_keys:
                    duplicate_count += 1
                    continue
                new_records.append(record)
                new_keys.append(record.dedupe_key)

            append_records(
                self.config.word_path,
                new_records,
                self.config.document_format,
                self.config.time_mode,
            )
            store.add_many(new_keys)
            return RecognitionResult(
                records=new_records,
                raw_text="\n".join(raw_parts),
                written_count=len(new_records),
                duplicate_count=duplicate_count,
                error="; ".join(errors) if errors else None,
            )
        except Exception as exc:
            return RecognitionResult(records=[], raw_text="", error=str(exc))
