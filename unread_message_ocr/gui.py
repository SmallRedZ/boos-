from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QAction, QFont, QIcon, QPainter, QColor, QGuiApplication, QPixmap, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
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
        self.resize(860, 680)
        self.setMinimumSize(760, 560)
        self.setWindowIcon(QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        self.tray = self.build_tray()
        self.build_ui()
        self.apply_style()
        self.load_to_widgets()
        self.refresh_start_enabled()

    def build_ui(self) -> None:
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.addTab(self.build_main_tab(), "识别")
        tabs.addTab(self.build_settings_tab(), "设置")
        self.setCentralWidget(tabs)

    def build_main_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 20, 22, 22)
        layout.setSpacing(14)
        layout.addWidget(self.build_page_header("未读消息识别", "自动写入 Word"))

        form_box = QGroupBox("识别设置")
        form_box.setObjectName("panel")
        form = QFormLayout(form_box)
        form.setContentsMargins(18, 20, 18, 18)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)

        self.region_label = QLabel("未选择")
        self.region_label.setObjectName("hintText")
        select_region_btn = QPushButton("选择区域")
        select_region_btn.setIcon(self.style_icon(QStyle.StandardPixmap.SP_DialogOpenButton))
        select_region_btn.clicked.connect(self.select_region)
        region_row = QHBoxLayout()
        region_row.setSpacing(10)
        region_row.addWidget(self.region_label, 1)
        region_row.addWidget(select_region_btn)
        form.addRow("框选区域", region_row)

        self.keep_border_check = QCheckBox("开始识别后继续显示红色边框")
        self.keep_border_check.toggled.connect(self.on_keep_border_toggled)
        form.addRow("边框显示", self.keep_border_check)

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
        browse_word_btn.setIcon(self.style_icon(QStyle.StandardPixmap.SP_DirOpenIcon))
        browse_word_btn.clicked.connect(self.choose_word_path)
        word_row = QHBoxLayout()
        word_row.setSpacing(10)
        word_row.addWidget(self.word_path_edit, 1)
        word_row.addWidget(browse_word_btn)
        form.addRow("Word 文档", word_row)

        button_row = QHBoxLayout()
        button_row.setSpacing(12)
        self.start_btn = QPushButton("开始识别")
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.setIcon(self.style_icon(QStyle.StandardPixmap.SP_MediaPlay))
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setObjectName("dangerButton")
        self.stop_btn.setIcon(self.style_icon(QStyle.StandardPixmap.SP_MediaStop))
        self.stop_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.start_recognition)
        self.stop_btn.clicked.connect(self.stop_recognition)
        button_row.addStretch(1)
        button_row.addWidget(self.start_btn)
        button_row.addWidget(self.stop_btn)

        self.log = QTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        result_label = QLabel("最近结果")
        result_label.setObjectName("sectionTitle")

        layout.addWidget(form_box)
        layout.addLayout(button_row)
        layout.addWidget(result_label)
        layout.addWidget(self.log, 1)
        return page

    def build_settings_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 20, 22, 22)
        layout.setSpacing(14)
        layout.addWidget(self.build_page_header("OCR 服务配置", "本地保存"))

        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        content.setObjectName("settingsContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(14)

        self.provider_edits: dict[str, dict[str, QLineEdit]] = {}
        for mode, title in [
            (OcrMode.BAIDU, "百度 OCR"),
            (OcrMode.TENCENT, "腾讯云 OCR"),
            (OcrMode.ALIYUN, "阿里云 OCR"),
            (OcrMode.QWEN, "Qwen OCR"),
        ]:
            box = QGroupBox(title)
            box.setObjectName("panel")
            box.setMinimumHeight(205)
            form = QFormLayout(box)
            form.setContentsMargins(18, 20, 18, 18)
            form.setHorizontalSpacing(18)
            form.setVerticalSpacing(12)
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
            content_layout.addWidget(box)

        content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        save_btn = QPushButton("保存设置")
        save_btn.setObjectName("primaryButton")
        save_btn.setIcon(self.style_icon(QStyle.StandardPixmap.SP_DialogSaveButton))
        save_btn.clicked.connect(self.save_from_widgets)
        save_row = QHBoxLayout()
        save_row.addStretch(1)
        save_row.addWidget(save_btn)
        layout.addLayout(save_row)
        return page

    def build_page_header(self, title: str, tag: str) -> QFrame:
        header = QFrame()
        header.setObjectName("pageHeader")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(18, 14, 18, 14)
        title_label = QLabel(title)
        title_label.setObjectName("pageTitle")
        tag_label = QLabel(tag)
        tag_label.setObjectName("tagPill")
        layout.addWidget(title_label)
        layout.addStretch(1)
        layout.addWidget(tag_label)
        return header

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
        self.keep_border_check.setChecked(self.config.keep_region_border_visible)
        self.update_region_label()
        if self.config.keep_region_border_visible and self.config.region and self.config.region.is_valid():
            self.show_region_border(self.config.region)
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
        self.config.keep_region_border_visible = self.keep_border_check.isChecked()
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
        if self.config.keep_region_border_visible and self.config.region:
            self.show_region_border(self.config.region)
        else:
            self.hide_region_border()
        self.append_log("开始识别")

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
            self.append_log(
                f"新增 {result.written_count} 条，更新 {result.updated_count} 条，跳过 {result.duplicate_count} 条"
            )
            for record in result.records:
                self.append_log(record.as_line())
        else:
            self.append_log(f"未发现新增或更新，跳过 {result.duplicate_count} 条")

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

    def on_keep_border_toggled(self, checked: bool) -> None:
        self.config.keep_region_border_visible = checked
        save_config(self.config)
        if checked and self.config.region and self.config.region.is_valid():
            self.show_region_border(self.config.region)
        elif not checked:
            self.hide_region_border()

    def apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QTabWidget, QWidget {
                background: #eef6f3;
                color: #1f2933;
                font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
                font-size: 13px;
            }
            QFrame#pageHeader {
                background: #0f766e;
                border: 1px solid #0b5f59;
                border-radius: 8px;
            }
            QLabel#pageTitle {
                color: #ffffff;
                font-size: 18px;
                font-weight: 700;
            }
            QLabel#tagPill {
                background: #f6c453;
                border: 1px solid #e0a82e;
                border-radius: 8px;
                color: #28323c;
                font-weight: 600;
                padding: 5px 12px;
            }
            QTabWidget::pane {
                border: 0;
            }
            QTabBar::tab {
                background: #d7ebe6;
                border: 0;
                color: #5c6670;
                padding: 10px 20px;
                margin: 8px 4px 0 4px;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
            }
            QTabBar::tab:selected {
                background: #0f766e;
                color: #ffffff;
                font-weight: 600;
            }
            QGroupBox#panel {
                background: #fff8e8;
                border: 1px solid #e6d4aa;
                border-radius: 8px;
                margin-top: 12px;
                font-weight: 600;
            }
            QGroupBox#panel::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px;
                color: #28323c;
                background: #eef6f3;
            }
            QLabel {
                background: transparent;
            }
            QLabel#hintText {
                color: #6b7480;
            }
            QLabel#sectionTitle {
                color: #28323c;
                font-weight: 600;
                padding-top: 4px;
            }
            QLineEdit, QComboBox, QSpinBox {
                background: #fbfdff;
                border: 1px solid #bfd3dc;
                border-radius: 6px;
                min-height: 34px;
                padding: 4px 9px;
                selection-background-color: #0f766e;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1px solid #0f766e;
            }
            QPushButton {
                background: #f3fbf8;
                border: 1px solid #9cc7bd;
                border-radius: 6px;
                color: #26313b;
                min-height: 34px;
                min-width: 88px;
                padding: 4px 14px;
            }
            QPushButton:hover {
                background: #eef7f5;
                border-color: #93c5bd;
            }
            QPushButton:pressed {
                background: #d8eee9;
            }
            QPushButton:disabled {
                background: #edf1f3;
                border-color: #d7dee3;
                color: #9aa4ad;
            }
            QPushButton#primaryButton {
                background: #0f766e;
                border-color: #0f766e;
                color: #ffffff;
                font-weight: 600;
            }
            QPushButton#primaryButton:hover {
                background: #0b6a63;
            }
            QPushButton#primaryButton:disabled {
                background: #9bc8c2;
                border-color: #9bc8c2;
            }
            QPushButton#dangerButton {
                color: #b42318;
            }
            QTextEdit#log {
                background: #edf7ff;
                border: 1px solid #a9cfe6;
                border-radius: 8px;
                padding: 10px;
                color: #25313b;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
            }
            QScrollArea#settingsScroll {
                background: transparent;
                border: 0;
            }
            QWidget#settingsContent {
                background: transparent;
            }
            QScrollBar:vertical {
                background: #d7ebe6;
                width: 10px;
                border-radius: 5px;
                margin: 0;
            }
            QScrollBar::handle:vertical {
                background: #74aaa2;
                border-radius: 5px;
                min-height: 42px;
            }
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0;
            }
            QMenu {
                background: #ffffff;
                border: 1px solid #dbe3e8;
                padding: 6px;
            }
            QMenu::item {
                padding: 6px 24px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background: #eef7f5;
                color: #0f766e;
            }
            """
        )
        self.set_icon_sizes(self)

    def set_icon_sizes(self, widget: QWidget) -> None:
        for button in widget.findChildren(QPushButton):
            button.setIconSize(QSize(16, 16))

    def style_icon(self, pixmap: QStyle.StandardPixmap) -> QIcon:
        return QApplication.style().standardIcon(pixmap)

    @staticmethod
    def set_combo_value(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)


def create_app() -> QApplication:
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setQuitOnLastWindowClosed(False)
    return app
