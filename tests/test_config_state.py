from pathlib import Path

from unread_message_ocr.config import AppConfig, load_config, save_config
from unread_message_ocr.models import CaptureRegion, OcrMode
from unread_message_ocr.state import DedupeStore


def test_config_round_trip(tmp_path: Path):
    path = tmp_path / "config.json"
    config = AppConfig(
        interval_seconds=7,
        region=CaptureRegion(1, 2, 300, 400),
        ocr_mode=OcrMode.QWEN,
        word_path="D:/out.docx",
        keep_region_border_visible=True,
    )
    config.providers["qwen"].api_key = "secret"

    save_config(config, path)
    loaded = load_config(path)

    assert loaded.interval_seconds == 7
    assert loaded.region == CaptureRegion(1, 2, 300, 400)
    assert loaded.ocr_mode == OcrMode.QWEN
    assert loaded.keep_region_border_visible is True
    assert loaded.providers["qwen"].api_key == "secret"


def test_dedupe_store(tmp_path: Path):
    path = tmp_path / "state.json"
    store = DedupeStore(path)
    assert not store.contains("a")
    store.add_many(["a", "b"])

    reloaded = DedupeStore(path)
    assert reloaded.contains("a")
    assert reloaded.contains("b")
