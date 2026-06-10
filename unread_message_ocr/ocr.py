from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from typing import Protocol
from urllib.parse import urlparse

from PIL import Image

from .config import AppConfig, ProviderConfig
from .models import OcrMode


@dataclass
class OcrResult:
    text: str
    confidence: float | None = None
    error: str | None = None


class OcrProvider(Protocol):
    def recognize(self, image: Image.Image) -> OcrResult:
        ...


class PaddleOcrProvider:
    def __init__(self) -> None:
        self._ocr = None

    def _client(self):
        if self._ocr is None:
            from paddleocr import PaddleOCR

            major_version = paddleocr_major_version()
            if major_version is not None and major_version >= 3:
                raise RuntimeError(
                    "当前安装的 PaddleOCR 3.x 与离线识别代码不兼容，"
                    "请按 requirements.txt 安装 paddleocr<3 和 paddlepaddle<3，"
                    "或切换到在线 OCR 模式。"
                )
            self._ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
        return self._ocr

    def recognize(self, image: Image.Image) -> OcrResult:
        import numpy as np

        try:
            result = self._client().ocr(np.array(image.convert("RGB")), cls=True)
            lines: list[str] = []
            confidences: list[float] = []
            for page in result or []:
                for item in page or []:
                    if len(item) >= 2:
                        text, score = item[1]
                        if text:
                            lines.append(str(text))
                            confidences.append(float(score))
            confidence = sum(confidences) / len(confidences) if confidences else None
            return OcrResult(text="\n".join(lines), confidence=confidence)
        except Exception as exc:
            return OcrResult(text="", error=f"离线 OCR 失败: {exc}")


def paddleocr_major_version() -> int | None:
    try:
        raw_version = version("paddleocr")
    except PackageNotFoundError:
        return None
    try:
        return int(raw_version.split(".", 1)[0])
    except ValueError:
        return None


class NotImplementedCloudProvider:
    def __init__(self, name: str, config: ProviderConfig) -> None:
        self.name = name
        self.config = config

    def recognize(self, image: Image.Image) -> OcrResult:
        if not self.config.api_key:
            return OcrResult(text="", error=f"{self.name} OCR 缺少 API Key")
        return OcrResult(
            text="",
            error=f"{self.name} OCR Provider 已预留配置入口，需补充该账号使用的正式接口签名实现。",
        )


def image_to_base64(image: Image.Image) -> str:
    buffered = io.BytesIO()
    image.convert("RGB").save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode("ascii")


class BaiduOcrProvider:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self._access_token: str | None = None
        self._expires_at = 0.0

    def recognize(self, image: Image.Image) -> OcrResult:
        if not self.config.api_key or not self.config.secret_key:
            return OcrResult(text="", error="百度 OCR 缺少 API Key 或 Secret Key")
        try:
            import requests

            token = self._token()
            endpoint = self.config.endpoint or "https://aip.baidubce.com/rest/2.0/ocr/v1/accurate_basic"
            response = requests.post(
                endpoint,
                params={"access_token": token},
                data={"image": image_to_base64(image)},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30,
            )
            data = response.json()
            if response.status_code >= 400 or "error_code" in data:
                return OcrResult(text="", error=f"百度 OCR 请求失败: {data}")
            words = [item.get("words", "") for item in data.get("words_result", [])]
            return OcrResult(text="\n".join(word for word in words if word))
        except Exception as exc:
            return OcrResult(text="", error=f"百度 OCR 失败: {exc}")

    def _token(self) -> str:
        if self._access_token and time.time() < self._expires_at:
            return self._access_token
        import requests

        response = requests.post(
            "https://aip.baidubce.com/oauth/2.0/token",
            params={
                "grant_type": "client_credentials",
                "client_id": self.config.api_key,
                "client_secret": self.config.secret_key,
            },
            timeout=30,
        )
        data = response.json()
        if "access_token" not in data:
            raise RuntimeError(f"获取百度 access_token 失败: {data}")
        self._access_token = data["access_token"]
        self._expires_at = time.time() + int(data.get("expires_in", 3600)) - 60
        return self._access_token


class TencentOcrProvider:
    service = "ocr"
    host = "ocr.tencentcloudapi.com"
    action = "GeneralBasicOCR"
    version = "2018-11-19"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def recognize(self, image: Image.Image) -> OcrResult:
        if not self.config.api_key or not self.config.secret_key:
            return OcrResult(text="", error="腾讯云 OCR 缺少 SecretId 或 SecretKey")
        try:
            import requests

            payload = {"ImageBase64": image_to_base64(image)}
            body = json.dumps(payload, separators=(",", ":"))
            timestamp = int(time.time())
            authorization = self._authorization(body, timestamp)
            response = requests.post(
                f"https://{self.host}",
                data=body,
                headers={
                    "Authorization": authorization,
                    "Content-Type": "application/json; charset=utf-8",
                    "Host": self.host,
                    "X-TC-Action": self.action,
                    "X-TC-Timestamp": str(timestamp),
                    "X-TC-Version": self.version,
                    "X-TC-Region": self.config.endpoint or "ap-guangzhou",
                },
                timeout=30,
            )
            data = response.json()
            if response.status_code >= 400 or data.get("Response", {}).get("Error"):
                return OcrResult(text="", error=f"腾讯云 OCR 请求失败: {data}")
            items = data.get("Response", {}).get("TextDetections", [])
            lines = [item.get("DetectedText", "") for item in items]
            return OcrResult(text="\n".join(line for line in lines if line))
        except Exception as exc:
            return OcrResult(text="", error=f"腾讯云 OCR 失败: {exc}")

    def _authorization(self, body: str, timestamp: int) -> str:
        date = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
        canonical_headers = f"content-type:application/json; charset=utf-8\nhost:{self.host}\n"
        signed_headers = "content-type;host"
        hashed_request_payload = hashlib.sha256(body.encode("utf-8")).hexdigest()
        canonical_request = "\n".join(
            ["POST", "/", "", canonical_headers, signed_headers, hashed_request_payload]
        )
        credential_scope = f"{date}/{self.service}/tc3_request"
        string_to_sign = "\n".join(
            [
                "TC3-HMAC-SHA256",
                str(timestamp),
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        secret_date = hmac.new(("TC3" + self.config.secret_key).encode("utf-8"), date.encode("utf-8"), hashlib.sha256).digest()
        secret_service = hmac.new(secret_date, self.service.encode("utf-8"), hashlib.sha256).digest()
        secret_signing = hmac.new(secret_service, b"tc3_request", hashlib.sha256).digest()
        signature = hmac.new(secret_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        return (
            "TC3-HMAC-SHA256 "
            f"Credential={self.config.api_key}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )


class AliyunOcrProvider:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def recognize(self, image: Image.Image) -> OcrResult:
        if not self.config.api_key or not self.config.secret_key:
            return OcrResult(text="", error="阿里云 OCR 缺少 AccessKeyId 或 AccessKeySecret")
        try:
            import requests

            endpoint = self.config.endpoint or "https://ocr-api.cn-hangzhou.aliyuncs.com"
            model_or_version = self.config.model or "2021-07-07"
            body = json.dumps({"body": image_to_base64(image)}, separators=(",", ":"))
            headers = self._headers(endpoint, "RecognizeGeneral", model_or_version, body)
            response = requests.post(endpoint, data=body, headers=headers, timeout=30)
            data = response.json()
            if response.status_code >= 400 or data.get("Code"):
                return OcrResult(text="", error=f"阿里云 OCR 请求失败: {data}")
            text = (
                data.get("Data", {}).get("Content")
                or data.get("Data", {}).get("OCRTexts")
                or data.get("Content")
                or ""
            )
            if isinstance(text, list):
                text = "\n".join(str(item) for item in text)
            return OcrResult(text=str(text))
        except Exception as exc:
            return OcrResult(text="", error=f"阿里云 OCR 失败: {exc}")

    def _headers(self, endpoint: str, action: str, version: str, body: str) -> dict[str, str]:
        parsed = urlparse(endpoint)
        host = parsed.netloc
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        nonce = str(uuid.uuid4())
        hashed_body = hashlib.sha256(body.encode("utf-8")).hexdigest()
        headers = {
            "host": host,
            "content-type": "application/json; charset=utf-8",
            "x-acs-action": action,
            "x-acs-version": version,
            "x-acs-date": now,
            "x-acs-signature-nonce": nonce,
            "x-acs-content-sha256": hashed_body,
        }
        signed_names = sorted(headers)
        canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in signed_names)
        signed_headers = ";".join(signed_names)
        canonical_request = "\n".join(["POST", "/", "", canonical_headers, signed_headers, hashed_body])
        string_to_sign = "ACS3-HMAC-SHA256\n" + hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
        signature = hmac.new(
            self.config.secret_key.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        headers["Authorization"] = (
            "ACS3-HMAC-SHA256 "
            f"Credential={self.config.api_key},SignedHeaders={signed_headers},Signature={signature}"
        )
        return headers


class QwenOcrProvider:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def recognize(self, image: Image.Image) -> OcrResult:
        if not self.config.api_key:
            return OcrResult(text="", error="Qwen OCR 缺少 API Key")
        try:
            import requests

            encoded = image_to_base64(image)
            endpoint = self.config.endpoint or "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
            model = self.config.model or "qwen-vl-ocr-latest"
            payload = {
                "model": model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": "请只输出图片中的联系人姓名、岗位标题和最新消息文本，保持原始换行，不要解释。",
                            },
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{encoded}"},
                            },
                        ],
                    }
                ],
            }
            response = requests.post(
                endpoint,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=30,
            )
            if response.status_code >= 400:
                return OcrResult(text="", error=f"Qwen OCR 请求失败 {response.status_code}: {response.text[:300]}")
            data = response.json()
            text = data["choices"][0]["message"]["content"]
            return OcrResult(text=str(text).strip())
        except Exception as exc:
            return OcrResult(text="", error=f"Qwen OCR 失败: {exc}")


def build_provider(config: AppConfig) -> OcrProvider:
    if config.ocr_mode == OcrMode.OFFLINE:
        return PaddleOcrProvider()
    if config.ocr_mode == OcrMode.BAIDU:
        return BaiduOcrProvider(config.providers[OcrMode.BAIDU.value])
    if config.ocr_mode == OcrMode.TENCENT:
        return TencentOcrProvider(config.providers[OcrMode.TENCENT.value])
    if config.ocr_mode == OcrMode.ALIYUN:
        return AliyunOcrProvider(config.providers[OcrMode.ALIYUN.value])
    if config.ocr_mode == OcrMode.QWEN:
        return QwenOcrProvider(config.providers[OcrMode.QWEN.value])
    provider_config = config.providers[config.ocr_mode.value]
    return NotImplementedCloudProvider(config.ocr_mode.value, provider_config)
