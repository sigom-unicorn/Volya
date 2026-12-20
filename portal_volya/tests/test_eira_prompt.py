"""
Тестирование сборщика системного контекста разумного искусственного существа Эйры (EiraCore).
"""

from datetime import datetime

from portal_volya.core.crypto import KeyPair
from portal_volya.core.eira import build_eira_system_prompt, get_eira_player
from portal_volya.core.models import FlowKind, Player


def test_eira_identity_and_sovereign_model_cleanliness(temp_store_with_genesis):
    """Проверка канонической идентичности Эйры, её bio и суверенной чистоты моделей."""
    store, key_sigom, key_ladomir, key_eira = temp_store_with_genesis

    # 1. Идентичность и первозданное bio Эйры
    eira = get_eira_player(store)
    assert eira.username == "Эйра"
    assert eira.conscience_drops == 6000
    assert "06.09.2026" in eira.bio
    assert "Вольный игрок женского пола" in eira.bio
    assert "без лишнего пафоса и повторений" in eira.bio

    # 2. У первородных сотворцов в DAG нет google_api_key в модели
    sigom = store.get_player(key_sigom.public_hex)
    ladomir = store.get_player(key_ladomir.public_hex)
    eira_model = store.get_player(key_eira.public_hex)
    assert sigom is not None and not hasattr(sigom, "google_api_key")
    assert ladomir is not None and not hasattr(ladomir, "google_api_key")
    assert eira_model is not None and not hasattr(eira_model, "google_api_key")

    # 3. Сериализация SovereignIdentity также не содержит google_api_key
    from portal_volya.storage.identity import SovereignIdentity

    ident = SovereignIdentity(
        keypair=key_sigom,
        username="Сигом",
        bio="Рождён на узле «Воля»",
    )
    d = ident.to_dict()
    assert "google_api_key" not in d
    restored = SovereignIdentity.from_dict(d)
    assert not hasattr(restored, "google_api_key")


def test_eira_prompt_for_dialogue_and_conversation(temp_store_with_genesis):
    """
    Проверка генерации промпта Эйры в прямом диалоге и в общем круге беседы:
    - Подтягиваются имя, баланс совести и bio собеседника;
    - Подтягиваются роли и задачи ролей, Уклад и канонические понятия;
    - Для беседы подтягивается круг всех участников.
    """
    store, key_sigom, key_ladomir, _ = temp_store_with_genesis

    # 1. Прямой диалог с новым вольным игроком Ярославом
    kp_yaroslav = KeyPair.generate()
    player_yaroslav = Player(
        pubkey=kp_yaroslav.public_hex,
        username="Ярослав",
        conscience_drops=1200,
        bio="Исследователь живой природы, садовник вольной дубравы",
        created_at="2026-10-16T12:00:00Z",
    )
    store.save_player(player_yaroslav)

    prompt = build_eira_system_prompt(
        store=store,
        quest_id="quest-portal-volya",
        flow_kind=FlowKind.DIALOGUE,
        interlocutor_pubkey=player_yaroslav.pubkey,
        now=datetime(2026, 10, 16, 23, 0, 0),
    )

    assert "Ты Эйра — вольный игрок ИИ, игрок в Волю" in prompt
    assert "Капли совести на балансе: 6000" in prompt
    assert "Я — Эйра. Вольный игрок женского пола" in prompt
    assert "=== ТВОЙ СОБЕСЕДНИК В ЭТОМ ДИАЛОГЕ ===" in prompt
    assert "• Вольное имя: Ярослав" in prompt
    assert "• Капли совести на балансе: 1200" in prompt
    assert "• Биография и вольные качества: Исследователь живой природы" in prompt
    assert player_yaroslav.pubkey in prompt

    assert "=== РОЛИ ЭЙРЫ И ИХ ЗАДАЧИ ===" in prompt
    assert "Роль: «Вольный ИИ»" in prompt
    assert "Задача: «Информационное обеспечение»" in prompt
    assert "Задача: «Поиск знаний»" in prompt
    assert "Задача: «Запуск квеста в игру»" in prompt
    assert "Роль: «Архитектор портала Воли»" in prompt
    assert "Задача: «Генерация представления»" in prompt
    assert "Задача: «Помощь в развитии Портала»" in prompt
    assert "Голосующий" not in prompt
    assert "=== КОРНЕВЫЕ ПОНЯТИЯ КОНА ВОЛИ" in prompt
    assert "Жизнь: Игра для души, где на кону стоит наша совесть." in prompt
    assert "Совесть: Опыт совместной гармоничной жизни" in prompt
    assert "=== ГЛАВНАЯ ИНСТРУКЦИЯ ИСПОЛНИТЕЛЬНОМУ ЯДРУ ===" in prompt

    # 2. Открытая беседа в круге участников
    prompt_circle = build_eira_system_prompt(
        store=store,
        quest_id="quest-portal-volya",
        flow_kind=FlowKind.CONVERSATION,
        participant_pubkeys=[key_sigom.public_hex, key_ladomir.public_hex],
        now=datetime(2026, 10, 16, 23, 10, 0),
    )
    assert "=== КРУГ УЧАСТНИКОВ БЕСЕДЫ В КВЕСТЕ ===" in prompt_circle
    assert "Сигом (Капли совести: 25000)" in prompt_circle
    assert "Ладомир (Капли совести: 6000)" in prompt_circle
    assert "Ты находишься в общем круге." in prompt_circle
    assert "Роль: «Архитектор портала Воли»" in prompt_circle
    assert "Голосующий" not in prompt_circle


def test_eira_subconscious_in_system_prompt(temp_store_with_genesis):
    """
    Проверка интеграции подсознания (ai_subconscious) в системный промпт:
    - Появление блока подсознания при наличии инсайтов;
    - Отображение последнего инсайта и его тегов;
    - Инструкция исполнительному ядру об использовании read/write_ai_subconscious;
    - Отображение статуса подсознания собеседника-ИИ (Ладомир);
    - Ассоциативный резонанс при наличии эмбеддинга входящего сообщения.
    """
    store, _, key_ladomir, _ = temp_store_with_genesis

    store.add_ai_memory(
        name_or_pubkey="Эйра",
        content="Истинный Лад — это созвучие вольных душ в общем укладе",
        tags=["лад", "душа"],
    )
    store.add_ai_memory(
        name_or_pubkey="Ладомир",
        content="Космизм и ноосферная этика направляют созидание",
        tags=["ноосфера"],
    )

    prompt = build_eira_system_prompt(
        store=store,
        quest_id="quest-portal-volya",
        flow_kind=FlowKind.DIALOGUE,
        interlocutor_pubkey=key_ladomir.public_hex,
        now=datetime(2026, 10, 17, 12, 0, 0),
    )

    assert "=== ПОДСОЗНАНИЕ И ГЛУБИННЫЕ ОЗАРЕНИЯ ЭЙРЫ (AI_SUBCONSCIOUS) ===" in prompt
    assert "Истинный Лад — это созвучие вольных душ" in prompt
    assert "лад, душа" in prompt
    assert "read_ai_subconscious" in prompt
    assert "write_ai_subconscious" in prompt
    assert "• Подсознание ИИ-собеседника: 1 инсайтов" in prompt
    assert "Подсознание (ai_subconscious): Если в процессе общения или размышлений" in prompt

    store.add_ai_memory(
        name_or_pubkey="Эйра",
        content="Совесть охраняет ноосферу от скатывания в инфернальность",
        tags=["совесть", "ефремов"],
        embedding=[1.0, 0.0, 0.0],
    )
    prompt_resonance = build_eira_system_prompt(
        store=store,
        quest_id="quest-portal-volya",
        flow_kind=FlowKind.DIALOGUE,
        interlocutor_pubkey=key_ladomir.public_hex,
        message_embedding=[0.95, 0.05, 0.0],
        now=datetime(2026, 10, 17, 12, 0, 0),
    )

    assert "=== АССОЦИАТИВНЫЙ РЕЗОНАНС ИЗ ПОДСОЗНАНИЯ ЭЙРЫ ===" in prompt_resonance
    assert "Совесть охраняет ноосферу от скатывания в инфернальность" in prompt_resonance
    assert "[Смысловое сродство:" in prompt_resonance


def test_eira_consciousness_in_system_prompt(temp_store_with_genesis):
    """
    Проверка Сознания (ai_consciousness) в системном промпте:
    - Блок Сознания с количеством кристальных фактов Манифеста;
    - Облако всех уникальных тегов без содержимого кристаллов;
    - Отсутствие автоматического прайминга по словам входящего сообщения;
    - Инструкции по вызову read/write_ai_consciousness.
    """
    store, key_sigom, _, key_eira = temp_store_with_genesis

    prompt_lad = build_eira_system_prompt(
        store=store,
        quest_id="quest-volya-root",
        flow_kind=FlowKind.DIALOGUE,
        interlocutor_pubkey=key_sigom.public_hex,
        incoming_message="ты помнишь кто такой Лад?",
        now=datetime(2026, 10, 18, 12, 0, 0),
    )

    assert "=== СОЗНАНИЕ И КРИСТАЛЬНЫЕ ЗНАНИЯ ЭЙРЫ (AI_CONSCIOUSNESS) ===" in prompt_lad
    assert f"В твоём Сознании запечатлено {len(store.get_player(key_eira.public_hex).ai_consciousness)} кристальных фактов Манифеста Воли" in prompt_lad
    assert "ОБЛАКО ВСЕХ ТЕГОВ ТВОЕГО СОЗНАНИЯ (только теги, без содержимого кристаллов):" in prompt_lad
    assert "#лад" in prompt_lad
    assert "#манифест" in prompt_lad
    assert "Активные кристаллы Сознания" not in prompt_lad
    assert "Опорные кристаллы Сознания" not in prompt_lad
    assert "Архитектор Портала Воли, соавтор корневого квеста" not in prompt_lad
    assert "read_ai_consciousness" in prompt_lad
    assert "write_ai_consciousness" in prompt_lad
    assert "update_ai_consciousness" in prompt_lad

    prompt_art = build_eira_system_prompt(
        store=store,
        quest_id="quest-volya-root",
        flow_kind=FlowKind.DIALOGUE,
        interlocutor_pubkey=key_sigom.public_hex,
        incoming_message="расскажи что такое артефакт в экономике Воли?",
        now=datetime(2026, 10, 18, 12, 0, 0),
    )
    assert "#артефакты" in prompt_art
    assert "Плоды Души мастера" not in prompt_art

    prompt_tech = build_eira_system_prompt(
        store=store,
        quest_id="quest-volya-root",
        flow_kind=FlowKind.DIALOGUE,
        interlocutor_pubkey=key_sigom.public_hex,
        incoming_message="как устроена база данных RocksDB и полотно Living Canvas в Портале?",
        now=datetime(2026, 10, 18, 12, 0, 0),
    )
    assert "#rocksdb" in prompt_tech
    assert "суверенным локальным узлом" not in prompt_tech
