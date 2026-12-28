"""
Управление открытым Потоком сотворчества из QuestTreeHUD (LivingFlowStreamMixin).

Сам Поток показывается в отдельном прозрачном окне FlowWindow без рамок;
mixin связывает HUD, окно Потока и фоновый отклик ИИ, сохраняя контракты
_active_flow_id / _active_flow / _load_active_flow_drops для моста и тестов.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QWidget

from portal_volya.core.models import FlowDrop
from portal_volya.ui_desktop.flow_window import FlowDropWorker, FlowWindow


class LivingFlowStreamMixin:
    """Миксин-контроллер Потока: открывает и закрывает прозрачное окно FlowWindow."""

    def open_flow(self, flow_id: str) -> None:
        """Открытие выбранного потока в отдельном прозрачном окне без рамок."""
        if getattr(self, "_flow_window", None) is not None:
            try:
                self._flow_window.close()
            except Exception:
                pass
            self._flow_window = None

        self._active_flow_id = flow_id
        try:
            self._active_flow = self.node.dag_store.get_quest_flow(flow_id)
        except Exception:
            self._active_flow = None
        self._flow_menu_mode = "none"
        self._flow_view_active = False
        self._flow_create_active = False
        self._create_step = "idle"
        if hasattr(self, "flow_title_input"):
            self.flow_title_input.setVisible(False)
        if hasattr(self, "flow_next_btn"):
            self.flow_next_btn.setVisible(False)

        owner_window: Optional[QWidget] = None
        if isinstance(self, QWidget):
            owner_window = self.window()
            if owner_window is self and self.parentWidget() is not None:
                owner_window = self.parentWidget().window()

        window = FlowWindow(
            self.node,
            self.active_quest_id,
            flow_id,
            parent=owner_window,
            owner_hud=self,
        )
        self._flow_window = window
        window.closed.connect(self._on_flow_window_closed)
        window.show()
        window.raise_()
        window.activateWindow()
        self._load_active_flow_drops()
        self.update()

    def close_active_flow(self) -> None:
        """Закрытие открытого потока капель."""
        window = getattr(self, "_flow_window", None)
        if window is not None:
            try:
                window.close()
            except Exception:
                pass
            self._flow_window = None
        self._clear_active_flow_state()

    def _clear_active_flow_state(self) -> None:
        self._active_flow_id = None
        self._active_flow = None
        if hasattr(self, "_active_flow_drops"):
            self._active_flow_drops.clear()
        self.update()

    def _on_flow_window_closed(self) -> None:
        self._flow_window = None
        self._clear_active_flow_state()

    def _load_active_flow_drops(self) -> None:
        """Загрузка капель открытого потока (в окно Потока и в кэш HUD)."""
        if not getattr(self, "_active_flow_id", None):
            if hasattr(self, "_active_flow_drops"):
                self._active_flow_drops = []
            return
        window = getattr(self, "_flow_window", None)
        if window is not None and window.flow_id == self._active_flow_id:
            window.reload_drops()
            self._active_flow_drops = list(window._active_flow_drops)
            return
        try:
            self._active_flow_drops = self.node.get_accessible_drops(self._active_flow_id)
        except Exception:
            self._active_flow_drops = []
        self._sync_eira_spirit_with_drops(self._active_flow_drops)

    def _on_flow_drops_updated(self, drops: list[FlowDrop]) -> None:
        """Синхронизация кэша HUD с каплями открытого окна Потока."""
        self._active_flow_drops = list(drops)
        self._sync_eira_spirit_with_drops(self._active_flow_drops)
        if hasattr(self, "update"):
            self.update()

    def _sync_eira_spirit_with_drops(self, drops: list[FlowDrop]) -> None:
        # Синхронизация эмоционального отклика Эйры с последней каплей
        if hasattr(self, "eira_spirit") and self.eira_spirit and drops:
            latest = drops[-1]
            eira_pk = getattr(getattr(self.node, "triad", None), "eira_pk", None)
            if (
                latest.author_name == "Эйра"
                or (eira_pk and latest.author_pubkey == eira_pk)
            ) and latest.id != getattr(self, "_eira_last_known_drop_id", None):
                self._eira_last_known_drop_id = latest.id
                emo = latest.details.get("emotion") if latest.details else None
                if not emo and hasattr(self, "_detect_eira_emotion"):
                    emo = self._detect_eira_emotion(latest.content)
                self.eira_spirit.trigger_speech(emotion=emo, intensity=1.4)


__all__ = ["FlowDropWorker", "FlowWindow", "LivingFlowStreamMixin"]
