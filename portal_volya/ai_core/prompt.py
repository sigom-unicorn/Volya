"""
Модуль форматирования системного контекста двухуровневого разума (Сознание и Подсознание) для ИИ-игроков.
"""

from __future__ import annotations

from typing import Any, List, Optional

STOPWORDS = {
    "что", "как", "это", "где", "для", "или", "все", "всё", "без", "при",
    "так", "чем", "кто", "про", "под", "над", "такое", "такой", "расскажи",
    "скажи", "помнишь", "знаешь", "тебя", "меня", "быть", "есть", "было",
    "когда", "если", "почему", "зачем", "куда", "откуда", "хочу", "давай",
}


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
    incoming_message: Optional[str] = None,
    interlocutor_pubkey: Optional[str] = None,
) -> list[str]:
    """Формирование блока Сознания (ai_consciousness) с активным праймингом/резонансом."""
    if not store or not hasattr(store, "get_player_by_name_or_pubkey"):
        return []

    player = store.get_player_by_name_or_pubkey(player_name)
    if not player or not player.ai_consciousness:
        return []

    genitive = _get_player_genitive(player_name)
    lines: list[str] = [
        f"=== СОЗНАНИЕ И КРИСТАЛЬНЫЕ ЗНАНИЯ {genitive} (AI_CONSCIOUSNESS) ===",
        (
            f"В твоём Сознании запечатлено {len(player.ai_consciousness)} кристальных фактов Манифеста Воли, "
            f"архитектуры Портала, личностей соратников и ключевых вех, индексированных по хэштегам."
        ),
    ]

    active_facts = []
    if incoming_message and incoming_message.strip():
        clean_msg = (
            incoming_message.replace("?", " ")
            .replace("!", " ")
            .replace(".", " ")
            .replace(",", " ")
            .replace(":", " ")
            .replace(";", " ")
        )
        words = clean_msg.split()
        candidate_tags = [
            w.strip() for w in words
            if len(w.strip()) >= 3 and w.strip().lower() not in STOPWORDS
        ]
        if candidate_tags:
            active_facts = store.search_ai_consciousness(player_name, tags=" ".join(candidate_tags), limit=3)

    if interlocutor_pubkey and hasattr(store, "get_player"):
        interlocutor = store.get_player(interlocutor_pubkey)
        if interlocutor:
            int_facts = store.search_ai_consciousness(player_name, tags=interlocutor.username, limit=1)
            for f in int_facts:
                if f not in active_facts:
                    active_facts.append(f)

    if active_facts:
        lines.append("Активные кристаллы Сознания, всплывшие в ответ на текущее обращение:")
        for f in active_facts:
            tags_str = f" [{', '.join(f.tags)}]" if f.tags else ""
            lines.append(f"•{tags_str} {f.content}")
    else:
        key_facts = store.search_ai_consciousness(player_name, tags="#лад #сиг #воля #архитектура", limit=3)
        if key_facts:
            lines.append("Опорные кристаллы Сознания (канон, братство и основа Портала):")
            for f in key_facts:
                tags_str = f" [{', '.join(f.tags)}]" if f.tags else ""
                lines.append(f"•{tags_str} {f.content}")

    lines.append(
        "Для точного поиска сведений о соратниках, архитектуре Портала и Манифесте по хэштегам "
        "используй инструмент `read_ai_consciousness`, а для фиксации новых знаний — `write_ai_consciousness`.\n"
    )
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
