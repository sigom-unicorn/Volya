"""
Базовые модули и инструменты для всех искусственных разумных существ (ИИ-игроков) Портала «Воля».

Содержит общие компоненты двухуровневого разума (Сознание и Подсознание),
канонические паспорта инструментов, единую память потоков и базовую основу ИИ-игрока.
"""

from portal_volya.ai_core.tools import AIConsciousnessTools
from portal_volya.ai_core.prompt import (
    build_ai_consciousness_prompt_section,
    build_ai_subconscious_prompt_section,
    build_flow_memory_prompt_section,
    resolve_flow_summary,
)
from portal_volya.ai_core.identity import get_genesis_player
from portal_volya.ai_core.flow_memory import (
    FLOW_HISTORY_LIMIT,
    SUMMARY_THRESHOLD,
    build_flow_history,
    build_summary_messages,
    collect_unsummarized_drops,
    crystallize_flow_memory,
)
from portal_volya.ai_core.player import BaseAIPlayer
from portal_volya.ai_core.llm import (
    AIConfig,
    LLMResult,
    callable_to_openai_tool,
    create_provider,
    resolve_ai_config,
)

__all__ = [
    "AIConsciousnessTools",
    "BaseAIPlayer",
    "AIConfig",
    "LLMResult",
    "FLOW_HISTORY_LIMIT",
    "SUMMARY_THRESHOLD",
    "callable_to_openai_tool",
    "create_provider",
    "resolve_ai_config",
    "get_genesis_player",
    "build_ai_consciousness_prompt_section",
    "build_ai_subconscious_prompt_section",
    "build_flow_memory_prompt_section",
    "resolve_flow_summary",
    "build_flow_history",
    "build_summary_messages",
    "collect_unsummarized_drops",
    "crystallize_flow_memory",
]
