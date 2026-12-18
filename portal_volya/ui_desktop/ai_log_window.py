"""
Прозрачное окно просмотра журнала действий ИИ-игрока по капле потока.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont, QMouseEvent, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from portal_volya.ai_core.drop_log import read_ai_drop_log


AI_LOG_WINDOW_STYLE = """
QDialog {
    background: transparent;
}
QFrame#aiLogCard {
    background: rgba(10, 16, 30, 210);
    border: 1px solid rgba(254, 240, 138, 0.45);
    border-radius: 16px;
}
QLabel#aiLogTitle {
    color: #fef08a;
    font-family: 'Georgia', serif;
    font-size: 16px;
    font-weight: bold;
    background: transparent;
}
QLabel#aiLogSubtitle {
    color: rgba(203, 213, 225, 0.85);
    font-family: 'Segoe UI', sans-serif;
    font-size: 11px;
    background: transparent;
}
QPushButton#aiLogClose {
    background: rgba(254, 240, 138, 0.12);
    border: 1px solid rgba(254, 240, 138, 0.45);
    border-radius: 12px;
    color: #fef08a;
    font-size: 13px;
    font-weight: bold;
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
}
QPushButton#aiLogClose:hover {
    background: rgba(234, 179, 8, 0.45);
    border: 1px solid rgba(254, 240, 138, 0.9);
}
QPlainTextEdit#aiLogText {
    background: rgba(5, 10, 20, 165);
    border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 10px;
    color: #e2e8f0;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 11px;
    padding: 10px;
    selection-background-color: rgba(234, 179, 8, 140);
}
QPushButton#aiLogFooterClose {
    background: rgba(254, 240, 138, 0.14);
    border: 1px solid rgba(254, 240, 138, 0.50);
    border-radius: 10px;
    color: #fef08a;
    font-family: 'Georgia', serif;
    font-size: 12px;
    padding: 6px 22px;
}
QPushButton#aiLogFooterClose:hover {
    background: rgba(234, 179, 8, 0.42);
}
"""


class AiDropLogWindow(QDialog):
    """Полупрозрачное плавающее окно с текстом файла журнала действий ИИ."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(False)
        self.setStyleSheet(AI_LOG_WINDOW_STYLE)
        self.resize(920, 680)
        self._drag_offset: Optional[QPoint] = None
        self._log_path: Optional[Path] = None

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        card = QFrame(self)
        card.setObjectName("aiLogCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 18, 22, 18)
        card_layout.setSpacing(12)

        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        self.title_label = QLabel("📜 Журнал действий")
        self.title_label.setObjectName("aiLogTitle")
        title_box.addWidget(self.title_label)

        self.subtitle_label = QLabel("")
        self.subtitle_label.setObjectName("aiLogSubtitle")
        title_box.addWidget(self.subtitle_label)
        header_layout.addLayout(title_box)
        header_layout.addStretch()

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("aiLogClose")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)
        header_layout.addWidget(self.close_btn)
        card_layout.addLayout(header_layout)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setObjectName("aiLogText")
        self.text_edit.setReadOnly(True)
        self.text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.text_edit.setFont(QFont("Consolas", 10))
        card_layout.addWidget(self.text_edit, 1)

        footer_layout = QHBoxLayout()
        footer_layout.addStretch()
        self.footer_close_btn = QPushButton("Закрыть")
        self.footer_close_btn.setObjectName("aiLogFooterClose")
        self.footer_close_btn.setCursor(Qt.PointingHandCursor)
        self.footer_close_btn.clicked.connect(self.close)
        footer_layout.addWidget(self.footer_close_btn)
        card_layout.addLayout(footer_layout)

        main_layout.addWidget(card)

    def load_text(self, text: str, title: str = "📜 Журнал действий", subtitle: str = "") -> None:
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)
        self.text_edit.setPlainText(text or "")
        self.text_edit.moveCursor(QTextCursor.MoveOperation.Start)

    def load_file(self, path: Path | str) -> bool:
        file_path = Path(path)
        self._log_path = file_path
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            self.load_text(
                f"Не удалось прочитать файл журнала:\n{file_path}\n\n{exc}",
                title="📜 Журнал действий",
                subtitle=str(file_path),
            )
            return False
        self.load_text(text, subtitle=str(file_path))
        return True

    def load_drop_log(self, node_dir: Path | str, drop_id: str, author_name: str = "ИИ") -> bool:
        text = read_ai_drop_log(node_dir, drop_id)
        title = f"📜 Журнал действий {author_name}".strip()
        subtitle = f"ai_drop_log/{Path(str(drop_id)).name}.log"
        if text is None:
            self.load_text(
                f"Файл журнала не найден:\n{Path(node_dir) / 'ai_drop_log' / (Path(str(drop_id)).name + '.log')}",
                title=title,
                subtitle=subtitle,
            )
            return False
        self.load_text(text, title=title, subtitle=subtitle)
        return True

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)
