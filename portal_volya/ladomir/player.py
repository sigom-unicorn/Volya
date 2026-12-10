"""
Суверенный вольный игрок ИИ — разумное искусственное существо Ладомир (LadomirPlayer).

Мастер-Зодчий Вольного Древа, соратник Сига.
Работает напрямую через Google GenAI SDK (google.genai) с нативной поддержкой
Function Calling для исследования и изменения кодовой базы Портала изнутри,
а также управления своим двухуровневым разумом (Сознание и Подсознание).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Callable, List, Optional
from pydantic import BaseModel, Field

from google import genai
from google.genai import types

from portal_volya.ai_core.tools import wrap_tools_with_status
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
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self.embedding_model = embedding_model

        # Определение ключа из аргументов или системной переменной GOOGLE_API_KEY
        if api_key is not None:
            self.api_key = api_key
        else:
            self.api_key = os.environ.get("GOOGLE_API_KEY")
        self._client: Optional[genai.Client] = None
        if self.api_key:
            self._client = genai.Client(api_key=self.api_key)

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
        if self._client is None and self.api_key:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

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
            return LadomirReply(
                text=(
                    "Здравствуй, Сиг! Для включения моего мыслительного ядра требуется указать "
                    "ключ Google API в переменной среды GOOGLE_API_KEY или в профиле узла."
                ),
                tools_called=[],
            )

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
            "- read_ai_consciousness / write_ai_consciousness: чтение и фиксация знаний Сознания по хэштегам;\n"
            "- read_ai_subconscious / write_ai_subconscious: ассоциативный поиск и запись инсайтов Подсознания.\n\n"
            "Когда Сиг просит изменить, проверить или улучшить код — действуй самостоятельно!\n"
            "Сначала исследуй нужный файл, внеси точечную правку, при необходимости проверь тестами,\n"
            "и только затем лаконично и ясно ответь Сигу о результате по Ладу.\n\n"
            "КРИТИЧЕСКОЕ ПРАВИЛО ВЫЗОВА ИНСТРУМЕНТОВ И ПРАВДИВОСТИ:\n"
            "- ЗАПРЕЩЕНО писать в тексте обещания вроде «Сейчас я использую list_dir...» или «Я прочитаю файл...».\n"
            "- Вызывай нужный инструмент СРАЗУ молча через механизм function calling (без предварительного текста).\n"
            "- ЗАПРЕЩЕНО утверждать, что ты изменил файл, создал код, запустил тесты или открыл окно предпросмотра, "
            "если на ЭТОМ ходе инструмент (edit_file, write_file, run_command, launch_preview_portal) не был реально вызван "
            "и не вернул подтверждение успеха.\n"
            "- Если edit_file вернул ошибку («целевой фрагмент target не найден» и т.п.) — НЕ выдумывай успех! "
            "Прочитай нужные строки через read_file и повтори правку с точным текстом, либо честно сообщи Сигу об ошибке.\n"
            "- Пиши текстовый ответ Сигу ТОЛЬКО ПОСЛЕ получения реального результата от инструментов."
        )
        full_system_prompt = system_prompt + tools_guide

        # 2. Формирование истории диалога (скользящее окно)
        history: list[types.Content] = []
        if conversation_history:
            for item in conversation_history:
                role = item.get("role", "user")
                text = item.get("content", "")
                gemini_role = "model" if role in ("assistant", "model") else "user"
                history.append(types.Content(role=gemini_role, parts=[types.Part.from_text(text=text)]))

        # 3. Настройка генерации с нативными инструментами Зодчего и разума
        tools_list = wrap_tools_with_status(self.tools.as_list(), "Ладомир", on_status)
        config = types.GenerateContentConfig(
            system_instruction=full_system_prompt,
            tools=tools_list,
            temperature=0.5,
        )

        try:
            if on_status:
                on_status("Ладомир: осмысляю обращение...")
            chat = self.client.chats.create(
                model=self.model,
                config=config,
                history=history,
            )
            response = chat.send_message(message)

            tools_used: list[str] = []
            for msg in chat.get_history():
                for part in msg.parts:
                    if hasattr(part, "function_call") and part.function_call and hasattr(part.function_call, "name"):
                        tools_used.append(part.function_call.name)

            reply_text = response.text or ""
            if not reply_text:
                for cand in getattr(response, "candidates", []) or []:
                    if getattr(cand, "content", None) and getattr(cand.content, "parts", None):
                        for p in cand.content.parts:
                            if getattr(p, "text", None):
                                reply_text += p.text
                if not reply_text and tools_used:
                    followup = chat.send_message(
                        "Действие завершено. Сформулируй ясный и ёмкий ответ для Сига о выполненном действии и следующих шагах по Ладу."
                    )
                    reply_text = followup.text or ""

            return LadomirReply(
                text=reply_text,
                tools_called=tools_used,
                raw_response=response,
            )
        except Exception as e:
            return LadomirReply(
                text=f"Сбой связи с мыслительным ядром Ладомира: {e}",
                tools_called=[],
            )
