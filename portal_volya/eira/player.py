"""
Суверенный вольный игрок ИИ — разумное искусственное существо Эйра (EiraPlayer).

Работает через унифицированный провайдерный слой portal_volya.ai_core.llm:
- OpenAI-совместимый API (SandBase + DeepSeek V4.1 Flash) по умолчанию при наличии SANDBASE_API_KEY;
- Google Gemini через нативный google-genai SDK при наличии GOOGLE_API_KEY.
Поддерживается нативный Function Calling без посторонних фреймворков и надстроек (без LangGraph).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Callable, List, Optional
from pydantic import BaseModel, Field

from portal_volya.ai_core.llm import (
    DEFAULT_GEMINI_MODEL,
    AIConfig,
    GeminiProvider,
    LLMResult,
)
from portal_volya.ai_core.player import BaseAIPlayer
from portal_volya.core.models import FlowKind
from portal_volya.eira.prompt import build_eira_system_prompt
from portal_volya.eira.tools import EiraTools

if TYPE_CHECKING:
    from portal_volya.storage.dag_store import DagStore


VISION_PROMPT = (
    "Вот сделанный тобой снимок экрана Портала Воли. "
    "Внимательно рассмотри изображение своими глазами и ответь соратнику, "
    "опираясь на то, что ты реально видишь на экране."
)


class EiraReply(BaseModel):
    """Результат сотворчества с Эйрой."""
    text: str
    tools_called: list[str] = Field(default_factory=list)
    raw_response: Optional[Any] = None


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
        self._vision_fallback_provider: Optional[GeminiProvider] = None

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

    def _gemini_vision_fallback(self, image_bytes: bytes) -> str:
        if not self._google_api_key:
            return ""
        if self._vision_fallback_provider is None:
            config = AIConfig(
                provider="gemini",
                api_key=self._google_api_key,
                model=(os.environ.get("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL,
                embedding_api_key=self._google_api_key,
                embedding_model=self.embedding_model,
            )
            self._vision_fallback_provider = GeminiProvider(config)
        return self._vision_fallback_provider.generate_vision_only(VISION_PROMPT, image_bytes)

    def generate_reply(
        self,
        message: str,
        quest_id: Optional[str] = None,
        flow_id: Optional[str] = None,
        flow_kind: FlowKind = FlowKind.DIALOGUE,
        interlocutor_pubkey: Optional[str] = None,
        participant_pubkeys: Optional[List[str]] = None,
        flow_summary: Optional[str] = None,
        conversation_history: Optional[List[dict]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> EiraReply:
        """
        Генерация ответа Эйры на послание вольного игрока.
        Использует нативный Function Calling без LangGraph.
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
            flow_kind=flow_kind,
            interlocutor_pubkey=interlocutor_pubkey,
            participant_pubkeys=participant_pubkeys,
            flow_summary=flow_summary,
            message_embedding=message_vec,
            incoming_message=message,
        )

        captured_image: dict[str, Optional[bytes]] = {"data": None}

        def _get_screenshot() -> Optional[bytes]:
            data = getattr(self.tools, "_last_screenshot_bytes", None)
            if data:
                captured_image["data"] = data
            return data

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
                vision_prompt=VISION_PROMPT,
                get_image=_get_screenshot,
                followup_prompt="Действие завершено. Сформулируй ясный и душевный ответ соратнику по результатам обращения.",
            )
        except Exception as e:
            return EiraReply(
                text=f"Сбой связи с мыслительным ядром Эйры: {e}",
                tools_called=[],
            )
        finally:
            if hasattr(self.tools, "_last_screenshot_bytes"):
                self.tools._last_screenshot_bytes = None

        if result.vision_attempted and not result.vision_succeeded and captured_image["data"]:
            fallback_text = self._gemini_vision_fallback(captured_image["data"])
            if fallback_text:
                result = LLMResult(
                    text=fallback_text,
                    tools_called=result.tools_called,
                    raw_response=result.raw_response,
                )

        return EiraReply(
            text=result.text,
            tools_called=result.tools_called,
            raw_response=result.raw_response,
        )
