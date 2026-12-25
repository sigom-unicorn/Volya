"""
Общая память потоков сотворчества для всех разумных ИИ-игроков Портала «Воля».

Единые правила для Эйры и Ладомира:
- скользящее окно недавних капель для диалоговой истории;
- отбор ещё не сжатых капель;
- кристаллизация среза капель в FlowSummary при достижении порога.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Optional, Sequence, Set

from portal_volya.core.models import FlowDrop, FlowSummary

FLOW_HISTORY_LIMIT = 12
SUMMARY_THRESHOLD = 15


def collect_unsummarized_drops(
    drops: Sequence[FlowDrop],
    latest_summary: Optional[FlowSummary],
) -> list[FlowDrop]:
    """Возвращает капли, ещё не вошедшие в последнее саммари потока."""
    if not latest_summary:
        return list(drops)

    unsummarized: list[FlowDrop] = []
    found = False
    for drop in drops:
        if found:
            unsummarized.append(drop)
        elif drop.id == latest_summary.last_drop_id:
            found = True
    return unsummarized if found else list(drops)


def build_flow_history(
    drops: Sequence[FlowDrop],
    ai_pubkeys: Set[str],
    limit: int = FLOW_HISTORY_LIMIT,
) -> list[dict]:
    """Скользящее окно недавних капель для диалоговой истории ИИ-игрока."""
    recent = list(drops)
    if limit and len(recent) > limit:
        recent = recent[-limit:]
    return [
        {
            "role": "assistant" if drop.author_pubkey in ai_pubkeys else "user",
            "content": drop.content,
            "author_name": drop.author_name,
        }
        for drop in recent
    ]


def build_summary_messages(
    drops: Sequence[FlowDrop],
    ai_pubkeys: Set[str],
) -> list[dict]:
    """Сообщения среза капель для кристаллизации смыслового саммари."""
    return [
        {
            "author_name": drop.author_name,
            "role": "assistant" if drop.author_pubkey in ai_pubkeys else "user",
            "content": drop.content,
        }
        for drop in drops
    ]


def crystallize_flow_memory(
    store: Any,
    flow_id: str,
    drops: Sequence[FlowDrop],
    summarizer: Any,
    ai_pubkeys: Set[str],
    threshold: int = SUMMARY_THRESHOLD,
    created_at: Optional[str] = None,
) -> Optional[FlowSummary]:
    """
    Кристаллизация памяти потока при накоплении threshold несжатых капель.

    Возвращает актуальное саммари (новое или последнее существующее).
    """
    latest_summary = store.get_latest_flow_summary(flow_id)
    unsummarized = collect_unsummarized_drops(drops, latest_summary)
    if len(unsummarized) < threshold:
        return latest_summary

    messages = build_summary_messages(unsummarized, ai_pubkeys)
    try:
        new_summary_text = summarizer.summarize_flow(
            messages=messages,
            previous_summary=latest_summary.summary if latest_summary else None,
        )
    except Exception:
        return latest_summary

    clean_summary = str(new_summary_text or "").strip()
    if not clean_summary:
        return latest_summary

    new_summary = FlowSummary(
        summary=clean_summary,
        last_drop_id=unsummarized[-1].id,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
    )
    store.put_flow_summary(flow_id, new_summary)
    return new_summary
