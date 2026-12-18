"""
Живой Поток сотворчества на полотне мира (LivingFlowStreamMixin и FlowDropWorker).

Отрисовка русла потока, сакральной двойной спирали, органических ветвей Безье,
нанизанных капель мысли, живого скроллинга и фонового отклика Эйры и Ладомира.
"""

from __future__ import annotations

from datetime import datetime
import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget

from portal_volya.core.models import DropKind, FlowDrop, FlowKind
from portal_volya.node import VolyaNode
from portal_volya.triad.engine import AddressingKind
from portal_volya.ui_desktop.ai_log_window import AiDropLogWindow
from portal_volya.ui_desktop.auth_dialogs import make_circular_pixmap
from portal_volya.ui_desktop.avatar_generator import generate_default_avatar_png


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


class LivingFlowStreamMixin:
    """
    Миксин полотна QuestTreeHUD для управления и отрисовки живого Потока капель
    прямо на полотне мира (без отдельных окон).
    """

    def open_flow(self, flow_id: str) -> None:
        """Открытие выбранного потока сотворчества прямо на полотне мира (без окон)."""
        self._active_flow_id = flow_id
        try:
            self._active_flow = self.node.dag_store.get_quest_flow(flow_id)
        except Exception:
            self._active_flow = None
        self._flow_menu_mode = "none"
        self._flow_input_active = False
        self._load_active_flow_drops()
        self.flow_title_input.setVisible(False)
        self.flow_drop_input.setVisible(False)
        self.flow_drop_input.setText("")
        self._scroll_to_flow_bottom()
        self.update()

    def close_active_flow(self) -> None:
        """Закрытие открытого потока капель по клику на двойную спираль."""
        self._pending_anim_timer.stop()
        self._pending_flow_drop = None
        self._active_flow_id = None
        self._active_flow = None
        self._active_flow_drops.clear()
        self._flow_input_active = False
        self.flow_drop_input.setVisible(False)
        self._flow_drop_hitboxes.clear()
        if hasattr(self, "_flow_drop_log_hitboxes"):
            self._flow_drop_log_hitboxes.clear()
        if hasattr(self, "_hovered_flow_drop_id"):
            self._hovered_flow_drop_id = None
        if hasattr(self, "_hovered_flow_log_drop_id"):
            self._hovered_flow_log_drop_id = None
        self.update()

    def _tick_pending_drop_anim(self) -> None:
        """Обновление живой анимации точек у капли ожидания ИИ."""
        if self._pending_flow_drop is not None:
            self._pending_dot_phase = (self._pending_dot_phase + 1) % 4
            self.update()
        else:
            self._pending_anim_timer.stop()

    def _load_active_flow_drops(self) -> None:
        """Загрузка капель открытого потока."""
        if not self._active_flow_id:
            self._active_flow_drops = []
            return
        try:
            self._active_flow_drops = self.node.get_accessible_drops(self._active_flow_id)
        except Exception:
            self._active_flow_drops = []

        # Синхронизация эмоционального отклика Эйры с последней каплей
        if hasattr(self, "eira_spirit") and self.eira_spirit and self._active_flow_drops:
            latest = self._active_flow_drops[-1]
            eira_pk = getattr(getattr(self.node, "triad", None), "eira_pk", None)
            if (latest.author_name == "Эйра" or (eira_pk and latest.author_pubkey == eira_pk)) and latest.id != getattr(self, "_eira_last_known_drop_id", None):
                self._eira_last_known_drop_id = latest.id
                emo = latest.details.get("emotion") if latest.details else None
                if not emo:
                    emo = self._detect_eira_emotion(latest.content)
                self.eira_spirit.trigger_speech(emotion=emo, intensity=1.4)

    def _toggle_flow_input(self) -> None:
        """Включение/выключение поля ввода новой капли у кнопки-капли."""
        self._flow_input_active = not self._flow_input_active
        if self._flow_input_active:
            self._position_flow_input()
            self.flow_drop_input.setVisible(True)
            self.flow_drop_input.setFocus()
        else:
            self.flow_drop_input.setVisible(False)
        self.update()

    def _position_flow_input(self) -> None:
        """Позиционирование поля ввода капли справа от кнопки-капли (внутрь потока на всю ширину)."""
        c_btn = self._get_flow_drop_btn_center()
        pt_right = self._flow_right_trunk_point(c_btn.y())
        input_w = max(240, int(pt_right.x() - 12.0 - 26.0 - (c_btn.x() + 24.0)))
        self.flow_drop_input.setFixedWidth(input_w)
        self.flow_drop_input.setGeometry(int(c_btn.x() + 24.0), int(c_btn.y() - 14.0), input_w, 28)
        self.flow_drop_submit_btn.move(
            input_w - 24, (self.flow_drop_input.height() - 20) // 2
        )

    def _drop_has_ai_log(self, drop: FlowDrop) -> bool:
        """Есть ли у капли ссылка на сохранённый журнал действий ИИ."""
        details = getattr(drop, "details", None) or {}
        return bool(details.get("ai_drop_log"))

    def _calculate_drop_bubble_height(
        self,
        content: str,
        bubble_width: float = 524.0,
        has_log: bool = False,
    ) -> float:
        """Точный расчет высоты капли мысли на базе QFontMetrics с переносом строк без обрезания."""
        font = QFont("Georgia", 11)
        fm = QFontMetrics(font)
        text_w = max(60, int(bubble_width - 24.0))
        rect = fm.boundingRect(0, 0, text_w, 100000, Qt.TextFlag.TextWordWrap, content)
        extra = 20.0 if has_log else 0.0
        return max(44.0, float(rect.height() + 32.0 + extra))

    def _submit_new_flow_drop(self) -> None:
        """Отправка новой капли мысли в поток с неблокирующим откликом и живым статусом ИИ."""
        text = self.flow_drop_input.text().strip()
        if not text or not self._active_flow_id:
            return
        if self._flow_worker is not None and self._flow_worker.isRunning():
            return

        quest_id = self.active_quest_id
        flow_id = self._active_flow_id

        try:
            user_drop = self.node.triad.create_user_drop(
                quest_id=quest_id,
                flow_id=flow_id,
                content=text,
            )
        except Exception as e:
            print(f"Error creating flow drop: {e}")
            return

        self.flow_drop_input.clear()
        self._flow_input_active = False
        self.flow_drop_input.setVisible(False)
        self._load_active_flow_drops()
        self._scroll_to_flow_bottom()
        self.update()

        target = self.node.triad.resolve_target(flow_id, text)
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

        flow_kind = self._active_flow.kind if self._active_flow else FlowKind.CONVERSATION
        self._pending_dot_phase = 0
        self._pending_flow_drop = FlowDrop(
            id="pending-ai-status",
            quest_id=quest_id,
            flow_id=flow_id,
            flow_kind=flow_kind,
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
        self.update()

        worker = FlowDropWorker(self.node, quest_id, flow_id, user_drop, target, parent=self)
        self._flow_worker = worker
        worker.status_changed.connect(self._on_hud_worker_status)
        worker.replies_ready.connect(self._on_hud_worker_replies)
        worker.failed.connect(self._on_hud_worker_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_hud_worker_status(self, status_text: str) -> None:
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
        self._active_flow_drops = [d for d in self._active_flow_drops if d.id != "pending-ai-status"]
        self._active_flow_drops.append(self._pending_flow_drop)
        self._scroll_to_flow_bottom()
        self.update()

    def _on_hud_worker_replies(self, replies: list) -> None:
        self._pending_anim_timer.stop()
        self._pending_flow_drop = None
        self._flow_worker = None
        self._load_active_flow_drops()
        self._scroll_to_flow_bottom()
        self.update()

    def _on_hud_worker_failed(self, err: str) -> None:
        self._pending_anim_timer.stop()
        self._pending_flow_drop = None
        self._flow_worker = None
        self._load_active_flow_drops()
        self.update()

    def _clear_copied_drop_badge(self) -> None:
        """Сброс индикатора скопированной мысли."""
        self._copied_drop_id = None
        self.update()

    def _copy_flow_drop_text(self, drop: FlowDrop) -> None:
        """Копирование чистого текста капли в системный буфер обмена."""
        text = drop.content or ""
        clipboard = QApplication.clipboard()
        if clipboard:
            clipboard.setText(text)
        self._copied_drop_id = drop.id
        self._copied_drop_badge_timer.start(1800)
        self.update()

    def _open_ai_drop_log(self, drop: FlowDrop) -> None:
        """Открытие прозрачного окна с журналом действий ИИ по капле."""
        window = getattr(self, "_ai_log_window", None)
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

    def _is_near_flow_spiral(self, pt: QPointF) -> bool:
        """Проверка наведения на двойную спираль активного потока."""
        if not self._active_flow_id:
            return False
        return math.hypot(pt.x() - self._flow_spiral_center.x(), pt.y() - self._flow_spiral_center.y()) <= 24.0

    def _is_near_flow_drop_btn(self, pt: QPointF) -> bool:
        """Проверка наведения на круглую кнопку-каплю на левой ветви."""
        if not self._active_flow_id:
            return False
        c_btn = self._get_flow_drop_btn_center()
        return math.hypot(pt.x() - c_btn.x(), pt.y() - c_btn.y()) <= 18.0

    def _flow_left_trunk_point(self, y: float) -> QPointF:
        """Плавная органическая форма левой ветви потока (без прямых линий и без изломов)."""
        c_spiral = self._flow_spiral_center
        p_fork = QPointF(c_spiral.x(), 102.0)
        x_base = 240.0
        y_trans = 240.0

        if y <= 102.0:
            return p_fork
        elif y < y_trans:
            t = (y - 102.0) / (y_trans - 102.0)
            for _ in range(5):
                u = 1.0 - t
                yt = u**3 * 102.0 + 3.0*u**2*t * 147.0 + 3.0*u*t**2 * 175.0 + t**3 * 240.0
                dy = 135.0*u**2 + 168.0*u*t + 195.0*t**2
                if abs(dy) < 1e-6:
                    break
                t = max(0.0, min(1.0, t - (yt - y) / dy))
            u = 1.0 - t
            x = u**3 * c_spiral.x() + 3.0*u**2*t * (c_spiral.x() - 140.0) + 3.0*u*t**2 * x_base + t**3 * x_base
            return QPointF(x, y)
        else:
            dy = y - y_trans
            offset_x = 5.0 * (1.0 - math.cos(dy * 0.035)) * math.sin(dy * 0.018)
            return QPointF(x_base + offset_x, y)

    def _flow_right_trunk_point(self, y: float) -> QPointF:
        """Плавная органическая форма правой ветви потока (без прямых линий и без изломов)."""
        c_spiral = self._flow_spiral_center
        p_fork = QPointF(c_spiral.x(), 102.0)
        x_base = 840.0
        y_trans = 240.0

        if y <= 102.0:
            return p_fork
        elif y < y_trans:
            t = (y - 102.0) / (y_trans - 102.0)
            for _ in range(5):
                u = 1.0 - t
                yt = u**3 * 102.0 + 3.0*u**2*t * 147.0 + 3.0*u*t**2 * 175.0 + t**3 * 240.0
                dy = 135.0*u**2 + 168.0*u*t + 195.0*t**2
                if abs(dy) < 1e-6:
                    break
                t = max(0.0, min(1.0, t - (yt - y) / dy))
            u = 1.0 - t
            x = u**3 * c_spiral.x() + 3.0*u**2*t * (c_spiral.x() + 140.0) + 3.0*u*t**2 * x_base + t**3 * x_base
            return QPointF(x, y)
        else:
            dy = y - y_trans
            offset_x = -5.0 * (1.0 - math.cos(dy * 0.035)) * math.sin(dy * 0.018)
            return QPointF(x_base + offset_x, y)

    def _get_flow_max_bottom_y(self) -> float:
        """Максимальная Y-координата для ветвей потока."""
        h_screen = float(self.height())
        return max(340.0, h_screen - 38.0)

    def _get_flow_btn_max_y(self) -> float:
        """Максимальная Y-координата кнопки-капли 💧 на левой ветви."""
        return self._get_flow_max_bottom_y() - 30.0

    def _is_drop_mine(self, drop: FlowDrop) -> bool:
        my_pk = self.node.identity.pubkey if hasattr(self.node, "identity") and self.node.identity else ""
        if my_pk and drop.author_pubkey:
            return drop.author_pubkey == my_pk
        if drop.author_name:
            return drop.author_name == self.node.username
        return True

    def _compute_unshifted_drops_bottom(self) -> float:
        """Вычисление нижней границы содержимого капель без учёта скролла."""
        y_cursor = 260.0
        y_left_last = 250.0
        y_right_last = 250.0

        for drop in self._active_flow_drops:
            is_mine = self._is_drop_mine(drop)
            h_drop = self._calculate_drop_bubble_height(
                drop.content, self._flow_drop_width, has_log=self._drop_has_ai_log(drop)
            )
            if is_mine:
                y_pos = max(y_cursor, y_left_last + 26.0)
                y_left_last = y_pos + h_drop
            else:
                y_pos = max(y_cursor, y_right_last + 26.0)
                y_right_last = y_pos + h_drop
            y_cursor = max(y_cursor, y_pos) + h_drop + 14.0

        return y_cursor

    def _get_flow_scroll_bounds(self) -> tuple[float, float]:
        """Диапазон допустимого скролла (min_scroll, max_scroll)."""
        unshifted_bottom = self._compute_unshifted_drops_bottom()
        btn_max_y = self._get_flow_btn_max_y()
        target_content_bottom = btn_max_y - 24.0

        if unshifted_bottom > target_content_bottom:
            min_scroll = target_content_bottom - unshifted_bottom
        else:
            min_scroll = 0.0
        return min_scroll, 0.0

    def _scroll_to_flow_bottom(self) -> None:
        """Скролл живого потока к последним каплям мысли."""
        min_scroll, _ = self._get_flow_scroll_bounds()
        self._flow_scroll_y = min_scroll

    def _get_flow_drop_btn_center(self) -> QPointF:
        """Расчет позиции кнопки-капли на конце левой ветви."""
        btn_max_y = self._get_flow_btn_max_y()
        unshifted_bottom = self._compute_unshifted_drops_bottom()
        target_content_bottom = btn_max_y - 24.0

        if unshifted_bottom > target_content_bottom:
            y_btn = btn_max_y
        else:
            y_btn = max(275.0, unshifted_bottom + 24.0)

        return self._flow_left_trunk_point(y_btn)

    def _draw_living_flow_stream(
        self,
        painter: QPainter,
        glow_color: QColor,
        core_color: QColor,
        night: bool,
    ) -> None:
        """Отрисовка живого потока капель прямо на полотне мира."""
        c_quest = self.spiral_center
        c_spiral = self._flow_spiral_center
        r_spiral = self._flow_spiral_radius

        # 1. Органическая ветвь вправо от выбранного квеста до двойной спирали
        p_q_right = QPointF(c_quest.x() + self.spiral_radius, c_quest.y())
        p_sp_left = QPointF(c_spiral.x() - r_spiral, c_spiral.y())
        dx = p_sp_left.x() - p_q_right.x()
        pts_bridge = self._sample_cubic_bezier(
            p_q_right,
            QPointF(p_q_right.x() + dx * 0.35, p_q_right.y() + 9.0),
            QPointF(p_q_right.x() + dx * 0.70, p_q_right.y() - 7.0),
            p_sp_left,
            steps=35,
        )
        self._draw_volumetric_branch(painter, pts_bridge, 3.6, 2.4, night)

        # 2. Сакральная двойная спираль потока
        self._draw_flow_double_spiral(
            painter, c_spiral, r_spiral, glow_color, core_color, self._flow_spiral_hovered
        )

        if self._flow_spiral_hovered and self._active_flow:
            self._draw_flow_spiral_tooltip(painter, c_spiral)

        # 3. Стебель от нижнего полюса спирали вниз к развилке
        p_sp_bottom = QPointF(c_spiral.x(), c_spiral.y() + r_spiral)
        p_fork = QPointF(c_spiral.x(), 102.0)
        stem_pts = [
            p_sp_bottom,
            QPointF(c_spiral.x(), 97.0),
            p_fork,
        ]
        self._draw_volumetric_branch(painter, stem_pts, 3.4, 3.2, night)

        # 4. Левая и правая живые ветви
        c_btn = self._get_flow_drop_btn_center()
        y_btn = c_btn.y()
        y_max_bot = self._get_flow_max_bottom_y()

        y_left_tail = min(y_max_bot, y_btn + 28.0)
        n_left = max(32, int((y_left_tail - 102.0) / 5.0))
        left_pts = [
            self._flow_left_trunk_point(102.0 + (y_left_tail - 102.0) * (i / n_left))
            for i in range(n_left + 1)
        ]
        self._draw_volumetric_branch(painter, left_pts, 3.2, 0.7, night)
        self._draw_flow_drop_button(painter, c_btn, glow_color, core_color, night)

        y_right_tail = min(y_max_bot, y_btn + 28.0)
        n_right = max(32, int((y_right_tail - 102.0) / 5.0))
        right_pts = [
            self._flow_right_trunk_point(102.0 + (y_right_tail - 102.0) * (i / n_right))
            for i in range(n_right + 1)
        ]
        self._draw_volumetric_branch(painter, right_pts, 3.2, 0.5, night)

        # 5. Отрисовка нанизанных капель ВНУТРЬ потока
        self._flow_drop_hitboxes.clear()
        if hasattr(self, "_flow_drop_log_hitboxes"):
            self._flow_drop_log_hitboxes.clear()
        y_turn = 240.0
        y_clip_bottom = y_btn - 28.0
        clip_rect = QRectF(0.0, y_turn, float(self.width()), max(10.0, y_clip_bottom - y_turn))

        y_c = 260.0 + self._flow_scroll_y
        y_l_acc = 250.0 + self._flow_scroll_y
        y_r_acc = 250.0 + self._flow_scroll_y

        for drop in self._active_flow_drops:
            is_mine = self._is_drop_mine(drop)
            h_drop = self._calculate_drop_bubble_height(
                drop.content, self._flow_drop_width, has_log=self._drop_has_ai_log(drop)
            )

            if is_mine:
                y_pos = max(y_c, y_l_acc + 26.0)
                y_l_acc = y_pos + h_drop
            else:
                y_pos = max(y_c, y_r_acc + 26.0)
                y_r_acc = y_pos + h_drop

            y_node = y_pos + 12.0
            y_c = max(y_c, y_pos) + h_drop + 14.0
            y_bottom = y_pos + h_drop

            # Отсекаем только когда ВСЯ капля вышла за границы видимого русла
            if y_bottom < y_turn or y_pos > y_clip_bottom:
                continue

            r_av = 12.0
            y_sample = max(y_node, y_turn)
            if is_mine:
                pt_node_w = self._flow_left_trunk_point(y_sample)
                pt_other_w = self._flow_right_trunk_point(y_sample)
                pt_node = QPointF(pt_node_w.x(), y_node)
                b_x = pt_node_w.x() + r_av + 22.0 + 4.0
                b_w = max(240.0, pt_other_w.x() - r_av - 22.0 - 4.0 - b_x)
            else:
                pt_node_w = self._flow_right_trunk_point(y_sample)
                pt_other_w = self._flow_left_trunk_point(y_sample)
                pt_node = QPointF(pt_node_w.x(), y_node)
                b_x = pt_other_w.x() + r_av + 22.0 + 4.0
                b_w = max(240.0, pt_node_w.x() - r_av - 22.0 - 4.0 - b_x)

            bubble_rect = QRectF(b_x, y_pos + 2.0, b_w, h_drop)
            vis_rect = bubble_rect.intersected(clip_rect)
            if not vis_rect.isEmpty():
                self._flow_drop_hitboxes.append((vis_rect, drop))

            # Плавное растворение только когда последний край капли уходит за границу
            fade_top = min(1.0, max(0.0, (y_bottom - y_turn) / 32.0))
            fade_bot = min(1.0, max(0.0, (y_clip_bottom - y_pos) / 28.0))
            fade = min(fade_top, fade_bot)

            painter.save()
            painter.setClipRect(clip_rect)
            painter.setOpacity(fade)
            if is_mine:
                self._draw_strung_user_drop(
                    painter, pt_node, drop, h_drop, glow_color, core_color,
                    bubble_width=b_w, visible_clip=clip_rect,
                )
            else:
                self._draw_strung_partner_drop(
                    painter, pt_node, drop, h_drop, glow_color, core_color,
                    bubble_width=b_w, visible_clip=clip_rect,
                )
            painter.restore()

    def _draw_flow_double_spiral(
        self,
        painter: QPainter,
        center: QPointF,
        radius: float,
        glow_color: QColor,
        core_color: QColor,
        hovered: bool,
    ) -> None:
        """Отрисовка сакральной двойной спирали потока."""
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        glow_spread = 10.0 if hovered else 6.5
        r_outer = radius + glow_spread
        grad = QRadialGradient(center, r_outer)
        peak_alpha = 210 if hovered else 130
        grad.setColorAt(0.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), peak_alpha))
        grad.setColorAt(0.65, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), int(peak_alpha * 0.45)))
        grad.setColorAt(1.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(center, r_outer, r_outer)

        painter.setBrush(QColor(14, 20, 36, 235))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(center, radius, radius)

        pix = self.get_double_spiral_pixmap(size=int(radius * 2.0))
        if pix and not pix.isNull():
            target_rect = QRectF(center.x() - radius + 1.0, center.y() - radius + 1.0, (radius - 1.0) * 2.0, (radius - 1.0) * 2.0)
            painter.drawPixmap(target_rect.toRect(), pix)

        rim_pen = QPen(
            QColor(core_color.red(), core_color.green(), core_color.blue(), 230 if hovered else 170),
            1.4 if hovered else 1.1,
        )
        painter.setPen(rim_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center, radius, radius)
        painter.restore()

    def _draw_flow_spiral_tooltip(self, painter: QPainter, center: QPointF) -> None:
        """Отрисовка всплывающей подсказки с заглавием потока над двойной спиралью."""
        if not self._active_flow:
            return
        painter.save()
        font = QFont("Georgia", 11)
        font.setBold(True)
        painter.setFont(font)
        fm = QFontMetrics(font)

        title = self._active_flow.title
        text_w = fm.horizontalAdvance(title)
        pill_w = max(110.0, text_w + 24.0)
        pill_rect = QRectF(center.x() - pill_w * 0.5, center.y() - 38.0, pill_w, 24.0)

        painter.setPen(QPen(QColor(254, 240, 138, 200), 1.2))
        painter.setBrush(QColor(14, 20, 36, 235))
        painter.drawRoundedRect(pill_rect, 12.0, 12.0)

        painter.setPen(QColor(254, 240, 138, 255))
        painter.drawText(pill_rect, Qt.AlignCenter, title)
        painter.restore()

    def _draw_flow_drop_button(
        self,
        painter: QPainter,
        center: QPointF,
        glow_color: QColor,
        core_color: QColor,
        night: bool,
    ) -> None:
        """Отрисовка круглой кнопки с символом капли 💧 на конце левой ветви."""
        painter.save()
        radius = 13.5
        hovered = self._flow_drop_btn_hovered

        if hovered or self._flow_input_active:
            grad = QRadialGradient(center, radius + 8.0)
            grad.setColorAt(0.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 200))
            grad.setColorAt(0.7, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 60))
            grad.setColorAt(1.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(grad))
            painter.drawEllipse(center, radius + 8.0, radius + 8.0)

        bg_grad = QLinearGradient(center.x() - radius, center.y() - radius, center.x() + radius, center.y() + radius)
        if hovered or self._flow_input_active:
            bg_grad.setColorAt(0.0, QColor(48, 64, 98, 255))
            bg_grad.setColorAt(1.0, QColor(16, 24, 42, 255))
            border_pen = QPen(QColor(254, 240, 138, 245), 1.4)
        else:
            bg_grad.setColorAt(0.0, QColor(32, 42, 68, 240))
            bg_grad.setColorAt(1.0, QColor(14, 20, 36, 240))
            border_pen = QPen(QColor(254, 240, 138, 160), 1.1)

        painter.setBrush(QBrush(bg_grad))
        painter.setPen(border_pen)
        painter.drawEllipse(center, radius, radius)

        drop_path = QPainterPath()
        p_top = QPointF(center.x(), center.y() - 6.5)
        p_bot = QPointF(center.x(), center.y() + 6.0)
        drop_path.moveTo(p_top)
        drop_path.cubicTo(
            center.x() + 6.0, center.y() - 1.0,
            center.x() + 5.5, p_bot.y(),
            p_bot.x(), p_bot.y(),
        )
        drop_path.cubicTo(
            center.x() - 5.5, p_bot.y(),
            center.x() - 6.0, center.y() - 1.0,
            p_top.x(), p_top.y(),
        )

        drop_grad = QLinearGradient(p_top.x(), p_top.y(), p_bot.x(), p_bot.y())
        drop_grad.setColorAt(0.0, QColor(56, 189, 248, 255))
        drop_grad.setColorAt(1.0, QColor(254, 240, 138, 255))

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(drop_grad))
        painter.drawPath(drop_path)
        painter.restore()

    def _draw_drop_bubble_content(
        self,
        painter: QPainter,
        bubble_rect: QRectF,
        drop: FlowDrop,
        text_color: QColor,
        time_color: QColor,
        night: bool,
        visible_clip: Optional[QRectF] = None,
    ) -> None:
        """Общая отрисовка карточки мысли (фон, подсветка, бейдж копирования, текст и время)."""
        painter.setPen(Qt.NoPen)
        bg_grad = QLinearGradient(bubble_rect.left(), bubble_rect.top(), bubble_rect.right(), bubble_rect.bottom())
        if not night:
            bg_grad.setColorAt(0.0, QColor(20, 28, 48, 185))
            bg_grad.setColorAt(1.0, QColor(12, 18, 32, 205))
        else:
            bg_grad.setColorAt(0.0, QColor(14, 20, 36, 185))
            bg_grad.setColorAt(1.0, QColor(8, 12, 22, 205))
        painter.setBrush(QBrush(bg_grad))
        painter.drawRoundedRect(bubble_rect, 10.0, 10.0)

        if self._hovered_flow_drop_id == drop.id:
            hover_pen = QPen(QColor(254, 240, 138, 115) if not night else QColor(226, 232, 240, 110), 1.0)
            painter.setPen(hover_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(bubble_rect, 10.0, 10.0)

        is_pending = (drop.id == "pending-ai-status")
        if not is_pending:
            if self._copied_drop_id == drop.id:
                font_badge = QFont("Georgia", 8, QFont.Bold)
                painter.setFont(font_badge)
                painter.setPen(QColor(34, 197, 94, 245) if night else QColor(254, 240, 138, 255))
                badge_rect = QRectF(bubble_rect.right() - 95.0, bubble_rect.top() + 4.0, 88.0, 14.0)
                painter.drawText(badge_rect, Qt.AlignRight | Qt.AlignVCenter, "✔ Скопировано")
            elif self._hovered_flow_drop_id == drop.id:
                font_badge = QFont("Georgia", 9)
                painter.setFont(font_badge)
                painter.setPen(QColor(254, 240, 138, 160) if not night else QColor(226, 232, 240, 160))
                badge_rect = QRectF(bubble_rect.right() - 22.0, bubble_rect.top() + 4.0, 16.0, 14.0)
                painter.drawText(badge_rect, Qt.AlignCenter, "⧉")

        if is_pending:
            font = QFont("Georgia", 11, QFont.Normal, True)
            painter.setFont(font)
            painter.setPen(QColor(254, 240, 138, 215))
            dots = "." * self._pending_dot_phase
            display_text = f"⏳ {drop.content.rstrip('.')}{dots}"
            text_rect = QRectF(bubble_rect.left() + 12.0, bubble_rect.top() + 8.0, bubble_rect.width() - 24.0, bubble_rect.height() - 16.0)
            painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, display_text)
        else:
            has_log = self._drop_has_ai_log(drop)
            font = QFont("Georgia", 11)
            painter.setFont(font)
            painter.setPen(text_color)
            footer_reserve = 44.0 if has_log else 26.0
            text_rect = QRectF(
                bubble_rect.left() + 12.0,
                bubble_rect.top() + 8.0,
                bubble_rect.width() - 24.0,
                max(12.0, bubble_rect.height() - footer_reserve),
            )
            painter.drawText(text_rect, Qt.AlignLeft | Qt.TextWordWrap, drop.content)

            if has_log:
                link_font = QFont("Georgia", 9)
                painter.setFont(link_font)
                link_hovered = getattr(self, "_hovered_flow_log_drop_id", None) == drop.id
                link_color = (
                    QColor(125, 211, 252, 255)
                    if link_hovered
                    else (QColor(125, 211, 252, 220) if not night else QColor(147, 197, 253, 210))
                )
                painter.setPen(link_color)
                link_text = "📜 Журнал действий"
                fm_link = QFontMetrics(link_font)
                link_w = float(fm_link.horizontalAdvance(link_text)) + 6.0
                link_rect = QRectF(
                    bubble_rect.left() + 12.0,
                    bubble_rect.bottom() - 22.0,
                    min(link_w, max(80.0, bubble_rect.width() - 100.0)),
                    16.0,
                )
                painter.drawText(link_rect, Qt.AlignLeft | Qt.AlignVCenter, link_text)
                if link_hovered:
                    underline_y = link_rect.bottom() - 1.0
                    painter.drawLine(
                        QPointF(link_rect.left(), underline_y),
                        QPointF(link_rect.left() + min(link_w, link_rect.width()), underline_y),
                    )
                if hasattr(self, "_flow_drop_log_hitboxes"):
                    hit_rect = link_rect.adjusted(-4.0, -2.0, 4.0, 2.0)
                    if visible_clip is not None:
                        hit_rect = hit_rect.intersected(visible_clip)
                    if not hit_rect.isEmpty():
                        self._flow_drop_log_hitboxes.append((hit_rect, drop))

            time_str = ""
            try:
                time_str = datetime.fromisoformat(drop.created_at).strftime("%H:%M")
            except Exception:
                pass
            if time_str:
                font_time = QFont("sans-serif", 9)
                painter.setFont(font_time)
                painter.setPen(time_color)
                time_rect = QRectF(bubble_rect.left() + 12.0, bubble_rect.bottom() - 18.0, bubble_rect.width() - 24.0, 14.0)
                painter.drawText(time_rect, Qt.AlignRight | Qt.AlignVCenter, time_str)

    def _draw_strung_user_drop(
        self,
        painter: QPainter,
        node_pt: QPointF,
        drop: FlowDrop,
        h_drop: float,
        glow_color: QColor,
        core_color: QColor,
        bubble_width: float = 524.0,
        visible_clip: Optional[QRectF] = None,
    ) -> None:
        """Отрисовка капли игрока, нанизанной на левую ветвь."""
        painter.save()
        night = self.is_night()
        r_av = 12.0
        c_av = node_pt

        text_color = QColor(254, 240, 138, 245) if not night else QColor(241, 245, 249, 240)
        time_color = QColor(212, 165, 36, 200) if not night else QColor(148, 163, 184, 180)
        bud_color = QColor(254, 240, 138, 230) if not night else QColor(226, 232, 240, 220)
        rim_color = QColor(254, 240, 138, 220) if not night else QColor(226, 232, 240, 210)

        p_start = QPointF(c_av.x() + 4.0, c_av.y())
        p_end = QPointF(c_av.x() + r_av + 22.0, c_av.y() + 2.0)
        twig_pts = self._sample_cubic_bezier(
            p_start,
            QPointF(p_start.x() + 10.0, p_start.y() + 5.0),
            QPointF(p_start.x() + 18.0, p_start.y() - 3.0),
            p_end,
            steps=18,
        )
        self._draw_volumetric_branch(painter, twig_pts, 2.2, 0.8, night)

        painter.setPen(Qt.NoPen)
        painter.setBrush(bud_color)
        painter.drawEllipse(p_end, 2.2, 2.2)

        grad = QRadialGradient(c_av, r_av + 6.0)
        if not night:
            grad.setColorAt(0.0, QColor(254, 240, 138, 220))
            grad.setColorAt(0.65, QColor(234, 179, 8, 80))
            grad.setColorAt(1.0, QColor(234, 179, 8, 0))
        else:
            grad.setColorAt(0.0, QColor(226, 232, 240, 200))
            grad.setColorAt(0.65, QColor(148, 163, 184, 70))
            grad.setColorAt(1.0, QColor(148, 163, 184, 0))
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(c_av, r_av + 6.0, r_av + 6.0)

        painter.setBrush(QColor(18, 24, 40, 245))
        painter.setPen(QPen(rim_color, 1.3))
        painter.drawEllipse(c_av, r_av, r_av)

        author_pk = drop.author_pubkey or (self.node.identity.pubkey if hasattr(self.node, "identity") and self.node.identity else "")
        author_name = drop.author_name or self.node.username or "Сиг"
        pix = None
        if author_pk and author_pk in self._player_avatar_cache:
            pix = self._player_avatar_cache[author_pk]
        elif author_pk:
            raw_bytes = self.node.get_player_avatar_bytes(author_pk)
            if raw_bytes:
                pix = make_circular_pixmap(raw_bytes, 48)
            else:
                png = generate_default_avatar_png(author_name, size=48)
                pix = make_circular_pixmap(png, 48)
            self._player_avatar_cache[author_pk] = pix
        else:
            png = generate_default_avatar_png(author_name, size=48)
            pix = make_circular_pixmap(png, 48)

        if pix and not pix.isNull():
            clip_path = QPainterPath()
            clip_path.addEllipse(c_av, r_av, r_av)
            painter.save()
            painter.setClipPath(clip_path, Qt.IntersectClip)
            target_rect = QRectF(c_av.x() - r_av, c_av.y() - r_av, 2.0 * r_av, 2.0 * r_av)
            painter.drawPixmap(target_rect.toRect(), pix)
            painter.restore()
        else:
            font_initial = QFont("Georgia", 9, QFont.Bold)
            painter.setFont(font_initial)
            painter.setPen(rim_color)
            name_char = (author_name or "С")[0].upper()
            painter.drawText(QRectF(c_av.x() - r_av, c_av.y() - r_av, 2 * r_av, 2 * r_av), Qt.AlignCenter, name_char)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(rim_color, 1.2))
        painter.drawEllipse(c_av, r_av, r_av)

        bubble_rect = QRectF(p_end.x() + 4.0, node_pt.y() - 10.0, bubble_width, h_drop)
        self._draw_drop_bubble_content(
            painter, bubble_rect, drop, text_color, time_color, night, visible_clip=visible_clip
        )
        painter.restore()

    def _draw_strung_partner_drop(
        self,
        painter: QPainter,
        node_pt: QPointF,
        drop: FlowDrop,
        h_drop: float,
        glow_color: QColor,
        core_color: QColor,
        bubble_width: float = 524.0,
        visible_clip: Optional[QRectF] = None,
    ) -> None:
        """Отрисовка капли собеседника/ИИ, нанизанной на правую ветвь."""
        painter.save()
        night = self.is_night()
        r_av = 12.0
        c_av = node_pt

        text_color = QColor(254, 240, 138, 245) if not night else QColor(241, 245, 249, 240)
        time_color = QColor(212, 165, 36, 200) if not night else QColor(148, 163, 184, 180)
        bud_color = QColor(254, 240, 138, 230) if not night else QColor(226, 232, 240, 220)
        rim_color = QColor(254, 240, 138, 220) if not night else QColor(226, 232, 240, 210)

        p_start = QPointF(c_av.x() - 4.0, c_av.y())
        p_end = QPointF(c_av.x() - r_av - 22.0, c_av.y() + 2.0)
        twig_pts = self._sample_cubic_bezier(
            p_start,
            QPointF(p_start.x() - 10.0, p_start.y() + 5.0),
            QPointF(p_start.x() - 18.0, p_start.y() - 3.0),
            p_end,
            steps=18,
        )
        self._draw_volumetric_branch(painter, twig_pts, 2.2, 0.8, night)

        painter.setPen(Qt.NoPen)
        painter.setBrush(bud_color)
        painter.drawEllipse(p_end, 2.2, 2.2)

        grad = QRadialGradient(c_av, r_av + 6.0)
        if not night:
            grad.setColorAt(0.0, QColor(254, 240, 138, 220))
            grad.setColorAt(0.65, QColor(234, 179, 8, 80))
            grad.setColorAt(1.0, QColor(234, 179, 8, 0))
        else:
            grad.setColorAt(0.0, QColor(226, 232, 240, 200))
            grad.setColorAt(0.65, QColor(148, 163, 184, 70))
            grad.setColorAt(1.0, QColor(148, 163, 184, 0))
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(c_av, r_av + 6.0, r_av + 6.0)

        painter.setBrush(QColor(18, 24, 40, 245))
        painter.setPen(QPen(rim_color, 1.2))
        painter.drawEllipse(c_av, r_av, r_av)

        author_pk = drop.author_pubkey or ""
        author_name = drop.author_name or "Эйра"
        pix = None
        if author_pk and author_pk in self._player_avatar_cache:
            pix = self._player_avatar_cache[author_pk]
        elif author_pk:
            raw_bytes = self.node.get_player_avatar_bytes(author_pk)
            if raw_bytes:
                pix = make_circular_pixmap(raw_bytes, 48)
            else:
                png = generate_default_avatar_png(author_name, size=48)
                pix = make_circular_pixmap(png, 48)
            self._player_avatar_cache[author_pk] = pix
        elif author_name != "Эйра":
            png = generate_default_avatar_png(author_name, size=48)
            pix = make_circular_pixmap(png, 48)

        if pix and not pix.isNull():
            clip_path = QPainterPath()
            clip_path.addEllipse(c_av, r_av, r_av)
            painter.save()
            painter.setClipPath(clip_path, Qt.IntersectClip)
            target_rect = QRectF(c_av.x() - r_av, c_av.y() - r_av, 2.0 * r_av, 2.0 * r_av)
            painter.drawPixmap(target_rect.toRect(), pix)
            painter.restore()
        elif author_name == "Эйра":
            pen_eira = QPen(rim_color, 1.3, Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen_eira)
            painter.drawArc(QRectF(c_av.x() - 4.5, c_av.y() - 5.5, 6.0, 11.0), int(-70 * 16), int(140 * 16))
            painter.drawArc(QRectF(c_av.x() - 1.5, c_av.y() - 5.5, 6.0, 11.0), int(110 * 16), int(140 * 16))
        else:
            font_initial = QFont("Georgia", 9, QFont.Bold)
            painter.setFont(font_initial)
            painter.setPen(rim_color)
            name_char = (author_name or "И")[0].upper()
            painter.drawText(QRectF(c_av.x() - r_av, c_av.y() - r_av, 2 * r_av, 2 * r_av), Qt.AlignCenter, name_char)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(rim_color, 1.2))
        painter.drawEllipse(c_av, r_av, r_av)

        bubble_rect = QRectF(p_end.x() - bubble_width - 4.0, node_pt.y() - 10.0, bubble_width, h_drop)
        self._draw_drop_bubble_content(
            painter, bubble_rect, drop, text_color, time_color, night, visible_clip=visible_clip
        )
        painter.restore()
