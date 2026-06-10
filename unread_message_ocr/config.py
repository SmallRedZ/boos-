from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .models import CaptureRegion, DocumentFormat, OcrMode, TimeMode


APP_DIR_NAME = "UnreadMessageOCR"


@dataclass
class ProviderConfig:
    api_key: str = ""
    secret_key: str = ""
    endpoint: str = ""
    model: str = ""


@dataclass
class AppConfig:
    interval_seconds: int = 5
    region: CaptureRegion | None = None
    ocr_mode: OcrMode = OcrMode.OFFLINE
    document_format: DocumentFormat = DocumentFormat.TABLE
    time_mode: TimeMode = TimeMode.PER_ITEM
    word_path: str = ""
    keep_region_border_visible: bool = False
    providers: dict[str, ProviderConfig] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for mode in (OcrMode.BAIDU, OcrMode.TENCENT, OcrMode.ALIYUN, OcrMode.QWEN):
            self.providers.setdefault(mode.value, ProviderConfig())
        qwen = self.providers[OcrMode.QWEN.value]
        if not qwen.endpoint:
            qwen.endpoint = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
        if not qwen.model:
            qwen.model = "qwen-vl-ocr-latest"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        region_data = data.get("region")
        region = CaptureRegion(**region_data) if region_data else None
        providers = {
            key: ProviderConfig(**value)
            for key, value in data.get("providers", {}).items()
            if isinstance(value, dict)
        }
        return cls(
            interval_seconds=int(data.get("interval_seconds", 5)),
            region=region,
            ocr_mode=OcrMode(data.get("ocr_mode", OcrMode.OFFLINE.value)),
            document_format=DocumentFormat(data.get("document_format", DocumentFormat.TABLE.value)),
            time_mode=TimeMode(data.get("time_mode", TimeMode.PER_ITEM.value)),
            word_path=str(data.get("word_path", "")),
            keep_region_border_visible=bool(data.get("keep_region_border_visible", False)),
            providers=providers,
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["ocr_mode"] = self.ocr_mode.value
        data["document_format"] = self.document_format.value
        data["time_mode"] = self.time_mode.value
        return data


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        root = Path(base)
    else:
        root = Path.home() / "AppData" / "Roaming"
    path = root / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return app_data_dir() / "config.json"


def state_path() -> Path:
    return app_data_dir() / "state.json"


def load_config(path: Path | None = None) -> AppConfig:
    target = path or config_path()
    if not target.exists():
        return AppConfig()
    try:
        return AppConfig.from_dict(json.loads(target.read_text(encoding="utf-8")))
    except Exception:
        return AppConfig()


def save_config(config: AppConfig, path: Path | None = None) -> None:
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(config.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
