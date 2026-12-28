"""
Прозрачное окно Потока сотворчества (FlowWindow).

Фон окна — процедурно генерируемые каждый раз случайно вертикальные волнистые
ленты в цветовой схеме от бирюзового к фиолетовому (по мотивам образа волн).
Окно без системной рамки: перетаскивается зажатием ЛКМ, меняет размер за края
и углы, закрывается кнопкой-двойной спиралью по центру сверху.

Внизу — панель ввода капли с миниатюрами вложений: авто-растущее многострочное
поле без рамки, мелкий пунктирный разделитель и компактные кнопки-иконки
«+» (добавить файл) и капелька (отправить). Скриншот из буфера по Ctrl+V
добавляется как вложение-картинка.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
import mimetypes
from pathlib import Path
import random
from typing import Any, Optional

from PySide6.QtCore import (
    QBuffer,
    QIODevice,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QKeySequence,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from portal_volya.core.models import DropKind, FlowDrop, QuestFlow
from portal_volya.node import VolyaNode
from portal_volya.triad.engine import AddressingKind
from portal_volya.ui_desktop.ai_log_window import AiDropLogWindow
from portal_volya.ui_desktop.auth_dialogs import make_circular_pixmap
from portal_volya.ui_desktop.avatar_generator import generate_default_avatar_png


MIN_FLOW_WINDOW_WIDTH = 520
MIN_FLOW_WINDOW_HEIGHT = 420
DEFAULT_FLOW_WINDOW_WIDTH = 1038
DEFAULT_FLOW_WINDOW_HEIGHT = 797
FLOW_WINDOW_OPACITY = 1.0
# Лёгкая стеклянная вуаль окна: прозрачная основа, сквозь которую виден рабочий стол
BACKGROUND_BASE_ALPHAS = (34, 24, 28)
RESIZE_EDGE = 8
# Кнопка закрытия: виджет 40×40 с полем 7px под ореол, его верх = 1,
# чтобы видимый край кнопки (радиус 13) отстоял от верхнего края окна на 8px,
# а ореол при наведении целиком помещался внутри окна.
CLOSE_BUTTON_TOP = 1
# Верхняя панель: видимый нижний край кнопки (y=34) + 5px зазор снизу.
# Сверху 3px съедает светлая обводка-рамка окна, поэтому 5px снизу
# визуально дают тот же просвет, что и 8px сверху.
HEADER_HEIGHT = 39
INPUT_MARGIN = 40
ATTACHMENTS_BAR_HEIGHT = 56
PENDING_DROP_ID = "pending-ai-status"

TURQUOISE = QColor(20, 184, 166)
VIOLET = QColor(139, 92, 246)


def _lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def _palette_color(t: float, alpha: int = 255) -> QColor:
    """Плавный переход от бирюзового к фиолетовому."""
    base = _lerp_color(TURQUOISE, VIOLET, t)
    return QColor(base.red(), base.green(), base.blue(), alpha)


def generate_flow_background_specs(
    count: int = 7,
    seed: Optional[int] = None,
) -> list[dict[str, Any]]:
    """
    Генерация случайных плавных вертикальных лент для фона окна Потока.
    Каждая лента — пучок мягких градиентных полотен и тонких текучих линий,
    идущих единой гладкой волной сверху вниз (координаты нормализованы).
    Каждый вызов без seed даёт новую композицию.
    """
    if seed is None:
        seed = random.SystemRandom().randrange(1 << 63)
    rng = random.Random(seed)

    specs: list[dict[str, Any]] = []
    group_count = max(1, count)
    for index in range(group_count):
        base_x = (index + rng.uniform(0.18, 0.82)) / group_count
        drift = rng.uniform(-0.26, 0.26)
        amp = rng.uniform(0.045, 0.095)
        freq = rng.uniform(0.55, 1.05)
        phase = rng.uniform(0.0, math.tau)
        harm2 = rng.uniform(0.15, 0.35)
        harm2_freq = rng.uniform(1.6, 2.1)
        phase2 = rng.uniform(0.0, math.tau)
        y0 = rng.uniform(-0.12, -0.03)
        y1 = rng.uniform(1.03, 1.12)

        color_start = rng.uniform(0.0, 0.45)
        color_end = min(1.0, color_start + rng.uniform(0.45, 0.75))
        sheet_width = rng.uniform(0.05, 0.105)
        base_alpha = rng.randint(11, 19)
        layer_scales = (1.0, 0.78, 0.56, 0.36)
        layer_weights = (1.0, 1.08, 1.22, 1.42)
        layers = [
            (scale, max(4, int(base_alpha * weight)))
            for scale, weight in zip(layer_scales, layer_weights)
        ]

        lines: list[dict[str, Any]] = []
        for _line in range(rng.randint(3, 5)):
            lines.append(
                {
                    "width": rng.uniform(0.8, 1.8),
                    "offset": rng.uniform(-0.72, 0.72) * sheet_width,
                    "alpha": rng.randint(55, 125),
                    "color_shift": rng.uniform(-0.08, 0.08),
                    "peak_t": rng.uniform(0.32, 0.68),
                    "fade": rng.uniform(0.18, 0.32),
                }
            )

        specs.append(
            {
                "base_x": base_x,
                "drift": drift,
                "amp": amp,
                "freq": freq,
                "phase": phase,
                "harm2": harm2,
                "harm2_freq": harm2_freq,
                "phase2": phase2,
                "y0": y0,
                "y1": y1,
                "color_start": color_start,
                "color_end": color_end,
                "sheet_width": sheet_width,
                "layers": layers,
                "lines": lines,
            }
        )
    return specs


def _curve_point(spec: dict[str, Any], t: float, width: float, height: float) -> QPointF:
    t = max(0.0, min(1.0, t))
    envelope = math.sin(math.pi * t) ** 0.75
    wave = math.sin(math.tau * spec["freq"] * t + spec["phase"]) + spec["harm2"] * math.sin(
        math.tau * spec["freq"] * spec["harm2_freq"] * t + spec["phase2"]
    )
    x_norm = spec["base_x"] + spec["drift"] * (t - 0.5) + spec["amp"] * envelope * wave
    y_norm = spec["y0"] + (spec["y1"] - spec["y0"]) * t
    return QPointF(x_norm * width, y_norm * height)


def _sample_curve(spec: dict[str, Any], width: float, height: float, steps: int = 44) -> list[QPointF]:
    return [_curve_point(spec, i / steps, width, height) for i in range(steps + 1)]


def _normals(points: list[QPointF]) -> list[QPointF]:
    result: list[QPointF] = []
    n = len(points)
    for i in range(n):
        p_prev = points[max(0, i - 1)]
        p_next = points[min(n - 1, i + 1)]
        dx = p_next.x() - p_prev.x()
        dy = p_next.y() - p_prev.y()
        length = math.hypot(dx, dy) or 1.0
        result.append(QPointF(-dy / length, dx / length))
    return result


def _qimage_to_png_bytes(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    data = bytes(buffer.data())
    buffer.close()
    return data


def _short_time(timestamp: str) -> str:
    if not timestamp:
        return ""
    try:
        if "T" in timestamp:
            dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            return dt.astimezone().strftime("%H:%M")
        return timestamp
    except Exception:
        return timestamp


@dataclass
class PendingAttachment:
    """Вложение, подготовленное к отправке в каплю."""

    name: str
    data: bytes
    mime: str = "application/octet-stream"
    is_image: bool = False
    image: Optional[QImage] = None


class FlowDropWorker(QThread):
    """Фоновый рабочий поток для генерации отклика Эйры и Ладомира без заморозки UI."""

    status_changed = Signal(str)
    replies_ready = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        node: VolyaNode,
        quest_id: str,
        flow_id: str,
        user_drop: FlowDrop,
        target: AddressingKind,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.node = node
        self.quest_id = quest_id
        self.flow_id = flow_id
        self.user_drop = user_drop
        self.target = target

    def run(self) -> None:
        try:
            replies = self.node.triad.respond_to_drop(
                quest_id=self.quest_id,
                flow_id=self.flow_id,
                user_drop=self.user_drop,
                target=self.target,
                on_status=lambda msg: self.status_changed.emit(msg),
            )
            self.replies_ready.emit([r for r in replies if r is not None])
        except Exception as exc:
            self.failed.emit(str(exc))


class FlowSpiralCloseButton(QWidget):
    """Круглая кнопка с двойной спиралью — точная копия кнопки выбора потока HUD."""

    clicked = Signal()

    RADIUS = 13.0
    PADDING = 7.0
    GLOW_RADIUS = 5.5

    def __init__(
        self,
        owner_hud: Optional[QWidget] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.owner_hud = owner_hud
        side = int((self.RADIUS + self.PADDING) * 2)
        self.setFixedSize(side, side)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self._hovered = False
        self._pressed = False
        self._spiral_cache: Optional[QPixmap] = None

    def is_hovered(self) -> bool:
        return self._hovered

    def _is_night(self) -> bool:
        if self.owner_hud is not None and hasattr(self.owner_hud, "is_night"):
            try:
                return bool(self.owner_hud.is_night())
            except Exception:
                return False
        return False

    def _spiral_pixmap(self) -> QPixmap:
        size = int(self.RADIUS * 1.85)
        if self.owner_hud is not None and hasattr(self.owner_hud, "get_double_spiral_pixmap"):
            try:
                pix = self.owner_hud.get_double_spiral_pixmap(size=size)
                if pix is not None and not pix.isNull():
                    return pix
            except Exception:
                pass
        if self._spiral_cache is None:
            base_dir = Path(__file__).parent / "assets" / "images"
            gold_path = base_dir / "sacred_double_spiral_gold.webp"
            if not gold_path.exists():
                gold_path = base_dir / "sacred_double_spiral_gold.png"
            if gold_path.exists():
                self._spiral_cache = QPixmap(str(gold_path)).scaled(
                    size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            else:
                self._spiral_cache = QPixmap()
        return self._spiral_cache

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        parent = self.parentWidget()
        if parent is not None:
            parent.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        parent = self.parentWidget()
        if parent is not None:
            parent.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        radius = self.RADIUS
        night = self._is_night()
        glow_color = QColor(241, 245, 249) if night else QColor(250, 204, 21)
        core_color = QColor(255, 255, 255) if night else QColor(254, 240, 138)

        # 1. Ореол свечения — один в один с кнопкой выбора потока
        if self._hovered:
            r_glow = radius + self.GLOW_RADIUS
            grad = QRadialGradient(center, r_glow)
            alpha_peak = 140
            grad.setColorAt(0.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), alpha_peak))
            grad.setColorAt(
                0.65,
                QColor(glow_color.red(), glow_color.green(), glow_color.blue(), int(alpha_peak * 0.45)),
            )
            grad.setColorAt(1.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(grad))
            painter.drawEllipse(center, r_glow, r_glow)

        # 2. Непрозрачное тёмное стекло
        bg = QColor(14, 20, 36, 245) if night else QColor(22, 28, 44, 240)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawEllipse(center, radius, radius)

        # 3. Сакральная двойная спираль (ассет HUD)
        pix = self._spiral_pixmap()
        if pix is not None and not pix.isNull():
            d = (radius - 1.0) * 1.85
            target = QRectF(center.x() - d / 2.0, center.y() - d / 2.0, d, d)
            painter.drawPixmap(target.toRect(), pix)

        # 4. Золотой ободок
        b_col = (
            glow_color
            if self._hovered
            else QColor(core_color.red(), core_color.green(), core_color.blue(), 160)
        )
        border_pen = QPen(b_col, 1.2 if self._hovered else 1.0)
        painter.setPen(border_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)
        painter.end()


class FlowDropTextEdit(QTextEdit):
    """Многострочное поле капли: авто-высота, Ctrl+V со скриншотом добавляет картинку."""

    MIN_AUTO_HEIGHT = 42
    MAX_AUTO_HEIGHT = 160
    image_pasted = Signal(QImage)
    submit_requested = Signal()
    auto_height_changed = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setPlaceholderText("Капля мысли в поток...  Ctrl+V — вставить скриншот")
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._syncing_height = False
        self._manual_min_height = self.MIN_AUTO_HEIGHT
        self.setFixedHeight(self.MIN_AUTO_HEIGHT)
        self.document().documentLayout().documentSizeChanged.connect(self._sync_auto_height)
        self.textChanged.connect(self._sync_auto_height)

    def _sync_auto_height(self, *_args) -> None:
        if getattr(self, "_syncing_height", False):
            return
        changed = False
        target = self.MIN_AUTO_HEIGHT
        self._syncing_height = True
        try:
            doc = self.document()
            width = max(40, self.viewport().width())
            if abs(doc.textWidth() - width) > 0.5:
                doc.setTextWidth(width)
            content_height = doc.size().height()
            manual_min = max(self.MIN_AUTO_HEIGHT, int(getattr(self, "_manual_min_height", self.MIN_AUTO_HEIGHT)))
            max_allowed = max(self.MAX_AUTO_HEIGHT, manual_min)
            target = int(math.ceil(content_height + 14))
            target = max(manual_min, target)
            target = min(max_allowed, target)
            changed = self.height() != target
            if changed:
                self.setFixedHeight(target)
        finally:
            self._syncing_height = False
        if changed:
            self.auto_height_changed.emit(target)

    def set_manual_min_height(self, height: int) -> None:
        self._manual_min_height = max(self.MIN_AUTO_HEIGHT, int(height))
        self._sync_auto_height()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_auto_height()

    def _clipboard_image(self) -> Optional[QImage]:
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return None
        mime = clipboard.mimeData()
        if mime is not None and mime.hasImage():
            image = clipboard.image()
            if image is not None and not image.isNull():
                return image
        return None

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.StandardKey.Paste):
            image = self._clipboard_image()
            if image is not None:
                self.image_pasted.emit(image)
                event.accept()
                return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.submit_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def canInsertFromMimeData(self, source) -> bool:
        if source is not None and source.hasImage():
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source) -> None:
        if source is not None and source.hasImage():
            image = self._clipboard_image()
            if image is not None:
                self.image_pasted.emit(image)
                return
            try:
                candidate = source.imageData()
                if isinstance(candidate, QImage) and not candidate.isNull():
                    self.image_pasted.emit(candidate)
                    return
            except Exception:
                pass
        super().insertFromMimeData(source)


class AttachmentThumb(QWidget):
    """Миниатюра добавленного в каплю файла с кнопкой удаления."""

    remove_requested = Signal()

    def __init__(self, attachment: PendingAttachment, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.attachment = attachment
        self.setFixedSize(54, 54)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{attachment.name} ({len(attachment.data)} байт)")
        self.setMouseTracking(True)
        self._hovered = False
        self._remove_hovered = False

    def _remove_rect(self) -> QRectF:
        return QRectF(self.width() - 18.0, 1.0, 17.0, 17.0)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._remove_hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event) -> None:
        self._remove_hovered = self._remove_rect().contains(event.position())
        self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._remove_rect().contains(event.position()):
            self.remove_requested.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        outer = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        border_color = QColor(139, 92, 246, 210) if self._hovered else QColor(99, 102, 241, 120)
        painter.setPen(QPen(border_color, 1.4))
        painter.setBrush(QColor(255, 255, 255, 215))
        painter.drawRoundedRect(outer, 10.0, 10.0)

        inner = outer.adjusted(4.0, 4.0, -4.0, -4.0)
        if self.attachment.is_image and self.attachment.image is not None and not self.attachment.image.isNull():
            clip = QPainterPath()
            clip.addRoundedRect(inner, 7.0, 7.0)
            painter.save()
            painter.setClipPath(clip)
            painter.drawImage(inner, self.attachment.image)
            painter.restore()
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(99, 102, 241, 30))
            painter.drawRoundedRect(inner, 7.0, 7.0)
            suffix = Path(self.attachment.name).suffix.replace(".", "").upper()[:4] or "FILE"
            font = QFont("Segoe UI", 8)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor(67, 56, 202, 230))
            painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, suffix)

        # Кнопка удаления
        remove_rect = self._remove_rect()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(220, 38, 38, 235) if self._remove_hovered else QColor(15, 23, 42, 200))
        painter.drawEllipse(remove_rect)
        painter.setPen(QPen(QColor(255, 255, 255), 1.5))
        painter.drawLine(
            QPointF(remove_rect.left() + 5.5, remove_rect.top() + 5.5),
            QPointF(remove_rect.right() - 5.5, remove_rect.bottom() - 5.5),
        )
        painter.drawLine(
            QPointF(remove_rect.right() - 5.5, remove_rect.top() + 5.5),
            QPointF(remove_rect.left() + 5.5, remove_rect.bottom() - 5.5),
        )
        painter.end()


class FlowDashedSeparator(QWidget):
    """Тонкая пунктирная линия между полем ввода капли и нижней панелью."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        pen = QPen(QColor(67, 56, 202, 95), 1.0)
        pen.setStyle(Qt.PenStyle.CustomDashLine)
        pen.setDashPattern([2.0, 3.0])
        painter.setPen(pen)
        y = self.height() / 2.0
        painter.drawLine(QPointF(0.0, y), QPointF(float(self.width()), y))
        painter.end()


class FlowIconButton(QPushButton):
    """Кнопка нижней панели без подписи: слева «+», справа капелька."""

    def __init__(self, kind: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.setText("")
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if kind == "plus":
            self.setFixedSize(26, 26)
        else:
            self.setFixedSize(38, 26)
        self._hovered = False
        self.setStyleSheet("background: transparent; border: none;")

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        pressed = self.isDown()
        if self.kind == "plus":
            bg = QColor(255, 255, 255, 160 if self._hovered else 120)
            if pressed:
                bg = QColor(255, 255, 255, 190)
            border = QColor(67, 56, 202, 160 if self._hovered else 105)
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(bg)
            painter.drawRoundedRect(rect, 8.0, 8.0)

            cx = self.width() / 2.0
            cy = self.height() / 2.0
            plus_pen = QPen(QColor(49, 46, 129, 235 if self._hovered else 205), 1.7)
            plus_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(plus_pen)
            painter.drawLine(QPointF(cx - 4.5, cy), QPointF(cx + 4.5, cy))
            painter.drawLine(QPointF(cx, cy - 4.5), QPointF(cx, cy + 4.5))
        else:
            grad = QLinearGradient(0.0, 0.0, float(self.width()), float(self.height()))
            if pressed:
                grad.setColorAt(0.0, QColor(13, 148, 136, 235))
                grad.setColorAt(0.55, QColor(79, 70, 229, 235))
                grad.setColorAt(1.0, QColor(124, 58, 237, 235))
            elif self._hovered:
                grad.setColorAt(0.0, QColor(45, 212, 191, 240))
                grad.setColorAt(0.55, QColor(129, 140, 248, 240))
                grad.setColorAt(1.0, QColor(167, 139, 250, 240))
            else:
                grad.setColorAt(0.0, QColor(20, 184, 166, 230))
                grad.setColorAt(0.55, QColor(99, 102, 241, 230))
                grad.setColorAt(1.0, QColor(139, 92, 246, 230))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(grad))
            painter.drawRoundedRect(rect, 8.0, 8.0)

            cx = self.width() / 2.0
            cy = self.height() / 2.0 + 0.5
            drop = QPainterPath()
            drop.moveTo(cx, cy - 6.5)
            drop.cubicTo(cx + 1.8, cy - 3.0, cx + 5.2, cy - 0.4, cx + 5.2, cy + 2.4)
            drop.cubicTo(cx + 5.2, cy + 5.0, cx + 2.9, cy + 7.0, cx, cy + 7.0)
            drop.cubicTo(cx - 2.9, cy + 7.0, cx - 5.2, cy + 5.0, cx - 5.2, cy + 2.4)
            drop.cubicTo(cx - 5.2, cy - 0.4, cx - 1.8, cy - 3.0, cx, cy - 6.5)
            painter.setBrush(QColor(255, 255, 255, 240))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPath(drop)
        painter.end()


class FlowResizeHandle(QWidget):
    """Ползунок-пилюля сверху панели ввода: перетаскиванием меняет её высоту."""

    resize_delta = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(48, 10)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setMouseTracking(True)
        self._hovered = False
        self._last_y: Optional[float] = None

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._last_y = event.globalPosition().y()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._last_y is not None:
            current_y = event.globalPosition().y()
            delta = int(round(self._last_y - current_y))
            if delta:
                self._last_y = current_y
                self.resize_delta.emit(delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._last_y is not None:
            self._last_y = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(67, 56, 202, 165 if self._hovered else 105))
        pill = QRectF((self.width() - 40.0) / 2.0, 3.0, 40.0, 4.0)
        painter.drawRoundedRect(pill, 2.0, 2.0)
        painter.end()


class FlowInputFrame(QFrame):
    """Рамка панели ввода капли с ползунком изменения высоты сверху по центру."""

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        handle = getattr(self, "resize_handle", None)
        if handle is not None:
            handle.move((self.width() - handle.width()) // 2, 2)


class FlowWindow(QWidget):
    """Прозрачное окно открытого Потока сотворчества."""

    closed = Signal()

    def __init__(
        self,
        node: VolyaNode,
        quest_id: str,
        flow_id: str,
        parent: Optional[QWidget] = None,
        owner_hud: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.node = node
        self.quest_id = quest_id
        self.flow_id = flow_id
        self.owner_hud = owner_hud

        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowOpacity(FLOW_WINDOW_OPACITY)
        self.setMouseTracking(True)
        self.setMinimumSize(MIN_FLOW_WINDOW_WIDTH, MIN_FLOW_WINDOW_HEIGHT)
        self.setWindowTitle("Поток")

        self._active_flow: Optional[QuestFlow] = None
        try:
            self._active_flow = self.node.dag_store.get_quest_flow(flow_id)
        except Exception:
            self._active_flow = None

        self._active_flow_drops: list[FlowDrop] = []
        self._background_specs: list[dict[str, Any]] = generate_flow_background_specs()

        self._flow_drop_hitboxes: list[tuple[QRectF, FlowDrop]] = []
        self._flow_drop_log_hitboxes: list[tuple[QRectF, FlowDrop]] = []
        self._hovered_flow_drop_id: Optional[str] = None
        self._hovered_flow_log_drop_id: Optional[str] = None
        self._copied_drop_id: Optional[str] = None
        self._ai_log_window: Optional[AiDropLogWindow] = None

        self._flow_scroll_y: float = 0.0
        self._drop_items_cache: list[dict[str, Any]] = []
        self._drop_total_height: float = 0.0
        self._drop_view_rect: QRectF = QRectF()

        self._drag_offset: Optional[QPoint] = None
        self._drag_press_global: Optional[QPoint] = None
        self._drag_moved: bool = False
        self._pressed_drop: Optional[FlowDrop] = None
        self._pressed_log_drop: Optional[FlowDrop] = None
        self._resize_edges: set[str] = set()
        self._resize_start_rect: Optional[QRect] = None
        self._resize_start_global: Optional[QPoint] = None

        self._flow_worker: Optional[FlowDropWorker] = None
        self._pending_flow_drop: Optional[FlowDrop] = None
        self._pending_dot_phase: int = 0
        self._pending_anim_timer = QTimer(self)
        self._pending_anim_timer.timeout.connect(self._tick_pending_drop_anim)

        self._copied_drop_badge_timer = QTimer(self)
        self._copied_drop_badge_timer.setSingleShot(True)
        self._copied_drop_badge_timer.timeout.connect(self._clear_copied_drop_badge)

        self._avatar_cache: dict[str, QPixmap] = {}
        self._closed_emitted = False

        # Кнопка закрытия — точная копия кнопки выбора потока HUD
        self.close_button = FlowSpiralCloseButton(owner_hud=owner_hud, parent=self)
        self.close_button.clicked.connect(self.close)

        # Поле ввода капли и панель вложений
        self.input_frame = FlowInputFrame(self)
        self.input_frame.setObjectName("flowInputPanel")
        self.input_frame.setStyleSheet(
            """
            QFrame#flowInputPanel {
                background: rgba(255, 255, 255, 0.50);
                border: 1px solid rgba(99, 102, 241, 0.35);
                border-radius: 16px;
            }
            """
        )

        self._input_layout = QVBoxLayout(self.input_frame)
        self._input_layout.setContentsMargins(12, 14, 12, 8)
        self._input_layout.setSpacing(6)

        self.input_resize_handle = FlowResizeHandle(self.input_frame)
        self.input_frame.resize_handle = self.input_resize_handle
        self.input_resize_handle.resize_delta.connect(self._on_input_resize_delta)

        self.attachments_bar = QWidget(self.input_frame)
        self.attachments_bar.setStyleSheet("background: transparent;")
        self._attachments_layout = QHBoxLayout(self.attachments_bar)
        self._attachments_layout.setContentsMargins(0, 0, 0, 0)
        self._attachments_layout.setSpacing(8)
        self._attachments_layout.addStretch(1)
        self.attachments_bar.setFixedHeight(ATTACHMENTS_BAR_HEIGHT)
        self.attachments_bar.setVisible(False)
        self._input_layout.addWidget(self.attachments_bar)

        self.text_edit = FlowDropTextEdit(self.input_frame)
        self.text_edit.setStyleSheet(
            """
            QTextEdit {
                background: transparent;
                border: none;
                border-radius: 0px;
                padding: 4px 4px;
                color: #1e1b4b;
                font-family: 'Segoe UI', 'Georgia', sans-serif;
                font-size: 13px;
                selection-background-color: rgba(139, 92, 246, 110);
            }
            QTextEdit:focus {
                border: none;
                background: transparent;
            }
            """
        )
        self.text_edit.image_pasted.connect(self.add_image_attachment)
        self.text_edit.submit_requested.connect(self._submit_drop)
        self.text_edit.auto_height_changed.connect(self._on_text_edit_height_changed)
        self._input_layout.addWidget(self.text_edit)

        self.input_separator = FlowDashedSeparator(self.input_frame)
        self._input_layout.addWidget(self.input_separator)

        self.toolbar = QWidget(self.input_frame)
        self.toolbar.setStyleSheet("background: transparent;")
        self._toolbar_layout = QHBoxLayout(self.toolbar)
        self._toolbar_layout.setContentsMargins(0, 0, 0, 0)
        self._toolbar_layout.setSpacing(8)

        self.attach_btn = FlowIconButton("plus", self.toolbar)
        self.attach_btn.clicked.connect(self._pick_files)
        self._toolbar_layout.addWidget(self.attach_btn)
        self._toolbar_layout.addStretch(1)

        self.send_btn = FlowIconButton("drop", self.toolbar)
        self.send_btn.clicked.connect(self._submit_drop)
        self._toolbar_layout.addWidget(self.send_btn)
        self.toolbar.setFixedHeight(26)
        self._input_layout.addWidget(self.toolbar)

        self.attachments: list[PendingAttachment] = []

        self.resize(DEFAULT_FLOW_WINDOW_WIDTH, DEFAULT_FLOW_WINDOW_HEIGHT)
        self._place_initially(parent)
        self._layout_input_frame()
        self._load_active_flow_drops()
        self.close_button.move((self.width() - self.close_button.width()) // 2, CLOSE_BUTTON_TOP)

    # ------------------------------------------------------------------
    # Начальное размещение и раскладка
    # ------------------------------------------------------------------

    def _place_initially(self, parent: Optional[QWidget]) -> None:
        target_w = self.width()
        target_h = self.height()
        x: Optional[int] = None
        y: Optional[int] = None
        if parent is not None:
            owner_win = parent.window()
            if owner_win is not None and owner_win.width() >= 400 and owner_win.height() >= 300:
                center = owner_win.frameGeometry().center()
                x = center.x() - target_w // 2
                y = center.y() - target_h // 2
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else None
        if x is None or y is None:
            if available is not None:
                x = available.center().x() - target_w // 2
                y = available.center().y() - target_h // 2
            else:
                x = 0
                y = 0
        if available is not None:
            x = max(available.left(), min(x, available.right() - target_w + 1))
            y = max(available.top(), min(y, available.bottom() - target_h + 1))
        self.move(x, y)

    def _input_panel_chrome_height(self) -> int:
        # Поля 14+8, панель вложений 56px (если есть), промежутки 6px, линия 1px, кнопки 26px
        gaps = 3 if self.attachments else 2
        attachments_h = ATTACHMENTS_BAR_HEIGHT if self.attachments else 0
        return 22 + attachments_h + gaps * 6 + 1 + 26

    def _input_panel_height(self) -> int:
        base = self._input_panel_chrome_height() + self.text_edit.height()
        return min(base, max(130, self.height() - HEADER_HEIGHT - 70))

    def _max_text_edit_height(self) -> int:
        max_panel = max(130, self.height() - HEADER_HEIGHT - 70)
        return max(self.text_edit.MIN_AUTO_HEIGHT, max_panel - self._input_panel_chrome_height())

    def _on_text_edit_height_changed(self, _height: int) -> None:
        self._layout_input_frame()
        min_scroll, max_scroll = self._get_flow_scroll_bounds()
        self._flow_scroll_y = max(min_scroll, min(max_scroll, self._flow_scroll_y))
        self.update()

    def _on_input_resize_delta(self, delta: int) -> None:
        current = self.text_edit.height()
        new_height = max(
            self.text_edit.MIN_AUTO_HEIGHT,
            min(self._max_text_edit_height(), current + int(delta)),
        )
        if new_height == current:
            return
        self.text_edit.set_manual_min_height(new_height)
        if self.text_edit.height() == current:
            return
        self._layout_input_frame()
        min_scroll, max_scroll = self._get_flow_scroll_bounds()
        self._flow_scroll_y = max(min_scroll, min(max_scroll, self._flow_scroll_y))
        self.update()

    def _layout_input_frame(self) -> None:
        # При появлении вложений панель подросла, а поле ввода могло упереться в потолок
        max_edit_h = self._max_text_edit_height()
        if self.text_edit.height() > max_edit_h:
            self.text_edit.set_manual_min_height(max_edit_h)
        w = self.width()
        h = self.height()
        panel_h = self._input_panel_height()
        self.input_frame.setGeometry(
            INPUT_MARGIN,
            h - INPUT_MARGIN - panel_h,
            max(200, w - INPUT_MARGIN * 2),
            panel_h,
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.close_button.move((self.width() - self.close_button.width()) // 2, CLOSE_BUTTON_TOP)
        self._layout_input_frame()
        min_scroll, max_scroll = self._get_flow_scroll_bounds()
        self._flow_scroll_y = max(min_scroll, min(max_scroll, self._flow_scroll_y))
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._scroll_to_flow_bottom()

    # ------------------------------------------------------------------
    # Загрузка капель и синхронизация с HUD
    # ------------------------------------------------------------------

    def _load_active_flow_drops(self) -> None:
        try:
            loaded = self.node.get_accessible_drops(self.flow_id)
        except Exception:
            loaded = []
        if self._pending_flow_drop is not None:
            loaded = [d for d in loaded if d.id != PENDING_DROP_ID]
            loaded.append(self._pending_flow_drop)
        self._active_flow_drops = loaded
        self._sync_owner()

    def reload_drops(self) -> None:
        self._load_active_flow_drops()
        self._scroll_to_flow_bottom()
        self.update()

    def _sync_owner(self) -> None:
        owner = self.owner_hud
        if owner is not None and hasattr(owner, "_on_flow_drops_updated"):
            try:
                owner._on_flow_drops_updated(list(self._active_flow_drops))
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Фон окна: случайные вертикальные ленты
    # ------------------------------------------------------------------

    def _paint_background(self, painter: QPainter) -> None:
        w = float(self.width())
        h = float(self.height())
        rounded = QPainterPath()
        rounded.addRoundedRect(QRectF(1.0, 1.0, w - 2.0, h - 2.0), 22.0, 22.0)

        painter.save()
        painter.setClipPath(rounded)

        base_grad = QLinearGradient(0.0, 0.0, 0.0, h)
        base_grad.setColorAt(0.0, QColor(255, 255, 255, BACKGROUND_BASE_ALPHAS[0]))
        base_grad.setColorAt(0.55, QColor(248, 250, 255, BACKGROUND_BASE_ALPHAS[1]))
        base_grad.setColorAt(1.0, QColor(240, 244, 255, BACKGROUND_BASE_ALPHAS[2]))
        painter.fillPath(rounded, QBrush(base_grad))

        def _paint_sheet(spec: dict[str, Any], points: list[QPointF], normals: list[QPointF], scale: float, alpha: int) -> None:
            count = len(points)
            width_px = spec["sheet_width"] * w * scale
            left: list[QPointF] = []
            right: list[QPointF] = []
            for i, (pt, nrm) in enumerate(zip(points, normals)):
                t = i / (count - 1)
                profile = 0.10 + 0.90 * (math.sin(math.pi * t) ** 0.65)
                half = width_px * 0.5 * profile
                left.append(QPointF(pt.x() + nrm.x() * half, pt.y() + nrm.y() * half))
                right.append(QPointF(pt.x() - nrm.x() * half, pt.y() - nrm.y() * half))
            polygon = QPainterPath()
            polygon.moveTo(left[0])
            for point in left[1:]:
                polygon.lineTo(point)
            for point in reversed(right):
                polygon.lineTo(point)
            polygon.closeSubpath()

            c_start = spec["color_start"]
            c_end = spec["color_end"]
            fill_grad = QLinearGradient(0.0, spec["y0"] * h, 0.0, spec["y1"] * h)
            fill_grad.setColorAt(0.0, _palette_color(c_start, 0))
            fill_grad.setColorAt(0.16, _palette_color(c_start, alpha))
            fill_grad.setColorAt(0.50, _palette_color((c_start + c_end) * 0.5, min(255, int(alpha * 1.15))))
            fill_grad.setColorAt(0.84, _palette_color(c_end, alpha))
            fill_grad.setColorAt(1.0, _palette_color(c_end, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(fill_grad))
            painter.drawPath(polygon)

        def _paint_line(spec: dict[str, Any], points: list[QPointF], normals: list[QPointF], line: dict[str, Any]) -> None:
            offset_px = line["offset"] * w
            path = QPainterPath()
            for i, (pt, nrm) in enumerate(zip(points, normals)):
                x = pt.x() + nrm.x() * offset_px
                y = pt.y() + nrm.y() * offset_px
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)

            c_start = max(0.0, min(1.0, spec["color_start"] + line["color_shift"]))
            c_end = max(0.0, min(1.0, spec["color_end"] + line["color_shift"]))
            peak = max(0.05, min(0.95, float(line["peak_t"])))
            fade = max(0.05, min(peak, float(line["fade"])))
            alpha = int(line["alpha"])
            stops = {
                0.0: 0,
                max(0.0, peak - fade): 0,
                peak: alpha,
                min(1.0, peak + fade): 0,
                1.0: 0,
            }
            pen_grad = QLinearGradient(0.0, spec["y0"] * h, 0.0, spec["y1"] * h)
            for t_stop in sorted(stops):
                color = _palette_color(
                    c_start + (c_end - c_start) * t_stop,
                    int(stops[t_stop]),
                )
                pen_grad.setColorAt(t_stop, color)
            pen = QPen(QBrush(pen_grad), float(line["width"]))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

        # Ленты: сначала мягкие многослойные градиентные полотна, затем текучие линии
        for spec in self._background_specs:
            points = _sample_curve(spec, w, h, steps=48)
            normals = _normals(points)
            for scale, alpha in spec["layers"]:
                _paint_sheet(spec, points, normals, float(scale), int(alpha))
            for line in spec["lines"]:
                _paint_line(spec, points, normals, line)

        painter.restore()

        # Тонкая рамка-ободок окна
        border_pen = QPen(QColor(99, 102, 241, 105), 1.5)
        painter.setPen(border_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(rounded)
        inner_pen = QPen(QColor(255, 255, 255, 150), 1.0)
        painter.setPen(inner_pen)
        inner_rounded = QPainterPath()
        inner_rounded.addRoundedRect(QRectF(2.5, 2.5, w - 5.0, h - 5.0), 20.0, 20.0)
        painter.drawPath(inner_rounded)

    def _paint_header(self, painter: QPainter) -> None:
        # Название потока постоянно отображается мелким шрифтом в левом верхнем углу
        title = self._active_flow.title if self._active_flow is not None else "Поток"
        if not title:
            return
        font = QFont("Segoe UI", 8)
        font.setBold(False)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        max_width = max(80, (self.width() - self.close_button.width()) // 2 - 24)
        center_y = CLOSE_BUTTON_TOP + self.close_button.height() / 2.0
        text_rect = QRectF(16.0, center_y - 9.0, max_width, 18.0)
        elided = metrics.elidedText(title, Qt.TextElideMode.ElideRight, max_width)
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        # Светлая подложка-тень для читаемости поверх прозрачного фона
        painter.setPen(QColor(255, 255, 255, 160))
        for dx, dy in ((-1, 0), (1, 0), (0, 1)):
            painter.drawText(text_rect.translated(dx, dy), align, elided)
        painter.setPen(QColor(49, 46, 129, 235))
        painter.drawText(text_rect, align, elided)

    # ------------------------------------------------------------------
    # Капли: геометрия, отрисовка, hitboxes
    # ------------------------------------------------------------------

    def _drop_has_ai_log(self, drop: FlowDrop) -> bool:
        details = getattr(drop, "details", None) or {}
        return bool(details.get("ai_drop_log"))

    def _drops_view_rect(self) -> QRectF:
        top = float(HEADER_HEIGHT)
        bottom = float(self.input_frame.y() - 8)
        height = max(40.0, bottom - top)
        return QRectF(14.0, top, max(100.0, self.width() - 28.0), height)

    def _compute_drop_items(self, view_rect: QRectF) -> tuple[list[dict[str, Any]], float]:
        items: list[dict[str, Any]] = []
        y = 0.0
        font = QFont("Georgia", 11)
        fm = QFontMetrics(font)
        inner_w = max(140.0, view_rect.width() - 20.0)
        bubble_width = min(560.0, max(210.0, inner_w * 0.68))
        bubble_width = min(bubble_width, max(150.0, inner_w - 48.0))

        for drop in self._active_flow_drops:
            is_mine = (
                drop.id != PENDING_DROP_ID
                and drop.author_pubkey == self.node.identity.pubkey
            )
            content = drop.content or ""
            display_measure = content + "..." if drop.id == PENDING_DROP_ID else content
            details = getattr(drop, "details", None) or {}
            attachments = details.get("attachments") or []
            has_log = self._drop_has_ai_log(drop)

            text_width = max(60, int(bubble_width - 28.0))
            text_rect = fm.boundingRect(
                0, 0, text_width, 100000,
                int(Qt.TextFlag.TextWordWrap),
                display_measure,
            )
            text_height = float(max(fm.height(), text_rect.height()))
            attach_height = (len(attachments) * 22.0) if attachments else 0.0
            footer_height = 18.0
            bubble_height = 10.0 + text_height + attach_height + 4.0 + footer_height + 8.0

            if is_mine:
                avatar_rect = QRectF(view_rect.right() - 10.0 - 28.0, y + 2.0, 28.0, 28.0)
                bubble_rect = QRectF(
                    avatar_rect.left() - 8.0 - bubble_width,
                    y,
                    bubble_width,
                    bubble_height,
                )
            else:
                avatar_rect = QRectF(view_rect.left() + 10.0, y + 2.0, 28.0, 28.0)
                bubble_rect = QRectF(
                    avatar_rect.right() + 8.0,
                    y,
                    bubble_width,
                    bubble_height,
                )

            items.append(
                {
                    "drop": drop,
                    "is_mine": is_mine,
                    "bubble_rect": bubble_rect,
                    "avatar_rect": avatar_rect,
                    "text_height": text_height,
                    "attachments": attachments,
                    "has_log": has_log,
                    "footer_height": footer_height,
                }
            )
            y += bubble_height + 12.0

        return items, max(0.0, y - 6.0)

    def _get_flow_scroll_bounds(self) -> tuple[float, float]:
        view_rect = self._drops_view_rect()
        _, total_height = self._compute_drop_items(view_rect)
        min_scroll = min(0.0, view_rect.height() - total_height)
        return min_scroll, 0.0

    def _scroll_to_flow_bottom(self) -> None:
        min_scroll, _ = self._get_flow_scroll_bounds()
        self._flow_scroll_y = min_scroll

    def _avatar_pixmap(self, drop: FlowDrop) -> QPixmap:
        key = drop.author_pubkey or drop.author_name
        cached = self._avatar_cache.get(key)
        if cached is not None:
            return cached
        data: Optional[bytes] = None
        try:
            data = self.node.get_player_avatar_bytes(drop.author_pubkey)
        except Exception:
            data = None
        if not data:
            data = generate_default_avatar_png(
                drop.author_name or "Игрок",
                key or "player",
                size=64,
            )
        pix = make_circular_pixmap(data, size=64)
        self._avatar_cache[key] = pix
        return pix

    def _paint_avatar(self, painter: QPainter, drop: FlowDrop, avatar_rect: QRectF, is_mine: bool) -> None:
        pix = self._avatar_pixmap(drop)
        if pix is not None and not pix.isNull():
            painter.drawPixmap(avatar_rect.toRect(), pix)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(99, 102, 241, 200))
            painter.drawEllipse(avatar_rect)
        ring = QColor(139, 92, 246, 170) if is_mine else QColor(20, 184, 166, 170)
        painter.setPen(QPen(ring, 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(avatar_rect.adjusted(0.8, 0.8, -0.8, -0.8))

    def _paint_drop_bubble(
        self,
        painter: QPainter,
        item: dict[str, Any],
        bubble_rect: QRectF,
        view_rect: QRectF,
    ) -> None:
        drop: FlowDrop = item["drop"]
        is_mine: bool = item["is_mine"]
        attachments: list[dict[str, Any]] = item["attachments"]
        has_log: bool = item["has_log"]

        hovered = self._hovered_flow_drop_id == drop.id
        if self._pressed_drop is not None and self._pressed_drop.id == drop.id:
            hovered = True

        if is_mine:
            bg = QColor(36, 27, 68, 236)
            accent = QColor(167, 139, 250, 210)
        else:
            bg = QColor(17, 24, 44, 236)
            accent = QColor(45, 212, 191, 200)
        if hovered:
            bg = bg.lighter(118)
            accent = accent.lighter(112)

        painter.setPen(QPen(accent, 1.4))
        painter.setBrush(bg)
        painter.drawRoundedRect(bubble_rect, 14.0, 14.0)

        # Цветной акцент-штрих у края пузыря
        stripe_rect = QRectF(
            bubble_rect.left() + 1.5,
            bubble_rect.top() + 10.0,
            3.0,
            max(8.0, bubble_rect.height() - 20.0),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawRoundedRect(stripe_rect, 1.5, 1.5)

        text_font = QFont("Georgia", 11)
        painter.setFont(text_font)
        painter.setPen(QColor(238, 243, 255))
        text = drop.content or ""
        if drop.id == PENDING_DROP_ID:
            text = text + "." * (self._pending_dot_phase % 4)
        text_rect = QRectF(
            bubble_rect.left() + 14.0,
            bubble_rect.top() + 10.0,
            bubble_rect.width() - 26.0,
            item["text_height"],
        )
        painter.drawText(
            text_rect,
            int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
            text,
        )

        # Вложения капли
        attach_y = text_rect.bottom() + 4.0
        if attachments:
            painter.setFont(QFont("Segoe UI", 8))
            fm_small = QFontMetrics(QFont("Segoe UI", 8))
            for att in attachments:
                name = str(att.get("name", "файл"))
                kind = att.get("kind", "file")
                prefix = "🖼" if kind == "image" else "📎"
                label = f"{prefix} {name}"
                label = fm_small.elidedText(label, Qt.TextElideMode.ElideMiddle, int(bubble_rect.width() - 36.0))
                painter.setPen(QColor(196, 181, 253, 230) if kind == "image" else QColor(153, 246, 228, 225))
                painter.drawText(
                    QRectF(bubble_rect.left() + 14.0, attach_y, bubble_rect.width() - 26.0, 19.0),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    label,
                )
                attach_y += 22.0

        # Нижняя строка: время, ссылка на журнал действий, бейдж копирования
        footer_rect = QRectF(
            bubble_rect.left() + 14.0,
            bubble_rect.bottom() - 8.0 - item["footer_height"],
            bubble_rect.width() - 26.0,
            item["footer_height"],
        )
        painter.setFont(QFont("Segoe UI", 8))
        fm_footer = QFontMetrics(QFont("Segoe UI", 8))
        painter.setPen(QColor(165, 180, 222, 190))
        painter.drawText(
            QRectF(footer_rect.left(), footer_rect.top(), 60.0, footer_rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _short_time(drop.created_at),
        )

        if has_log:
            log_text = "📜 Журнал действий"
            log_w = float(fm_footer.horizontalAdvance(log_text) + 8)
            log_rect = QRectF(footer_rect.right() - log_w, footer_rect.top(), log_w, footer_rect.height())
            is_log_hovered = self._hovered_flow_log_drop_id == drop.id
            painter.setPen(QColor(216, 180, 254) if is_log_hovered else QColor(167, 139, 250, 225))
            painter.drawText(
                log_rect,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                log_text,
            )
            visible_log = log_rect.intersected(view_rect)
            if visible_log.height() > 6.0 and visible_log.width() > 6.0:
                self._flow_drop_log_hitboxes.append((visible_log, drop))

        if self._copied_drop_id == drop.id:
            painter.setPen(QColor(153, 246, 228, 255))
            painter.drawText(
                QRectF(footer_rect.right() - 110.0, footer_rect.top(), 110.0, footer_rect.height()),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                "✔ Скопировано",
            )

        visible_bubble = bubble_rect.intersected(view_rect)
        if visible_bubble.height() > 4.0 and visible_bubble.width() > 4.0:
            self._flow_drop_hitboxes.append((visible_bubble, drop))

    def _paint_drops(self, painter: QPainter) -> None:
        self._flow_drop_hitboxes.clear()
        self._flow_drop_log_hitboxes.clear()
        view_rect = self._drops_view_rect()
        self._drop_view_rect = view_rect
        items, total_height = self._compute_drop_items(view_rect)
        self._drop_items_cache = items
        self._drop_total_height = total_height

        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(view_rect, 12.0, 12.0)
        painter.setClipPath(clip)

        offset_y = view_rect.top() + self._flow_scroll_y
        if not items:
            painter.setFont(QFont("Georgia", 11))
            painter.setPen(QColor(67, 56, 202, 145))
            painter.drawText(
                view_rect,
                Qt.AlignmentFlag.AlignCenter,
                "Поток тих. Влейте первую каплю мысли...",
            )

        for item in items:
            drop: FlowDrop = item["drop"]
            bubble_rect = item["bubble_rect"].translated(0.0, offset_y)
            avatar_rect = item["avatar_rect"].translated(0.0, offset_y)
            if bubble_rect.bottom() < view_rect.top() - 24.0 or bubble_rect.top() > view_rect.bottom() + 24.0:
                continue
            self._paint_avatar(painter, drop, avatar_rect, item["is_mine"])
            self._paint_drop_bubble(painter, item, bubble_rect, view_rect)

        painter.restore()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self._paint_background(painter)
        self._paint_header(painter)
        self._paint_drops(painter)
        painter.end()

    # ------------------------------------------------------------------
    # Вложения и отправка капли
    # ------------------------------------------------------------------

    def add_file_attachment(self, path: str) -> bool:
        file_path = Path(path)
        try:
            data = file_path.read_bytes()
        except Exception:
            return False
        image: Optional[QImage] = None
        if file_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}:
            candidate = QImage()
            if candidate.loadFromData(data):
                image = candidate
        mime = mimetypes.guess_type(str(file_path))[0]
        if not mime:
            mime = "image/png" if image is not None else "application/octet-stream"
        self.attachments.append(
            PendingAttachment(
                name=file_path.name,
                data=data,
                mime=mime,
                is_image=image is not None,
                image=image,
            )
        )
        self._rebuild_attachments_bar()
        self._layout_input_frame()
        self.update()
        return True

    def add_image_attachment(self, image: QImage) -> None:
        if image is None or image.isNull():
            return
        png_bytes = _qimage_to_png_bytes(image)
        if not png_bytes:
            return
        name = f"screenshot_{datetime.now().strftime('%H%M%S')}.png"
        self.attachments.append(
            PendingAttachment(
                name=name,
                data=png_bytes,
                mime="image/png",
                is_image=True,
                image=image.copy(),
            )
        )
        self._rebuild_attachments_bar()
        self._layout_input_frame()
        self.update()

    def _remove_attachment(self, index: int) -> None:
        if 0 <= index < len(self.attachments):
            self.attachments.pop(index)
            self._rebuild_attachments_bar()
            self._layout_input_frame()
            self.update()

    def _rebuild_attachments_bar(self) -> None:
        while self._attachments_layout.count():
            item = self._attachments_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for index, attachment in enumerate(self.attachments):
            thumb = AttachmentThumb(attachment, self.attachments_bar)
            thumb.remove_requested.connect(lambda i=index: self._remove_attachment(i))
            self._attachments_layout.addWidget(thumb)
        self._attachments_layout.addStretch(1)
        self.attachments_bar.setVisible(bool(self.attachments))

    def _pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Добавить файл к капле",
            "",
            "Все файлы (*.*);;Изображения (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        for path in paths:
            self.add_file_attachment(path)

    def _clipboard_image(self) -> Optional[QImage]:
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return None
        mime = clipboard.mimeData()
        if mime is not None and mime.hasImage():
            image = clipboard.image()
            if image is not None and not image.isNull():
                return image
        return None

    def _submit_drop(self) -> None:
        """Отправка капли мысли (с вложениями) в поток с фоновым откликом ИИ."""
        text = self.text_edit.toPlainText().strip()
        attachments = list(self.attachments)
        if not text and not attachments:
            return
        if self._flow_worker is not None and self._flow_worker.isRunning():
            return

        details: dict[str, Any] = {}
        media_hash: Optional[str] = None
        if attachments:
            metas: list[dict[str, Any]] = []
            for attachment in attachments:
                try:
                    blob_hash = self.node.store_flow_attachment(self.quest_id, attachment.data)
                except Exception as exc:
                    print(f"Error storing flow attachment: {exc}")
                    continue
                if media_hash is None:
                    media_hash = blob_hash
                metas.append(
                    {
                        "name": attachment.name,
                        "blob_hash": blob_hash,
                        "size": len(attachment.data),
                        "mime": attachment.mime,
                        "kind": "image" if attachment.is_image else "file",
                    }
                )
            if metas:
                details["attachments"] = metas

        content = text or ("📎 " + ", ".join(a.name for a in attachments))

        try:
            user_drop = self.node.triad.create_user_drop(
                quest_id=self.quest_id,
                flow_id=self.flow_id,
                content=content,
                details=details or None,
                media_hash=media_hash,
            )
        except Exception as exc:
            print(f"Error creating flow drop: {exc}")
            return

        self.text_edit.clear()
        self.attachments = []
        self._rebuild_attachments_bar()
        self._layout_input_frame()
        self._load_active_flow_drops()
        self._scroll_to_flow_bottom()
        self.update()

        try:
            target = self.node.triad.resolve_target(self.flow_id, content)
        except Exception:
            return
        if target == AddressingKind.NONE:
            return

        if target == AddressingKind.TO_LADOMIR:
            author_name = "Ладомир"
            author_pk = self.node.triad.ladomir_pk
            init_status = "Ладомир: осмысляю обращение"
        else:
            author_name = "Эйра"
            author_pk = self.node.triad.eira_pk
            init_status = "Эйра: настраиваюсь на поток"

        self._pending_dot_phase = 0
        self._pending_flow_drop = FlowDrop(
            id=PENDING_DROP_ID,
            quest_id=self.quest_id,
            flow_id=self.flow_id,
            kind=DropKind.TEXT,
            author_pubkey=author_pk,
            author_name=author_name,
            content=init_status,
            created_at="",
            signature="",
        )
        self._active_flow_drops.append(self._pending_flow_drop)
        self._pending_anim_timer.start(420)
        self._scroll_to_flow_bottom()
        self._sync_owner()
        self.update()

        worker = FlowDropWorker(
            self.node,
            self.quest_id,
            self.flow_id,
            user_drop,
            target,
            parent=self,
        )
        self._flow_worker = worker
        worker.status_changed.connect(self._on_worker_status)
        worker.replies_ready.connect(self._on_worker_replies)
        worker.failed.connect(self._on_worker_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _tick_pending_drop_anim(self) -> None:
        if self._pending_flow_drop is not None:
            self._pending_dot_phase = (self._pending_dot_phase + 1) % 4
            self.update()
        else:
            self._pending_anim_timer.stop()

    def _on_worker_status(self, status_text: str) -> None:
        if self._pending_flow_drop is None:
            return
        clean_status = status_text.rstrip(".")
        author_name = self._pending_flow_drop.author_name
        author_pk = self._pending_flow_drop.author_pubkey
        if clean_status.startswith("Ладомир:"):
            author_name = "Ладомир"
            author_pk = self.node.triad.ladomir_pk
        elif clean_status.startswith("Эйра:"):
            author_name = "Эйра"
            author_pk = self.node.triad.eira_pk

        self._pending_flow_drop = self._pending_flow_drop.model_copy(
            update={
                "author_name": author_name,
                "author_pubkey": author_pk,
                "content": clean_status,
            }
        )
        self._active_flow_drops = [
            d for d in self._active_flow_drops if d.id != PENDING_DROP_ID
        ]
        self._active_flow_drops.append(self._pending_flow_drop)
        self._scroll_to_flow_bottom()
        self._sync_owner()
        self.update()

    def _on_worker_replies(self, replies: list) -> None:
        self._pending_anim_timer.stop()
        self._pending_flow_drop = None
        self._flow_worker = None
        self._load_active_flow_drops()
        self._scroll_to_flow_bottom()
        self.update()

    def _on_worker_failed(self, err: str) -> None:
        self._pending_anim_timer.stop()
        self._pending_flow_drop = None
        self._flow_worker = None
        self._load_active_flow_drops()
        self.update()

    # ------------------------------------------------------------------
    # Копирование и журнал действий ИИ
    # ------------------------------------------------------------------

    def _clear_copied_drop_badge(self) -> None:
        self._copied_drop_id = None
        self.update()

    def _copy_flow_drop_text(self, drop: FlowDrop) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(drop.content or "")
        self._copied_drop_id = drop.id
        self._copied_drop_badge_timer.start(1800)
        self.update()

    def _open_ai_drop_log(self, drop: FlowDrop) -> None:
        window = self._ai_log_window
        if window is None:
            window = AiDropLogWindow(parent=self)
            self._ai_log_window = window
        window.load_drop_log(
            self.node.node_dir,
            drop.id,
            author_name=drop.author_name or "ИИ",
        )
        window.show()
        window.raise_()
        window.activateWindow()

    # ------------------------------------------------------------------
    # Мышь: перемещение, ресайз, наведение, клики
    # ------------------------------------------------------------------

    def _resize_edges_at(self, pos: QPointF) -> set[str]:
        edges: set[str] = set()
        w = float(self.width())
        h = float(self.height())
        if pos.x() <= RESIZE_EDGE:
            edges.add("left")
        elif pos.x() >= w - 1 - RESIZE_EDGE:
            edges.add("right")
        if pos.y() <= RESIZE_EDGE:
            edges.add("top")
        elif pos.y() >= h - 1 - RESIZE_EDGE:
            edges.add("bottom")
        return edges

    @staticmethod
    def _cursor_for_edges(edges: set[str]):
        if ({"left", "top"} <= edges) or ({"right", "bottom"} <= edges):
            return Qt.CursorShape.SizeFDiagCursor
        if ({"right", "top"} <= edges) or ({"left", "bottom"} <= edges):
            return Qt.CursorShape.SizeBDiagCursor
        if "left" in edges or "right" in edges:
            return Qt.CursorShape.SizeHorCursor
        if "top" in edges or "bottom" in edges:
            return Qt.CursorShape.SizeVerCursor
        return None

    def _log_drop_under(self, pos: QPointF) -> Optional[FlowDrop]:
        for rect, drop in self._flow_drop_log_hitboxes:
            if rect.contains(pos):
                return drop
        return None

    def _card_drop_under(self, pos: QPointF) -> Optional[FlowDrop]:
        for rect, drop in self._flow_drop_hitboxes:
            if rect.contains(pos):
                return drop
        return None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        global_pos = event.globalPosition().toPoint()
        pos = event.position()

        if self._resize_edges and self._resize_start_rect is not None and self._resize_start_global is not None:
            dx = global_pos.x() - self._resize_start_global.x()
            dy = global_pos.y() - self._resize_start_global.y()
            start = self._resize_start_rect
            x, y, w, h = start.x(), start.y(), start.width(), start.height()
            if "right" in self._resize_edges:
                w = max(MIN_FLOW_WINDOW_WIDTH, start.width() + dx)
            if "left" in self._resize_edges:
                new_w = max(MIN_FLOW_WINDOW_WIDTH, start.width() - dx)
                x = start.x() + (start.width() - new_w)
                w = new_w
            if "bottom" in self._resize_edges:
                h = max(MIN_FLOW_WINDOW_HEIGHT, start.height() + dy)
            if "top" in self._resize_edges:
                new_h = max(MIN_FLOW_WINDOW_HEIGHT, start.height() - dy)
                y = start.y() + (start.height() - new_h)
                h = new_h
            self.setGeometry(x, y, w, h)
            event.accept()
            return

        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if (
                not self._drag_moved
                and self._drag_press_global is not None
                and (global_pos - self._drag_press_global).manhattanLength() > 3
            ):
                self._drag_moved = True
            if self._drag_moved:
                self.move(global_pos - self._drag_offset)
                event.accept()
                return

        edges = self._resize_edges_at(pos)
        cursor = self._cursor_for_edges(edges)
        if cursor is not None:
            self.setCursor(cursor)
            event.accept()
            return

        old_hovered_drop = self._hovered_flow_drop_id
        old_hovered_log = self._hovered_flow_log_drop_id
        log_drop = self._log_drop_under(pos)
        self._hovered_flow_log_drop_id = log_drop.id if log_drop else None
        card_drop = None if log_drop is not None else self._card_drop_under(pos)
        self._hovered_flow_drop_id = card_drop.id if card_drop else None
        if self._hovered_flow_log_drop_id or self._hovered_flow_drop_id:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        if old_hovered_drop != self._hovered_flow_drop_id or old_hovered_log != self._hovered_flow_log_drop_id:
            self.update()
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        pos = event.position()
        global_pos = event.globalPosition().toPoint()

        edges = self._resize_edges_at(pos)
        if edges:
            self._resize_edges = edges
            self._resize_start_rect = self.geometry()
            self._resize_start_global = global_pos
            self.setCursor(self._cursor_for_edges(edges))
            event.accept()
            return

        log_drop = self._log_drop_under(pos)
        card_drop = None if log_drop is not None else self._card_drop_under(pos)
        self._pressed_log_drop = log_drop
        self._pressed_drop = card_drop
        self._drag_offset = global_pos - self.frameGeometry().topLeft()
        self._drag_press_global = global_pos
        self._drag_moved = False
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return

        if self._resize_edges:
            self._resize_edges = set()
            self._resize_start_rect = None
            self._resize_start_global = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return

        if self._drag_offset is not None:
            was_moved = self._drag_moved
            log_drop = self._pressed_log_drop
            card_drop = self._pressed_drop
            self._drag_offset = None
            self._drag_press_global = None
            self._drag_moved = False
            self._pressed_log_drop = None
            self._pressed_drop = None
            if not was_moved:
                if log_drop is not None:
                    self._open_ai_drop_log(log_drop)
                elif card_drop is not None:
                    self._copy_flow_drop_text(card_drop)
            self.update()
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        view_rect = self._drops_view_rect()
        if view_rect.contains(event.position()):
            delta = event.angleDelta().y() * 0.45
            min_scroll, max_scroll = self._get_flow_scroll_bounds()
            self._flow_scroll_y = max(min_scroll, min(max_scroll, self._flow_scroll_y + delta))
            self.update()
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.StandardKey.Paste):
            image = self._clipboard_image()
            if image is not None:
                self.add_image_attachment(image)
                event.accept()
                return
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        pt = QPointF(event.pos())
        card_drop = self._card_drop_under(pt)
        if card_drop is not None:
            from PySide6.QtWidgets import QMenu

            menu = QMenu(self)
            menu.setStyleSheet(
                """
                QMenu {
                    background-color: #0e1424;
                    color: #fef08a;
                    border: 1px solid rgba(254, 240, 138, 0.4);
                    border-radius: 8px;
                    padding: 4px;
                    font-family: 'Georgia', serif;
                }
                QMenu::item { padding: 6px 20px; border-radius: 4px; }
                QMenu::item:selected { background-color: rgba(254, 240, 138, 0.15); color: #ffffff; }
                """
            )
            act_copy = menu.addAction("Скопировать текст мысли")
            chosen = menu.exec(event.globalPos())
            if chosen == act_copy:
                self._copy_flow_drop_text(card_drop)
            event.accept()
            return
        super().contextMenuEvent(event)

    def closeEvent(self, event) -> None:
        self._pending_anim_timer.stop()
        if self._ai_log_window is not None:
            try:
                self._ai_log_window.close()
            except Exception:
                pass
            self._ai_log_window = None
        if not self._closed_emitted:
            self._closed_emitted = True
            self.closed.emit()
        if self._flow_worker is not None and self._flow_worker.isRunning():
            self._flow_worker.finished.connect(self.deleteLater)
        else:
            self.deleteLater()
        super().closeEvent(event)
