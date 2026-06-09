from __future__ import annotations

from pathlib import Path

from .models import DocumentFormat, MessageRecord, TimeMode


def append_records(
    word_path: str,
    records: list[MessageRecord],
    document_format: DocumentFormat,
    time_mode: TimeMode,
) -> None:
    if not records:
        return

    from docx import Document

    path = Path(word_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document(str(path)) if path.exists() else Document()

    if document_format == DocumentFormat.TABLE:
        append_table(doc, records, time_mode)
    elif document_format == DocumentFormat.PLAIN_LINES:
        append_plain_lines(doc, records, time_mode)
    else:
        append_batch_list(doc, records, time_mode)

    doc.save(str(path))


def append_table(doc, records: list[MessageRecord], time_mode: TimeMode) -> None:
    headers = ["姓名", "工作", "消息"]
    if time_mode == TimeMode.PER_ITEM:
        headers.insert(0, "识别时间")

    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for index, header in enumerate(headers):
        table.rows[0].cells[index].text = header
    for record in records:
        cells = table.add_row().cells
        values = [record.name, record.job, record.message]
        if time_mode == TimeMode.PER_ITEM:
            values.insert(0, record.seen_at.strftime("%Y-%m-%d %H:%M:%S"))
        for index, value in enumerate(values):
            cells[index].text = value
    doc.add_paragraph("")


def append_plain_lines(doc, records: list[MessageRecord], time_mode: TimeMode) -> None:
    if time_mode == TimeMode.BATCH:
        doc.add_paragraph(records[0].seen_at.strftime("%Y-%m-%d %H:%M:%S"))
    for record in records:
        prefix = ""
        if time_mode == TimeMode.PER_ITEM:
            prefix = f"{record.seen_at:%Y-%m-%d %H:%M:%S} "
        doc.add_paragraph(f"{prefix}{record.as_line()}")


def append_batch_list(doc, records: list[MessageRecord], time_mode: TimeMode) -> None:
    if time_mode in (TimeMode.BATCH, TimeMode.PER_ITEM):
        doc.add_heading(records[0].seen_at.strftime("%Y-%m-%d %H:%M:%S"), level=2)
    for record in records:
        doc.add_paragraph(record.as_line(), style="List Bullet")
