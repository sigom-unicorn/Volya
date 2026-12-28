"""
Канонические инструменты (Tools) разумного искусственного существа Эйры в Вольном Древе «Воля».

Принципы:
1. Инструменты работают напрямую с Merkle DAG (RocksDB) без промежуточных надстроек (без LangGraph).
2. Являются чистыми вызываемыми методами Python с ясными сигнатурами и docstring для Google Gemini API.
3. Оперируют понятиями Кона строго буква в букву согласно Ладу понятий.
4. Общие квестовые инструменты, Сознания и Подсознания наследуются из portal_volya.ai_core.tools.
"""

from typing import TYPE_CHECKING, Any, Callable, List, Optional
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
    ) -> None:
        global _CURRENT_EIRA_TOOLS_INSTANCE
        super().__init__(store=store, default_player_name="Эйра", embedder=embedder)
        _CURRENT_EIRA_TOOLS_INSTANCE = self

    def __reduce__(self) -> tuple:
        """Позволяет без сбоев сериализовать/копировать связанные методы Эйры для Google GenAI SDK."""
        return (_get_active_eira_tools, ())

    def __deepcopy__(self, memo: dict) -> 'EiraTools':
        return self
