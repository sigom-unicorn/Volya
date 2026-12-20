"""
Провайдеры мыслительного ядра ИИ-игроков Портала «Воля».

Поддерживаются:
- GeminiProvider — нативный Google GenAI SDK (google-genai);
- OpenAICompatProvider — любой OpenAI-совместимый Chat Completions API
  (SandBase, DeepSeek и др.) с нативным Function Calling.

Выбор провайдера через переменные среды:
- VOLYA_AI_PROVIDER=gemini|openai (явное указание);
- SANDBASE_API_KEY / AI_API_KEY / AI_BASE_URL — OpenAI-совместимый провайдер
  (по умолчанию SandBase: https://api.sandbase.ai/v1, модель deepseek/deepseek-v4.1-flash:free);
- GOOGLE_API_KEY — Google Gemini.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import html
import inspect
import json
import os
import re
import time
import types as pytypes
import typing
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from google import genai
from google.genai import types

from portal_volya.ai_core.drop_log import format_empty_final_reply, format_interrupted_reply
from portal_volya.ai_core.tools import TOOL_STATUS_LABELS, wrap_tools_with_status


DEFAULT_SANDBASE_BASE_URL = "https://api.sandbase.ai/v1"
DEFAULT_SANDBASE_MODEL = "deepseek/deepseek-v4.1-flash:free"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_REQUEST_TIMEOUT = 300.0
DEFAULT_MAX_RETRIES = 1

MAX_TOOL_ROUNDS = 12

_DSML_OPEN = r"<\s*[|｜]\s*DSML\s*[|｜]"
_DSML_CLOSE = r"<\s*/\s*[|｜]\s*DSML\s*[|｜]"
_DSML_CALLS_RE = re.compile(
    _DSML_OPEN + r"\s*calls\s*>(.*?)" + _DSML_CLOSE + r"\s*calls\s*>",
    re.DOTALL,
)
_DSML_INVOKE_RE = re.compile(
    _DSML_OPEN + r"\s*invoke\s+([^>]*)>(.*?)" + _DSML_CLOSE + r"\s*invoke\s*>",
    re.DOTALL,
)
_DSML_PARAM_RE = re.compile(
    _DSML_OPEN + r"\s*parameter\s+([^>]*)>(.*?)" + _DSML_CLOSE + r"\s*parameter\s*>",
    re.DOTALL,
)
_DSML_TAG_RE = re.compile(r"<\s*/?\s*[|｜]\s*DSML\s*[|｜][^>]*>")
_DSML_ATTR_RE = re.compile(r"""([A-Za-z_]\w*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def _parse_dsml_attrs(raw: str) -> Dict[str, str]:
    attrs: Dict[str, str] = {}
    for match in _DSML_ATTR_RE.finditer(raw or ""):
        attrs[match.group(1).lower()] = match.group(2) if match.group(2) is not None else match.group(3)
    return attrs


def strip_dsml_markup(content: str) -> str:
    """Удаляет служебную разметку вызовов инструментов DSML из текста."""
    if not content:
        return ""
    cleaned = _DSML_CALLS_RE.sub("", content)
    cleaned = _DSML_INVOKE_RE.sub("", cleaned)
    cleaned = _DSML_TAG_RE.sub("", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def has_dsml_markup(content: str) -> bool:
    return bool(content and _DSML_TAG_RE.search(content))


def parse_dsml_tool_calls(content: str) -> tuple[List[Dict[str, str]], str]:
    """
    Извлекает вызовы инструментов из текстовой разметки DSML (fallback, когда шлюз
    вернул их в content вместо структурированного tool_calls).

    Возвращает (список вызовов [{'name', 'arguments'}], очищенный текст).
    """
    calls: List[Dict[str, str]] = []
    if not content:
        return calls, ""

    for invoke_match in _DSML_INVOKE_RE.finditer(content):
        invoke_attrs = _parse_dsml_attrs(invoke_match.group(1))
        tool_name = invoke_attrs.get("name", "").strip()
        if not tool_name:
            continue
        arguments: Dict[str, Any] = {}
        for param_match in _DSML_PARAM_RE.finditer(invoke_match.group(2)):
            param_attrs = _parse_dsml_attrs(param_match.group(1))
            param_name = param_attrs.get("name", "").strip()
            if not param_name:
                continue
            raw_value = param_match.group(2)
            if param_attrs.get("string", "true").strip().lower() == "false":
                raw_text = raw_value.strip()
                try:
                    arguments[param_name] = json.loads(raw_text)
                except Exception:
                    arguments[param_name] = raw_text
            else:
                arguments[param_name] = html.unescape(raw_value)
        calls.append({
            "name": tool_name,
            "arguments": json.dumps(arguments, ensure_ascii=False),
        })

    return calls, strip_dsml_markup(content)


@dataclass
class AIConfig:
    """Разрешённая конфигурация мыслительного ядра."""
    provider: str
    api_key: str = ""
    model: str = ""
    base_url: Optional[str] = None
    extra_body: Optional[Dict[str, Any]] = None
    embedding_api_key: str = ""
    embedding_model: str = "gemini-embedding-001"
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT
    max_retries: int = DEFAULT_MAX_RETRIES


@dataclass
class LLMResult:
    """Унифицированный результат ответа модели с инструментами."""
    text: str
    tools_called: List[str] = field(default_factory=list)
    raw_response: Any = None
    vision_attempted: bool = False
    vision_succeeded: bool = True
    timed_out: bool = False
    error: Optional[str] = None
    tool_events: List[Dict[str, Any]] = field(default_factory=list)
    llm_calls: List[Dict[str, Any]] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    duration_sec: float = 0.0


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_float_env(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _parse_int_env(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value >= 0 else default


def is_timeout_error(exc: BaseException) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return True
    text = str(exc).lower()
    return any(token in text for token in ("timed out", "timeout", "время генерации истекло"))


def _parse_extra_body(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    if not raw or not raw.strip():
        return None
    try:
        parsed = json.loads(raw)
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


def resolve_ai_config(
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    embedding_model: str = "gemini-embedding-001",
) -> AIConfig:
    """Разрешение провайдера, ключа и модели из аргументов и переменных среды."""
    provider_env = (os.environ.get("VOLYA_AI_PROVIDER") or "").strip().lower()
    google_key = (os.environ.get("GOOGLE_API_KEY") or "").strip()
    sandbase_key = (os.environ.get("SANDBASE_API_KEY") or "").strip()
    generic_key = (os.environ.get("AI_API_KEY") or "").strip()
    base_env = (os.environ.get("AI_BASE_URL") or "").strip()

    if provider_env in ("gemini", "google"):
        provider = "gemini"
    elif provider_env in ("openai", "sandbase", "openai_compat", "deepseek"):
        provider = "openai"
    elif api_key is not None:
        # Явный аргумент api_key сохраняет прежнюю семантику Google-ключа
        provider = "gemini"
    elif sandbase_key or generic_key or base_env:
        provider = "openai"
    else:
        provider = "gemini"

    extra_body = _parse_extra_body(os.environ.get("AI_EXTRA_BODY"))
    request_timeout = _parse_float_env("AI_REQUEST_TIMEOUT", DEFAULT_REQUEST_TIMEOUT)
    max_retries = _parse_int_env("AI_MAX_RETRIES", DEFAULT_MAX_RETRIES)

    if provider == "openai":
        resolved_key = api_key if api_key is not None else (generic_key or sandbase_key)
        resolved_model = model or (os.environ.get("AI_MODEL") or "").strip() or DEFAULT_SANDBASE_MODEL
        resolved_base = base_env or DEFAULT_SANDBASE_BASE_URL
    else:
        resolved_key = api_key if api_key is not None else google_key
        resolved_model = model or (os.environ.get("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
        resolved_base = None

    return AIConfig(
        provider=provider,
        api_key=resolved_key or "",
        model=resolved_model,
        base_url=resolved_base,
        extra_body=extra_body,
        embedding_api_key=google_key,
        embedding_model=embedding_model,
        request_timeout=request_timeout,
        max_retries=max_retries,
    )


def _type_to_json_schema(tp: Any) -> Dict[str, Any]:
    if tp is Any or tp is None or tp is str:
        return {"type": "string"}
    if tp is bool:
        return {"type": "boolean"}
    if tp is int:
        return {"type": "integer"}
    if tp is float:
        return {"type": "number"}

    origin = typing.get_origin(tp)
    args = typing.get_args(tp)

    if origin in (typing.Union, pytypes.UnionType):
        non_none = [a for a in args if a is not type(None)]
        schemas = [_type_to_json_schema(a) for a in non_none]
        if len(schemas) == 1:
            return schemas[0]
        if schemas:
            return {"anyOf": schemas}
        return {"type": "string"}

    if origin in (list, List):
        item_schema = _type_to_json_schema(args[0]) if args else {"type": "string"}
        return {"type": "array", "items": item_schema}

    if origin in (dict, Dict):
        return {"type": "object"}

    return {"type": "string"}


def _parse_arg_descriptions(doc: str) -> Dict[str, str]:
    descriptions: Dict[str, str] = {}
    in_args = False
    current_name: Optional[str] = None
    for raw in doc.splitlines():
        stripped = raw.strip()
        if stripped == "Args:":
            in_args = True
            current_name = None
            continue
        if not in_args:
            continue
        if stripped and not raw[:1].isspace():
            break
        if not stripped:
            current_name = None
            continue
        match = re.match(r"^([A-Za-z_]\w*)\s*:\s*(.*)$", stripped)
        if match and raw.startswith("    ") and not raw.startswith("        "):
            current_name = match.group(1)
            descriptions[current_name] = match.group(2).strip()
        elif current_name:
            descriptions[current_name] = (descriptions[current_name] + " " + stripped).strip()
    return {name: desc for name, desc in descriptions.items() if desc}


def callable_to_openai_tool(fn: Callable[..., Any]) -> Dict[str, Any]:
    """Конвертация Python-инструмента (сигнатура + docstring) в JSON Schema OpenAI Function Calling."""
    name = getattr(fn, "__name__", "tool")
    description = inspect.getdoc(fn) or ""
    try:
        hints = typing.get_type_hints(fn)
    except Exception:
        hints = getattr(fn, "__annotations__", {}) or {}
    signature = inspect.signature(fn)
    arg_descriptions = _parse_arg_descriptions(description)

    properties: Dict[str, Any] = {}
    required: List[str] = []
    for param_name, param in signature.parameters.items():
        if param_name in ("self", "cls"):
            continue
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        schema = _type_to_json_schema(hints.get(param_name, str))
        if param_name in arg_descriptions:
            schema = {**schema, "description": arg_descriptions[param_name]}
        properties[param_name] = schema
        if param.default is inspect.Parameter.empty:
            required.append(param_name)

    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") in ("text", "output_text"):
                parts.append(str(item.get("text", "")))
            elif getattr(item, "text", None):
                parts.append(str(item.text))
        return "".join(parts)
    return ""


class BaseLLMProvider:
    """Общий интерфейс провайдера мыслительного ядра."""

    def __init__(self, config: AIConfig) -> None:
        self.config = config

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        user_message: str,
        tools: List[Callable[..., Any]],
        tool_executor: Callable[[str, Dict[str, Any]], str],
        player_name: str,
        temperature: float = 0.7,
        conversation_history: Optional[List[dict]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        vision_prompt: Optional[str] = None,
        get_image: Optional[Callable[[], Optional[bytes]]] = None,
        followup_prompt: Optional[str] = None,
    ) -> LLMResult:
        raise NotImplementedError

    def generate_text(self, prompt: str, temperature: float = 0.3) -> str:
        raise NotImplementedError


class GeminiProvider(BaseLLMProvider):
    """Провайдер Google Gemini через нативный google-genai SDK."""

    def __init__(self, config: AIConfig) -> None:
        super().__init__(config)
        self._client: Optional[genai.Client] = None

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            if not self.config.api_key:
                raise RuntimeError("Не задан ключ Google API (GOOGLE_API_KEY).")
            self._client = genai.Client(api_key=self.config.api_key)
        return self._client

    @staticmethod
    def _extract_gemini_text(response: Any) -> str:
        text = getattr(response, "text", None) or ""
        if text:
            return text
        for cand in getattr(response, "candidates", []) or []:
            content = getattr(cand, "content", None)
            if content and getattr(content, "parts", None):
                for part in content.parts:
                    if getattr(part, "text", None):
                        text += part.text
        return text

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        user_message: str,
        tools: List[Callable[..., Any]],
        tool_executor: Callable[[str, Dict[str, Any]], str],
        player_name: str,
        temperature: float = 0.7,
        conversation_history: Optional[List[dict]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        vision_prompt: Optional[str] = None,
        get_image: Optional[Callable[[], Optional[bytes]]] = None,
        followup_prompt: Optional[str] = None,
    ) -> LLMResult:
        history: List[types.Content] = []
        if conversation_history:
            for item in conversation_history:
                role = item.get("role", "user")
                text = item.get("content", "")
                gemini_role = "model" if role in ("assistant", "model") else "user"
                if gemini_role == "model":
                    text = strip_dsml_markup(str(text or ""))
                    if not text:
                        continue
                history.append(types.Content(role=gemini_role, parts=[types.Part.from_text(text=text)]))

        tools_list = wrap_tools_with_status(tools, player_name, on_status)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools_list,
            temperature=temperature,
        )

        chat = self.client.chats.create(
            model=self.config.model,
            config=config,
            history=history,
        )
        response = chat.send_message(user_message)

        tools_used: List[str] = []
        for msg in chat.get_history():
            for part in msg.parts:
                if hasattr(part, "function_call") and part.function_call and hasattr(part.function_call, "name"):
                    tools_used.append(part.function_call.name)

        reply_text = self._extract_gemini_text(response)
        if not reply_text and tools_used and followup_prompt:
            followup = chat.send_message(followup_prompt)
            reply_text = self._extract_gemini_text(followup)

        vision_attempted = False
        vision_succeeded = True
        image_bytes = get_image() if get_image else None
        if image_bytes and vision_prompt:
            vision_attempted = True
            try:
                img_part = types.Part.from_bytes(data=image_bytes, mime_type="image/png")
                vision_resp = chat.send_message([vision_prompt, img_part])
                vision_text = self._extract_gemini_text(vision_resp)
                if vision_text:
                    reply_text = vision_text
                else:
                    vision_succeeded = False
            except Exception:
                vision_succeeded = False

        return LLMResult(
            text=reply_text,
            tools_called=tools_used,
            raw_response=response,
            vision_attempted=vision_attempted,
            vision_succeeded=vision_succeeded,
        )

    def generate_text(self, prompt: str, temperature: float = 0.3) -> str:
        res = self.client.models.generate_content(
            model=self.config.model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=temperature),
        )
        return (self._extract_gemini_text(res) or "").strip()

    def generate_vision_only(self, prompt: str, image_bytes: bytes) -> str:
        try:
            img_part = types.Part.from_bytes(data=image_bytes, mime_type="image/png")
            res = self.client.models.generate_content(
                model=self.config.model,
                contents=[img_part, prompt],
            )
            return (self._extract_gemini_text(res) or "").strip()
        except Exception:
            return ""


class OpenAICompatProvider(BaseLLMProvider):
    """Провайдер OpenAI-совместимого Chat Completions API (SandBase, DeepSeek и др.)."""

    def __init__(self, config: AIConfig) -> None:
        super().__init__(config)
        self._client: Any = None

    @property
    def client(self) -> Any:
        if self._client is None:
            if not self.config.api_key:
                raise RuntimeError("Не задан API-ключ OpenAI-совместимого провайдера.")
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise RuntimeError(
                    "Не установлен пакет openai. Установите его: pip install openai"
                ) from exc
            self._client = OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                timeout=self.config.request_timeout,
                max_retries=self.config.max_retries,
            )
        return self._client

    def _build_messages(
        self,
        system_instruction: str,
        conversation_history: Optional[List[dict]],
        user_message: str,
    ) -> List[Dict[str, Any]]:
        messages: List[Dict[str, Any]] = [{"role": "system", "content": system_instruction}]
        if conversation_history:
            for item in conversation_history:
                role = item.get("role", "user")
                content = item.get("content", "")
                if content is None:
                    content = ""
                content_text = str(content)
                out_role = "assistant" if role in ("assistant", "model") else "user"
                if out_role == "assistant":
                    content_text = strip_dsml_markup(content_text)
                    if not content_text:
                        continue
                messages.append({
                    "role": out_role,
                    "content": content_text,
                })
        messages.append({"role": "user", "content": user_message})
        return messages

    def _create_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        temperature: float,
    ) -> Any:
        kwargs: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if self.config.extra_body:
            kwargs["extra_body"] = self.config.extra_body
        return self.client.chat.completions.create(**kwargs)

    @staticmethod
    def _build_finalize_messages(
        system_instruction: str,
        user_message: str,
        tool_events: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        lines: List[str] = []
        for idx, event in enumerate(tool_events, 1):
            name = event.get("name", "инструмент")
            arguments = event.get("arguments")
            if isinstance(arguments, dict):
                args_text = json.dumps(arguments, ensure_ascii=False, default=str)
            else:
                args_text = str(event.get("arguments_raw") or "{}")
            preview = " ".join(str(event.get("result_preview") or "").split())
            lines.append(f"{idx}. {name} ({args_text[:220]}): {preview[:220]}")
        actions_text = "\n".join(lines) if lines else "Инструменты не вызывались."
        return [
            {"role": "system", "content": system_instruction},
            {
                "role": "user",
                "content": (
                    f"Запрос соратника:\n{user_message}\n\n"
                    f"Уже выполненные действия:\n{actions_text}\n\n"
                    "На основе этих действий дай итоговый ответ соратнику: кратко, по существу, на русском языке, "
                    "без вызовов инструментов и служебной разметки."
                ),
            },
        ]

    @staticmethod
    def _extract_choice_text(response: Any) -> str:
        choices = getattr(response, "choices", None) or []
        if not choices:
            return ""
        message = getattr(choices[0], "message", None)
        if message is None:
            return ""
        return _content_to_text(getattr(message, "content", None))

    @staticmethod
    def _clean_model_text(text: str) -> str:
        if not text:
            return ""
        return strip_dsml_markup(text) if has_dsml_markup(text) else text

    @staticmethod
    def _extract_usage_info(response: Any) -> tuple[int, int, int]:
        usage = getattr(response, "usage", None) if response is not None else None
        if usage is None:
            return 0, 0, 0

        def _field(name: str) -> int:
            if isinstance(usage, dict):
                value = usage.get(name)
            else:
                value = getattr(usage, name, 0)
            try:
                return int(value or 0)
            except (TypeError, ValueError):
                return 0

        prompt_tokens = _field("prompt_tokens")
        completion_tokens = _field("completion_tokens")
        total_tokens = _field("total_tokens") or (prompt_tokens + completion_tokens)
        return prompt_tokens, completion_tokens, total_tokens

    @staticmethod
    def _extract_finish_reason(response: Any) -> str:
        choices = getattr(response, "choices", None) or []
        if not choices:
            return ""
        return str(getattr(choices[0], "finish_reason", "") or "")

    @classmethod
    def _make_call_record(
        cls,
        *,
        stage: str,
        round_num: int,
        timestamp: str,
        duration: float,
        response: Any = None,
        status: str = "ok",
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        prompt_tokens, completion_tokens, total_tokens = cls._extract_usage_info(response)
        return {
            "stage": stage,
            "round": round_num,
            "timestamp": timestamp,
            "duration_sec": duration,
            "status": status,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "finish_reason": cls._extract_finish_reason(response) if response is not None else "",
            "error": error,
        }

    @staticmethod
    def _preview_text(text: str, limit: int = 2000) -> str:
        if len(text) <= limit:
            return text
        return text[: max(0, limit - 1)] + "…"

    @staticmethod
    def _execute_tool_call(
        name: str,
        arguments: str,
        tool_executor: Callable[[str, Dict[str, Any]], str],
        player_name: str,
        on_status: Optional[Callable[[str], None]],
        tools_called: List[str],
        *,
        round_num: int = 0,
    ) -> tuple[str, Dict[str, Any]]:
        tools_called.append(name)
        if on_status:
            label = TOOL_STATUS_LABELS.get(name, f"вызываю {name}")
            try:
                on_status(f"{player_name}: {label} ({name})...")
            except Exception:
                pass

        started_at = _now_iso()
        started_perf = time.perf_counter()
        parsed: Any = None
        status = "ok"
        error_text: Optional[str] = None

        try:
            parsed = json.loads(arguments) if arguments else {}
        except Exception:
            result_text = f"Ошибка: некорректный JSON аргументов инструмента «{name}»."
            status = "error"
            error_text = "некорректный JSON аргументов"
        else:
            if not isinstance(parsed, dict):
                result_text = f"Ошибка: аргументы инструмента «{name}» должны быть JSON-объектом."
                status = "error"
                error_text = "аргументы не являются JSON-объектом"
            else:
                try:
                    result_text = str(tool_executor(name, parsed))
                    if result_text.lstrip().startswith("Ошибка"):
                        status = "error"
                except Exception as exc:
                    result_text = f"Ошибка выполнения инструмента {name}: {exc}"
                    status = "exception"
                    error_text = str(exc)

        duration = time.perf_counter() - started_perf
        event = {
            "round": round_num,
            "name": name,
            "arguments": parsed if isinstance(parsed, dict) else None,
            "arguments_raw": arguments,
            "started_at": started_at,
            "duration_sec": duration,
            "status": status,
            "result_preview": OpenAICompatProvider._preview_text(result_text),
            "result_chars": len(result_text),
            "error": error_text,
        }
        return result_text, event

    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        user_message: str,
        tools: List[Callable[..., Any]],
        tool_executor: Callable[[str, Dict[str, Any]], str],
        player_name: str,
        temperature: float = 0.7,
        conversation_history: Optional[List[dict]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        vision_prompt: Optional[str] = None,
        get_image: Optional[Callable[[], Optional[bytes]]] = None,
        followup_prompt: Optional[str] = None,
    ) -> LLMResult:
        started_at = _now_iso()
        started_perf = time.perf_counter()
        messages = self._build_messages(system_instruction, conversation_history, user_message)
        tool_schemas = [callable_to_openai_tool(fn) for fn in tools] if tools else []
        tools_called: List[str] = []
        tool_events: List[Dict[str, Any]] = []
        llm_calls: List[Dict[str, Any]] = []
        raw_response: Any = None
        final_text = ""
        saw_malformed_dsml = False
        timed_out = False
        error_message: Optional[str] = None

        rounds = 0
        while rounds < MAX_TOOL_ROUNDS:
            rounds += 1
            call_timestamp = _now_iso()
            call_started = time.perf_counter()
            try:
                response = self._create_completion(messages, tool_schemas or None, temperature)
            except Exception as exc:
                call_duration = time.perf_counter() - call_started
                timed_out = is_timeout_error(exc)
                error_message = str(exc) or type(exc).__name__
                llm_calls.append(self._make_call_record(
                    stage="chat",
                    round_num=rounds,
                    timestamp=call_timestamp,
                    duration=call_duration,
                    status="timeout" if timed_out else "error",
                    error=error_message,
                ))
                break

            call_duration = time.perf_counter() - call_started
            call_record = self._make_call_record(
                stage="chat",
                round_num=rounds,
                timestamp=call_timestamp,
                duration=call_duration,
                response=response,
            )
            llm_calls.append(call_record)
            raw_response = response
            choices = getattr(response, "choices", None) or []
            if not choices:
                break
            message = getattr(choices[0], "message", None)
            if message is None:
                break
            content_text = _content_to_text(getattr(message, "content", None))
            raw_tool_calls = getattr(message, "tool_calls", None) or []
            normalized_calls: List[Dict[str, str]] = []

            if raw_tool_calls:
                for tc in raw_tool_calls:
                    normalized_calls.append({
                        "id": getattr(tc, "id", "") or f"call_{rounds}_{len(normalized_calls)}",
                        "name": getattr(tc.function, "name", "") or "",
                        "arguments": getattr(tc.function, "arguments", "") or "{}",
                    })

            if content_text and has_dsml_markup(content_text):
                saw_malformed_dsml = True
                if not raw_tool_calls:
                    parsed_calls, content_text = parse_dsml_tool_calls(content_text)
                    for idx, call in enumerate(parsed_calls):
                        normalized_calls.append({
                            "id": f"dsml_{rounds}_{idx}",
                            "name": call["name"],
                            "arguments": call["arguments"],
                        })
                else:
                    content_text = strip_dsml_markup(content_text)

            if not normalized_calls:
                final_text = content_text
                break

            messages.append({
                "role": "assistant",
                "content": content_text or "",
                "tool_calls": [
                    {
                        "id": call["id"],
                        "type": "function",
                        "function": {
                            "name": call["name"],
                            "arguments": call["arguments"],
                        },
                    }
                    for call in normalized_calls
                ],
            })
            round_tokens_note = (
                f"Токены раунда #{rounds}: prompt={call_record['prompt_tokens']}, "
                f"completion={call_record['completion_tokens']}, "
                f"total={call_record['total_tokens']}"
            )
            for call in normalized_calls:
                result_text, event = self._execute_tool_call(
                    call["name"],
                    call["arguments"],
                    tool_executor,
                    player_name,
                    on_status,
                    tools_called,
                    round_num=rounds,
                )
                event["calls_tokens"] = round_tokens_note
                tool_events.append(event)
                messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": result_text,
                })

        if not final_text and not error_message and (tools_called or saw_malformed_dsml) and followup_prompt:
            followup_text = followup_prompt
            if saw_malformed_dsml and not tools_called:
                followup_text = (
                    "Ответь соратнику обычным текстом, без служебной разметки вызовов инструментов."
                )
            messages.append({"role": "user", "content": followup_text})
            call_timestamp = _now_iso()
            call_started = time.perf_counter()
            try:
                response = self._create_completion(messages, None, temperature)
            except Exception as exc:
                call_duration = time.perf_counter() - call_started
                timed_out = is_timeout_error(exc)
                error_message = str(exc) or type(exc).__name__
                llm_calls.append(self._make_call_record(
                    stage="followup",
                    round_num=rounds,
                    timestamp=call_timestamp,
                    duration=call_duration,
                    status="timeout" if timed_out else "error",
                    error=error_message,
                ))
            else:
                call_duration = time.perf_counter() - call_started
                llm_calls.append(self._make_call_record(
                    stage="followup",
                    round_num=rounds,
                    timestamp=call_timestamp,
                    duration=call_duration,
                    response=response,
                ))
                raw_response = response
                final_text = self._clean_model_text(self._extract_choice_text(response))

        if not final_text and not error_message and (tools_called or saw_malformed_dsml):
            finalize_messages = self._build_finalize_messages(
                system_instruction, user_message, tool_events,
            )
            call_timestamp = _now_iso()
            call_started = time.perf_counter()
            try:
                response = self._create_completion(finalize_messages, None, temperature)
            except Exception as exc:
                call_duration = time.perf_counter() - call_started
                timed_out = is_timeout_error(exc)
                error_message = str(exc) or type(exc).__name__
                llm_calls.append(self._make_call_record(
                    stage="finalize",
                    round_num=rounds,
                    timestamp=call_timestamp,
                    duration=call_duration,
                    status="timeout" if timed_out else "error",
                    error=error_message,
                ))
            else:
                call_duration = time.perf_counter() - call_started
                llm_calls.append(self._make_call_record(
                    stage="finalize",
                    round_num=rounds,
                    timestamp=call_timestamp,
                    duration=call_duration,
                    response=response,
                ))
                raw_response = response
                final_text = self._clean_model_text(self._extract_choice_text(response))

        vision_attempted = False
        vision_succeeded = True
        image_bytes = get_image() if get_image else None
        if image_bytes and vision_prompt:
            vision_attempted = True
            try:
                vision_messages = list(messages)
                if final_text:
                    vision_messages.append({"role": "assistant", "content": final_text})
                data_url = "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
                vision_messages.append({
                    "role": "user",
                    "content": [
                        {"type": "text", "text": vision_prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                })
                call_timestamp = _now_iso()
                call_started = time.perf_counter()
                try:
                    vision_response = self._create_completion(vision_messages, None, temperature)
                except Exception as vision_exc:
                    call_duration = time.perf_counter() - call_started
                    llm_calls.append(self._make_call_record(
                        stage="vision",
                        round_num=rounds,
                        timestamp=call_timestamp,
                        duration=call_duration,
                        status="timeout" if is_timeout_error(vision_exc) else "error",
                        error=str(vision_exc) or type(vision_exc).__name__,
                    ))
                    vision_succeeded = False
                else:
                    call_duration = time.perf_counter() - call_started
                    llm_calls.append(self._make_call_record(
                        stage="vision",
                        round_num=rounds,
                        timestamp=call_timestamp,
                        duration=call_duration,
                        response=vision_response,
                    ))
                    vision_text = self._clean_model_text(self._extract_choice_text(vision_response))
                    if vision_text:
                        final_text = vision_text
                        raw_response = vision_response
                    else:
                        vision_succeeded = False
            except Exception as vision_exc:
                llm_calls.append(self._make_call_record(
                    stage="vision",
                    round_num=rounds,
                    timestamp=_now_iso(),
                    duration=0.0,
                    status="timeout" if is_timeout_error(vision_exc) else "error",
                    error=str(vision_exc) or type(vision_exc).__name__,
                ))
                vision_succeeded = False
            if not vision_succeeded and not final_text:
                final_text = (
                    f"Снимок экрана Портала получен ({len(image_bytes)} байт), "
                    "но модель не смогла его проанализировать."
                )

        if error_message and not final_text:
            final_text = format_interrupted_reply(
                player_name,
                timed_out=timed_out,
                error=error_message,
                tool_events=tool_events,
                timeout_sec=self.config.request_timeout,
            )
        elif not final_text:
            final_text = format_empty_final_reply(
                player_name,
                tool_events=tool_events,
            )

        finished_at = _now_iso()
        duration_sec = time.perf_counter() - started_perf
        return LLMResult(
            text=final_text,
            tools_called=tools_called,
            raw_response=raw_response,
            vision_attempted=vision_attempted,
            vision_succeeded=vision_succeeded,
            timed_out=timed_out,
            error=error_message,
            tool_events=tool_events,
            llm_calls=llm_calls,
            started_at=started_at,
            finished_at=finished_at,
            duration_sec=duration_sec,
        )

    def generate_text(self, prompt: str, temperature: float = 0.3) -> str:
        response = self._create_completion(
            [{"role": "user", "content": prompt}],
            None,
            temperature,
        )
        return self._clean_model_text(self._extract_choice_text(response)).strip()


def create_provider(config: AIConfig) -> BaseLLMProvider:
    if config.provider == "openai":
        return OpenAICompatProvider(config)
    return GeminiProvider(config)
