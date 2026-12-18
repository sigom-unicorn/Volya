"""
Тестирование провайдерного слоя мыслительного ядра (ai_core.llm):
- разрешение конфигурации из переменных среды;
- конвертация Python-инструментов в OpenAI JSON Schema;
- цикл Function Calling и трансляция статусов через OpenAI-совместимый провайдер (без сети);
- передача изображения в зрительный контур;
- разбор утёкшей DSML-разметки вызовов инструментов.
"""

import json
from types import SimpleNamespace
from typing import List

from portal_volya.ai_core.llm import (
    AIConfig,
    OpenAICompatProvider,
    callable_to_openai_tool,
    parse_dsml_tool_calls,
    resolve_ai_config,
    strip_dsml_markup,
)
from portal_volya.eira.tools import EiraTools
from portal_volya.ladomir.player import LadomirPlayer


AI_ENV_KEYS = (
    "VOLYA_AI_PROVIDER",
    "AI_API_KEY",
    "AI_BASE_URL",
    "AI_MODEL",
    "AI_EXTRA_BODY",
    "SANDBASE_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_MODEL",
)


def _clear_ai_env(monkeypatch):
    for key in AI_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _make_response(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _make_tool_call(call_id: str, name: str, arguments: dict):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=json.dumps(arguments, ensure_ascii=False)),
    )


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


class FakeClient:
    def __init__(self, responses):
        self.completions = FakeCompletions(responses)
        self.chat = SimpleNamespace(completions=self.completions)


def test_resolve_ai_config(monkeypatch):
    # SandBase по умолчанию при наличии SANDBASE_API_KEY
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("SANDBASE_API_KEY", "sb-test-key")

    config = resolve_ai_config()
    assert config.provider == "openai"
    assert config.api_key == "sb-test-key"
    assert config.base_url == "https://api.sandbase.ai/v1"
    assert config.model == "deepseek/deepseek-v4.1-flash:free"

    # Переопределения через переменные среды
    monkeypatch.setenv("AI_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("AI_MODEL", "custom/model")
    monkeypatch.setenv("AI_EXTRA_BODY", '{"reasoning_effort": "low"}')

    config_override = resolve_ai_config()
    assert config_override.provider == "openai"
    assert config_override.base_url == "https://example.invalid/v1"
    assert config_override.model == "custom/model"
    assert config_override.extra_body == {"reasoning_effort": "low"}

    # Фоллбэк на Gemini при наличии GOOGLE_API_KEY
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("GOOGLE_API_KEY", "google-test-key")

    config_gemini = resolve_ai_config()
    assert config_gemini.provider == "gemini"
    assert config_gemini.api_key == "google-test-key"
    assert config_gemini.base_url is None
    assert config_gemini.model == "gemini-3.5-flash-lite"
    assert config_gemini.embedding_api_key == "google-test-key"

    # Явно переданный пустой api_key сохраняет легаси-семантику Gemini
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("SANDBASE_API_KEY", "sb-test-key")

    config_legacy = resolve_ai_config(api_key="")
    assert config_legacy.provider == "gemini"
    assert config_legacy.api_key == ""


def test_ladomir_player_selects_sandbase_provider(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("SANDBASE_API_KEY", "sb-test-key")

    player = LadomirPlayer(store=None)

    assert player.provider_name == "openai"
    assert player.api_key == "sb-test-key"
    assert player.model == "deepseek/deepseek-v4.1-flash:free"
    assert len(player.tools.as_list()) == 11


def test_callable_to_openai_tool_schema():
    tools = EiraTools(store=None)
    schemas = {fn.__name__: callable_to_openai_tool(fn) for fn in tools.as_list()}

    read_schema = schemas["read_ai_consciousness"]
    assert read_schema["type"] == "function"
    assert read_schema["function"]["name"] == "read_ai_consciousness"
    assert "УСЛОВИЯ ПРИМЕНЕНИЯ" in read_schema["function"]["description"]

    params = read_schema["function"]["parameters"]
    assert params["required"] == ["tags"]
    assert "anyOf" in params["properties"]["tags"]
    assert params["properties"]["limit"]["type"] == "integer"
    assert "ОБЯЗАТЕЛЬНЫЙ" in params["properties"]["tags"]["description"]

    view_schema = schemas["capture_portal_view"]
    view_params = view_schema["function"]["parameters"]
    assert view_params["required"] == []
    assert view_params["properties"]["reason"]["type"] == "string"


def test_openai_provider_tool_loop_with_status():
    def list_dir(directory: str = ".") -> str:
        """Просмотр содержимого директории.

        Args:
            directory: Путь к директории (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию '.').
        """
        return f"contents of {directory}"

    config = AIConfig(
        provider="openai",
        api_key="sb-test-key",
        model="deepseek/deepseek-v4.1-flash:free",
        base_url="https://api.sandbase.ai/v1",
    )
    provider = OpenAICompatProvider(config)
    provider._client = FakeClient([
        _make_response(tool_calls=[_make_tool_call("call_1", "list_dir", {"directory": "."})]),
        _make_response(content="Готово, структура изучена."),
    ])

    executed = []
    statuses: List[str] = []

    def executor(name, args):
        executed.append((name, args))
        return list_dir(**args)

    result = provider.generate_with_tools(
        system_instruction="Ты Ладомир.",
        user_message="Осмотри папку.",
        tools=[list_dir],
        tool_executor=executor,
        player_name="Ладомир",
        temperature=0.2,
        on_status=statuses.append,
    )

    assert result.text == "Готово, структура изучена."
    assert result.tools_called == ["list_dir"]
    assert executed == [("list_dir", {"directory": "."})]
    assert statuses == ["Ладомир: изучаю структуру папки (list_dir)..."]

    calls = provider._client.completions.calls
    assert len(calls) == 2
    assert calls[0]["tools"][0]["function"]["name"] == "list_dir"
    assert calls[0]["tool_choice"] == "auto"
    second_messages = calls[1]["messages"]
    assert second_messages[-2]["role"] == "assistant"
    assert second_messages[-2]["tool_calls"][0]["function"]["name"] == "list_dir"
    assert second_messages[-1]["role"] == "tool"
    assert second_messages[-1]["tool_call_id"] == "call_1"
    assert "contents of ." in second_messages[-1]["content"]


def test_openai_provider_vision_request():
    config = AIConfig(
        provider="openai",
        api_key="sb-test-key",
        model="deepseek/deepseek-v4.1-flash:free",
        base_url="https://api.sandbase.ai/v1",
    )
    provider = OpenAICompatProvider(config)
    provider._client = FakeClient([
        _make_response(content="Сейчас рассмотрю снимок."),
        _make_response(content="Вижу живое Древо Воли."),
    ])

    result = provider.generate_with_tools(
        system_instruction="Ты Эйра.",
        user_message="Что на экране?",
        tools=[],
        tool_executor=lambda name, args: "",
        player_name="Эйра",
        temperature=0.7,
        vision_prompt="Рассмотри снимок экрана.",
        get_image=lambda: b"\x89PNG\r\n\x1a\nfake",
    )

    assert result.vision_attempted is True
    assert result.vision_succeeded is True
    assert result.text == "Вижу живое Древо Воли."

    calls = provider._client.completions.calls
    assert len(calls) == 2
    vision_content = calls[1]["messages"][-1]["content"]
    assert vision_content[0] == {"type": "text", "text": "Рассмотри снимок экрана."}
    assert vision_content[1]["type"] == "image_url"
    assert vision_content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_dsml_parsing_history_sanitization_and_strip():
    raw = (
        "Проверю тесты.\n"
        '<|DSML| calls>\n'
        '<|DSML| invoke name="run_command">\n'
        '<|DSML| parameter name="command" string="true">python -m pytest -q 2>&1 | tail -30</|DSML| parameter>\n'
        "</|DSML| invoke>\n"
        "</|DSML| calls>"
    )

    calls, cleaned = parse_dsml_tool_calls(raw)
    assert len(calls) == 1
    assert calls[0]["name"] == "run_command"
    assert json.loads(calls[0]["arguments"]) == {
        "command": "python -m pytest -q 2>&1 | tail -30"
    }
    assert cleaned == "Проверю тесты."
    assert strip_dsml_markup(raw) == "Проверю тесты."

    fullwidth = (
        "<｜DSML｜ calls><｜DSML｜ invoke name='read_file'>"
        '<｜DSML｜ parameter name="start_line" string="false">1</｜DSML｜ parameter>'
        '<｜DSML｜ parameter name="path" string="true">a&amp;b.py</｜DSML｜ parameter>'
        "</｜DSML｜ invoke></｜DSML｜ calls>"
    )
    calls_fw, cleaned_fw = parse_dsml_tool_calls(fullwidth)
    assert len(calls_fw) == 1
    assert calls_fw[0]["name"] == "read_file"
    assert json.loads(calls_fw[0]["arguments"]) == {"start_line": 1, "path": "a&b.py"}
    assert cleaned_fw == ""

    config = AIConfig(
        provider="openai",
        api_key="sb-test-key",
        model="deepseek/deepseek-v4.1-flash:free",
        base_url="https://api.sandbase.ai/v1",
    )
    provider = OpenAICompatProvider(config)
    history = [
        {
            "role": "assistant",
            "content": '<|DSML| calls><|DSML| invoke name="list_dir"></|DSML| invoke></|DSML| calls>',
        },
        {"role": "assistant", "content": "Обычный ответ."},
    ]
    messages = provider._build_messages("Ты Ладомир.", history, "Продолжай.")

    assistant_contents = [m["content"] for m in messages if m["role"] == "assistant"]
    assert assistant_contents == ["Обычный ответ."]
    assert all("DSML" not in m["content"] for m in messages)
    assert strip_dsml_markup("Готово.<|DSML| calls>мусор</|DSML| calls>") == "Готово."


def test_openai_provider_executes_leaked_dsml_tool_call():
    def run_command(command: str, timeout_seconds: int = 60) -> str:
        """Выполняет консольную команду.

        Args:
            command: Строка команды (ОБЯЗАТЕЛЬНЫЙ).
        """
        return "[Return code: 0]"

    leaked = (
        '<|DSML| calls>\n'
        '<|DSML| invoke name="run_command">\n'
        '<|DSML| parameter name="command" string="true">python -m pytest -q</|DSML| parameter>\n'
        "</|DSML| invoke>\n"
        "</|DSML| calls>"
    )

    config = AIConfig(
        provider="openai",
        api_key="sb-test-key",
        model="deepseek/deepseek-v4.1-flash:free",
        base_url="https://api.sandbase.ai/v1",
    )
    provider = OpenAICompatProvider(config)
    provider._client = FakeClient([
        _make_response(content=leaked),
        _make_response(content="Тесты прошли, всё в порядке."),
    ])

    executed = []
    statuses: List[str] = []

    def executor(name, args):
        executed.append((name, args))
        return run_command(**args)

    result = provider.generate_with_tools(
        system_instruction="Ты Ладомир.",
        user_message="Проверь тесты.",
        tools=[run_command],
        tool_executor=executor,
        player_name="Ладомир",
        temperature=0.2,
        on_status=statuses.append,
    )

    assert result.text == "Тесты прошли, всё в порядке."
    assert result.tools_called == ["run_command"]
    assert executed == [("run_command", {"command": "python -m pytest -q"})]
    assert statuses == ["Ладомир: выполняю команду (run_command)..."]

    calls = provider._client.completions.calls
    assert len(calls) == 2
    second_messages = calls[1]["messages"]
    assert second_messages[-2]["tool_calls"][0]["id"] == "dsml_1_0"
    assert second_messages[-2]["tool_calls"][0]["function"]["name"] == "run_command"
    assert second_messages[-1]["role"] == "tool"
    assert second_messages[-1]["tool_call_id"] == "dsml_1_0"
    assert "[Return code: 0]" in second_messages[-1]["content"]
