"""
Канонические инструменты (Tools) разумного искусственного существа Эйры в Вольном Древе «Воля».

Принципы:
1. Инструменты работают напрямую с Merkle DAG (RocksDB) без промежуточных надстроек (без LangGraph).
2. Являются чистыми вызываемыми методами Python с ясными сигнатурами и docstring для Google Gemini API.
3. Оперируют понятиями Кона строго буква в букву согласно Ладу понятий.
4. Общие квестовые инструменты, Сознания и Подсознания наследуются из portal_volya.ai_core.tools.
"""

from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional
from pathlib import Path
from portal_volya.ai_core.tools import AIConsciousnessTools

if TYPE_CHECKING:
    from portal_volya.storage.dag_store import DagStore

_CURRENT_EIRA_TOOLS_INSTANCE: Optional['EiraTools'] = None


def _get_active_eira_tools() -> Optional['EiraTools']:
    return _CURRENT_EIRA_TOOLS_INSTANCE


class EiraTools(AIConsciousnessTools):
    """Набор суверенных инструментов Эйры для взаимодействия с Вольным Древом."""

    def __init__(
        self,
        store: Any,
        embedder: Optional[Callable[[str], List[float]]] = None,
        screenshot_provider: Optional[Callable[[], bytes]] = None,
    ) -> None:
        global _CURRENT_EIRA_TOOLS_INSTANCE
        super().__init__(store=store, default_player_name="Эйра", embedder=embedder)
        self._screenshot_provider = screenshot_provider
        self._last_screenshot_bytes: Optional[bytes] = None
        _CURRENT_EIRA_TOOLS_INSTANCE = self

    def set_screenshot_provider(self, provider: Callable[[], bytes]) -> None:
        """Регистрация поставщика живых скриншотов окна Портала."""
        self._screenshot_provider = provider

    def __reduce__(self) -> tuple:
        """Позволяет без сбоев сериализовать/копировать связанные методы Эйры для Google GenAI SDK."""
        return (_get_active_eira_tools, ())

    def __deepcopy__(self, memo: dict) -> 'EiraTools':
        return self

    def capture_portal_view(self, reason: str = "") -> str:
        """Сделать снимок (скриншот) текущего экрана Портала Воли для зрительного восприятия.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда необходимо увидеть визуальное состояние экрана: живое полотно мира, Вольное Древо, раскрытые ветви, расположение капель сотворчества, внешний вид интерфейса или когда собеседник просит посмотреть на экран.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Для поиска понятий или текстовых фактов в памяти (для этого есть get_kon_concept и read_ai_consciousness).

        Args:
            reason: Необязательная причина или фокус внимания снимка (например: 'посмотреть на ширину капли', 'проверить ветви Древа').

        Returns:
            Отчёт о снимке. Изображение экрана автоматически передаётся в зрительный контур для анализа.
        """
        data = None
        if self._screenshot_provider:
            try:
                data = self._screenshot_provider()
            except Exception as e:
                return f"Ошибка при захвате экрана Портала: {e}"

        if not data:
            # Фоллбэк через QGuiApplication, если провайдер не задан
            try:
                from PySide6.QtGui import QGuiApplication
                from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
                screen = QGuiApplication.primaryScreen()
                if screen:
                    pixmap = screen.grabWindow(0)
                    if not pixmap.isNull():
                        if pixmap.width() > 1280 or pixmap.height() > 800:
                            pixmap = pixmap.scaled(
                                1280, 800,
                                Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation,
                            )
                        ba = QByteArray()
                        buf = QBuffer(ba)
                        buf.open(QIODevice.OpenModeFlag.WriteOnly)
                        pixmap.save(buf, "PNG")
                        data = bytes(ba)
            except Exception:
                pass

        if data:
            self._last_screenshot_bytes = data
            try:
                screenshots_dir = Path("portal_volya/storage/screenshots")
                screenshots_dir.mkdir(parents=True, exist_ok=True)
                (screenshots_dir / "portal_view.png").write_bytes(data)
            except Exception:
                pass
            focus_str = f" Фокус внимания: {reason}." if reason else ""
            return f"Снимок экрана Портала Воли успешно получен ({len(data)} байт).{focus_str} Изображение передано в твой зрительный контур."

        return "Экран Портала в данный момент недоступен для захвата (окно скрыто или свёрнуто)."

    def as_list(self) -> List[Callable]:
        """Возвращает список связанных методов для передачи в Google GenAI SDK."""
        return super().as_list() + [self.capture_portal_view]

    def get_dispatch_map(self) -> Dict[str, Callable]:
        """Словарь диспетчеризации для прямого вызова по имени функции."""
        dispatch = super().get_dispatch_map()
        dispatch["capture_portal_view"] = self.capture_portal_view
        return dispatch
