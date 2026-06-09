from datetime import datetime
from pathlib import Path

from unread_message_ocr.models import DocumentFormat, MessageRecord, TimeMode
from unread_message_ocr.word_writer import append_records


def test_append_plain_lines(tmp_path: Path):
    path = tmp_path / "out.docx"
    records = [
        MessageRecord(
            name="杨莹",
            job="自拍馆前台",
            message="女生比较喜欢的那种",
            seen_at=datetime(2026, 6, 9, 12, 0, 0),
        )
    ]

    append_records(str(path), records, DocumentFormat.PLAIN_LINES, TimeMode.NONE)

    assert path.exists()
