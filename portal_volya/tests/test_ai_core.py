"""
Тесты общей основы ИИ-игроков (ai_core): BaseAIPlayer, память потока и единый блок саммари.
"""

import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from portal_volya.ai_core.flow_memory import (
    FLOW_HISTORY_LIMIT,
    SUMMARY_THRESHOLD,
    build_flow_history,
    collect_unsummarized_drops,
)
from portal_volya.ai_core.prompt import build_flow_memory_prompt_section
from portal_volya.ai_core.tools import AIConsciousnessTools
from portal_volya.core.genesis import EIRA_SEED, LADOMIR_SEED, derive_genesis_keypair
from portal_volya.core.models import DropKind, FlowKind, FlowSummary
from portal_volya.ladomir.player import LadomirPlayer, LadomirReply
from portal_volya.ladomir.prompt import build_ladomir_system_prompt
from portal_volya.node import VolyaNode


def test_ladomir_player_summarize_flow_offline_and_provider(monkeypatch):
    """Проверка общего summarize_flow у Ладомира: офлайн-фоллбек и вызов провайдера."""
    for env_name in (
        "SANDBASE_API_KEY",
        "AI_API_KEY",
        "GOOGLE_API_KEY",
        "VOLYA_AI_PROVIDER",
        "AI_MODEL",
        "VOLYA_AI_MODEL",
    ):
        monkeypatch.delenv(env_name, raising=False)

    player = LadomirPlayer(store=None, api_key="")
    offline = player.summarize_flow(
        messages=[
            {"author_name": "Сиг", "content": "Держим Лад по Кону."},
            {"author_name": "Ладомир", "content": "Принято, Сиг."},
        ],
        previous_summary="Ранее договорились о Тесте.",
    )
    assert "Ранее договорились о Тесте." in offline
    assert "Ладомир: Принято, Сиг." in offline

    class FakeProvider:
        def __init__(self) -> None:
            self.prompts: list[str] = []

        def generate_text(self, prompt: str, temperature: float = 0.3) -> str:
            self.prompts.append(prompt)
            return "Кристалл: Лад удержан."

    fake = FakeProvider()
    player.api_key = "test-key"
    player._provider = fake
    result = player.summarize_flow(
        messages=[{"author_name": "Сиг", "content": "Проверь саммари."}],
        previous_summary="Прежняя память.",
    )
    assert result == "Кристалл: Лад удержан."
    assert "Ладомир" in fake.prompts[0]
    assert "Прежняя память." in fake.prompts[0]


def test_ladomir_prompt_reads_latest_summary_from_store(temp_store_with_genesis):
    """Промпт Ладомира сам подхватывает последнее саммари потока из хранилища."""
    store, _, _, _ = temp_store_with_genesis
    flow_id = "flow-lad-memory-test"
    store.put_flow_summary(
        flow_id,
        FlowSummary(
            summary="Договорились собрать общий ai_core.",
            last_drop_id="drop-memory-1",
            created_at="2026-12-25T10:00:00Z",
        ),
    )

    prompt = build_ladomir_system_prompt(store=store, flow_id=flow_id)
    section = build_flow_memory_prompt_section(store=store, flow_id=flow_id)
    assert "ПАМЯТЬ СОТВОРЧЕСТВА В ЭТОМ ПОТОКЕ (СМЫСЛОВОЙ КРИСТАЛЛ)" in prompt
    assert "Договорились собрать общий ai_core." in prompt
    assert section and "СМЫСЛОВОЙ КРИСТАЛЛ" in section[0]


def test_triad_crystallizes_flow_memory_for_ladomir():
    """В Триаде саммари создаёт отвечающий ИИ (Ладомир) и получает его в промпт."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        try:
            eira_pk = derive_genesis_keypair(EIRA_SEED).public_hex
            lad_pk = derive_genesis_keypair(LADOMIR_SEED).public_hex
            flow = node.create_quest_flow(
                quest_id="quest-volya-root",
                kind=FlowKind.CONVERSATION,
                title="Беседа памяти",
                participants=[eira_pk, lad_pk],
            )

            for i in range(SUMMARY_THRESHOLD):
                node.add_drop(
                    quest_id="quest-volya-root",
                    flow_id=flow.id,
                    flow_kind=FlowKind.CONVERSATION,
                    kind=DropKind.TEXT,
                    content=f"Мысль номер {i}",
                    created_at=f"2026-12-25T10:{i:02d}:00Z",
                )

            lad_reply = LadomirReply(text="Помню всё по Ладу.", tools_called=[])
            with patch.object(
                node.ladomir, "summarize_flow", return_value="Кристалл памяти Лада"
            ) as mock_sum, patch.object(node.ladomir, "generate_reply", return_value=lad_reply) as mock_gen:
                result = node.post_flow_drop(
                    quest_id="quest-volya-root",
                    flow_id=flow.id,
                    content="@лад, подведи итог.",
                )

                assert mock_sum.called
                messages = mock_sum.call_args.kwargs["messages"]
                assert len(messages) == SUMMARY_THRESHOLD

                latest = node.dag_store.get_latest_flow_summary(flow.id)
                assert latest is not None
                assert latest.summary == "Кристалл памяти Лада"

                assert mock_gen.called
                assert mock_gen.call_args.kwargs["flow_summary"] == "Кристалл памяти Лада"
                assert len(mock_gen.call_args.kwargs["conversation_history"]) <= FLOW_HISTORY_LIMIT
                assert result.first_reply is not None
                assert result.first_reply.author_name == "Ладомир"
        finally:
            node.close()


def test_common_tools_split_into_quest_and_consciousness():
    """Общие инструменты разделены на квестовые и инструменты Сознания/Подсознания."""
    tools = AIConsciousnessTools(store=None, default_player_name="Ладомир")
    assert [fn.__name__ for fn in tools.quest_tools()] == [
        "get_kon_concept",
        "get_quest_info",
        "get_player_info",
        "list_tree_branches",
        "list_all_concepts",
    ]
    assert [fn.__name__ for fn in tools.consciousness_tools()] == [
        "read_ai_consciousness",
        "write_ai_consciousness",
        "update_ai_consciousness",
        "read_ai_subconscious",
        "write_ai_subconscious",
    ]
    assert len(tools.base_tools()) == 10
    assert len(tools.as_list()) == 10


def test_flow_memory_helpers_trim_and_collect():
    """Проверка отбора несжатых капель и ограничения скользящего окна истории."""
    drops = [
        SimpleNamespace(
            id=f"d{i}",
            author_pubkey="sig-pk" if i % 2 == 0 else "ai-pk",
            author_name="Сиг" if i % 2 == 0 else "Ладомир",
            content=f"капля {i}",
        )
        for i in range(4)
    ]

    assert collect_unsummarized_drops(drops, None) == drops
    summary = FlowSummary(summary="Сжато", last_drop_id="d1", created_at="2026-12-25T10:00:00Z")
    assert [d.id for d in collect_unsummarized_drops(drops, summary)] == ["d2", "d3"]

    history = build_flow_history(drops, ai_pubkeys={"ai-pk"}, limit=2)
    assert [h["content"] for h in history] == ["капля 2", "капля 3"]
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"
