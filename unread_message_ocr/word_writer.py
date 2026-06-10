from __future__ import annotations

from pathlib import Path

from .models import DocumentFormat, MessageRecord, TimeMode


def record_identity_key(name: str, job: str) -> str:
    return "|".join(part.strip().lower() for part in (name, job))


def format_seen_at(record: MessageRecord) -> str:
    return record.seen_at.strftime("%Y-%m-%d %H:%M:%S")


def load_existing_identity_keys(word_path: str) -> set[str]:
    from docx import Document

    path = Path(word_path)
    if not path.exists():
        return set()

    doc = Document(str(path))
    keys: set[str] = set()
    for table in doc.tables:
        header = [cell.text.strip() for cell in table.rows[0].cells] if table.rows else []
        name_index = find_column(header, "姓名")
        job_index = find_column(header, "工作")
        if name_index is None or job_index is None:
            continue
        for row in table.rows[1:]:
            name = row.cells[name_index].text.strip()
            job = row.cells[job_index].text.strip()
            if name and job:
                keys.add(record_identity_key(name, job))

    for paragraph in doc.paragraphs:
        parsed = parse_line_identity(paragraph.text)
        if parsed:
            keys.add(record_identity_key(*parsed))
    return keys


def upsert_records(
    word_path: str,
    records: list[MessageRecord],
    document_format: DocumentFormat,
    time_mode: TimeMode,
) -> tuple[int, int, int, list[MessageRecord]]:
    if not records:
        return 0, 0, 0, []

    from docx import Document

    path = Path(word_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document(str(path)) if path.exists() else Document()

    existing_keys = load_document_identity_keys(doc)
    seen_in_batch: set[str] = set()
    to_append: list[MessageRecord] = []
    changed_records: list[MessageRecord] = []
    updated_count = 0
    duplicate_count = 0

    for record in records:
        key = record.identity_key
        if key in seen_in_batch:
            duplicate_count += 1
            continue
        seen_in_batch.add(key)
        if key in existing_keys:
            if update_existing_record(doc, record, time_mode):
                updated_count += 1
                changed_records.append(record)
            else:
                duplicate_count += 1
            continue
        to_append.append(record)
        changed_records.append(record)
        existing_keys.add(key)

    if document_format == DocumentFormat.TABLE:
        append_table(doc, to_append, time_mode)
    elif document_format == DocumentFormat.PLAIN_LINES:
        append_plain_lines(doc, to_append, time_mode)
    else:
        append_batch_list(doc, to_append, time_mode)

    if to_append or updated_count:
        doc.save(str(path))
    return len(to_append), updated_count, duplicate_count, changed_records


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


def load_document_identity_keys(doc) -> set[str]:
    keys: set[str] = set()
    for table in doc.tables:
        header = [cell.text.strip() for cell in table.rows[0].cells] if table.rows else []
        name_index = find_column(header, "姓名")
        job_index = find_column(header, "工作")
        if name_index is None or job_index is None:
            continue
        for row in table.rows[1:]:
            name = row.cells[name_index].text.strip()
            job = row.cells[job_index].text.strip()
            if name and job:
                keys.add(record_identity_key(name, job))

    for paragraph in doc.paragraphs:
        parsed = parse_line_identity(paragraph.text)
        if parsed:
            keys.add(record_identity_key(*parsed))
    return keys


def update_existing_record(doc, record: MessageRecord, time_mode: TimeMode) -> bool:
    return update_existing_table_record(doc, record, time_mode) or update_existing_paragraph_record(doc, record, time_mode)


def update_existing_table_record(doc, record: MessageRecord, time_mode: TimeMode) -> bool:
    for table in doc.tables:
        header = [cell.text.strip() for cell in table.rows[0].cells] if table.rows else []
        name_index = find_column(header, "姓名")
        job_index = find_column(header, "工作")
        message_index = find_column(header, "消息")
        time_index = find_column(header, "识别时间")
        if name_index is None or job_index is None or message_index is None:
            continue
        for row in table.rows[1:]:
            name = row.cells[name_index].text.strip()
            job = row.cells[job_index].text.strip()
            if record_identity_key(name, job) != record.identity_key:
                continue
            old_message = row.cells[message_index].text.strip()
            if old_message == record.message:
                return False
            row.cells[message_index].text = record.message
            if time_index is not None and time_mode == TimeMode.PER_ITEM:
                row.cells[time_index].text = format_seen_at(record)
            return True
    return False


def update_existing_paragraph_record(doc, record: MessageRecord, time_mode: TimeMode) -> bool:
    for paragraph in doc.paragraphs:
        parsed = parse_line_identity(paragraph.text)
        if not parsed or record_identity_key(*parsed) != record.identity_key:
            continue
        if parse_line_message(paragraph.text) == record.message:
            return False
        prefix = f"{format_seen_at(record)} " if time_mode == TimeMode.PER_ITEM else ""
        text = f"{prefix}{record.as_line()}"
        if paragraph.text == text:
            return False
        paragraph.text = text
        return True
    return False


def find_column(header: list[str], name: str) -> int | None:
    try:
        return header.index(name)
    except ValueError:
        return None


def parse_line_identity(text: str) -> tuple[str, str] | None:
    body = text.strip()
    if not body:
        return None
    if len(body) >= 20 and body[4:5] == "-" and body[7:8] == "-" and body[10:11] == " ":
        body = body[20:].strip()
    if ":" not in body and "：" not in body:
        return None
    header = body.split(":", 1)[0] if ":" in body else body.split("：", 1)[0]
    if "-" not in header:
        return None
    name, job = header.split("-", 1)
    name = name.strip()
    job = job.strip()
    if not name or not job:
        return None
    return name, job


def parse_line_message(text: str) -> str:
    body = text.strip()
    if len(body) >= 20 and body[4:5] == "-" and body[7:8] == "-" and body[10:11] == " ":
        body = body[20:].strip()
    if ":" in body:
        return body.split(":", 1)[1].strip()
    if "：" in body:
        return body.split("：", 1)[1].strip()
    return ""


def append_table(doc, records: list[MessageRecord], time_mode: TimeMode) -> None:
    if not records:
        return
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
    if not records:
        return
    if time_mode == TimeMode.BATCH:
        doc.add_paragraph(records[0].seen_at.strftime("%Y-%m-%d %H:%M:%S"))
    for record in records:
        prefix = ""
        if time_mode == TimeMode.PER_ITEM:
            prefix = f"{record.seen_at:%Y-%m-%d %H:%M:%S} "
        doc.add_paragraph(f"{prefix}{record.as_line()}")


def append_batch_list(doc, records: list[MessageRecord], time_mode: TimeMode) -> None:
    if not records:
        return
    if time_mode in (TimeMode.BATCH, TimeMode.PER_ITEM):
        doc.add_heading(records[0].seen_at.strftime("%Y-%m-%d %H:%M:%S"), level=2)
    for record in records:
        doc.add_paragraph(record.as_line(), style="List Bullet")
