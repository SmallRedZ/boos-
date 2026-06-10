from __future__ import annotations

import re
from datetime import datetime

from .models import MessageRecord


TIME_RE = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b")
UNREAD_RE = re.compile(r"^[0-9]+$")
JOB_START_KEYWORDS = ("自拍馆", "前台", "客服", "店员", "销售", "助理", "文员", "运营")


def clean_ocr_line(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip(" ,，。|")


def parse_records(raw_text: str, seen_at: datetime | None = None) -> list[MessageRecord]:
    """Parse OCR text from the message list into message records.

    The BOSS list commonly OCRs as rows like:
    姓名 岗位标题
    最新消息

    This parser is intentionally tolerant. It skips obvious counters/times and pairs
    a likely name+job line with the following non-time line as the message.
    """
    seen_at = seen_at or datetime.now()
    lines = [
        clean_ocr_line(line)
        for line in raw_text.splitlines()
        if clean_ocr_line(line)
    ]
    filtered = [
        line for line in lines
        if line not in {"全部", "未读", "批量"}
        and not TIME_RE.fullmatch(line)
        and not UNREAD_RE.fullmatch(line)
    ]

    records: list[MessageRecord] = []
    index = 0
    while index < len(filtered):
        header = filtered[index]
        if index + 1 >= len(filtered):
            break
        message = filtered[index + 1]
        parsed = parse_header(header)
        if parsed and message != header:
            name, job = parsed
            records.append(MessageRecord(name=name, job=job, message=message, seen_at=seen_at))
            index += 2
        else:
            index += 1
    return records


def parse_header(header: str) -> tuple[str, str] | None:
    header = clean_ocr_line(header)
    if not header or TIME_RE.search(header):
        return None
    for sep in (" - ", "-", "：", ":"):
        if sep in header:
            left, right = header.split(sep, 1)
            if valid_name(left) and right.strip():
                return left.strip(), right.strip()
    parts = header.split(" ", 1)
    if len(parts) == 2 and valid_name(parts[0]) and len(parts[1]) >= 2:
        return parts[0].strip(), parts[1].strip()
    for keyword in JOB_START_KEYWORDS:
        index = header.find(keyword)
        if index > 0:
            left = header[:index]
            right = header[index:]
            if valid_name(left) and len(right.strip()) >= 2:
                return left.strip(), right.strip()
    match = re.match(r"^([\u4e00-\u9fffA-Za-z]{1,6})(.+)$", header)
    if match and len(match.group(2).strip()) >= 4:
        return match.group(1).strip(), match.group(2).strip()
    return None


def valid_name(value: str) -> bool:
    value = value.strip()
    return 1 <= len(value) <= 12 and not any(ch.isdigit() for ch in value)
