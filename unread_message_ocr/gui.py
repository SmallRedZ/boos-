from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QAction, QIcon, QPainter, QColor, QGuiApplication, QPixmap, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QStyle,
)

from .config import AppConfig, ProviderConfig, load_config, save_config
from .models import CaptureRegion, DocumentFormat, OcrMode, TimeMode
from .worker import RecognitionWorker


class RegionSelector(QWidget):
    region_selected = Signal(object)

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setWindowState(Qt.WindowFullScreen)
        self.start: QPoint | None = None
        self.end: QPoint | None = None
        self.background = self.capture_desktop()
        self.setCursor(Qt.CrossCursor)

    def capture_desktop(self) -> QPixmap:
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return QPixmap()
        return screen.grabWindow(0)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.start = event.globalPosition().toPoint()
            self.end = self.start
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self.start:
            self.end = event.globalPosition().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.start and self.end:
            rect = QRect(self.start, self.end).normalized()
            region = CaptureRegion(rect.left(), rect.top(), rect.width(), rect.height())
            self.region_selected.emit(region)
            self.close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.close()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not self.background.isNull():
            painter.drawPixmap(self.rect(), self.background)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 45))
        if self.start and self.end:
            rect = QRect(self.start, self.end).normalized()
            if not self.background.isNull():
                painter.drawPixmap(rect, self.background, rect)
            painter.fillRect(rect, QColor(255, 255, 255, 25))
            painter.setPen(QPen(QColor(255, 0, 0), 3))
            painter.drawRect(rect)


class RegionBorderOverlay(QWidget):
    def __init__(self, region: CaptureRegion) -> None:
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool)
        normalized = region.normalized()
        self.setGeometry(normalized.left, normalized.top, normalized.width, normalized.height)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(255, 0, 0), 4))
        painter.drawRect(self.rect().adjusted(2, 2, -3, -3))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.config = load_config()
        self.worker: RecognitionWorker | None = None
        self.selector: RegionSelector | None = None
        self.region_border: RegionBorderOverlay | None = None
        self.setWindowTitle("未读消息识别")
        self.resize(780, 620)
        self.tray = self.build_tray()
        self.build_ui()
        self.load_to_widgets()
        self.refresh_start_enabled()

    def build_ui(self) -> None:
        tabs = QTabWidget()
        tabs.addTab(self.build_main_tab(), "识别")
        tabs.addTab(self.build_settings_tab(), "设置")
        self.setCentralWidget(tabs)

    def build_main_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        form_box = QGroupBox("识别设置")
        form = QFormLayout(form_box)

        self.region_label = QLabel("未选择")
        select_region_btn = QPushButton("选择区域")
        select_region_btn.clicked.connect(self.select_region)
        region_row = QHBoxLayout()
        region_row.addWidget(self.region_label, 1)
        region_row.addWidget(select_region_btn)
        form.addRow("框选区域", region_row)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 3600)
        self.interval_spin.setSuffix(" 秒")
        form.addRow("识别间隔", self.interval_spin)

        self.ocr_combo = QComboBox()
        for label, mode in [
            ("离线 PaddleOCR", OcrMode.OFFLINE),
            ("百度 OCR", OcrMode.BAIDU),
            ("腾讯云 OCR", OcrMode.TENCENT),
            ("阿里云 OCR", OcrMode.ALIYUN),
            ("Qwen OCR", OcrMode.QWEN),
        ]:
            self.ocr_combo.addItem(label, mode.value)
        form.addRow("OCR 模式", self.ocr_combo)

        self.doc_format_combo = QComboBox()
        self.doc_format_combo.addItem("表格", DocumentFormat.TABLE.value)
        self.doc_format_combo.addItem("纯文本行", DocumentFormat.PLAIN_LINES.value)
        self.doc_format_combo.addItem("分批标题+列表", DocumentFormat.BATCH_LIST.value)
        form.addRow("Word 格式", self.doc_format_combo)

        self.time_mode_combo = QComboBox()
        self.time_mode_combo.addItem("每条记录时间", TimeMode.PER_ITEM.value)
        self.time_mode_combo.addItem("不记录时间", TimeMode.NONE.value)
        self.time_mode_combo.addItem("按批次记录", TimeMode.BATCH.value)
        form.addRow("时间记录", self.time_mode_combo)

        self.word_path_edit = QLineEdit()
        browse_word_btn = QPushButton("选择")
        browse_word_btn.clicked.connect(self.choose_word_path)
        word_row = QHBoxLayout()
        word_row.addWidget(self.word_path_edit, 1)
        word_row.addWidget(browse_word_btn)
        form.addRow("Word 文档", word_row)

        button_row = QHBoxLayout()
        self.start_btn = QPushButton("开始识别")
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.start_recognition)
        self.stop_btn.clicked.connect(self.stop_recognition)
        button_row.addWidget(self.start_btn)
        button_row.addWidget(self.stop_btn)

        self.log = QTextEdit()
        self.log.setReadOnly(True)

        layout.addWidget(form_box)
        layout.addLayout(button_row)
        layout.addWidget(QLabel("最近结果"))
        layout.addWidget(self.log, 1)
        return page

    def build_settings_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.provider_edits: dict[str, dict[str, QLineEdit]] = {}
        for mode, title in [
            (OcrMode.BAIDU, "百度 OCR"),
            (OcrMode.TENCENT, "腾讯云 OCR"),
            (OcrMode.ALIYUN, "阿里云 OCR"),
            (OcrMode.QWEN, "Qwen OCR"),
        ]:
            box = QGroupBox(title)
            form = QFormLayout(box)
            api_key = QLineEdit()
            secret_key = QLineEdit()
            endpoint = QLineEdit()
            model = QLineEdit()
            for edit in (api_key, secret_key):
                edit.setEchoMode(QLineEdit.Password)
            form.addRow("API Key / SecretId", api_key)
            form.addRow("Secret Key", secret_key)
            form.addRow("Endpoint", endpoint)
            form.addRow("Model", model)
            self.provider_edits[mode.value] = {
                "api_key": api_key,
                "secret_key": secret_key,
                "endpoint": endpoint,
                "model": model,
            }
            layout.addWidget(box)

        save_btn = QPushButton("保存设置")
        save_btn.clicked.connect(self.save_from_widgets)
        layout.addWidget(save_btn)
        layout.addStretch(1)
        return page

    def build_tray(self) -> QSystemTrayIcon:
        icon = QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        tray = QSystemTrayIcon(icon, self)
        menu = QMenu()
        open_action = QAction("打开", self)
        stop_action = QAction("停止识别", self)
        exit_action = QAction("退出", self)
        open_action.triggered.connect(self.show_window)
        stop_action.triggered.connect(self.stop_recognition)
        exit_action.triggered.connect(self.exit_app)
        menu.addAction(open_action)
        menu.addAction(stop_action)
        menu.addSeparator()
        menu.addAction(exit_action)
        tray.setContextMenu(menu)
        tray.activated.connect(self.on_tray_activated)
        tray.show()
        return tray

    def load_to_widgets(self) -> None:
        self.interval_spin.setValue(self.config.interval_seconds)
        self.set_combo_value(self.ocr_combo, self.config.ocr_mode.value)
        self.set_combo_value(self.doc_format_combo, self.config.document_format.value)
        self.set_combo_value(self.time_mode_combo, self.config.time_mode.value)
        self.word_path_edit.setText(self.config.word_path)
        self.update_region_label()
        for name, provider in self.config.providers.items():
            edits = self.provider_edits.get(name)
            if edits:
                edits["api_key"].setText(provider.api_key)
                edits["secret_key"].setText(provider.secret_key)
                edits["endpoint"].setText(provider.endpoint)
                edits["model"].setText(provider.model)

    def save_from_widgets(self) -> None:
        self.config.interval_seconds = self.interval_spin.value()
        self.config.ocr_mode = OcrMode(self.ocr_combo.currentData())
        self.config.document_format = DocumentFormat(self.doc_format_combo.currentData())
        self.config.time_mode = TimeMode(self.time_mode_combo.currentData())
        self.config.word_path = self.word_path_edit.text().strip()
        for name, edits in self.provider_edits.items():
            self.config.providers[name] = ProviderConfig(
                api_key=edits["api_key"].text().strip(),
                secret_key=edits["secret_key"].text().strip(),
                endpoint=edits["endpoint"].text().strip(),
                model=edits["model"].text().strip(),
            )
        save_config(self.config)
        self.refresh_start_enabled()
        self.append_log("设置已保存")

    def select_region(self) -> None:
        self.selector = RegionSelector()
        self.selector.region_selected.connect(self.on_region_selected)
        self.selector.show()

    def on_region_selected(self, region: CaptureRegion) -> None:
        region = region.normalized()
        if not region.is_valid():
            QMessageBox.warning(self, "区域太小", "请选择更大的识别区域。")
            return
        self.config.region = region
        save_config(self.config)
        self.update_region_label()
        self.refresh_start_enabled()
        self.show_region_border(region)

    def show_region_border(self, region: CaptureRegion) -> None:
        if self.region_border:
            self.region_border.close()
        self.region_border = RegionBorderOverlay(region)
        self.region_border.show()

    def hide_region_border(self) -> None:
        if self.region_border:
            self.region_border.close()
            self.region_border = None

    def choose_word_path(self) -> None:
        start = self.word_path_edit.text() or str(Path.home() / "Desktop" / "未读消息.docx")
        path, _ = QFileDialog.getSaveFileName(self, "选择 Word 文档", start, "Word 文档 (*.docx)")
        if path:
            if not path.lower().endswith(".docx"):
                path += ".docx"
            self.word_path_edit.setText(path)
            self.save_from_widgets()

    def start_recognition(self) -> None:
        try:
            self.save_from_widgets()
            error = self.validate_start()
        except Exception as exc:
            QMessageBox.warning(self, "无法开始", f"启动前校验失败：{exc}")
            return
        if error:
            QMessageBox.warning(self, "无法开始识别", error)
            return
        self.worker = RecognitionWorker(self.config)
        self.worker.result_ready.connect(self.on_result)
        self.worker.start()
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.hide_region_border()
        self.append_log("开始识别，窗口已隐藏到右下角托盘")
        self.hide()

    def stop_recognition(self) -> None:
        if self.worker:
            self.worker.stop()
            self.worker.wait(3000)
            self.worker = None
        self.stop_btn.setEnabled(False)
        self.refresh_start_enabled()
        self.append_log("已停止识别")

    def validate_start(self) -> str | None:
        if not self.config.region or not self.config.region.is_valid():
            return "请先选择识别区域。"
        if not self.config.word_path:
            return "请先选择 Word 输出文档。"
        if self.config.ocr_mode != OcrMode.OFFLINE:
            provider = self.config.providers.get(self.config.ocr_mode.value)
            if not provider:
                return "当前在线 OCR 模式缺少配置，请到设置页保存一次配置。"
            if not provider.api_key:
                return "当前在线 OCR 模式缺少 API Key，请到设置页填写。"
            if self.config.ocr_mode in (OcrMode.BAIDU, OcrMode.TENCENT, OcrMode.ALIYUN) and not provider.secret_key:
                return "当前在线 OCR 模式缺少 Secret Key，请到设置页填写。"
        return None

    def on_result(self, result) -> None:
        if result.error:
            self.append_log(f"错误: {result.error}")
        if result.records:
            self.append_log(f"写入 {result.written_count} 条，去重 {result.duplicate_count} 条")
            for record in result.records:
                self.append_log(record.as_line())
        else:
            self.append_log(f"未发现新增未读消息，去重 {result.duplicate_count} 条")

    def on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.show_window()

    def show_window(self) -> None:
        self.showNormal()
        self.activateWindow()

    def exit_app(self) -> None:
        self.hide_region_border()
        self.stop_recognition()
        QApplication.quit()

    def closeEvent(self, event) -> None:
        if self.worker:
            event.ignore()
            self.hide()
            self.tray.showMessage("未读消息识别", "程序仍在后台识别，可从托盘打开。")
        else:
            event.accept()

    def update_region_label(self) -> None:
        if self.config.region:
            r = self.config.region.normalized()
            self.region_label.setText(f"left={r.left}, top={r.top}, width={r.width}, height={r.height}")
        else:
            self.region_label.setText("未选择")

    def refresh_start_enabled(self) -> None:
        self.start_btn.setEnabled(bool(self.config.region and self.config.region.is_valid()) and not self.worker)

    def append_log(self, text: str) -> None:
        self.log.append(text)

    @staticmethod
    def set_combo_value(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)


def create_app() -> QApplication:
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app
