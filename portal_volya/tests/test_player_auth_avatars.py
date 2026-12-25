"""
Тестирование авторизации игроков, PIN-кодов, аватаров и квеста «Посвящение».
"""

from PySide6.QtCore import QPointF, QEvent, Qt
from PySide6.QtGui import QMouseEvent
import pytest

from portal_volya.core.crypto import KeyPair
from portal_volya.core.models import TreeTier
from portal_volya.node import VolyaNode
from portal_volya.storage.device_identities import DeviceIdentitiesManager
from portal_volya.ui_desktop.avatar_generator import (
    generate_default_avatar_png,
    process_custom_avatar_png,
)


def test_avatar_generator(qapp):
    """Проверка генерации аватаров по умолчанию из 9 золотых нитей и обработки пользовательских."""
    pk = "a" * 64
    png_bytes = generate_default_avatar_png("Алексей", pk, size=128)
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(png_bytes) > 500

    # Детерминированность: одинаковые параметры дают идентичный узор
    png_bytes_again = generate_default_avatar_png("Алексей", pk, size=128)
    assert png_bytes == png_bytes_again

    # Разные игроки получают уникальные узоры нитей
    png_bytes_other = generate_default_avatar_png("Сигом", "b" * 64, size=128)
    assert png_bytes != png_bytes_other

    # Обработка пользовательского
    processed = process_custom_avatar_png(png_bytes, size=64)
    assert processed[:8] == b"\x89PNG\r\n\x1a\n"


def test_device_identities_manager(temp_node_dir):
    """Проверка менеджера суверенных игроков на устройстве и PIN-кода."""
    mgr = DeviceIdentitiesManager(node_dir=temp_node_dir)

    # 1. По умолчанию сидируется Сигом, а Эйры и Ладомира в выборе НЕТ!
    players = mgr.list_players()
    usernames = [p.username for p in players]
    assert "Сигом" in usernames
    assert "Эйра" not in usernames
    assert "Ладомир" not in usernames

    # 2. Регистрация нового игрока с PIN-кодом
    neophyte_id = mgr.register_new_player("Радомир", pin="1234", bio="Вольный странник")
    assert neophyte_id.username == "Радомир"
    assert neophyte_id.has_pin is True
    assert neophyte_id.verify_pin("1234") is True
    assert neophyte_id.verify_pin("0000") is False

    # 3. Переключение
    active = mgr.get_active_player()
    assert active.username == "Радомир"

    # 4. Проверка смены PIN
    neophyte_id.set_pin("5678")
    assert neophyte_id.verify_pin("5678") is True
    assert neophyte_id.verify_pin("1234") is False

    # 5. Автоматическая сверка и очистка фантомов при старте
    from portal_volya.core.genesis import create_genesis_tree
    from portal_volya.storage.dag_store import DagStore
    from portal_volya.storage.device_identities import DevicePlayerIdentity

    dag_store = DagStore(temp_node_dir / "test_reconcile.rocksdb")
    create_genesis_tree(dag_store)

    phantom = DevicePlayerIdentity(
        keypair=KeyPair.generate(),
        username="СтарыйТест",
    )
    mgr.add_or_update_player(phantom)
    assert any(p.username == "СтарыйТест" for p in mgr.list_players())

    pruned = mgr.reconcile_with_store(dag_store)
    assert "СтарыйТест" in pruned
    assert not any(p.username == "СтарыйТест" for p in mgr.list_players())
    dag_store.close()


def test_node_neophyte_creation_initiation_and_unique_names(temp_node_dir, qapp):
    """
    Проверка создания Неофита в квесте «Посвящение» с 0 капель совести,
    завершения Посвящения и строгого инварианта уникальности вольного имени.
    """
    with VolyaNode(node_dir=temp_node_dir) as node:
        # До создания Неофита квеста Посвящения еще нет на чистом Древе
        assert node.dag_store.get_quest("quest-posvyashchenie") is None

        # Создаём Неофита
        player, _ = node.create_neophyte_player(
            username="Добрыня",
            bio="В поисках лада",
            pin="4321",
        )
        assert player.username == "Добрыня"
        assert player.conscience_drops == 0
        assert player.avatar_hash is not None
        assert len(player.roles) == 1
        assert player.roles[0].quest_id == "quest-posvyashchenie"
        assert player.roles[0].role_title == "Неофит"

        # Квест «Посвящение» динамически пророс в Древе
        init_q = node.dag_store.get_quest("quest-posvyashchenie")
        assert init_q is not None
        assert init_q.tier == TreeTier.ROOT_CHILD
        assert init_q.title == "Посвящение"
        assert "Неофит" in [r.title for r in init_q.kon.roles]

        # Аватарка в хранилище блобов
        avatar_data = node.get_player_avatar_bytes(player.pubkey)
        assert avatar_data is not None
        assert avatar_data[:8] == b"\x89PNG\r\n\x1a\n"

        # Завершаем Посвящение
        updated_player = node.complete_initiation(player.pubkey, determined_drops=150)
        assert updated_player.conscience_drops == 150
        roles = [r.role_title for r in updated_player.roles]
        assert "Неофит" in roles
        assert "Вольный игрок" in roles

        # Уникальность вольного имени (без учёта регистра)
        assert node.dag_store.get_player_by_username("Сигом") is not None
        with pytest.raises(ValueError, match="уже занято"):
            node.create_neophyte_player("Сигом")
        with pytest.raises(ValueError, match="уже занято"):
            node.create_neophyte_player("сигом")

        p2, _ = node.create_neophyte_player("Радомир")
        assert p2.username == "Радомир"
        with pytest.raises(ValueError, match="уже занято"):
            node.create_neophyte_player("Радомир")


def test_player_pin_management(temp_node_dir):
    """Проверка установки, смены и удаления PIN-кода через узел."""
    with VolyaNode(node_dir=temp_node_dir) as node:
        pk = node.identity.pubkey
        dev_id = node.identities_mgr.get_player(pk)
        assert dev_id.has_pin is False

        node.set_player_pin(pk, "9876")
        assert dev_id.has_pin is True
        assert dev_id.verify_pin("9876") is True

        with pytest.raises(ValueError):
            node.set_player_pin(pk, "1111", current_pin="wrong")

        node.set_player_pin(pk, "1111", current_pin="9876")
        assert dev_id.verify_pin("1111") is True

        node.remove_player_pin(pk, current_pin="1111")
        assert dev_id.has_pin is False


def test_corner_avatar_and_profile_modal(temp_node_dir, qapp):
    """Проверка работы виджета CornerAvatarWidget и карточки профиля."""
    from portal_volya.ui_desktop.profile_pill import CornerAvatarWidget, PlayerProfileModal
    from portal_volya.ui_desktop.main_window import VolyaLivingWindow

    with VolyaNode(node_dir=temp_node_dir) as node:
        corner = CornerAvatarWidget(node, size=56)
        assert corner._pixmap is not None
        assert corner._pixmap.width() > 0

        modal = PlayerProfileModal(node)
        assert modal.lbl_username.text() == "Сигом"
        assert "💧 Чаша Души" in modal.lbl_drops.text()
        modal.close()

        node.create_neophyte_player("Яромир", bio="Искатель истины")
        corner.refresh()
        assert corner._pixmap is not None

        window = VolyaLivingWindow(node=node)
        window.show()
        qapp.processEvents()
        assert window.corner_avatar is not None
        assert window.corner_avatar.isVisible() is True
        window.close()
        qapp.processEvents()


def test_startup_pin_auth_flow(temp_node_dir, qapp):
    """Проверка блокировки окна при запуске, если у активного игрока установлен ПИН-код."""
    from portal_volya.ui_desktop.main_window import VolyaLivingWindow

    with VolyaNode(node_dir=temp_node_dir) as node:
        pk = node.identity.pubkey
        node.set_player_pin(pk, "7788")

        window = VolyaLivingWindow(node=node)
        window.show()
        qapp.processEvents()

        assert window.is_authenticated is False
        assert window.corner_avatar.isVisible() is False
        assert window.sacred_lock.isVisible() is True
        assert window.sacred_lock.lbl_name.text() == "Сигом"

        # Неверный ПИН
        window.sacred_lock.pin_input.setText("1234")
        assert "Осталось попыток: 2" in window.sacred_lock.lbl_status.text()
        assert window.is_authenticated is False

        # Верный ПИН — замок открывается
        window.sacred_lock.pin_input.setText("7788")
        if hasattr(window, "finish_auth_animation"):
            window.finish_auth_animation()
        qapp.processEvents()

        assert window.is_authenticated is True
        assert window.sacred_lock.isVisible() is False
        assert window.corner_avatar.isVisible() is True

        window.close()
        qapp.processEvents()


def test_sacred_lock_interactions_and_new_key_modes(temp_node_dir, qapp):
    """Проверка интерактива замка, а также режимов «Новый игрок» и «Вход по ключу»."""
    from portal_volya.ui_desktop.sacred_auth import SacredPinLockWidget

    with VolyaNode(node_dir=temp_node_dir) as node:
        pk = node.identity.pubkey
        node.set_player_pin(pk, "9999")
        dev_id = node.identities_mgr.get_player(pk)

        # 1. Интерактив дуги и кнопок
        widget = SacredPinLockWidget(node, dev_id)
        widget.show()
        qapp.processEvents()
        assert widget.btn_switch.isVisible() is False
        assert widget.btn_new.isVisible() is False
        assert widget.btn_key.isVisible() is False
        assert widget._arc_hovered is False

        hover_ev = QMouseEvent(
            QEvent.MouseMove,
            QPointF(widget.cx, widget.cy + widget.arc_radius - 5),
            QPointF(widget.cx, widget.cy + widget.arc_radius - 5),
            Qt.NoButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        widget.mouseMoveEvent(hover_ev)
        assert widget._arc_hovered is True
        assert widget.btn_switch.isVisible() is False
        assert widget.btn_new.isVisible() is True
        assert widget.btn_key.isVisible() is True

        node.create_neophyte_player("Второй Игрок")
        widget.switch_mode(widget.MODE_PIN)
        widget.mouseMoveEvent(hover_ev)
        assert widget.btn_switch.isVisible() is True

        widget.btn_switch.click()
        assert widget._switch_list_visible is True
        assert widget.switch_list_widget.isVisible() is True

        leave_ev = QMouseEvent(
            QEvent.MouseMove,
            QPointF(10, 10),
            QPointF(10, 10),
            Qt.NoButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        widget.btn_switch.click()
        widget.mouseMoveEvent(leave_ev)
        assert widget._arc_hovered is False
        assert widget.btn_switch.isVisible() is False

        widget.switch_mode(widget.MODE_NEW)
        assert widget.pin_input.isVisible() is False
        assert widget.input_new_name.isVisible() is True
        assert widget.input_new_bio.isVisible() is True
        assert widget.input_new_pin.isVisible() is True

        widget.switch_mode(widget.MODE_KEY)
        assert widget.input_new_name.isVisible() is False
        assert widget.input_key.isVisible() is True
        assert widget.input_key_pin.isVisible() is True
        widget.close()
        qapp.processEvents()

        # 2. Режим MODE_NEW: создание нового игрока
        widget = SacredPinLockWidget(node, node.identities_mgr.get_player(pk))
        widget.show()
        qapp.processEvents()
        widget.switch_mode(widget.MODE_NEW)
        auth_signals = []
        widget.authenticated.connect(lambda: auth_signals.append(True))

        widget._on_submit_new_clicked()
        assert "Укажите вольное имя" in widget.lbl_new_status.text()
        assert len(auth_signals) == 0

        widget.input_new_name.setText("Ладомир Тест")
        widget.input_new_bio.setText("Созидатель")
        widget.input_new_pin.setText("4321")
        widget._on_submit_new_clicked()
        assert len(auth_signals) == 1
        assert node.identities_mgr.get_active_player().username == "Ладомир Тест"

        # 3. Режим MODE_KEY: вход по приватному ключу
        widget.switch_mode(widget.MODE_KEY)
        auth_signals.clear()

        widget.input_key.setText("not_a_valid_hex_key")
        assert widget._key_found_player is None
        assert widget.lbl_name.text() == ""

        first_ident = node.identities_mgr.get_player(pk)
        widget.input_key.setText(first_ident.keypair.private_hex)
        assert widget._key_found_player is not None
        assert widget.lbl_name.text() == first_ident.username

        widget._on_submit_key_clicked()
        assert len(auth_signals) == 1
        widget.close()
        qapp.processEvents()


def test_pin_digits_validation_and_bruteforce_cooldown(temp_node_dir, qapp):
    """Проверка ввода только цифр в PIN-поля и защиты от брутфорса (3 попытки -> 30 сек остывания)."""
    from PySide6.QtTest import QTest
    from PySide6.QtGui import QValidator
    from portal_volya.ui_desktop.sacred_auth import CleanPinInput, SacredPinLockWidget
    from portal_volya.ui_desktop.auth_dialogs import PinCodeModal

    # 1. CleanPinInput принимает только цифры до 4 символов
    clean_pin = CleanPinInput()
    clean_pin.show()
    QTest.keyClicks(clean_pin, "1a2#b3 4x9")
    assert clean_pin.text() == "1234"

    val = clean_pin.validator()
    assert val is not None
    assert val.validate("1234", 0)[0] == QValidator.State.Acceptable
    assert val.validate("abcd", 0)[0] == QValidator.State.Invalid
    assert val.validate("12!4", 0)[0] == QValidator.State.Invalid
    assert val.validate("12345", 0)[0] == QValidator.State.Invalid

    with VolyaNode(node_dir=temp_node_dir) as node:
        pk = node.identity.pubkey
        node.set_player_pin(pk, "5555")
        dev_id = node.identities_mgr.get_player(pk)

        # 2. Поля ввода замка также фильтруют нецифровые символы
        widget = SacredPinLockWidget(node)
        widget.show()
        widget.input_new_pin.clear()
        QTest.keyClicks(widget.input_new_pin, "8abc$ 765")
        assert widget.input_new_pin.text() == "8765"
        widget.input_key_pin.clear()
        QTest.keyClicks(widget.input_key_pin, "43!@210")
        assert widget.input_key_pin.text() == "4321"
        widget.close()

        # 3. Защита от брутфорса в PinCodeModal
        modal = PinCodeModal(dev_id, node=node)
        modal.pin_input.setText("0000")
        assert "Осталось попыток: 2" in modal.lbl_error.text()
        assert modal.pin_input.isEnabled() is True

        modal.pin_input.setText("1111")
        assert "Осталось попыток: 1" in modal.lbl_error.text()
        assert modal.pin_input.isEnabled() is True

        modal.pin_input.setText("2222")
        assert "Подождите" in modal.lbl_error.text()
        assert modal.pin_input.isEnabled() is False
        assert modal.btn_submit.isEnabled() is False
        assert modal.cooldown_remaining > 0

        rem = node.get_pin_lockout_seconds(pk)
        assert rem > 0 and rem <= 30

        modal.cooldown_remaining = 1
        modal._on_cooldown_tick()
        assert modal.cooldown_remaining == 0
        assert modal.pin_input.isEnabled() is True
        assert modal.btn_submit.isEnabled() is True

        modal.pin_input.setText("5555")
        assert dev_id.failed_pin_attempts == 0
        assert node.get_pin_lockout_seconds(pk) == 0

        modal.close()
        qapp.processEvents()


def test_sacred_lock_switch_player_with_pin(temp_node_dir, qapp):
    """Проверка смены игрока на замке: выбор другого игрока, ввод его ПИНа -> активный игрок переключается на узле."""
    from portal_volya.ui_desktop.sacred_auth import SacredPinLockWidget

    with VolyaNode(node_dir=temp_node_dir) as node:
        sigom_pk = node.identities_mgr.get_active_player().pubkey
        node.set_player_pin(sigom_pk, "1234")
        sigom_ident = node.identities_mgr.get_player(sigom_pk)

        p_test, dev_test = node.create_neophyte_player("Test", pin="5678")
        assert node.identities_mgr.get_active_player().username == "Test"

        lock = SacredPinLockWidget(node, dev_test)
        lock.show()
        qapp.processEvents()

        lock._on_switch_player_selected(sigom_ident)
        assert lock.identity.username == "Сигом"

        auth_fired = []
        lock.authenticated.connect(lambda: auth_fired.append(True))
        lock.pin_input.setText("1234")
        qapp.processEvents()

        assert len(auth_fired) == 1
        assert node.identities_mgr.get_active_player().username == "Сигом"
        assert node.identity.username == "Сигом"
        assert node.my_player.username == "Сигом"
