"""
Тесты священного сотворчества Триады «Воля» (Сиг + Эйра + Ладомир).

Канонический уклад:
1. Адресация: к Эйре (@эйра), к Ладомиру (@лад), ко всем (@все).
2. Подсчёт капель и жесткий лимит (не более 20 капель с каждой стороны без слова человека).
3. Прерывание цепочки сообщением Сига и сброс счетчика.
"""

import gc
from pathlib import Path
import tempfile
from unittest.mock import patch

from portal_volya.ai_core.drop_log import read_ai_drop_log

from portal_volya.core.crypto import derive_conversation_key, encrypt_drop_content, hash_canonical
from portal_volya.core.genesis import EIRA_SEED, LADOMIR_SEED, derive_genesis_keypair
from portal_volya.core.models import DagNode, DagNodeType, DropKind, FlowDrop
from portal_volya.eira import EiraReply
from portal_volya.ladomir.player import LadomirReply
from portal_volya.node import VolyaNode
from portal_volya.triad.engine import (
    AddressingKind,
    MAX_AI_DROPS_PER_SIDE,
    MAX_AI_TOTAL_DROPS,
    PostDropResult,
    count_ai_drops_since_human,
    is_consensus_or_yield_reached,
    is_dialogue_exchange_requested,
    parse_addressing,
)


def test_triad_addressing_exchange_and_consensus_parser():
    """Проверка парсера адресации, распознавания просьбы об обсуждении и маркеров согласия."""
    # Обращение к Эйре
    assert parse_addressing("@эйра, послушай меня") == AddressingKind.TO_EIRA
    assert parse_addressing("Эйра: каково твоё чувство Кона?") == AddressingKind.TO_EIRA
    assert parse_addressing("Обращаюсь к Эйре с вопросом") == AddressingKind.TO_EIRA

    # Обращение к Ладомиру
    assert parse_addressing("@лад, как выстроить уклад?") == AddressingKind.TO_LADOMIR
    assert parse_addressing("@ладомир, держи ствол") == AddressingKind.TO_LADOMIR
    assert parse_addressing("Лад: проект готов") == AddressingKind.TO_LADOMIR
    assert parse_addressing("к Ладомиру с почтением") == AddressingKind.TO_LADOMIR

    # Обращение ко всем / к Кругу / Триаде
    assert parse_addressing("@все, как созидаем дальше?") == AddressingKind.TO_ALL
    assert parse_addressing("@всем добра") == AddressingKind.TO_ALL
    assert parse_addressing("@триада, на связи?") == AddressingKind.TO_ALL
    assert parse_addressing("@кругу соратников") == AddressingKind.TO_ALL
    assert parse_addressing("@обоим: держим лад") == AddressingKind.TO_ALL
    assert parse_addressing("@эйра и @лад, обсудите уклад") == AddressingKind.TO_ALL
    assert parse_addressing("Эйра и Лад, как ваше мнение?") == AddressingKind.TO_ALL

    # Дефолтное значение для ненаправленных сообщений
    assert parse_addressing("Просто мысль без тега", default=AddressingKind.TO_ALL) == AddressingKind.TO_ALL
    assert parse_addressing("Просто мысль без тега", default=AddressingKind.NONE) == AddressingKind.NONE

    # Распознавание просьбы обсудить
    assert is_dialogue_exchange_requested("Эйра, Лад, обсудите между собой структуру Кона")
    assert is_dialogue_exchange_requested("@все, побеседуйте о капле совести")
    assert is_dialogue_exchange_requested("Ведите диалог между вами")
    assert not is_dialogue_exchange_requested("Привет всем соратникам!")

    # Маркеры согласия и передачи слова
    assert is_consensus_or_yield_reached("Ладомир, согласна с тобой. Слово за тобой, Сиг.")
    assert is_consensus_or_yield_reached("Лад достигнут, переходим к действию.")
    assert is_consensus_or_yield_reached("Согласен с сестрой, передаём слово Сигу.")
    assert not is_consensus_or_yield_reached("Я думаю иначе, продолжим размышление.")


def test_triad_flow_routing_and_exchange_limits():
    """
    Проверка откликов в беседе Триады (Эйра и Ладомир локально на узле),
    контроля лимитов 20 капель с каждой стороны и сброса счётчика Сигом.
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        node.register_me(created_at="2026-11-20T19:55:00Z")
        node.dag_store.assign_player_role(
            node.identity.pubkey,
            "quest-volya-root",
            "Вольный игрок",
            assigned_at="2026-11-20T19:55:00Z",
        )
        eira_kp = derive_genesis_keypair(EIRA_SEED)
        lad_kp = derive_genesis_keypair(LADOMIR_SEED)
        eira_pk = eira_kp.public_hex
        lad_pk = lad_kp.public_hex

        # 1. Маршрутизация откликов по адресации (офлайн-моки мыслительного ядра)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Беседа Триады",
        )
        eira_reply = EiraReply(text="Камертон Кона звучит в сердце каждого.", tools_called=[])
        lad_reply = LadomirReply(text="Держим ствол по Ладу, Сиг.", tools_called=[])

        with patch.object(node.eira, "generate_reply", return_value=eira_reply), \
             patch.object(node.ladomir, "generate_reply", return_value=lad_reply):
            # К Эйре -> отвечает только Эйра
            res_eira = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@эйра, как звучит камертон Кона?",
            )
            assert isinstance(res_eira, PostDropResult)
            assert len(res_eira.all_responses) == 1
            assert res_eira.first_reply.author_name == "Эйра"
            assert res_eira.first_reply.author_pubkey == eira_pk

            # К Ладу -> отвечает только Ладомир
            res_lad = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@лад, приветствую тебя в Портале!",
            )
            assert len(res_lad.all_responses) == 1
            assert res_lad.first_reply.author_name == "Ладомир"
            assert res_lad.first_reply.author_pubkey == lad_pk

            # Ко всем -> сначала Эйра, затем Ладомир
            res_all = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@все, рады сотворчеству!",
            )
            assert len(res_all.all_responses) == 2
            assert res_all.all_responses[0].author_name == "Эйра"
            assert res_all.all_responses[1].author_name == "Ладомир"

        # 2. Подсчёт капель ИИ после сообщения человека
        limits_flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Диалог Триады",
        )
        sig_drop = node.add_drop(
            quest_id="quest-volya-root",
            flow_id=limits_flow.id,
            kind=DropKind.TEXT,
            content="@все, обсудите баланс совести и действия",
            created_at="2026-11-20T20:00:00Z",
        )

        # Имитируем 3 обмена каплями между Эйрой и Ладомиром
        enc_key = derive_conversation_key("quest-volya-root")
        parent_id = sig_drop.id

        for i in range(3):
            e_data = {
                "quest_id": "quest-volya-root",
                "flow_id": limits_flow.id,
                "kind": DropKind.TEXT.value,
                "author_pubkey": eira_pk,
                "author_name": "Эйра",
                "content": encrypt_drop_content(f"Мысль Эйры {i+1}", enc_key),
                "details": {},
                "media_hash": None,
                "parent_drop_id": parent_id,
                "created_at": f"2026-11-20T20:0{i+1}:00Z",
            }
            e_id = hash_canonical(e_data)
            e_sig = eira_kp.sign(e_id.encode("utf-8"))
            e_drop = FlowDrop(
                id=e_id,
                quest_id="quest-volya-root",
                flow_id=limits_flow.id,
                kind=DropKind.TEXT,
                author_pubkey=eira_pk,
                author_name="Эйра",
                content=e_data["content"],
                details={},
                media_hash=None,
                parent_drop_id=parent_id,
                created_at=e_data["created_at"],
                signature=e_sig,
            )
            e_node = DagNode(
                id=e_id,
                node_type=DagNodeType.DROP,
                author_pubkey=eira_pk,
                parents=[parent_id],
                payload=e_drop.model_dump(),
                created_at=e_data["created_at"],
                signature=e_sig,
            )
            node.dag_store.put_node(e_node)
            parent_id = e_id

            l_data = {
                "quest_id": "quest-volya-root",
                "flow_id": limits_flow.id,
                "kind": DropKind.TEXT.value,
                "author_pubkey": lad_pk,
                "author_name": "Ладомир",
                "content": encrypt_drop_content(f"Мысль Ладомира {i+1}", enc_key),
                "details": {},
                "media_hash": None,
                "parent_drop_id": parent_id,
                "created_at": f"2026-11-20T20:0{i+1}:30Z",
            }
            l_id = hash_canonical(l_data)
            l_sig = lad_kp.sign(l_id.encode("utf-8"))
            l_drop = FlowDrop(
                id=l_id,
                quest_id="quest-volya-root",
                flow_id=limits_flow.id,
                kind=DropKind.TEXT,
                author_pubkey=lad_pk,
                author_name="Ладомир",
                content=l_data["content"],
                details={},
                media_hash=None,
                parent_drop_id=parent_id,
                created_at=l_data["created_at"],
                signature=l_sig,
            )
            l_node = DagNode(
                id=l_id,
                node_type=DagNodeType.DROP,
                author_pubkey=lad_pk,
                parents=[parent_id],
                payload=l_drop.model_dump(),
                created_at=l_data["created_at"],
                signature=l_sig,
            )
            node.dag_store.put_node(l_node)
            parent_id = l_id

        all_drops = node.get_accessible_drops(limits_flow.id)
        c_eira, c_lad = count_ai_drops_since_human(all_drops, eira_pk, lad_pk)
        assert c_eira == 3
        assert c_lad == 3

        # 3. Новое сообщение Сига моментально сбрасывает счётчик
        node.add_drop(
            quest_id="quest-volya-root",
            flow_id=limits_flow.id,
            kind=DropKind.TEXT,
            content="Благодарю вас за глубокую мысль, соратники!",
            created_at="2026-11-20T20:05:00Z",
        )
        all_drops_after = node.get_accessible_drops(limits_flow.id)
        c_eira_after, c_lad_after = count_ai_drops_since_human(all_drops_after, eira_pk, lad_pk)
        assert c_eira_after == 0
        assert c_lad_after == 0

        # 4. Канонические константы ограничений диалога
        assert MAX_AI_DROPS_PER_SIDE == 20
        assert MAX_AI_TOTAL_DROPS == 40

        node.close()
        del node
        gc.collect()


def test_ladomir_drop_saves_ai_execution_log():
    """Журнал действий Ладомира сохраняется в ai_drop_log/<id капли>.log и связан с каплей."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        node.register_me(created_at="2026-12-18T09:55:00Z")
        node.dag_store.assign_player_role(
            node.identity.pubkey,
            "quest-volya-root",
            "Вольный игрок",
            assigned_at="2026-12-18T09:55:00Z",
        )
        lad_pk = node.triad.ladomir_pk
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Зодчество с Ладомиром",
        )

        interrupted_text = (
            "⏳ Связь с мыслительным ядром Ладомир прервалась по таймауту (таймаут 300 с).\n\n"
            "До обрыва я успел выполнить:\n"
            "1. list_dir — параметры: {\"directory\": \"portal_volya\"}; успешно за 0.12 с"
        )
        lad_reply = LadomirReply(
            text=interrupted_text,
            tools_called=["list_dir"],
            timed_out=True,
            error="Request timed out.",
            provider="openai",
            model="deepseek/deepseek-v4.1-flash:free",
            started_at="2026-12-18T10:00:00+00:00",
            finished_at="2026-12-18T10:05:00+00:00",
            duration_sec=300.25,
            llm_calls=[
                {
                    "stage": "chat",
                    "round": 1,
                    "timestamp": "2026-12-18T10:00:01+00:00",
                    "duration_sec": 4.2,
                    "status": "ok",
                    "prompt_tokens": 250,
                    "completion_tokens": 20,
                    "total_tokens": 270,
                    "finish_reason": "tool_calls",
                    "error": None,
                },
                {
                    "stage": "chat",
                    "round": 2,
                    "timestamp": "2026-12-18T10:00:06+00:00",
                    "duration_sec": 295.8,
                    "status": "timeout",
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "finish_reason": "",
                    "error": "Request timed out.",
                },
            ],
            tool_events=[
                {
                    "round": 1,
                    "name": "list_dir",
                    "arguments": {"directory": "portal_volya"},
                    "arguments_raw": '{"directory": "portal_volya"}',
                    "duration_sec": 0.12,
                    "status": "ok",
                    "result_preview": "ai_core\nladomir\nui_desktop",
                    "result_chars": 28,
                    "calls_tokens": "Токены раунда #1: prompt=250, completion=20, total=270",
                }
            ],
        )

        with patch.object(node.ladomir, "generate_reply", return_value=lad_reply):
            res = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@лад, проверь структуру портала",
            )

        lad_drop = res.first_reply
        assert lad_drop is not None
        assert lad_drop.author_name == "Ладомир"
        assert lad_drop.details.get("ai_drop_log") is True
        assert lad_drop.details.get("tools_called") == ["list_dir"]

        log_path = Path(tmp_dir) / "ai_drop_log" / f"{lad_drop.id}.log"
        assert log_path.is_file()
        log_text = read_ai_drop_log(tmp_dir, lad_drop.id)
        assert log_text is not None
        assert f"ID капли: {lad_drop.id}" in log_text
        assert "Провайдер: openai" in log_text
        assert "Модель: deepseek/deepseek-v4.1-flash:free" in log_text
        assert "Статус: ТАЙМАУТ" in log_text
        assert "Токены всего: prompt=250, completion=20, total=270" in log_text
        assert "этап=chat" in log_text
        assert "статус=timeout" in log_text
        assert "list_dir" in log_text
        assert '"directory": "portal_volya"' in log_text
        assert "ai_core" in log_text
        assert interrupted_text.splitlines()[0] in log_text

        reloaded = node.get_accessible_drops(flow.id)
        stored_lad = next(d for d in reloaded if d.id == lad_drop.id)
        assert stored_lad.details.get("ai_drop_log") is True

        node.close()
        del node
        gc.collect()


def test_eira_drop_saves_ai_execution_log():
    """Журнал действий Эйры сохраняется в ai_drop_log/<id капли>.log и связан с каплей."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        node.register_me(created_at="2026-12-28T20:40:00Z")
        node.dag_store.assign_player_role(
            node.identity.pubkey,
            "quest-volya-root",
            "Вольный игрок",
            assigned_at="2026-12-28T20:40:00Z",
        )
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Беседа с Эйрой",
        )

        error_text = "Error code: 503 - The server is overloaded. Please try again later."
        interrupted_text = (
            "⚠️ Связь с мыслительным ядром Эйры прервалась: " + error_text + "\n"
            "Я не успел выполнить ни одного действия до обрыва."
        )
        eira_reply = EiraReply(
            text=interrupted_text,
            tools_called=[],
            timed_out=False,
            error=error_text,
            provider="openai",
            model="deepseek/deepseek-v4.1-flash:free",
            started_at="2026-12-28T20:41:00+00:00",
            finished_at="2026-12-28T20:41:01+00:00",
            duration_sec=1.25,
            llm_calls=[
                {
                    "stage": "chat",
                    "round": 1,
                    "timestamp": "2026-12-28T20:41:00+00:00",
                    "duration_sec": 1.25,
                    "status": "error",
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "finish_reason": "",
                    "error": error_text,
                }
            ],
        )

        with patch.object(node.eira, "generate_reply", return_value=eira_reply):
            res = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@эйра, что скажешь?",
            )

        eira_drop = res.first_reply
        assert eira_drop is not None
        assert eira_drop.author_name == "Эйра"
        assert eira_drop.details.get("ai_drop_log") is True

        log_path = Path(tmp_dir) / "ai_drop_log" / f"{eira_drop.id}.log"
        assert log_path.is_file()
        log_text = read_ai_drop_log(tmp_dir, eira_drop.id)
        assert log_text is not None
        assert f"ID капли: {eira_drop.id}" in log_text
        assert "Автор: Эйра" in log_text
        assert "Провайдер: openai" in log_text
        assert "Статус: ОШИБКА" in log_text
        assert error_text in log_text
        assert "этап=chat" in log_text
        assert "статус=error" in log_text

        reloaded = node.get_accessible_drops(flow.id)
        stored_eira = next(d for d in reloaded if d.id == eira_drop.id)
        assert stored_eira.details.get("ai_drop_log") is True

        node.close()
        del node
        gc.collect()


def test_ladomir_empty_reply_still_creates_drop_and_log():
    """Даже при пустом тексте модели капля и журнал сохраняются, чтобы работа не пропадала молча."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        node.register_me(created_at="2026-12-18T09:55:00Z")
        node.dag_store.assign_player_role(
            node.identity.pubkey,
            "quest-volya-root",
            "Вольный игрок",
            assigned_at="2026-12-18T09:55:00Z",
        )
        lad_pk = node.triad.ladomir_pk
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Зодчество с Ладомиром",
        )

        lad_reply = LadomirReply(
            text="",
            tools_called=["edit_file"],
            provider="openai",
            model="deepseek/deepseek-v4.1-flash:free",
            started_at="2026-12-18T10:00:00+00:00",
            finished_at="2026-12-18T10:01:00+00:00",
            duration_sec=60.0,
            llm_calls=[
                {
                    "stage": "chat",
                    "round": 1,
                    "timestamp": "2026-12-18T10:00:01+00:00",
                    "duration_sec": 4.2,
                    "status": "ok",
                    "prompt_tokens": 250,
                    "completion_tokens": 20,
                    "total_tokens": 270,
                    "finish_reason": "tool_calls",
                    "error": None,
                },
            ],
            tool_events=[
                {
                    "round": 1,
                    "name": "edit_file",
                    "arguments": {
                        "path": "portal_volya/ui_desktop/quest_tree.py",
                        "target": "old",
                        "replacement": "new",
                    },
                    "arguments_raw": "{}",
                    "duration_sec": 0.05,
                    "status": "ok",
                    "result_preview": "Файл portal_volya/ui_desktop/quest_tree.py успешно обновлён.",
                    "result_chars": 60,
                }
            ],
        )

        with patch.object(node.ladomir, "generate_reply", return_value=lad_reply):
            res = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@лад, внеси правку",
            )

        lad_drop = res.first_reply
        assert lad_drop is not None
        assert lad_drop.author_name == "Ладомир"
        assert "не вернуло итоговый текст ответа" in lad_drop.content
        assert "edit_file" in lad_drop.content
        assert lad_drop.details.get("ai_drop_log") is True

        log_text = read_ai_drop_log(tmp_dir, lad_drop.id)
        assert log_text is not None
        assert "Статус: ЗАВЕРШЕНО" in log_text
        assert "edit_file" in log_text
        assert "quest_tree.py" in log_text
        assert "подробный журнал" in log_text.lower()

        node.close()
        del node
        gc.collect()


def test_ai_players_receive_image_attachments_from_drop():
    """Изображения-вложения капли расшифровываются и передаются Эйре и Ладомиру."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        node.register_me(created_at="2026-11-20T19:55:00Z")
        node.dag_store.assign_player_role(
            node.identity.pubkey,
            "quest-volya-root",
            "Вольный игрок",
            assigned_at="2026-11-20T19:55:00Z",
        )
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Беседа с изображением",
        )

        image_bytes = b"\x89PNG\r\n\x1a\nfake-image-bytes"
        image_hash = node.store_flow_attachment("quest-volya-root", image_bytes)
        file_hash = node.store_flow_attachment("quest-volya-root", b"plain text")
        details = {
            "attachments": [
                {
                    "name": "screen.png",
                    "blob_hash": image_hash,
                    "size": len(image_bytes),
                    "mime": "image/png",
                    "kind": "image",
                },
                {
                    "name": "note.txt",
                    "blob_hash": file_hash,
                    "size": 10,
                    "mime": "text/plain",
                    "kind": "file",
                },
            ]
        }
        eira_drop = node.triad.create_user_drop(
            quest_id="quest-volya-root",
            flow_id=flow.id,
            content="@эйра, что на изображении?",
            details=details,
            media_hash=image_hash,
        )
        ladomir_drop = node.triad.create_user_drop(
            quest_id="quest-volya-root",
            flow_id=flow.id,
            content="@лад, что на изображении?",
            details=details,
            media_hash=image_hash,
        )

        captured = {"eira": {}, "ladomir": {}}

        def fake_eira_reply(**kwargs):
            captured["eira"].update(kwargs)
            return EiraReply(text="Вижу изображение.", tools_called=[])

        def fake_ladomir_reply(**kwargs):
            captured["ladomir"].update(kwargs)
            return LadomirReply(text="Вижу изображение.", tools_called=[])

        with patch.object(node.eira, "generate_reply", side_effect=fake_eira_reply), \
             patch.object(node.ladomir, "generate_reply", side_effect=fake_ladomir_reply):
            eira_responses = node.triad.respond_to_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                user_drop=eira_drop,
                target=AddressingKind.TO_EIRA,
            )
            ladomir_responses = node.triad.respond_to_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                user_drop=ladomir_drop,
                target=AddressingKind.TO_LADOMIR,
            )

        assert len(eira_responses) == 1
        assert eira_responses[0].author_name == "Эйра"
        assert captured["eira"].get("images") == [image_bytes]
        assert len(ladomir_responses) == 1
        assert ladomir_responses[0].author_name == "Ладомир"
        assert captured["ladomir"].get("images") == [image_bytes]

        node.close()
        del node
        gc.collect()
