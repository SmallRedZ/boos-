# boos-

Windows desktop tool for selecting a screen region, detecting unread message rows, OCR-ing them, and appending unique records to a Word document.

## Features

- PySide6 desktop GUI.
- Drag-to-select fixed screen capture region.
- Scheduled recognition every N seconds.
- Tray icon with Open, Stop, and Exit actions.
- Red unread-dot detection before OCR.
- Manual OCR mode selection: offline PaddleOCR, Baidu, Tencent, Aliyun, or Qwen.
- Word output formats: table, plain text lines, or batch heading with list.
- Time modes: per item, no time, or batch heading.
- Plain JSON config under `%APPDATA%\UnreadMessageOCR\config.json`.

## Quick Start

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unread_message_ocr
```

The system `python` command on this machine may point to a broken runtime. Use `py -3.11` when creating the virtual environment.

## Build EXE

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install pyinstaller
pyinstaller unread_message_ocr.spec
```

The exe will be created under `dist\UnreadMessageOCR`.

## Online OCR Notes

The app has a unified provider interface. Qwen is implemented through DashScope/OpenAI-compatible chat completions using the `qwen-vl-ocr-latest` model. Baidu, Tencent, and Aliyun providers are implemented through their HTTP OCR APIs with configuration kept in the app settings.

For production use, test each cloud provider from the GUI log panel with the exact account, region, endpoint, and product you enabled.
