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
from portal_volya.ai_core.llm import (
    AIConfig,
    LLMResult,
    callable_to_openai_tool,
    create_provider,
    resolve_ai_config,
)

__all__ = [
    "AIConsciousnessTools",
    "AIConfig",
    "LLMResult",
    "callable_to_openai_tool",
    "create_provider",
    "resolve_ai_config",
    "build_ai_consciousness_prompt_section",
    "build_ai_subconscious_prompt_section",
]
