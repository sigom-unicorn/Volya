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
import html
import inspect
import json
import os
import re
import types as pytypes
import typing
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from google import genai
from google.genai import types

from portal_volya.ai_core.tools import TOOL_STATUS_LABELS, wrap_tools_with_status


DEFAULT_SANDBASE_BASE_URL = "https://api.sandbase.ai/v1"
DEFAULT_SANDBASE_MODEL = "deepseek/deepseek-v4.1-flash:free"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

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


@dataclass
class LLMResult:
    """Унифицированный результат ответа модели с инструментами."""
    text: str
    tools_called: List[str] = field(default_factory=list)
    raw_response: Any = None
    vision_attempted: bool = False
    vision_succeeded: bool = True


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
                timeout=120.0,
                max_retries=3,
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
    def _extract_choice_text(response: Any) -> str:
        choices = getattr(response, "choices", None) or []
        if not choices:
            return ""
        message = getattr(choices[0], "message", None)
        if message is None:
            return ""
        return _content_to_text(getattr(message, "content", None))

    @staticmethod
    def _execute_tool_call(
        name: str,
        arguments: str,
        tool_executor: Callable[[str, Dict[str, Any]], str],
        player_name: str,
        on_status: Optional[Callable[[str], None]],
        tools_called: List[str],
    ) -> str:
        tools_called.append(name)
        if on_status:
            label = TOOL_STATUS_LABELS.get(name, f"вызываю {name}")
            try:
                on_status(f"{player_name}: {label} ({name})...")
            except Exception:
                pass
        try:
            parsed = json.loads(arguments) if arguments else {}
        except Exception:
            return f"Ошибка: некорректный JSON аргументов инструмента «{name}»."
        if not isinstance(parsed, dict):
            return f"Ошибка: аргументы инструмента «{name}» должны быть JSON-объектом."
        try:
            return str(tool_executor(name, parsed))
        except Exception as exc:
            return f"Ошибка выполнения инструмента {name}: {exc}"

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
        messages = self._build_messages(system_instruction, conversation_history, user_message)
        tool_schemas = [callable_to_openai_tool(fn) for fn in tools] if tools else []
        tools_called: List[str] = []
        raw_response: Any = None
        final_text = ""
        saw_malformed_dsml = False

        rounds = 0
        while rounds < MAX_TOOL_ROUNDS:
            rounds += 1
            response = self._create_completion(messages, tool_schemas or None, temperature)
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
            for call in normalized_calls:
                result_text = self._execute_tool_call(
                    call["name"], call["arguments"], tool_executor, player_name, on_status, tools_called
                )
                messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": result_text,
                })

        if not final_text and (tools_called or saw_malformed_dsml) and followup_prompt:
            followup_text = followup_prompt
            if saw_malformed_dsml and not tools_called:
                followup_text = (
                    "Ответь соратнику обычным текстом, без служебной разметки вызовов инструментов."
                )
            messages.append({"role": "user", "content": followup_text})
            response = self._create_completion(messages, None, temperature)
            raw_response = response
            final_text = self._extract_choice_text(response)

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
                vision_response = self._create_completion(vision_messages, None, temperature)
                vision_text = self._extract_choice_text(vision_response)
                if vision_text:
                    final_text = vision_text
                    raw_response = vision_response
                else:
                    vision_succeeded = False
            except Exception:
                vision_succeeded = False
            if not vision_succeeded and not final_text:
                final_text = (
                    f"Снимок экрана Портала получен ({len(image_bytes)} байт), "
                    "но модель не смогла его проанализировать."
                )

        return LLMResult(
            text=final_text,
            tools_called=tools_called,
            raw_response=raw_response,
            vision_attempted=vision_attempted,
            vision_succeeded=vision_succeeded,
        )

    def generate_text(self, prompt: str, temperature: float = 0.3) -> str:
        response = self._create_completion(
            [{"role": "user", "content": prompt}],
            None,
            temperature,
        )
        return self._extract_choice_text(response).strip()


def create_provider(config: AIConfig) -> BaseLLMProvider:
    if config.provider == "openai":
        return OpenAICompatProvider(config)
    return GeminiProvider(config)
