"""
Тесты интерактивного UI выбора, создания и отображения Потоков сотворчества.
"""

import gc
import tempfile
from unittest.mock import patch

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from portal_volya.core.models import DropKind, QuestFlow
from portal_volya.node import VolyaNode
from portal_volya.triad.engine import AddressingKind
from portal_volya.ui_desktop.flow_stream_view import LivingFlowStreamMixin
from portal_volya.ui_desktop.quest_tree import QuestTreeHUD


def _join_root_quest(node: VolyaNode, stamp: str = "2026-11-11T12:00:00Z") -> None:
    """Регистрация локального игрока и вход в корневой квест «Воля» по роли."""
    node.register_me(created_at=stamp)
    node.dag_store.assign_player_role(
        node.identity.pubkey,
        "quest-volya-root",
        "Вольный игрок",
        assigned_at=stamp,
    )


def test_quest_tree_dual_arc_flow_menu(qapp):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        hud = QuestTreeHUD(node)
        hud.resize(1200, 800)
        hud.show()

        # Выбираем квест «Воля»
        hud.has_selected_quest = True
        hud.set_active_quest("quest-volya-root")

        # 1. Наведение на выбранный квест -> раскрывается главный серп квеста с 2 кнопками
        pt_quest = QPointF(264.0, 72.0)
        move_ev1 = QMouseEvent(QMouseEvent.Type.MouseMove, pt_quest, Qt.NoButton, Qt.NoButton, Qt.NoModifier)
        hud.mouseMoveEvent(move_ev1)
        assert hud._flow_menu_mode == "both"

        # 2. Клик по правой круглой кнопке (Просмотр потоков) -> раскрывается ветвь списка потоков
        pt_view_btn = QPointF(310.0, 72.0)
        hud._handle_flow_mouse_move(pt_view_btn)
        click_view_ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, pt_view_btn, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(click_view_ev)
        assert hud._flow_view_active is True
        assert hud._flow_menu_mode == "select"

        # 3. Повторный клик по кнопке просмотра -> ветвь просмотра закрывается
        hud._handle_flow_mouse_move(pt_view_btn)
        hud.mousePressEvent(click_view_ev)
        assert hud._flow_view_active is False
        assert hud._flow_menu_mode == "both"

        # 4. Клик по нижней 6-конечной звезде -> сразу раскрывается ветвь создания с полем ввода названия
        pt_create_btn = QPointF(264.0, 118.0)
        hud._handle_flow_mouse_move(pt_create_btn)
        click_create_ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, pt_create_btn, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(click_create_ev)
        assert hud._flow_create_active is True
        assert hud._flow_menu_mode == "create"
        assert hud._create_step == "title"
        assert hud.flow_title_input.isVisible() is True

        # 5. Проверка отмены сотворения: повторный клик по звезде закрывает ветвь
        hud._handle_flow_mouse_move(pt_create_btn)
        hud.mousePressEvent(click_create_ev)
        assert hud._flow_create_active is False
        assert hud._create_step == "idle"
        assert hud.flow_title_input.isVisible() is False
        assert hud._flow_menu_mode == "both"

        # Заново начинаем сотворение потока
        hud._handle_flow_mouse_move(pt_create_btn)
        hud.mousePressEvent(click_create_ev)
        assert hud._flow_create_active is True
        assert hud._create_step == "title"
        assert hud.flow_title_input.isVisible() is True

        # 6. Ввод названия и нажатие Enter -> поток квеста создаётся (без выбора участников)
        selected_flows = []
        hud.flow_selected.connect(lambda fid: selected_flows.append(fid))

        hud.flow_title_input.setText("Поток о совести и ладе")
        QTest.keyClick(hud.flow_title_input, Qt.Key_Return)

        assert len(selected_flows) == 1
        created_flow_id = selected_flows[0]
        created_flow = node.dag_store.get_quest_flow(created_flow_id)
        assert created_flow is not None
        assert created_flow.title == "Поток о совести и ладе"
        assert created_flow.quest_id == "quest-volya-root"
        assert hud._create_step == "idle"
        assert hud.flow_title_input.isVisible() is False

        # 6б. Создание второго потока кликом по диску '>'
        hud._handle_flow_mouse_move(pt_quest)
        assert hud._flow_menu_mode == "both"
        hud._handle_flow_mouse_move(pt_create_btn)
        hud.mousePressEvent(click_create_ev)
        assert hud._flow_create_active is True
        assert hud.flow_title_input.isVisible() is True
        hud.flow_title_input.setText("Поток о ладе")
        pt_next = QPointF(hud.flow_title_input.x() + hud.flow_title_input.width() - 14.0, hud.flow_title_input.y() + 14.0)
        hud._handle_flow_mouse_move(pt_next)
        click_next_ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, pt_next, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(click_next_ev)
        assert len(selected_flows) == 2
        second_flow = node.dag_store.get_quest_flow(selected_flows[1])
        assert second_flow is not None
        assert second_flow.title == "Поток о ладе"
        assert hud._create_step == "idle"
        assert hud.flow_title_input.isVisible() is False

        # 8. Ветвь просмотра показывает список всех потоков квеста; клик по потоку открывает его
        hud._handle_flow_mouse_move(pt_quest)
        assert hud._flow_menu_mode == "both"
        hud._handle_flow_mouse_move(pt_view_btn)
        hud.mousePressEvent(click_view_ev)
        assert hud._flow_view_active is True
        assert any(f.id == created_flow_id for f in hud._quest_flows_cache)

        first_flow = hud._quest_flows_cache[0]
        pt_flow_item = QPointF(500.0, 112.0)
        hud._handle_flow_mouse_move(pt_flow_item)
        assert hud._hovered_flow_item is not None
        assert hud._hovered_flow_item.id == first_flow.id
        click_flow_ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, pt_flow_item, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(click_flow_ev)
        assert len(selected_flows) == 3
        assert selected_flows[2] == first_flow.id
        assert hud._flow_menu_mode == "none"

        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_async_flow_drop_with_pending_status(qapp):
    """Проверка неблокирующей отправки капли, капли-маяка со статусом и замены на ответ ИИ."""
    import time
    from unittest.mock import patch
    from portal_volya.ladomir.player import LadomirReply

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Зодчество с Ладомиром",
        )

        hud = QuestTreeHUD(node)
        hud.resize(1200, 800)
        hud.open_flow(flow.id)

        def fake_ladomir_reply(**kwargs):
            on_status = kwargs.get("on_status")
            if on_status:
                on_status("Ладомир: изучаю структуру папки (list_dir)...")
            time.sleep(0.08)
            return LadomirReply(text="Готово, Сиг! Структура проверена по Ладу.", tools_called=["list_dir"])

        with patch.object(node.ladomir, "generate_reply", side_effect=fake_ladomir_reply):
            hud.flow_drop_input.setText("@лад проверь структуру")
            hud._submit_new_flow_drop()

            # 1. Мгновенно появились капля Сига и капля-маяк со статусом
            assert len(hud._active_flow_drops) == 2
            assert hud._active_flow_drops[0].content == "@лад проверь структуру"
            assert hud._active_flow_drops[1].id == "pending-ai-status"
            assert "Ладомир:" in hud._active_flow_drops[1].content

            # 2. Прокачиваем события Qt, пока рабочий поток не завершится
            deadline = time.time() + 3.0
            while hud._flow_worker is not None and time.time() < deadline:
                qapp.processEvents()
                time.sleep(0.02)
            qapp.processEvents()

            # 3. Маяк исчез, а в потоке появился реальный ответ Ладомира
            assert hud._pending_flow_drop is None
            assert all(d.id != "pending-ai-status" for d in hud._active_flow_drops)
            assert len(hud._active_flow_drops) == 2
            assert hud._active_flow_drops[1].content == "Готово, Сиг! Структура проверена по Ладу."

        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_tall_drop_remains_visible_when_top_scrolls_above(qapp):
    """
    Проверка фикса бага большой капли:
    Когда текст капли высокий и её верх (y_node) уходит выше y_turn (240px) при прокрутке вниз,
    нижняя часть капли должна оставаться видимой в русле и попадать в hitboxes.
    """
    assert issubclass(QuestTreeHUD, LivingFlowStreamMixin)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Беседа с длинной каплей",
        )

        # Создаём очень длинную каплю (выше доступной высоты русла при 700px)
        long_text = "\n".join([f"Строка живой мысли номер {i}: гармония, совесть, лад и сотворчество." for i in range(1, 35)])
        drop = node.add_drop(
            quest_id="quest-volya-root",
            flow_id=flow.id,
            kind=DropKind.TEXT,
            content=long_text,
            created_at="2026-11-11T12:05:00Z",
        )

        hud = QuestTreeHUD(node)
        hud.resize(1000, 700)
        hud.open_flow(flow.id)

        # Прокручиваем в самый низ — верх длинной капли уходит выше y_turn (240px)
        hud._scroll_to_flow_bottom()
        assert hud._flow_scroll_y < 0.0

        pix = QPixmap(1000, 700)
        hud.render(pix)

        # Капля не исчезла целиком, а осталась в видимой области и попала в _flow_drop_hitboxes
        assert len(hud._flow_drop_hitboxes) == 1
        vis_rect, rendered_drop = hud._flow_drop_hitboxes[0]
        assert rendered_drop.id == drop.id
        assert vis_rect.top() >= 240.0
        assert vis_rect.height() > 100.0

        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_living_flow_stream_on_canvas(qapp):
    """Тест работы живого потока капель прямо на полотне мира (без окон)."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Живая беседа на полотне",
        )

        hud = QuestTreeHUD(node)
        hud.resize(1200, 800)
        hud.show()

        # Открываем поток
        hud.open_flow(flow.id)
        assert hud._active_flow_id == flow.id
        assert hud._active_flow is not None
        assert hud._active_flow.title == "Живая беседа на полотне"

        # Клик по двойной спирали -> закрывает поток
        spiral_pt = hud._flow_spiral_center
        click_sp = QMouseEvent(QMouseEvent.Type.MouseButtonPress, spiral_pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(click_sp)
        assert hud._active_flow_id is None

        # Вновь открываем поток
        hud.open_flow(flow.id)
        assert hud._active_flow_id == flow.id

        # Клик по кнопке-капле на конце левой ветви -> раскрывает орган ввода
        btn_pt = hud._get_flow_drop_btn_center()
        assert not hud._flow_input_active
        click_btn = QMouseEvent(QMouseEvent.Type.MouseButtonPress, btn_pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(click_btn)
        assert hud._flow_input_active
        assert hud.flow_drop_input.isVisible()

        # Вводим текст капли и нажимаем подтверждение (Enter или кнопку ✔)
        # (отклик ИИ в этом тесте не проверяем — фокус на живом потоке полотна)
        hud.flow_drop_input.setText("Живое слово без единого окна!")
        with patch.object(node.triad, "resolve_target", return_value=AddressingKind.NONE):
            hud._submit_new_flow_drop()

        # Проверяем, что капля сохранена в DAG
        drops = node.get_accessible_drops(flow.id)
        assert len(drops) == 1
        assert drops[0].content == "Живое слово без единого окна!"
        assert not hud._flow_input_active
        assert not hud.flow_drop_input.isVisible()

        # Проверяем отрисовку и копирование текста капли в буфер обмена
        pix = QPixmap(1000, 700)
        hud.render(pix)
        assert len(hud._flow_drop_hitboxes) == 1
        drop_rect, drop_item = hud._flow_drop_hitboxes[0]
        assert drop_item.id == drops[0].id

        # Наведение мыши на каплю -> подсветка и курсор
        move_drop = QMouseEvent(QMouseEvent.Type.MouseMove, drop_rect.center(), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
        hud.mouseMoveEvent(move_drop)
        assert hud._hovered_flow_drop_id == drop_item.id

        # Клик по капле -> текст копируется в буфер обмена
        click_drop = QMouseEvent(QMouseEvent.Type.MouseButtonPress, drop_rect.center(), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(click_drop)
        assert QApplication.clipboard().text() == "Живое слово без единого окна!"
        assert hud._copied_drop_id == drop_item.id

        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_flow_drop_ai_log_link_opens_transparent_window(qapp):
    """Ссылка «Журнал действий» в капле открывает прозрачное окно с текстом лог-файла."""
    from unittest.mock import patch
    from portal_volya.ladomir.player import LadomirReply

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Зодчество с журналом",
        )
        lad_reply = LadomirReply(
            text="Проверил структуру папки, Сиг.",
            tools_called=["list_dir"],
            provider="openai",
            model="test-model",
            started_at="2026-12-18T10:00:00+00:00",
            finished_at="2026-12-18T10:00:02+00:00",
            duration_sec=2.0,
            llm_calls=[
                {
                    "stage": "chat",
                    "round": 1,
                    "timestamp": "2026-12-18T10:00:00+00:00",
                    "duration_sec": 1.5,
                    "status": "ok",
                    "prompt_tokens": 100,
                    "completion_tokens": 10,
                    "total_tokens": 110,
                    "finish_reason": "stop",
                    "error": None,
                }
            ],
            tool_events=[
                {
                    "round": 1,
                    "name": "list_dir",
                    "arguments": {"directory": "portal_volya"},
                    "arguments_raw": '{"directory": "portal_volya"}',
                    "duration_sec": 0.1,
                    "status": "ok",
                    "result_preview": "ai_core\nladomir",
                    "result_chars": 17,
                    "calls_tokens": "Токены раунда #1: prompt=100, completion=10, total=110",
                }
            ],
        )
        with patch.object(node.ladomir, "generate_reply", return_value=lad_reply):
            res = node.post_flow_drop(
                quest_id="quest-volya-root",
                flow_id=flow.id,
                content="@лад, посмотри папку",
            )
        assert res.first_reply is not None
        assert res.first_reply.details.get("ai_drop_log") is True

        hud = QuestTreeHUD(node)
        hud.resize(1200, 800)
        hud.show()
        hud.open_flow(flow.id)

        pix = QPixmap(1200, 800)
        hud.render(pix)
        assert len(hud._flow_drop_log_hitboxes) == 1
        link_rect, log_drop = hud._flow_drop_log_hitboxes[0]
        assert log_drop.id == res.first_reply.id

        move_ev = QMouseEvent(
            QMouseEvent.Type.MouseMove, link_rect.center(),
            Qt.NoButton, Qt.NoButton, Qt.NoModifier,
        )
        hud.mouseMoveEvent(move_ev)
        assert hud._hovered_flow_log_drop_id == log_drop.id

        click_ev = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress, link_rect.center(),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
        )
        hud.mousePressEvent(click_ev)

        window = hud._ai_log_window
        assert window is not None
        assert window.testAttribute(Qt.WA_TranslucentBackground) is True
        assert bool(window.windowFlags() & Qt.FramelessWindowHint) is True
        log_text = window.text_edit.toPlainText()
        assert f"ID капли: {res.first_reply.id}" in log_text
        assert "list_dir" in log_text
        assert "prompt=100" in log_text
        assert "Проверил структуру папки, Сиг." in log_text

        window.close()
        hud.deleteLater()
        node.close()
        del node
        gc.collect()
