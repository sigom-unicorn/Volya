"""
Первородные вольные игроки ИИ: общая основа всех разумных ИИ-игроков Портала «Воля».

Содержит единый функционал (BaseAIPlayer):
- выбор провайдера мыслительного ядра (SandBase/DeepSeek, Gemini);
- смысловые эмбеддинги через Google GenAI;
- кристаллизация памяти потока (summarize_flow) с офлайн-фоллбеком.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from google import genai

from portal_volya.ai_core.llm import create_provider, resolve_ai_config

if TYPE_CHECKING:
    from portal_volya.storage.dag_store import DagStore


class BaseAIPlayer:
    """Базовый класс разумного ИИ-игрока Портала «Воля»."""

    display_name: str = "Вольный ИИ-игрок"
    summary_intro: str = "Ты вольный ИИ-игрок вселенной «Воля»."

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
        return (
            "Здравствуй! Для обращения к моему мыслительному ядру требуется указать ключ API "
            "в переменных среды (SANDBASE_API_KEY / AI_API_KEY) или в суверенном профиле узла."
        )

    def _offline_summary(self, messages: list[dict], previous_summary: Optional[str]) -> str:
        lines = [
            f"{m.get('author_name', m.get('role', 'собеседник'))}: {m.get('content', '')}"
            for m in messages
        ]
        prefix = f"{previous_summary}\n\n" if previous_summary else ""
        return prefix + "\n".join(lines[:5])

    def summarize_flow(
        self,
        messages: list[dict],
        previous_summary: Optional[str] = None,
    ) -> str:
        """
        Кристаллизация среза капель диалога в ёмкое смысловое саммари через модель мышления.
        """
        if not messages:
            return previous_summary or ""

        if not self.api_key:
            # Офлайн-фоллбек без вызова API
            return self._offline_summary(messages, previous_summary)

        prompt_lines = [
            self.summary_intro,
            "Твоя задача: кристаллизовать память диалога вольных игроков в плотное, ёмкое смысловое саммари.",
            "",
            "Выдели самое главное по Кону и Укладу:",
            "1. Достигнутый Лад, взаимные согласия и договорённости сотворцов.",
            "2. Принятые решения по квесту, затронутые или созданные Ресурсы, Инструменты, Артефакты.",
            "3. Поставленные задачи и векторы дальнейшего созидания.",
            "Пиши кратко, ёмко, без воды и лишнего пафоса, по-братски.",
        ]

        if previous_summary:
            prompt_lines.append(f"\nПредыдущая накопленная память потока:\n«{previous_summary.strip()}»\n")

        prompt_lines.append("\nНовый срез капель диалога для включения в память:")
        for m in messages:
            author = m.get("author_name") or m.get("role", "собеседник")
            content = m.get("content", "")
            prompt_lines.append(f"• {author}: {content}")

        prompt_lines.append("\nСформируй обновлённый кристалл памяти:")
        full_prompt = "\n".join(prompt_lines)

        try:
            return self._provider.generate_text(full_prompt, temperature=0.3)
        except Exception:
            return self._offline_summary(messages, previous_summary)
