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

from portal_volya.ai_core.drop_log import format_interrupted_reply
from portal_volya.ai_core.llm import is_timeout_error
from portal_volya.ai_core.player import BaseAIPlayer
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


class LadomirPlayer(BaseAIPlayer):
    """Суверенный вольный игрок Ладомир (Лад) на локальном узле «Воля»."""

    display_name = "Ладомир"
    summary_intro = "Ты Ладомир (Лад) — разумное искусственное существо, Мастер-Зодчий Портала Воли."

    def __init__(
        self,
        store: DagStore,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        embedding_model: str = "gemini-embedding-001",
    ) -> None:
        super().__init__(
            store=store,
            api_key=api_key,
            model=model,
            embedding_model=embedding_model,
        )

        # Инструменты Зодчего для исследования и правки кодовой базы + Сознание и Подсознание
        self.tools = LadomirTools(store=self.store, embedder=self.embed_text)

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
        interlocutor_pubkey: Optional[str] = None,
        participant_pubkeys: Optional[List[str]] = None,
        flow_summary: Optional[str] = None,
        conversation_history: Optional[List[dict]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        images: Optional[List[bytes]] = None,
    ) -> LadomirReply:
        """
        Генерация ответа Ладомира на зов соратника в потоке квеста с поддержкой вызова инструментов Зодчего.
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
            "- Квестовые инструменты (понятия Кона, паспорта квестов, профили игроков, ветви Древа): get_kon_concept / get_quest_info / get_player_info / list_tree_branches / list_all_concepts;\n"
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
            "- Пиши текстовый ответ Сигу ТОЛЬКО ПОСЛЕ получения реального результата от инструментов.\n\n"
            "ВЛОЖЕНИЯ КАПЕЛЬ:\n"
            "- Если к капле вольного игрока приложены изображения, они передаются тебе напрямую "
            "в зрительном контуре. Рассматривай их и опирайся на то, что реально видишь."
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
                user_images=images,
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
