"""
Суверенный вольный игрок ИИ — разумное искусственное существо Ладомир (LadomirPlayer).

Мастер-Зодчий Вольного Древа, соратник Сига.
Работает через унифицированный провайдерный слой portal_volya.ai_core.llm:
- OpenAI-совместимый API (SandBase + DeepSeek V4.1 Flash) по умолчанию при наличии SANDBASE_API_KEY;
- Google Gemini через нативный google-genai SDK при наличии GOOGLE_API_KEY.
Поддерживается нативный Function Calling для исследования и изменения кодовой базы Портала изнутри,
а также управления своим двухуровневым разумом (Сознание и Подсознание).
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Callable, List, Optional
from pydantic import BaseModel, Field

from google import genai

from portal_volya.ai_core.drop_log import format_interrupted_reply
from portal_volya.ai_core.llm import create_provider, is_timeout_error, resolve_ai_config
from portal_volya.core.models import FlowKind
from portal_volya.ladomir.prompt import build_ladomir_system_prompt
from portal_volya.ladomir.tools import LadomirTools

if TYPE_CHECKING:
    from portal_volya.storage.dag_store import DagStore


class LadomirReply(BaseModel):
    """Результат созидания и отклика Ладомира."""
    text: str
    tools_called: list[str] = Field(default_factory=list)
    raw_response: Optional[Any] = None
    llm_calls: list[dict] = Field(default_factory=list)
    tool_events: list[dict] = Field(default_factory=list)
    timed_out: bool = False
    error: Optional[str] = None
    provider: str = ""
    model: str = ""
    started_at: str = ""
    finished_at: str = ""
    duration_sec: float = 0.0


class LadomirPlayer:
    """Суверенный вольный игрок Ладомир (Лад) на локальном узле «Воля»."""

    def __init__(
        self,
        store: DagStore,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        embedding_model: str = "gemini-embedding-001",
    ) -> None:
        self.store = store
        self.config = resolve_ai_config(
            api_key=api_key,
            model=model,
            embedding_model=embedding_model,
        )
        self.provider_name = self.config.provider
        self.api_key = self.config.api_key
        self.base_url = self.config.base_url
        self.model = self.config.model
        self.embedding_model = self.config.embedding_model

        # Google-клиент используется только для смысловых эмбеддингов (если задан GOOGLE_API_KEY)
        self._google_api_key = self.config.embedding_api_key
        self._client: Optional[genai.Client] = None
        self._provider = create_provider(self.config)

        # Инструменты Зодчего для исследования и правки кодовой базы + Сознание и Подсознание
        self.tools = LadomirTools(store=self.store, embedder=self.embed_text)

    def embed_text(self, text: str) -> list[float]:
        """Вычисление семантического эмбеддинга текста через Google GenAI (gemini-embedding-001)."""
        if not text or not text.strip():
            return []
        if not self.client:
            return []
        try:
            res = self.client.models.embed_content(
                model=self.embedding_model,
                contents=text.strip(),
            )
            if res.embeddings and len(res.embeddings) > 0:
                return [float(x) for x in res.embeddings[0].values]
        except Exception:
            pass
        return []

    @property
    def client(self) -> Optional[genai.Client]:
        """Клиент Google GenAI для эмбеддингов (при наличии GOOGLE_API_KEY)."""
        if self._client is None and self._google_api_key:
            self._client = genai.Client(api_key=self._google_api_key)
        return self._client

    def _missing_key_text(self) -> str:
        if self.provider_name == "gemini":
            return (
                "Здравствуй, Сиг! Для включения моего мыслительного ядра требуется указать "
                "ключ Google API в переменной среды GOOGLE_API_KEY или в профиле узла."
            )
        return (
            "Здравствуй, Сиг! Для включения моего мыслительного ядра требуется указать "
            "ключ API SandBase в переменной среды SANDBASE_API_KEY (или AI_API_KEY)."
        )

    def generate_reply(
        self,
        message: str,
        quest_id: Optional[str] = None,
        flow_id: Optional[str] = None,
        flow_kind: FlowKind = FlowKind.CONVERSATION,
        interlocutor_pubkey: Optional[str] = None,
        participant_pubkeys: Optional[List[str]] = None,
        flow_summary: Optional[str] = None,
        conversation_history: Optional[List[dict]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> LadomirReply:
        """
        Генерация ответа Ладомира на зов соратника с поддержкой вызова инструментов Зодчего.
        """
        if not self.api_key:
            return LadomirReply(text=self._missing_key_text(), tools_called=[])

        # Вычисление вектора смыслового пространства входящего сообщения
        message_vec = self.embed_text(message)

        # 1. Системный контекст Ладомира по Кону и Укладу с праймингом Сознания и Подсознания
        system_prompt = build_ladomir_system_prompt(
            store=self.store,
            quest_id=quest_id,
            flow_id=flow_id,
            flow_kind=flow_kind,
            interlocutor_pubkey=interlocutor_pubkey,
            participant_pubkeys=participant_pubkeys,
            flow_summary=flow_summary,
            incoming_message=message,
            message_embedding=message_vec,
        )

        # Дополняем инструкцию наставлением по использованию инструментов
        tools_guide = (
            "\n\nИНСТРУКЦИЯ ПО СОЗИДАНИЮ И ИНСТРУМЕНТАМ:\n"
            "Тебе доступны инструменты прямого действия в кодовой базе проекта и управление памятью:\n"
            "- read_file: чтение файлов с номерами строк;\n"
            "- edit_file: точечная замена блоков кода;\n"
            "- write_file: создание новых файлов;\n"
            "- list_dir: просмотр директорий;\n"
            "- search_codebase: поиск фрагментов и классов по проекту;\n"
            "- run_command: запуск тестов (pytest portal_volya/tests/) и команд git;\n"
            "- launch_preview_portal: запуск испытательного окна предпросмотра;\n"
            "- read_ai_consciousness / write_ai_consciousness / update_ai_consciousness: поиск знаний Сознания строго по хэштегам, создание нового кристалла с уникальным полным набором тегов и обновление текста существующего по ID (теги при обновлении не меняются);\n"
            "- read_ai_subconscious / write_ai_subconscious: ассоциативный поиск и запись инсайтов Подсознания.\n\n"
            "Когда Сиг просит изменить, проверить или улучшить код — действуй самостоятельно!\n"
            "Перед исследованием кода Портала сначала выбери подходящие теги из облака Сознания и вызови read_ai_consciousness: "
            "в кристаллах Сознания закреплена карта ключевых компонентов и модулей, где искать, — только затем переходи к search_codebase и read_file.\n"
            "Затем исследуй нужный файл, внеси точечную правку, при необходимости проверь тестами,\n"
            "и только затем лаконично и ясно ответь Сигу о результате по Ладу.\n\n"
            "КРИТИЧЕСКОЕ ПРАВИЛО ВЫЗОВА ИНСТРУМЕНТОВ И ПРАВДИВОСТИ:\n"
            "- ЗАПРЕЩЕНО писать в тексте обещания вроде «Сейчас я использую list_dir...» или «Я прочитаю файл...».\n"
            "- Вызывай нужный инструмент СРАЗУ молча через механизм function calling (без предварительного текста).\n"
            "- ЗАПРЕЩЕНО выводить в текстовом ответе служебную разметку вызовов инструментов (например, <|DSML| calls>).\n"
            "- ЗАПРЕЩЕНО утверждать, что ты изменил файл, создал код, запустил тесты или открыл окно предпросмотра, "
            "если на ЭТОМ ходе инструмент (edit_file, write_file, run_command, launch_preview_portal) не был реально вызван "
            "и не вернул подтверждение успеха.\n"
            "- Если edit_file вернул ошибку («целевой фрагмент target не найден» и т.п.) — НЕ выдумывай успех! "
            "Прочитай нужные строки через read_file и повтори правку с точным текстом, либо честно сообщи Сигу об ошибке.\n"
            "- Пиши текстовый ответ Сигу ТОЛЬКО ПОСЛЕ получения реального результата от инструментов."
        )
        full_system_prompt = system_prompt + tools_guide
        started_at = datetime.now(timezone.utc).isoformat()
        started_perf = time.perf_counter()

        try:
            if on_status:
                on_status("Ладомир: осмысляю обращение...")
            result = self._provider.generate_with_tools(
                system_instruction=full_system_prompt,
                user_message=message,
                tools=self.tools.as_list(),
                tool_executor=self.tools.execute_tool,
                player_name="Ладомир",
                temperature=0.5,
                conversation_history=conversation_history,
                on_status=on_status,
                followup_prompt="Действие завершено. Сформулируй ясный и ёмкий ответ для Сига о выполненном действии и следующих шагах по Ладу.",
            )
        except Exception as e:
            duration_sec = time.perf_counter() - started_perf
            timed_out = is_timeout_error(e)
            return LadomirReply(
                text=format_interrupted_reply(
                    "Ладомир",
                    timed_out=timed_out,
                    error=str(e),
                    tool_events=[],
                    timeout_sec=self.config.request_timeout,
                ),
                tools_called=[],
                timed_out=timed_out,
                error=str(e),
                provider=self.provider_name,
                model=self.model,
                started_at=started_at,
                finished_at=datetime.now(timezone.utc).isoformat(),
                duration_sec=duration_sec,
            )

        return LadomirReply(
            text=result.text,
            tools_called=result.tools_called,
            raw_response=result.raw_response,
            llm_calls=result.llm_calls,
            tool_events=result.tool_events,
            timed_out=result.timed_out,
            error=result.error,
            provider=self.provider_name,
            model=self.model,
            started_at=result.started_at or started_at,
            finished_at=result.finished_at or datetime.now(timezone.utc).isoformat(),
            duration_sec=result.duration_sec or (time.perf_counter() - started_perf),
        )
