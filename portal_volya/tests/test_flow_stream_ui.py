"""
Тесты интерактивного UI выбора, создания и отображения Потоков сотворчества:
прозрачное окно FlowWindow без рамок, случайный фон-ленты, ресайз/перемещение,
многострочный ввод, вложения и Ctrl+V со скриншотом.
"""

import gc
import tempfile
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from portal_volya.core.models import DropKind
from portal_volya.node import VolyaNode
from portal_volya.triad.engine import AddressingKind
from portal_volya.ui_desktop.flow_stream_view import LivingFlowStreamMixin
from portal_volya.ui_desktop.flow_window import (
    BACKGROUND_BASE_ALPHAS,
    DEFAULT_FLOW_WINDOW_HEIGHT,
    DEFAULT_FLOW_WINDOW_WIDTH,
    FLOW_WINDOW_OPACITY,
    HEADER_HEIGHT,
    FlowSpiralCloseButton,
    FlowWindow,
    _palette_color,
    generate_flow_background_specs,
)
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


def _mouse_event(kind, local: QPointF, global_pt: QPointF, button=Qt.LeftButton, buttons=Qt.LeftButton):
    return QMouseEvent(kind, local, global_pt, button, buttons, Qt.NoModifier)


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
        window = hud._flow_window
        assert isinstance(window, FlowWindow)

        def fake_ladomir_reply(**kwargs):
            on_status = kwargs.get("on_status")
            if on_status:
                on_status("Ладомир: изучаю структуру папки (list_dir)...")
            time.sleep(0.08)
            return LadomirReply(text="Готово, Сиг! Структура проверена по Ладу.", tools_called=["list_dir"])

        with patch.object(node.ladomir, "generate_reply", side_effect=fake_ladomir_reply):
            window.text_edit.setPlainText("@лад проверь структуру")
            window._submit_drop()

            # 1. Мгновенно появились капля Сига и капля-маяк со статусом
            assert len(window._active_flow_drops) == 2
            assert window._active_flow_drops[0].content == "@лад проверь структуру"
            assert window._active_flow_drops[1].id == "pending-ai-status"
            assert "Ладомир:" in window._active_flow_drops[1].content
            assert len(hud._active_flow_drops) == 2
            assert window.text_edit.toPlainText() == ""

            # 2. Прокачиваем события Qt, пока рабочий поток не завершится
            deadline = time.time() + 3.0
            while window._flow_worker is not None and time.time() < deadline:
                qapp.processEvents()
                time.sleep(0.02)
            qapp.processEvents()

            # 3. Маяк исчез, а в потоке появился реальный ответ Ладомира
            assert window._pending_flow_drop is None
            assert all(d.id != "pending-ai-status" for d in window._active_flow_drops)
            assert len(window._active_flow_drops) == 2
            assert window._active_flow_drops[1].content == "Готово, Сиг! Структура проверена по Ладу."
            assert hud._active_flow_drops[1].content == "Готово, Сиг! Структура проверена по Ладу."

        hud.close_active_flow()
        qapp.processEvents()
        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_tall_drop_remains_visible_when_top_scrolls_above(qapp):
    """Длинная капля прокручивается в окне Потока и остаётся видимой в hitboxes."""
    assert issubclass(QuestTreeHUD, LivingFlowStreamMixin)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Беседа с длинной каплей",
        )

        long_text = "\n".join(
            [f"Строка живой мысли номер {i}: гармония, совесть, лад и сотворчество." for i in range(1, 35)]
        )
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
        window = hud._flow_window
        window.resize(760, 600)
        window._layout_input_frame()

        window._scroll_to_flow_bottom()
        assert window._flow_scroll_y < 0.0

        pix = QPixmap(window.size())
        window.render(pix)

        assert len(window._flow_drop_hitboxes) == 1
        vis_rect, rendered_drop = window._flow_drop_hitboxes[0]
        assert rendered_drop.id == drop.id
        assert vis_rect.top() >= float(HEADER_HEIGHT)
        assert vis_rect.height() > 100.0

        hud.close_active_flow()
        qapp.processEvents()
        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_transparent_flow_window_interactions(qapp):
    """Прозрачное окно Потока: фон-ленты, кнопка-спираль, перемещение, ресайз, ввод и копирование."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Живая беседа в окне",
        )

        hud = QuestTreeHUD(node)
        hud.resize(1200, 800)
        hud.show()
        hud.open_flow(flow.id)

        window = hud._flow_window
        assert hud._active_flow_id == flow.id
        assert hud._active_flow is not None
        assert hud._active_flow.title == "Живая беседа в окне"
        assert bool(window.windowFlags() & Qt.FramelessWindowHint) is True
        assert window.testAttribute(Qt.WA_TranslucentBackground) is True
        assert window.isVisible() is True
        assert abs(window.windowOpacity() - FLOW_WINDOW_OPACITY) < 0.01
        assert FLOW_WINDOW_OPACITY == 1.0
        # Размер и расположение по умолчанию: как на эталонном скриншоте, по центру окна-владельца
        assert (DEFAULT_FLOW_WINDOW_WIDTH, DEFAULT_FLOW_WINDOW_HEIGHT) == (1038, 797)
        assert window.width() == DEFAULT_FLOW_WINDOW_WIDTH
        assert window.height() == DEFAULT_FLOW_WINDOW_HEIGHT
        owner_center = hud.frameGeometry().center()
        window_center = window.frameGeometry().center()
        assert abs(window_center.x() - owner_center.x()) <= 1
        assert abs(window_center.y() - owner_center.y()) <= 1
        # Основа фона полупрозрачная — сквозь окно виден рабочий стол
        assert max(BACKGROUND_BASE_ALPHAS) <= 60

        # Фон генерируется случайно и течёт вертикально: от бирюзового к фиолетовому
        specs1 = generate_flow_background_specs(seed=None)
        specs2 = generate_flow_background_specs(seed=None)
        assert specs1 != specs2
        assert generate_flow_background_specs(seed=4242) == generate_flow_background_specs(seed=4242)
        assert len(window._background_specs) > 0
        for spec in window._background_specs:
            assert spec["color_end"] >= spec["color_start"]
            assert len(spec["layers"]) >= 2
            assert len(spec["lines"]) >= 1
        c_start = _palette_color(0.0)
        c_end = _palette_color(1.0)
        assert c_start.green() > c_start.red() and c_start.blue() > c_start.red()
        assert c_end.blue() > c_end.green() and c_end.blue() > c_end.red()

        # Кнопка закрытия — один в один с круглой кнопкой выбора потока (радиус 13)
        first_specs = list(window._background_specs)
        assert FlowSpiralCloseButton.RADIUS == 13.0
        assert window.close_button._spiral_pixmap().isNull() is False
        assert window.close_button.toolTip() == ""
        btn_center = window.close_button.geometry().center()
        assert abs(btn_center.x() - window.width() // 2) <= 2
        assert btn_center.y() < 60
        # Верхняя граница области капель — ниже видимого края кнопки (5px с учётом обводки окна сверху)
        visual_button_top = window.close_button.y() + int(FlowSpiralCloseButton.PADDING)
        visual_button_bottom = window.close_button.y() + int(
            FlowSpiralCloseButton.PADDING + FlowSpiralCloseButton.RADIUS * 2
        )
        assert visual_button_top == 8
        assert HEADER_HEIGHT == visual_button_bottom + 5
        assert window._drops_view_rect().top() == float(HEADER_HEIGHT)
        # Название постоянно отображается в левом верхнем углу мелким шрифтом
        assert window._active_flow.title == "Живая беседа в окне"
        QTest.mouseClick(window.close_button, Qt.LeftButton)
        qapp.processEvents()
        assert hud._active_flow_id is None
        assert hud._flow_window is None

        # Повторное открытие создаёт новое окно со свежим случайным фоном
        hud.open_flow(flow.id)
        window2 = hud._flow_window
        assert window2 is not None
        assert window2._background_specs != first_specs

        # Компактные кнопки панели без подписей: «+» слева и капелька справа
        assert window2.attach_btn.text() == ""
        assert window2.send_btn.text() == ""
        assert window2.attach_btn.kind == "plus"
        assert window2.send_btn.kind == "drop"
        assert window2.attach_btn.size().width() == 26
        assert window2.send_btn.size().width() == 38

        # Перемещение зажатием ЛКМ в любом свободном месте окна
        window2.setGeometry(200, 150, 760, 640)
        qapp.processEvents()
        start_geom = window2.geometry()
        press_global = QPoint(start_geom.x() + 100, start_geom.y() + 40)
        move_global = QPoint(start_geom.x() + 160, start_geom.y() + 80)
        window2.mousePressEvent(
            _mouse_event(QEvent.Type.MouseButtonPress, QPointF(100, 40), QPointF(press_global))
        )
        window2.mouseMoveEvent(
            _mouse_event(QEvent.Type.MouseMove, QPointF(160, 80), QPointF(move_global), button=Qt.NoButton)
        )
        window2.mouseReleaseEvent(
            _mouse_event(QEvent.Type.MouseButtonRelease, QPointF(160, 80), QPointF(move_global))
        )
        assert window2.geometry().topLeft() == start_geom.topLeft() + QPoint(60, 40)

        # Ресайз за правый нижний угол
        geom_before = window2.geometry()
        corner_local = QPointF(geom_before.width() - 2, geom_before.height() - 2)
        corner_global = QPointF(geom_before.x() + geom_before.width() - 2, geom_before.y() + geom_before.height() - 2)
        assert window2._resize_edges_at(corner_local) == {"right", "bottom"}
        window2.mousePressEvent(
            _mouse_event(QEvent.Type.MouseButtonPress, corner_local, corner_global)
        )
        moved_corner_global = QPointF(corner_global.x() + 70, corner_global.y() + 45)
        window2.mouseMoveEvent(
            _mouse_event(
                QEvent.Type.MouseMove,
                QPointF(window2.width() - 2, window2.height() - 2),
                moved_corner_global,
                button=Qt.NoButton,
            )
        )
        window2.mouseReleaseEvent(
            _mouse_event(
                QEvent.Type.MouseButtonRelease,
                QPointF(window2.width() - 2, window2.height() - 2),
                moved_corner_global,
            )
        )
        assert window2.width() == geom_before.width() + 70
        assert window2.height() == geom_before.height() + 45

        # Отправка многострочной капли
        window2.text_edit.setPlainText("Первая строка мысли\nВторая строка мысли")
        with patch.object(node.triad, "resolve_target", return_value=AddressingKind.NONE):
            window2.send_btn.click()

        drops = node.get_accessible_drops(flow.id)
        assert len(drops) == 1
        assert drops[0].content == "Первая строка мысли\nВторая строка мысли"
        assert window2.text_edit.toPlainText() == ""

        # Отрисовка, наведение и копирование капли кликом
        pix = QPixmap(window2.size())
        window2.render(pix)
        assert len(window2._flow_drop_hitboxes) == 1
        drop_rect, drop_item = window2._flow_drop_hitboxes[0]
        assert drop_item.id == drops[0].id

        move_local = drop_rect.center()
        move_global_pt = QPointF(window2.x() + move_local.x(), window2.y() + move_local.y())
        window2.mouseMoveEvent(
            _mouse_event(QEvent.Type.MouseMove, move_local, move_global_pt, button=Qt.NoButton, buttons=Qt.NoButton)
        )
        assert window2._hovered_flow_drop_id == drop_item.id

        press_local = drop_rect.center()
        press_global_pt = QPointF(window2.x() + press_local.x(), window2.y() + press_local.y())
        window2.mousePressEvent(
            _mouse_event(QEvent.Type.MouseButtonPress, press_local, press_global_pt)
        )
        window2.mouseReleaseEvent(
            _mouse_event(QEvent.Type.MouseButtonRelease, press_local, press_global_pt)
        )
        assert QApplication.clipboard().text() == "Первая строка мысли\nВторая строка мысли"
        assert window2._copied_drop_id == drop_item.id

        hud.close_active_flow()
        qapp.processEvents()
        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_flow_input_panel_auto_height_and_compact_buttons(qapp):
    """Панель ввода капли: авто-высота поля, без внутренней рамки, пунктир и иконки."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Поток с живым вводом",
        )

        hud = QuestTreeHUD(node)
        hud.resize(1000, 700)
        hud.show()
        hud.open_flow(flow.id)
        qapp.processEvents()
        window = hud._flow_window
        window.resize(700, 560)
        qapp.processEvents()

        edit = window.text_edit
        initial_edit_h = edit.height()
        initial_panel_h = window.input_frame.height()
        assert initial_edit_h == edit.MIN_AUTO_HEIGHT
        assert window.attach_btn.text() == ""
        assert window.send_btn.text() == ""
        assert window.attach_btn.kind == "plus"
        assert window.send_btn.kind == "drop"
        assert window.attach_btn.width() == 26 and window.attach_btn.height() == 26
        assert window.send_btn.width() == 38 and window.send_btn.height() == 26
        assert window.input_separator.height() == 1
        assert window.input_frame.x() == 40
        assert window.input_resize_handle is not None
        assert "rgba(255, 255, 255, 0.50)" in window.input_frame.styleSheet()
        assert "background: transparent" in edit.styleSheet()
        assert "border: none" in edit.styleSheet()

        # Поле растёт по мере ввода многострочного текста
        edit.setPlainText("\n".join(f"Строка мысли номер {i}" for i in range(6)))
        qapp.processEvents()
        assert edit.height() > initial_edit_h
        assert window.input_frame.height() > initial_panel_h

        # Достигает максимума и дальше прокручивается
        edit.setPlainText("\n".join(f"Строка мысли номер {i}" for i in range(80)))
        qapp.processEvents()
        assert edit.height() == edit.MAX_AUTO_HEIGHT
        assert window.input_frame.height() <= window.height() - HEADER_HEIGHT - 70

        # После очистки панель возвращается к компактной высоте
        edit.clear()
        qapp.processEvents()
        assert edit.height() == edit.MIN_AUTO_HEIGHT
        assert window.input_frame.height() == initial_panel_h

        # Ползунок сверху панели меняет высоту вручную
        window.input_resize_handle.resize_delta.emit(36)
        qapp.processEvents()
        assert edit.height() == initial_edit_h + 36
        assert window.input_frame.height() == initial_panel_h + 36
        window.input_resize_handle.resize_delta.emit(-200)
        qapp.processEvents()
        assert edit.height() == edit.MIN_AUTO_HEIGHT
        assert window.input_frame.height() == initial_panel_h

        hud.close_active_flow()
        qapp.processEvents()
        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_flow_window_attachments_and_clipboard_paste(qapp):
    """Вложения капли: Ctrl+V со скриншотом, миниатюры, шифрованное хранение в CAS, отправка."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        _join_root_quest(node)
        flow = node.create_quest_flow(
            quest_id="quest-volya-root",
            title="Поток с образами",
        )

        hud = QuestTreeHUD(node)
        hud.resize(1200, 800)
        hud.open_flow(flow.id)
        window = hud._flow_window
        qapp.processEvents()

        # Скриншот в буфере -> Ctrl+V добавляет картинку-вложение
        before_panel_h = window.input_frame.height()
        screenshot = QImage(24, 18, QImage.Format.Format_ARGB32)
        screenshot.fill(QColor(200, 40, 80))
        QApplication.clipboard().setImage(screenshot)
        window.text_edit.setFocus()
        QTest.keyClick(window.text_edit, Qt.Key_V, Qt.ControlModifier)
        qapp.processEvents()

        assert len(window.attachments) == 1
        att = window.attachments[0]
        assert att.is_image is True
        assert att.name.startswith("screenshot_") and att.name.endswith(".png")
        assert att.data.startswith(b"\x89PNG")
        assert window.attachments_bar.isVisible() is True
        assert window._attachments_layout.count() >= 2  # миниатюра + stretch
        # Панель автоматически выросла под ленту миниатюр, миниатюра не наезжает на текст
        assert window.input_frame.height() >= before_panel_h + 56
        assert window.attachments_bar.geometry().bottom() < window.text_edit.geometry().top()

        window.text_edit.setPlainText("Смотри, какой образ")
        with patch.object(node.triad, "resolve_target", return_value=AddressingKind.NONE):
            window._submit_drop()

        drops = node.get_accessible_drops(flow.id)
        assert len(drops) == 1
        drop = drops[0]
        assert drop.content == "Смотри, какой образ"
        attachments_meta = drop.details.get("attachments")
        assert attachments_meta and len(attachments_meta) == 1
        meta = attachments_meta[0]
        assert meta["kind"] == "image"
        assert meta["name"] == att.name
        assert drop.media_hash == meta["blob_hash"]
        assert window.attachments == []
        assert window.attachments_bar.isVisible() is False

        # Вложение лежит в CAS зашифрованным ключом квеста
        raw_blob = node.dag_store.get_blob(meta["blob_hash"])
        assert raw_blob is not None
        assert raw_blob.startswith(b"enc:v1:")
        assert b"\x89PNG" not in raw_blob
        decrypted = node.get_flow_attachment_bytes("quest-volya-root", meta["blob_hash"])
        assert decrypted is not None and decrypted.startswith(b"\x89PNG")

        # Обычный файл добавляется через add_file_attachment
        file_path = Path(tmp_dir) / "заметка.txt"
        file_path.write_text("Лад и совесть", encoding="utf-8")
        assert window.add_file_attachment(str(file_path)) is True
        assert len(window.attachments) == 1
        assert window.attachments[0].is_image is False
        with patch.object(node.triad, "resolve_target", return_value=AddressingKind.NONE):
            window._submit_drop()

        drops2 = node.get_accessible_drops(flow.id)
        assert len(drops2) == 2
        assert "📎" in drops2[1].content and "заметка.txt" in drops2[1].content
        assert drops2[1].details["attachments"][0]["kind"] == "file"

        hud.close_active_flow()
        qapp.processEvents()
        hud.deleteLater()
        node.close()
        del node
        gc.collect()


def test_flow_drop_ai_log_link_opens_transparent_window(qapp):
    """Ссылка «Журнал действий» в капле открывает прозрачное окно с текстом лог-файла."""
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
        window = hud._flow_window

        pix = QPixmap(window.size())
        window.render(pix)
        assert len(window._flow_drop_log_hitboxes) == 1
        link_rect, log_drop = window._flow_drop_log_hitboxes[0]
        assert log_drop.id == res.first_reply.id

        move_local = link_rect.center()
        move_global = QPointF(window.x() + move_local.x(), window.y() + move_local.y())
        window.mouseMoveEvent(
            _mouse_event(QEvent.Type.MouseMove, move_local, move_global, button=Qt.NoButton, buttons=Qt.NoButton)
        )
        assert window._hovered_flow_log_drop_id == log_drop.id

        press_global = move_global
        window.mousePressEvent(
            _mouse_event(QEvent.Type.MouseButtonPress, move_local, press_global)
        )
        window.mouseReleaseEvent(
            _mouse_event(QEvent.Type.MouseButtonRelease, move_local, press_global)
        )

        log_window = window._ai_log_window
        assert log_window is not None
        assert log_window.testAttribute(Qt.WA_TranslucentBackground) is True
        assert bool(log_window.windowFlags() & Qt.FramelessWindowHint) is True
        log_text = log_window.text_edit.toPlainText()
        assert f"ID капли: {res.first_reply.id}" in log_text
        assert "list_dir" in log_text
        assert "prompt=100" in log_text
        assert "Проверил структуру папки, Сиг." in log_text

        log_window.close()
        hud.close_active_flow()
        qapp.processEvents()
        hud.deleteLater()
        node.close()
        del node
        gc.collect()
