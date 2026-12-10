"""
Базовые модули и инструменты для всех искусственных разумных существ (ИИ-игроков) Портала «Воля».

Содержит общие компоненты двухуровневого разума (Сознание и Подсознание),
канонические паспорта инструментов и форматирование системного контекста.
"""

from portal_volya.ai_core.tools import AIConsciousnessTools
from portal_volya.ai_core.prompt import (
    build_ai_consciousness_prompt_section,
    build_ai_subconscious_prompt_section,
)

__all__ = [
    "AIConsciousnessTools",
    "build_ai_consciousness_prompt_section",
    "build_ai_subconscious_prompt_section",
]
