"""
Тесты для Потоков квестов (QuestFlow), капель (FlowDrop) и участников.
"""

import gc
import tempfile
from unittest.mock import patch

from portal_volya.core.models import FlowKind, DropKind, QuestFlow
from portal_volya.eira import EiraReply
from portal_volya.node import VolyaNode


def test_quest_flow_storage_and_node_drop_operations():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        store = node.dag_store

        # 1. Изначально потоков у квеста «Воля» нет
        assert len(store.get_quest_flows("quest-volya-root")) == 0

        # 2. Прямая запись и чтение QuestFlow
        new_flow = QuestFlow(
            id="flow-test-dialogue-1",
            quest_id="quest-volya-root",
            kind=FlowKind.DIALOGUE,
            title="Диалог с Эйрой о ладах",
            initiator_pubkey="initiator123",
            participants=["initiator123", "eira_pk"],
            created_at="2026-11-11T12:00:00Z",
            updated_at="2026-11-11T12:00:00Z",
        )
        store.put_quest_flow(new_flow)

        loaded = store.get_quest_flow("flow-test-dialogue-1")
        assert loaded is not None
        assert loaded.title == "Диалог с Эйрой о ладах"
        assert loaded.kind == FlowKind.DIALOGUE
        assert len(store.get_quest_flows("quest-volya-root")) == 1

        # 3. Игроки квеста: Эйра всегда первая
        players = node.get_quest_players("quest-volya-root")
        assert len(players) >= 1
        assert players[0].username == "Эйра"
        eira_pk = players[0].pubkey

        # 4. Создание диалога с Эйрой
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            kind=FlowKind.DIALOGUE,
            title="Диалог о совести",
            participants=[eira_pk],
        )
        assert flow.id.startswith("flow-")
        assert flow.title == "Диалог о совести"
        assert flow.kind == FlowKind.DIALOGUE

        # 5. Отправка капли в поток и отклик Эйры (офлайн-мок)
        mock_reply = EiraReply(text="Лад — это согласие по душе каждого участника.", tools_called=[])
        with patch.object(node.eira, "generate_reply", return_value=mock_reply):
            user_drop, eira_drop = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="Здравствуй, Эйра! Каковы лады нашего диалога?",
                kind=DropKind.TEXT,
            )
        assert user_drop is not None
        assert user_drop.content == "Здравствуй, Эйра! Каковы лады нашего диалога?"
        assert user_drop.author_pubkey == node.identity.pubkey
        assert eira_drop is not None
        assert eira_drop.author_name == "Эйра"

        # 6. Извлечение доступных капель потока
        drops = node.get_accessible_drops(flow.id)
        assert len(drops) == 2
        assert drops[0].author_name == node.identity.username
        assert drops[1].author_name == "Эйра"

        node.close()
        del node
        gc.collect()
