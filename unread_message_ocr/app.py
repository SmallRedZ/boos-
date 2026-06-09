from __future__ import annotations

import sys
import traceback

from PySide6.QtWidgets import QMessageBox

from .config import app_data_dir
from .gui import MainWindow, create_app


def install_exception_hook() -> None:
    def handle_exception(exc_type, exc_value, exc_traceback) -> None:
        detail = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        log_path = app_data_dir() / "error.log"
        log_path.write_text(detail, encoding="utf-8")
        QMessageBox.critical(None, "程序错误", f"程序遇到错误，已写入日志：\n{log_path}\n\n{exc_value}")

    sys.excepthook = handle_exception


def main() -> int:
    app = create_app()
    install_exception_hook()
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
