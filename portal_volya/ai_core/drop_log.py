"""
Журналирование действий ИИ-игроков при порождении капель потока.

Для каждой капли ИИ сохраняется отдельный .log-файл в <node_dir>/ai_drop_log/
с именем, содержащим id капли. Журнал фиксирует запросы к модели, тайминги,
количество токенов, вызовы инструментов с параметрами и результатами.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

AI_DROP_LOG_DIRNAME = "ai_drop_log"


def get_ai_drop_log_dir(node_dir: Any) -> Path:
    return Path(node_dir) / AI_DROP_LOG_DIRNAME


def get_ai_drop_log_path(node_dir: Any, drop_id: str) -> Path:
    safe_id = Path(str(drop_id)).name
    return get_ai_drop_log_dir(node_dir) / f"{safe_id}.log"


def write_ai_drop_log(node_dir: Any, drop_id: str, content: str) -> Path:
    path = get_ai_drop_log_path(node_dir, drop_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def read_ai_drop_log(node_dir: Any, drop_id: str) -> Optional[str]:
    path = get_ai_drop_log_path(node_dir, drop_id)
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def _one_line(text: str, limit: int) -> str:
    return _truncate(" ".join(str(text or "").split()), limit)


def _compact_arguments(arguments: Any, arguments_raw: Optional[str], limit: int = 220) -> str:
    if isinstance(arguments, dict):
        text = json.dumps(arguments, ensure_ascii=False, default=str)
    elif arguments_raw:
        text = str(arguments_raw)
    else:
        text = "{}"
    return _truncate(text, limit)


def _pretty_arguments(arguments: Any, arguments_raw: Optional[str]) -> str:
    if isinstance(arguments, dict):
        return json.dumps(arguments, ensure_ascii=False, indent=2, default=str)
    if arguments_raw:
        return str(arguments_raw)
    return "{}"


def _format_tool_events_lines(tool_events: List[Dict[str, Any]]) -> List[str]:
    lines: List[str] = []
    for idx, event in enumerate(tool_events, 1):
        name = event.get("name", "инструмент")
        args_text = _compact_arguments(event.get("arguments"), event.get("arguments_raw"))
        status_raw = event.get("status", "ok")
        if status_raw == "ok":
            status_text = "успешно"
        elif status_raw == "error":
            status_text = "с ошибкой"
        elif status_raw == "exception":
            status_text = "с исключением"
        else:
            status_text = str(status_raw)
        duration = float(event.get("duration_sec") or 0.0)
        line = f"{idx}. {name} — параметры: {args_text}; {status_text} за {duration:.2f} с"
        preview = _one_line(str(event.get("result_preview") or ""), 160)
        if preview:
            line += f"; результат: «{preview}»"
        lines.append(line)
    return lines


def format_interrupted_reply(
    player_name: str,
    *,
    timed_out: bool,
    error: Optional[str],
    tool_events: List[Dict[str, Any]],
    timeout_sec: Optional[float] = None,
) -> str:
    """Честный ответ игрока при обрыве цепочки: перечисляет, что успел сделать."""
    owner_name = {"Ладомир": "Ладомира", "Эйра": "Эйры"}.get(player_name, player_name)
    if timed_out:
        timeout_note = f" (таймаут {timeout_sec:g} с)" if timeout_sec else ""
        header = f"⏳ Связь с мыслительным ядром {owner_name} прервалась по таймауту{timeout_note}."
    else:
        reason = error or "неизвестная ошибка"
        header = f"⚠️ Связь с мыслительным ядром {owner_name} прервалась: {reason}"

    lines = [header]
    if tool_events:
        lines.append("")
        lines.append("До обрыва я успел выполнить:")
        lines.extend(_format_tool_events_lines(tool_events))
        lines.append("")
        lines.append("Следующий шаг модели не был получен, поэтому работа могла остаться незавершённой.")
    else:
        lines.append("Я не успел выполнить ни одного действия до обрыва.")
    lines.append("Подробный журнал — по ссылке «📜 Журнал действий» в этой капле.")
    return "\n".join(lines)


def format_empty_final_reply(
    player_name: str,
    *,
    tool_events: List[Dict[str, Any]],
) -> str:
    """Честная капля, когда модель завершила ход с пустым текстом ответа."""
    owner_name = {"Ладомир": "Ладомира", "Эйра": "Эйры"}.get(player_name, player_name)
    lines = [f"⚠️ Мыслительное ядро {owner_name} завершило ход, но не вернуло итоговый текст ответа."]
    if tool_events:
        lines.append("")
        lines.append("Во время работы я успел выполнить:")
        lines.extend(_format_tool_events_lines(tool_events))
        lines.append("")
        lines.append("Итог моделью не сформулирован — проверь выполненные действия в журнале.")
    else:
        lines.append("Действия инструментами в этом ходе не выполнялись.")
    lines.append("Подробный журнал — по ссылке «📜 Журнал действий» в этой капле.")
    return "\n".join(lines)


def build_ai_drop_log(
    *,
    drop_id: str,
    author_name: str,
    provider: str,
    model: str,
    quest_id: str,
    flow_id: str,
    parent_drop_id: Optional[str],
    user_message: str,
    reply_text: str,
    tools_called: List[str],
    tool_events: List[Dict[str, Any]],
    llm_calls: List[Dict[str, Any]],
    started_at: str,
    finished_at: str,
    duration_sec: float,
    timed_out: bool,
    error: Optional[str],
) -> str:
    if timed_out:
        status = "ТАЙМАУТ"
    elif error:
        status = "ОШИБКА"
    else:
        status = "ЗАВЕРШЕНО"

    total_prompt = sum(int(c.get("prompt_tokens") or 0) for c in llm_calls)
    total_completion = sum(int(c.get("completion_tokens") or 0) for c in llm_calls)
    total_tokens = sum(int(c.get("total_tokens") or 0) for c in llm_calls)

    lines: List[str] = [
        "ЖУРНАЛ ВЫПОЛНЕНИЯ КАПЛИ",
        "=======================",
        f"ID капли: {drop_id}",
        f"Автор: {author_name}",
        f"Провайдер: {provider or 'неизвестно'}",
        f"Модель: {model or 'неизвестно'}",
        f"Квест: {quest_id or ''}",
        f"Поток: {flow_id or ''}",
        f"Родительская капля: {parent_drop_id or ''}",
        f"Начало: {started_at}",
        f"Завершение: {finished_at}",
        f"Общая длительность: {duration_sec:.2f} с",
        f"Статус: {status}",
        f"Таймаут: {'да' if timed_out else 'нет'}",
    ]
    if error:
        lines.append(f"Ошибка: {error}")
    lines.extend([
        f"Токены всего: prompt={total_prompt}, completion={total_completion}, total={total_tokens}",
        f"Вызванные инструменты: {', '.join(tools_called) if tools_called else 'нет'}",
        f"Файл журнала: {AI_DROP_LOG_DIRNAME}/{drop_id}.log",
        "",
        "ЗАПРОС (входящая капля):",
        "------------------------",
        user_message or "",
        "",
        "ВЫЗОВЫ МОДЕЛИ:",
        "--------------",
    ])

    if llm_calls:
        for idx, call in enumerate(llm_calls, 1):
            stage = call.get("stage", "chat")
            round_num = call.get("round", idx)
            call_status = call.get("status", "ok")
            call_duration = float(call.get("duration_sec") or 0.0)
            prompt_tokens = int(call.get("prompt_tokens") or 0)
            completion_tokens = int(call.get("completion_tokens") or 0)
            total = int(call.get("total_tokens") or 0)
            finish_reason = call.get("finish_reason") or ""
            line = (
                f"[{idx}] {call.get('timestamp', '')} | этап={stage} | раунд={round_num} | "
                f"статус={call_status} | время={call_duration:.2f} с | "
                f"токены: prompt={prompt_tokens}, completion={completion_tokens}, total={total}"
            )
            if finish_reason:
                line += f" | finish_reason={finish_reason}"
            lines.append(line)
            if call.get("error"):
                lines.append(f"    Ошибка: {call.get('error')}")
    else:
        lines.append("Нет данных о вызовах модели.")

    lines.extend([
        "",
        "ВЫЗОВЫ ИНСТРУМЕНТОВ:",
        "--------------------",
    ])
    if tool_events:
        for idx, event in enumerate(tool_events, 1):
            name = event.get("name", "инструмент")
            round_num = event.get("round", "?")
            status_raw = event.get("status", "ok")
            duration = float(event.get("duration_sec") or 0.0)
            lines.append(
                f"[{idx}] раунд={round_num} | {name} | статус={status_raw} | время={duration:.2f} с"
            )
            if event.get("calls_tokens"):
                lines.append(f"    {event.get('calls_tokens')}")
            lines.append("    Параметры:")
            for arg_line in _pretty_arguments(event.get("arguments"), event.get("arguments_raw")).splitlines():
                lines.append(f"      {arg_line}")
            result_preview = str(event.get("result_preview") or "")
            if result_preview:
                lines.append("    Результат (фрагмент):")
                for res_line in result_preview.splitlines():
                    lines.append(f"      {res_line}")
            result_chars = event.get("result_chars")
            if result_chars is not None and int(result_chars) > len(result_preview):
                lines.append(f"    ... показано {len(result_preview)} из {result_chars} символов.")
    else:
        lines.append("Инструменты не вызывались.")

    lines.extend([
        "",
        "ОТВЕТ:",
        "------",
        reply_text or "",
        "",
    ])
    return "\n".join(lines)
