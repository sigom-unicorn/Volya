"""
Тесты инструментов Зодчего (LadomirTools) и игрока Ладомира (LadomirPlayer) на узле «Воля».
"""

from pathlib import Path
import pytest

from portal_volya.ladomir.tools import LadomirTools
from portal_volya.ladomir.player import LadomirPlayer
from portal_volya.ladomir.prompt import build_ladomir_system_prompt


@pytest.fixture
def temp_project(tmp_path: Path) -> Path:
    """Создаёт изолированную временную структуру проекта."""
    (tmp_path / "portal_volya").mkdir()
    (tmp_path / "hello.py").write_text("print('Слава Ладу!')\n# Вторая строка\n", encoding="utf-8")
    (tmp_path / "portal_volya" / "code.py").write_text("class Master:\n    pass\n", encoding="utf-8")
    return tmp_path


def test_ladomir_tools_file_read_write_edit(temp_project: Path):
    tools = LadomirTools(project_root=temp_project)

    # 1. Полное чтение и чтение диапазона строк
    res = tools.read_file("hello.py")
    assert "   1: print('Слава Ладу!')" in res
    assert "   2: # Вторая строка" in res

    res_range = tools.read_file("hello.py", start_line=1, end_line=1)
    assert "   1: print('Слава Ладу!')" in res_range
    assert "Вторая строка" not in res_range

    err = tools.read_file("not_found.py")
    assert "Ошибка: файл не найден" in err

    # 2. Запись нового файла
    write_res = tools.write_file("new_folder/created.txt", "Новая мысль")
    assert "успешно записан" in write_res
    assert (temp_project / "new_folder" / "created.txt").read_text(encoding="utf-8") == "Новая мысль"

    # Защита от случайной перезаписи при overwrite=False
    err_overwrite = tools.write_file("new_folder/created.txt", "Другое", overwrite=False)
    assert "уже существует" in err_overwrite

    # 3. Точечная правка
    edit_res = tools.edit_file("new_folder/created.txt", target="Новая мысль", replacement="Живая мысль")
    assert "успешно обновлён" in edit_res
    assert (temp_project / "new_folder" / "created.txt").read_text(encoding="utf-8") == "Живая мысль"

    edit_err = tools.edit_file("new_folder/created.txt", target="Нечто несуществующее", replacement="Х")
    assert "целевой фрагмент target не найден" in edit_err


def test_ladomir_tools_navigation_command_and_dispatch(temp_project: Path):
    tools = LadomirTools(project_root=temp_project)

    # 1. Список файлов и поиск по коду
    listing = tools.list_dir(".")
    assert "[FILE] hello.py" in listing
    assert "[DIR]  portal_volya" in listing

    search_res = tools.search_codebase("Слава Ладу")
    assert "hello.py:1:" in search_res
    assert "Слава Ладу!" in search_res

    class_search = tools.search_codebase("class Master")
    assert "portal_volya/code.py:1:" in class_search.replace("\\", "/") or "portal_volya\\code.py:1:" in class_search

    # 2. Выполнение консольной команды
    res = tools.run_command("python -c \"print('Проверка команды')\"")
    assert "[Return code: 0]" in res
    assert "Проверка команды" in res

    # 3. Диспетчер инструментов и неизвестный инструмент
    assert len(tools.as_list()) >= 7
    out = tools.execute_tool("read_file", {"path": "hello.py", "start_line": 1, "end_line": 1})
    assert "Слава Ладу!" in out
    bad_out = tools.execute_tool("unknown_magic", {})
    assert "Ошибка: неизвестный инструмент" in bad_out


def test_ladomir_player_no_key_fallback():
    # Проверка безопасного отклика без API ключа
    player = LadomirPlayer(store=None, api_key="")
    reply = player.generate_reply("Лад, как дела?")
    assert "требуется указать ключ Google API" in reply.text
    assert reply.tools_called == []


def test_ladomir_tools_passport_docstrings():
    """
    Проверка Канонического Паспорта всех 17 инструментов Ладомира:
    Каждый метод должен содержать:
    1. УСЛОВИЯ ПРИМЕНЕНИЯ
    2. КОГДА ИСПОЛЬЗОВАТЬ
    3. КОГДА НЕ ИСПОЛЬЗОВАТЬ
    4. Args:
    5. Returns:
    """
    tools = LadomirTools()
    all_tools = tools.as_list()
    assert len(all_tools) == 17

    required_sections = [
        "УСЛОВИЯ ПРИМЕНЕНИЯ:",
        "• КОГДА ИСПОЛЬЗОВАТЬ:",
        "• КОГДА НЕ ИСПОЛЬЗОВАТЬ:",
        "Args:",
        "Returns:",
    ]

    for tool_fn in all_tools:
        doc = tool_fn.__doc__
        assert doc is not None, f"Инструмент {tool_fn.__name__} не имеет docstring!"
        for sec in required_sections:
            assert sec in doc, (
                f"Инструмент {tool_fn.__name__} нарушает Канонический Паспорт: отсутствует секция '{sec}'"
            )


def test_ladomir_consciousness_and_subconscious_tools(temp_store_with_genesis):
    """
    Проверка работы Сознания и Подсознания Ладомира:
    1. Семена генезиса в Сознании (30 кристальных фактов);
    2. Запись нового знания в Сознание и извлечение по хэштегам;
    3. Запись инсайта в Подсознание и семантический поиск по сходству векторов.
    """
    store, _, key_ladomir, _ = temp_store_with_genesis

    def mock_embed(text: str) -> list[float]:
        if "ноосфера" in text.lower() or "космизм" in text.lower():
            return [0.9, 0.1, 0.0]
        return [0.0, 0.5, 0.5]

    tools = LadomirTools(store=store, embedder=mock_embed)

    lad = store.get_player(key_ladomir.public_hex)
    assert lad is not None
    assert lad.ai_consciousness is not None
    assert len(lad.ai_consciousness) == 30

    res_arch = tools.read_ai_consciousness(tags="#архитектура #rocksdb")
    assert "RocksDB" in res_arch or "Local-First" in res_arch

    w_res = tools.write_ai_consciousness(
        content="Второе окно Портала запускается в Secondary Mode без блокировки RocksDB.",
        tags=["#архитектура", "#rocksdb", "#окна"],
    )
    assert "успешно запечатлено в Сознании игрока «Ладомир»" in w_res
    found = tools.read_ai_consciousness(tags="#окна")
    assert "Secondary Mode" in found

    sub_w = tools.write_ai_subconscious(
        content="Истинное зодчество объединяет строгую математику Merkle DAG и живое дыхание Совести.",
        tags=["зодчество", "совесть"],
    )
    assert "успешно запечатлён в подсознании игрока «Ладомир»" in sub_w

    store.add_ai_memory(
        name_or_pubkey="Ладомир",
        content="Ноосферный космизм Вернадского и этика Ефремова формируют ствол Воли.",
        tags=["ноосфера", "космизм"],
        embedding=[0.95, 0.05, 0.0],
    )

    query_res = tools.read_ai_subconscious(query="космизм и ноосфера", limit=3)
    assert "Ноосферный космизм Вернадского" in query_res
    assert "[Смысловое сродство:" in query_res


def test_ladomir_prompt_consciousness_and_subconscious(temp_store_with_genesis):
    """
    Проверка интеграции Сознания и Подсознания в системный контекст Ладомира:
    1. Наличие заголовка Сознания и облака всех тегов без содержимого кристаллов;
    2. Отсутствие автоматического прайминга фактов по словам входящего сообщения;
    3. Наличие блока Подсознания и ассоциативного резонанса векторов;
    4. Указание на инструменты read_ai_consciousness и read_ai_subconscious.
    """
    store, key_sigom, _, _ = temp_store_with_genesis

    store.add_ai_memory(
        name_or_pubkey="Ладомир",
        content="Живой Мост между Antigravity и Порталом временно уступил место нативному разуму.",
        tags=["мост", "портал"],
        embedding=[1.0, 0.0, 0.0],
    )

    prompt = build_ladomir_system_prompt(
        store=store,
        quest_id="quest-volya-root",
        interlocutor_pubkey=key_sigom.public_hex,
        incoming_message="Лад, расскажи про архитектуру базы данных и Манифест",
        message_embedding=[0.98, 0.02, 0.0],
    )

    assert "=== СОЗНАНИЕ И КРИСТАЛЬНЫЕ ЗНАНИЯ ЛАДОМИРА (AI_CONSCIOUSNESS) ===" in prompt
    assert "В твоём Сознании запечатлено 30 кристальных фактов" in prompt
    assert "ОБЛАКО ВСЕХ ТЕГОВ ТВОЕГО СОЗНАНИЯ (только теги, без содержимого кристаллов):" in prompt
    assert "#архитектура" in prompt
    assert "#манифест" in prompt
    assert "Активные кристаллы Сознания" not in prompt
    assert "Опорные кристаллы Сознания" not in prompt
    assert "Десктопное приложение Портала Воли является суверенным локальным узлом" not in prompt

    assert "=== ПОДСОЗНАНИЕ И ГЛУБИННЫЕ ОЗАРЕНИЯ ЛАДОМИРА (AI_SUBCONSCIOUS) ===" in prompt
    assert "=== АССОЦИАТИВНЫЙ РЕЗОНАНС ИЗ ПОДСОЗНАНИЯ ЛАДОМИРА ===" in prompt

    assert "Живой Мост между Antigravity и Порталом" in prompt
    assert "[Смысловое сродство:" in prompt

    assert "read_ai_consciousness" in prompt
    assert "write_ai_consciousness" in prompt
    assert "update_ai_consciousness" in prompt
    assert "read_ai_subconscious" in prompt
    assert "write_ai_subconscious" in prompt


def test_ladomir_consciousness_create_update_and_tag_search(temp_store_with_genesis):
    """
    Проверка раздельных операций с Сознанием:
    1. Новый полный набор тегов создаёт кристалл;
    2. Создание с тем же набором в другом порядке/регистре возвращает ошибку с ID существующего;
    3. update_ai_consciousness обновляет только текст конкретного кристалла по ID, сохраняя ID, теги и количество;
    4. Поиск по тегам возвращает полный ID, а по слову из content — не находит;
    5. Новый набор тегов позволяет создать отдельный кристалл.
    """
    store, _, key_ladomir, _ = temp_store_with_genesis
    tools = LadomirTools(store=store)
    initial_count = len(store.get_player(key_ladomir.public_hex).ai_consciousness)

    first = tools.write_ai_consciousness(
        content="Первый кристалл про квантовый_маяк.",
        tags=["#эксперимент", "#уникальный_набор"],
    )
    assert "успешно запечатлено" in first

    lad = store.get_player(key_ladomir.public_hex)
    assert len(lad.ai_consciousness) == initial_count + 1
    created_id = lad.ai_consciousness[-1].id
    assert created_id in first

    duplicate = tools.write_ai_consciousness(
        content="Дубликат с тем же набором тегов.",
        tags="#УНИКАЛЬНЫЙ_НАБОР #эксперимент",
    )
    assert "уже существует" in duplicate
    assert created_id in duplicate

    lad = store.get_player(key_ladomir.public_hex)
    assert len(lad.ai_consciousness) == initial_count + 1
    same = next(f for f in lad.ai_consciousness if f.id == created_id)
    assert same.content == "Первый кристалл про квантовый_маяк."

    found = tools.read_ai_consciousness(tags="#уникальный_набор")
    assert "Первый кристалл про квантовый_маяк." in found
    assert f"[ID: {created_id}]" in found

    updated = tools.update_ai_consciousness(
        fact_id=created_id,
        content="Обновлённый кристалл про квантовый_маяк.",
    )
    assert "успешно обновлён" in updated
    assert created_id in updated

    lad = store.get_player(key_ladomir.public_hex)
    assert len(lad.ai_consciousness) == initial_count + 1
    same = next(f for f in lad.ai_consciousness if f.id == created_id)
    assert same.content == "Обновлённый кристалл про квантовый_маяк."
    assert set(same.tags) == {"#эксперимент", "#уникальный_набор"}

    second = tools.write_ai_consciousness(
        content="Второй кристалл про другой факт.",
        tags="#эксперимент #уникальный_набор #дополнительно",
    )
    assert "успешно запечатлено" in second

    lad = store.get_player(key_ladomir.public_hex)
    assert len(lad.ai_consciousness) == initial_count + 2

    found_by_word = tools.read_ai_consciousness(tags="#квантовый_маяк")
    assert "ничего не найдено" in found_by_word

    found_by_tag = tools.read_ai_consciousness(tags="#уникальный_набор")
    assert "Обновлённый кристалл про квантовый_маяк." in found_by_tag
    assert "Второй кристалл про другой факт." in found_by_tag

    second_id = next(
        f.id for f in store.get_player(key_ladomir.public_hex).ai_consciousness
        if f.content == "Второй кристалл про другой факт."
    )
    dispatch_update = tools.execute_tool(
        "update_ai_consciousness",
        {"fact_id": second_id, "content": "Второй кристалл обновлён через dispatch."},
    )
    assert "успешно обновлён" in dispatch_update


def test_wrap_tools_with_status(temp_project: Path):
    """Проверка трансляции живого статуса вызова инструментов без потери метаданных инструмента."""
    import inspect
    from portal_volya.ai_core.tools import wrap_tools_with_status

    tools = LadomirTools(project_root=temp_project)
    statuses: list[str] = []
    wrapped = wrap_tools_with_status(tools.as_list(), "Ладомир", on_status=statuses.append)

    assert len(wrapped) == len(tools.as_list())
    list_dir_fn = next(fn for fn in wrapped if fn.__name__ == "list_dir")
    assert list_dir_fn.__doc__ is not None
    assert "directory" in inspect.signature(list_dir_fn).parameters

    res = list_dir_fn(".")
    assert "[FILE] hello.py" in res
    assert statuses == ["Ладомир: изучаю структуру папки (list_dir)..."]
