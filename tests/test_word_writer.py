from datetime import datetime
from pathlib import Path

from docx import Document

from unread_message_ocr.models import DocumentFormat, MessageRecord, TimeMode
from unread_message_ocr.word_writer import append_records, load_existing_identity_keys, upsert_records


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


def test_upsert_table_updates_existing_name_and_job(tmp_path: Path):
    path = tmp_path / "out.docx"
    first = MessageRecord(
        name="杨莹",
        job="自拍馆前台",
        message="女生比较喜欢的那种",
        seen_at=datetime(2026, 6, 9, 12, 0, 0),
    )
    second = MessageRecord(
        name="杨莹",
        job="自拍馆前台",
        message="现在还在招吗",
        seen_at=datetime(2026, 6, 9, 12, 5, 0),
    )

    assert upsert_records(str(path), [first], DocumentFormat.TABLE, TimeMode.PER_ITEM)[:3] == (1, 0, 0)
    assert upsert_records(str(path), [second], DocumentFormat.TABLE, TimeMode.PER_ITEM)[:3] == (0, 1, 0)

    doc = Document(str(path))
    table = doc.tables[0]
    assert len(table.rows) == 2
    cells = [cell.text for cell in table.rows[1].cells]
    assert cells == ["2026-06-09 12:05:00", "杨莹", "自拍馆前台", "现在还在招吗"]


def test_upsert_table_skips_same_name_job_and_message(tmp_path: Path):
    path = tmp_path / "out.docx"
    record = MessageRecord(
        name="杨莹",
        job="自拍馆前台",
        message="女生比较喜欢的那种",
        seen_at=datetime(2026, 6, 9, 12, 0, 0),
    )

    upsert_records(str(path), [record], DocumentFormat.TABLE, TimeMode.PER_ITEM)
    written_count, updated_count, duplicate_count, changed_records = upsert_records(
        str(path),
        [
            MessageRecord(
                name="杨莹",
                job="自拍馆前台",
                message="女生比较喜欢的那种",
                seen_at=datetime(2026, 6, 9, 12, 5, 0),
            )
        ],
        DocumentFormat.TABLE,
        TimeMode.PER_ITEM,
    )

    assert (written_count, updated_count, duplicate_count) == (0, 0, 1)
    assert changed_records == []


def test_load_existing_identity_keys_reads_word_table(tmp_path: Path):
    path = tmp_path / "out.docx"
    record = MessageRecord(
        name="杨莹",
        job="自拍馆前台",
        message="女生比较喜欢的那种",
        seen_at=datetime(2026, 6, 9, 12, 0, 0),
    )

    upsert_records(str(path), [record], DocumentFormat.TABLE, TimeMode.NONE)

    assert load_existing_identity_keys(str(path)) == {"杨莹|自拍馆前台"}
