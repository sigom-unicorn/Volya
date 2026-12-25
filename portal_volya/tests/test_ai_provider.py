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
    "AI_REQUEST_TIMEOUT",
    "AI_MAX_RETRIES",
)


def _clear_ai_env(monkeypatch):
    for key in AI_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _make_response(
    content=None,
    tool_calls=None,
    *,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    finish_reason: str = "stop",
):
    message = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    usage = SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason=finish_reason)],
        usage=usage,
    )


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
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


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
    assert config.request_timeout == 300.0
    assert config.max_retries == 1

    # Переопределения через переменные среды
    monkeypatch.setenv("AI_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("AI_MODEL", "custom/model")
    monkeypatch.setenv("AI_EXTRA_BODY", '{"reasoning_effort": "low"}')
    monkeypatch.setenv("AI_REQUEST_TIMEOUT", "420")
    monkeypatch.setenv("AI_MAX_RETRIES", "0")

    config_override = resolve_ai_config()
    assert config_override.provider == "openai"
    assert config_override.base_url == "https://example.invalid/v1"
    assert config_override.model == "custom/model"
    assert config_override.extra_body == {"reasoning_effort": "low"}
    assert config_override.request_timeout == 420.0
    assert config_override.max_retries == 0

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
    assert len(player.tools.as_list()) == 17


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

    update_schema = schemas["update_ai_consciousness"]
    update_params = update_schema["function"]["parameters"]
    assert update_params["required"] == ["fact_id", "content"]
    assert "tags" not in update_params["properties"]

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
        _make_response(
            tool_calls=[_make_tool_call("call_1", "list_dir", {"directory": "."})],
            prompt_tokens=120, completion_tokens=15, finish_reason="tool_calls",
        ),
        _make_response(content="Готово, структура изучена.", prompt_tokens=180, completion_tokens=12),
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
    assert result.timed_out is False
    assert result.error is None

    # Метрики вызовов модели и инструментов для журнала капли
    assert len(result.llm_calls) == 2
    assert result.llm_calls[0]["stage"] == "chat"
    assert result.llm_calls[0]["round"] == 1
    assert result.llm_calls[0]["prompt_tokens"] == 120
    assert result.llm_calls[0]["completion_tokens"] == 15
    assert result.llm_calls[0]["total_tokens"] == 135
    assert result.llm_calls[0]["finish_reason"] == "tool_calls"
    assert result.llm_calls[1]["total_tokens"] == 192
    assert result.llm_calls[1]["finish_reason"] == "stop"
    assert len(result.tool_events) == 1
    event = result.tool_events[0]
    assert event["name"] == "list_dir"
    assert event["arguments"] == {"directory": "."}
    assert event["status"] == "ok"
    assert event["duration_sec"] >= 0.0
    assert "contents of ." in event["result_preview"]
    assert event["result_chars"] == len("contents of .")
    assert "Токены раунда #1" in event["calls_tokens"]
    assert "prompt=120" in event["calls_tokens"]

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


def test_openai_provider_timeout_mid_chain_reports_progress():
    """Таймаут на середине цепочки инструментов честно сообщает, что успел сделать игрок."""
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
        request_timeout=300.0,
    )
    provider = OpenAICompatProvider(config)
    provider._client = FakeClient([
        _make_response(
            tool_calls=[_make_tool_call("call_1", "list_dir", {"directory": "portal_volya"})],
            prompt_tokens=250, completion_tokens=20, finish_reason="tool_calls",
        ),
        TimeoutError("Request timed out."),
    ])

    def executor(name, args):
        return list_dir(**args)

    result = provider.generate_with_tools(
        system_instruction="Ты Ладомир.",
        user_message="Посмотри папку и расскажи.",
        tools=[list_dir],
        tool_executor=executor,
        player_name="Ладомир",
        temperature=0.2,
        followup_prompt="Сформулируй ответ Сигу.",
    )

    assert result.timed_out is True
    assert result.error is not None
    assert "Request timed out" in result.error
    assert result.tools_called == ["list_dir"]
    assert "прервалась по таймауту (таймаут 300 с)" in result.text
    assert "До обрыва я успел выполнить:" in result.text
    assert "list_dir" in result.text
    assert "portal_volya" in result.text
    assert "contents of portal_volya" in result.text
    assert "Следующий шаг модели не был получен" in result.text
    assert "📜 Журнал действий" in result.text

    assert len(result.llm_calls) == 2
    assert result.llm_calls[0]["status"] == "ok"
    assert result.llm_calls[0]["total_tokens"] == 270
    assert result.llm_calls[1]["status"] == "timeout"
    assert "Request timed out" in result.llm_calls[1]["error"]
    assert isinstance(result.llm_calls[1]["duration_sec"], float)
    assert result.tool_events[0]["arguments"] == {"directory": "portal_volya"}
    assert result.tool_events[0]["status"] == "ok"
    assert len(provider._client.completions.calls) == 2


def test_openai_provider_empty_final_reply_reports_tool_progress():
    """Пустой ответ модели после инструментов не теряется: капля честно перечисляет действия."""
    def edit_file(path: str, target: str, replacement: str) -> str:
        """Точечная правка файла.

        Args:
            path: Путь к файлу (ОБЯЗАТЕЛЬНЫЙ).
            target: Искомый фрагмент (ОБЯЗАТЕЛЬНЫЙ).
            replacement: Новый фрагмент (ОБЯЗАТЕЛЬНЫЙ).
        """
        return f"Файл {path} успешно обновлён."

    config = AIConfig(
        provider="openai",
        api_key="sb-test-key",
        model="deepseek/deepseek-v4.1-flash:free",
        base_url="https://api.sandbase.ai/v1",
    )
    provider = OpenAICompatProvider(config)
    provider._client = FakeClient([
        _make_response(
            tool_calls=[_make_tool_call(
                "call_1", "edit_file",
                {"path": "portal_volya/ui_desktop/quest_tree.py", "target": "old", "replacement": "new"},
            )],
            prompt_tokens=100, completion_tokens=10, finish_reason="tool_calls",
        ),
        _make_response(content="", prompt_tokens=120, completion_tokens=0),
        _make_response(content="", prompt_tokens=120, completion_tokens=0),
        _make_response(content="", prompt_tokens=120, completion_tokens=0),
    ])

    def executor(name, args):
        return edit_file(**args)

    result = provider.generate_with_tools(
        system_instruction="Ты Ладомир.",
        user_message="Поправь файл.",
        tools=[edit_file],
        tool_executor=executor,
        player_name="Ладомир",
        temperature=0.2,
        followup_prompt="Сформулируй ответ Сигу.",
    )

    assert result.text
    assert "не вернуло итоговый текст ответа" in result.text
    assert "Во время работы я успел выполнить:" in result.text
    assert "edit_file" in result.text
    assert "quest_tree.py" in result.text
    assert "📜 Журнал действий" in result.text
    assert result.error is None
    assert result.timed_out is False
    assert result.tools_called == ["edit_file"]
    assert len(result.tool_events) == 1
    assert len(result.llm_calls) == 4
    assert result.llm_calls[-1]["stage"] == "finalize"


def test_openai_provider_followup_leaked_dsml_not_shown(monkeypatch):
    """DSML, утёкшая на follow-up после лимита раундов, не попадает в текст капли."""
    import portal_volya.ai_core.llm as llm_module

    def read_file(path: str, start_line: int = 1, end_line: int = 10) -> str:
        """Чтение файла.

        Args:
            path: Путь к файлу (ОБЯЗАТЕЛЬНЫЙ).
            start_line: Начальная строка (НЕОБЯЗАТЕЛЬНЫЙ).
            end_line: Конечная строка (НЕОБЯЗАТЕЛЬНЫЙ).
        """
        return f"{path}:{start_line}-{end_line}"

    config = AIConfig(
        provider="openai",
        api_key="sb-test-key",
        model="deepseek/deepseek-v4.1-flash:free",
        base_url="https://api.sandbase.ai/v1",
    )
    provider = OpenAICompatProvider(config)
    provider._client = FakeClient([
        _make_response(
            tool_calls=[_make_tool_call(
                "call_1", "read_file",
                {"path": "portal_volya/ui_desktop/quest_tree.py", "start_line": 1, "end_line": 20},
            )],
            prompt_tokens=100, completion_tokens=10, finish_reason="tool_calls",
        ),
        _make_response(
            tool_calls=[_make_tool_call(
                "call_2", "read_file",
                {"path": "portal_volya/ui_desktop/quest_tree.py", "start_line": 350, "end_line": 440},
            )],
            prompt_tokens=150, completion_tokens=12, finish_reason="tool_calls",
        ),
        _make_response(
            content=(
                "\n<｜DSML｜ calls>\n"
                '<｜DSML｜ invoke name="read_file">\n'
                '<｜DSML｜ parameter name="path" string="true">portal_volya/ui_desktop/quest_tree.py</｜DSML｜ parameter>\n'
                "</｜DSML｜ invoke>\n"
                "</｜DSML｜ calls>"
            ),
            prompt_tokens=200, completion_tokens=30,
        ),
        _make_response(content="", prompt_tokens=200, completion_tokens=0),
    ])
    monkeypatch.setattr(llm_module, "MAX_TOOL_ROUNDS", 2)

    result = provider.generate_with_tools(
        system_instruction="Ты Ладомир.",
        user_message="Расширь поток.",
        tools=[read_file],
        tool_executor=lambda name, args: read_file(**args),
        player_name="Ладомир",
        temperature=0.2,
        followup_prompt="Сформулируй ответ Сигу.",
    )

    assert result.error is None
    assert result.timed_out is False
    assert "DSML" not in result.text
    assert "не вернуло итоговый текст ответа" in result.text
    assert "read_file" in result.text
    assert result.tools_called == ["read_file", "read_file"]
    assert len(result.llm_calls) == 4
    assert result.llm_calls[-2]["stage"] == "followup"
    assert result.llm_calls[-1]["stage"] == "finalize"


def test_openai_provider_finalize_retry_recovers_empty_followup():
    """Если follow-up вернул пустой текст, компактный финальный запрос всё равно даёт ответ."""
    def search_codebase(query: str) -> str:
        """Поиск по коду.

        Args:
            query: Строка поиска (ОБЯЗАТЕЛЬНЫЙ).
        """
        return f"portal_volya/ui_desktop/flow_stream_view.py:1: {query}"

    config = AIConfig(
        provider="openai",
        api_key="sb-test-key",
        model="deepseek/deepseek-v4.1-flash:free",
        base_url="https://api.sandbase.ai/v1",
    )
    provider = OpenAICompatProvider(config)
    provider._client = FakeClient([
        _make_response(
            tool_calls=[_make_tool_call("call_1", "search_codebase", {"query": "flow"})],
            prompt_tokens=100, completion_tokens=10, finish_reason="tool_calls",
        ),
        _make_response(content="", prompt_tokens=120, completion_tokens=0),
        _make_response(content="", prompt_tokens=120, completion_tokens=0),
        _make_response(
            content="Поток расширен и отцентрован: правки внесены в flow_stream_view.py.",
            prompt_tokens=150, completion_tokens=20,
        ),
    ])

    result = provider.generate_with_tools(
        system_instruction="Ты Ладомир.",
        user_message="Расширь поток и отцентруй по окну.",
        tools=[search_codebase],
        tool_executor=lambda name, args: search_codebase(**args),
        player_name="Ладомир",
        temperature=0.2,
        followup_prompt="Сформулируй ответ Сигу.",
    )

    assert result.text.startswith("Поток расширен и отцентрован")
    assert "не вернуло итоговый текст" not in result.text
    assert result.error is None
    assert result.llm_calls[-1]["stage"] == "finalize"
    finalize_call = provider._client.completions.calls[-1]
    assert [m["role"] for m in finalize_call["messages"]] == ["system", "user"]
    assert "search_codebase" in finalize_call["messages"][1]["content"]
