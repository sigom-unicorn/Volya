"""
Тесты для Потоков квестов (QuestFlow), капель (FlowDrop) и доступа по ролям квеста.
"""

import gc
import tempfile
from unittest.mock import patch

from portal_volya.core.models import DropKind, QuestFlow
from portal_volya.eira import EiraReply
from portal_volya.node import VolyaNode


def test_quest_flow_storage_and_node_drop_operations():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        store = node.dag_store

        # Локальный игрок входит в квест «Воля» как вольный игрок
        node.register_me(created_at="2026-11-11T12:00:00Z")
        store.assign_player_role(
            node.identity.pubkey,
            "quest-volya-root",
            "Вольный игрок",
            assigned_at="2026-11-11T12:00:00Z",
        )

        # 1. Изначально потоков у квеста «Воля» нет
        assert len(store.get_quest_flows("quest-volya-root")) == 0

        # 2. Прямая запись и чтение QuestFlow (поток открыт всем игрокам квеста)
        new_flow = QuestFlow(
            id="flow-test-1",
            quest_id="quest-volya-root",
            title="Поток о ладах",
            initiator_pubkey="initiator123",
            created_at="2026-11-11T12:00:00Z",
            updated_at="2026-11-11T12:00:00Z",
        )
        store.put_quest_flow(new_flow)

        loaded = store.get_quest_flow("flow-test-1")
        assert loaded is not None
        assert loaded.title == "Поток о ладах"
        assert len(store.get_quest_flows("quest-volya-root")) == 1

        # 3. Игроки квеста: Эйра всегда первая
        players = node.get_quest_players("quest-volya-root")
        assert len(players) >= 1
        assert players[0].username == "Эйра"

        # 4. Создание потока квеста (без выбора участников)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Поток о совести",
        )
        assert flow.id.startswith("flow-")
        assert flow.title == "Поток о совести"

        # 5. Отправка капли в поток и отклик Эйры (офлайн-мок)
        mock_reply = EiraReply(text="Лад — это согласие по душе каждого участника.", tools_called=[])
        with patch.object(node.eira, "generate_reply", return_value=mock_reply):
            user_drop, eira_drop = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@эйра, здравствуй! Каковы лады нашего потока?",
                kind=DropKind.TEXT,
            )
        assert user_drop is not None
        assert user_drop.content == "@эйра, здравствуй! Каковы лады нашего потока?"
        assert user_drop.author_pubkey == node.identity.pubkey
        assert eira_drop is not None
        assert eira_drop.author_name == "Эйра"

        # 6. Извлечение доступных капель потока игроком квеста
        drops = node.get_accessible_drops(flow.id)
        assert len(drops) == 2
        assert drops[0].author_name == node.identity.username
        assert drops[1].author_name == "Эйра"

        node.close()
        del node
        gc.collect()
