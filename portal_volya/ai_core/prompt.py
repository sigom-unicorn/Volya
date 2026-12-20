"""
Модуль форматирования системного контекста двухуровневого разума (Сознание и Подсознание) для ИИ-игроков.
"""

from __future__ import annotations

from typing import Any, List, Optional


def _get_player_genitive(player_name: str) -> str:
    """Возвращает имя в родительном падеже (верхний регистр) для заголовков памяти."""
    if player_name == "Эйра":
        return "ЭЙРЫ"
    if player_name in ("Ладомир", "Лад"):
        return "ЛАДОМИРА"
    return player_name.upper()


def build_ai_consciousness_prompt_section(
    store: Any,
    player_name: str,
) -> list[str]:
    """Формирование блока Сознания (ai_consciousness): только облако тегов и правила работы с ним."""
    if not store or not hasattr(store, "get_player_by_name_or_pubkey"):
        return []

    player = store.get_player_by_name_or_pubkey(player_name)
    if not player or not player.ai_consciousness:
        return []

    genitive = _get_player_genitive(player_name)
    all_tags = sorted({tag for fact in player.ai_consciousness for tag in fact.tags if tag})
    lines: list[str] = [
        f"=== СОЗНАНИЕ И КРИСТАЛЬНЫЕ ЗНАНИЯ {genitive} (AI_CONSCIOUSNESS) ===",
        (
            f"В твоём Сознании запечатлено {len(player.ai_consciousness)} кристальных фактов Манифеста Воли, "
            f"архитектуры Портала, личностей соратников и ключевых вех, индексированных по хэштегам."
        ),
        "ОБЛАКО ВСЕХ ТЕГОВ ТВОЕГО СОЗНАНИЯ (только теги, без содержимого кристаллов):",
        " ".join(all_tags),
        "",
        "ПРАВИЛА РАБОТЫ С СОЗНАНИЕМ:",
        "- Перед ответом на вопрос о Портале Воли, Манифесте, архитектуре, соратниках или каноне, а также ПЕРЕД любым исследованием или правкой кода Портала сначала выбери в облаке теги по смыслу и вызови инструмент `read_ai_consciousness` с этими тегами. Там закреплена карта ключевых компонентов и модулей; только после чтения Сознания переходи к `search_codebase`, `list_dir`, `read_file` и другим действиям.",
        "- Поиск в Сознании идёт только по точному совпадению тегов; слова из текста кристаллов для поиска не используются.",
        "- Если подходящих тегов в облаке нет — не вызывай поиск и не выдумывай факты.",
        "- Новый кристалл: выбери новый уникальный полный набор тегов и вызови `write_ai_consciousness`. Если инструмент сообщит, что набор уже занят, не создавай дубль — прочитай существующий кристалл и при необходимости обнови его.",
        "- Изменение существующего кристалла: сначала прочитай его через `read_ai_consciousness`, получи полный ID и вызови `update_ai_consciousness` с этим ID и полным обновлённым текстом. Меняется только текст, теги не изменяются; для другого набора тегов создай новый кристалл.",
        "- Одинаковый полный набор тегов = один кристалл; отдельные теги могут повторяться у разных кристаллов.\n",
    ]
    return lines


def build_ai_subconscious_prompt_section(
    store: Any,
    player_name: str,
    message_embedding: Optional[List[float]] = None,
) -> list[str]:
    """Формирование блока Подсознания (ai_subconscious) с ассоциативным резонансом векторов."""
    if not store or not hasattr(store, "get_player_by_name_or_pubkey"):
        return []

    player = store.get_player_by_name_or_pubkey(player_name)
    if not player or not player.ai_subconscious:
        return []

    genitive = _get_player_genitive(player_name)
    lines: list[str] = [
        f"=== ПОДСОЗНАНИЕ И ГЛУБИННЫЕ ОЗАРЕНИЯ {genitive} (AI_SUBCONSCIOUS) ===",
        f"Всего запечатлено инсайтов: {len(player.ai_subconscious)}. Последние озарения:",
    ]
    for mem in player.ai_subconscious[-5:]:
        tags_str = f" [{', '.join(mem.tags)}]" if mem.tags else ""
        lines.append(f"•{tags_str} {mem.content}")

    lines.append(
        "Для ассоциативного семантического поиска в подсознании используй инструмент `read_ai_subconscious`, "
        "а для фиксации новых инсайтов — `write_ai_subconscious`.\n"
    )

    if message_embedding and hasattr(store, "search_ai_memories_by_embedding"):
        resonances = store.search_ai_memories_by_embedding(
            name_or_pubkey=player_name,
            query_embedding=message_embedding,
            min_similarity=0.45,
            limit=3,
        )
        if resonances:
            lines.append(f"=== АССОЦИАТИВНЫЙ РЕЗОНАНС ИЗ ПОДСОЗНАНИЯ {genitive} ===")
            lines.append("На тему мысли соратника в твоём подсознании всплыли созвучные озарения:")
            for m, sim in resonances:
                lines.append(f"• [Смысловое сродство: {sim:.0%}] {m.content}")
            lines.append("")

    return lines
