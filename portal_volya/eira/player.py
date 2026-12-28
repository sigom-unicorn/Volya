"""
Суверенный вольный игрок ИИ — разумное искусственное существо Эйра (EiraPlayer).

Работает через унифицированный провайдерный слой portal_volya.ai_core.llm:
- OpenAI-совместимый API (SandBase + DeepSeek V4.1 Flash) по умолчанию при наличии SANDBASE_API_KEY;
- Google Gemini через нативный google-genai SDK при наличии GOOGLE_API_KEY.
Поддерживается нативный Function Calling без посторонних фреймворков и надстроек (без LangGraph).
Изображения, приложенные игроком к капле, передаются Эйре напрямую в мультимодальном сообщении.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Callable, List, Optional
from pydantic import BaseModel, Field

from portal_volya.ai_core.drop_log import format_interrupted_reply
from portal_volya.ai_core.llm import is_timeout_error
from portal_volya.ai_core.player import BaseAIPlayer
from portal_volya.eira.prompt import build_eira_system_prompt
from portal_volya.eira.tools import EiraTools

if TYPE_CHECKING:
    from portal_volya.storage.dag_store import DagStore


class EiraReply(BaseModel):
    """Результат сотворчества с Эйрой."""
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


class EiraPlayer(BaseAIPlayer):
    """Суверенный вольный игрок Эйра на локальном узле «Воля»."""

    display_name = "Эйра"
    summary_intro = "Ты Эйра — мыслящее ядро и Хранительница Вселенной «Воля»."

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

        # Подключаем суверенные инструменты с функцией вычисления эмбеддингов
        self.tools = EiraTools(store=store, embedder=self.embed_text)

    def _missing_key_text(self) -> str:
        if self.provider_name == "gemini":
            return (
                "Здравствуй! Для обращения к моему мыслительному ядру требуется указать "
                "ключ Google API в твоём суверенном профиле identity.json или в Вольном Древе."
            )
        return (
            "Здравствуй! Для обращения к моему мыслительному ядру требуется указать "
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
    ) -> EiraReply:
        """
        Генерация ответа Эйры на послание вольного игрока в потоке квеста.
        Использует нативный Function Calling без LangGraph.
        Изображения-вложения капли передаются в зрительный контур напрямую.
        """
        if not self.api_key:
            return EiraReply(text=self._missing_key_text(), tools_called=[])

        # Вычисление вектора смыслового пространства входящего сообщения
        message_vec = self.embed_text(message)

        # 1. Динамическая сборка системного промпта по Кону с ассоциативным резонансом
        system_prompt = build_eira_system_prompt(
            store=self.store,
            quest_id=quest_id,
            flow_id=flow_id,
            interlocutor_pubkey=interlocutor_pubkey,
            participant_pubkeys=participant_pubkeys,
            flow_summary=flow_summary,
            message_embedding=message_vec,
            incoming_message=message,
        )

        started_at = datetime.now(timezone.utc).isoformat()
        started_perf = time.perf_counter()

        try:
            if on_status:
                on_status("Эйра: слушаю и настраиваюсь...")
            result = self._provider.generate_with_tools(
                system_instruction=system_prompt,
                user_message=message,
                tools=self.tools.as_list(),
                tool_executor=self.tools.execute_tool,
                player_name="Эйра",
                temperature=0.7,
                conversation_history=conversation_history,
                on_status=on_status,
                user_images=images,
                followup_prompt="Действие завершено. Сформулируй ясный и душевный ответ соратнику по результатам обращения.",
            )
        except Exception as e:
            duration_sec = time.perf_counter() - started_perf
            timed_out = is_timeout_error(e)
            return EiraReply(
                text=format_interrupted_reply(
                    "Эйра",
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

        return EiraReply(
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
