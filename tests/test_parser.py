from datetime import datetime

from unread_message_ocr.parser import parse_header, parse_records


def test_parse_header_with_space_between_name_and_job():
    assert parse_header("杨莹 自拍馆前台日结300-500+包吃住") == (
        "杨莹",
        "自拍馆前台日结300-500+包吃住",
    )


def test_parse_header_with_dash():
    assert parse_header("吴女士-自拍馆前台日结300-500+包吃住") == (
        "吴女士",
        "自拍馆前台日结300-500+包吃住",
    )


def test_parse_header_without_space_before_job_keyword():
    assert parse_header("程司鑫宇自拍馆前台日结300-500+包吃住") == (
        "程司鑫宇",
        "自拍馆前台日结300-500+包吃住",
    )


def test_parse_records_pairs_header_and_message():
    raw = """
    杨莹 自拍馆前台日结300-500+包吃住
    女生比较喜欢的那种
    14:38
    吴女士 自拍馆前台日结300-500+包吃住
    地址在哪
    """
    records = parse_records(raw, seen_at=datetime(2026, 6, 9, 12, 0, 0))
    assert [record.as_line() for record in records] == [
        "杨莹-自拍馆前台日结300-500+包吃住: 女生比较喜欢的那种",
        "吴女士-自拍馆前台日结300-500+包吃住: 地址在哪",
    ]
