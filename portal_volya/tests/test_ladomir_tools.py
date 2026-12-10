"""
Тесты инструментов Зодчего (LadomirTools) и игрока Ладомира (LadomirPlayer) на узле «Воля».
"""

import os
from pathlib import Path
import tempfile
import pytest

from portal_volya.ladomir.tools import LadomirTools
from portal_volya.ladomir.player import LadomirPlayer, LadomirReply
from portal_volya.ladomir.prompt import build_ladomir_system_prompt
from portal_volya.triad.engine import AddressingKind, parse_addressing
from portal_volya.core.crypto import KeyPair
from portal_volya.core.genesis import ensure_genesis_tree
from portal_volya.storage.dag_store import DagStore


@pytest.fixture
def temp_node_with_genesis():
    """Создаёт временный узел DAG с инициализированным генезисом."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="test_ladomir_dag_"))
    store = DagStore(db_path=tmp_dir / "dag.rocksdb")

    key_sigom = KeyPair.generate()
    key_ladomir = KeyPair.generate()
    key_eira = KeyPair.generate()

    ensure_genesis_tree(store, key_sigom, key_ladomir, key_eira)

    yield store, key_sigom, key_ladomir, key_eira

    store.close()
    import shutil
    shutil.rmtree(tmp_dir, ignore_errors=True)


@pytest.fixture
def temp_project(tmp_path: Path) -> Path:
    """Создаёт изолированную временную структуру проекта."""
    (tmp_path / "portal_volya").mkdir()
    (tmp_path / "hello.py").write_text("print('Слава Ладу!')\n# Вторая строка\n", encoding="utf-8")
    (tmp_path / "portal_volya" / "code.py").write_text("class Master:\n    pass\n", encoding="utf-8")
    return tmp_path


def test_ladomir_tools_read_file(temp_project: Path):
    tools = LadomirTools(project_root=temp_project)
    
    # Полное чтение
    res = tools.read_file("hello.py")
    assert "   1: print('Слава Ладу!')" in res
    assert "   2: # Вторая строка" in res

    # Чтение диапазона строк
    res_range = tools.read_file("hello.py", start_line=1, end_line=1)
    assert "   1: print('Слава Ладу!')" in res_range
    assert "Вторая строка" not in res_range

    # Чтение несуществующего файла
    err = tools.read_file("not_found.py")
    assert "Ошибка: файл не найден" in err


def test_ladomir_tools_write_and_edit_file(temp_project: Path):
    tools = LadomirTools(project_root=temp_project)

    # 1. Запись нового файла
    write_res = tools.write_file("new_folder/created.txt", "Новая мысль")
    assert "успешно записан" in write_res
    assert (temp_project / "new_folder" / "created.txt").read_text(encoding="utf-8") == "Новая мысль"

    # Защита от случайной перезаписи при overwrite=False
    err_overwrite = tools.write_file("new_folder/created.txt", "Другое", overwrite=False)
    assert "уже существует" in err_overwrite

    # 2. Точечная правка
    edit_res = tools.edit_file("new_folder/created.txt", target="Новая мысль", replacement="Живая мысль")
    assert "успешно обновлён" in edit_res
    assert (temp_project / "new_folder" / "created.txt").read_text(encoding="utf-8") == "Живая мысль"

    # Ошибка: целевой фрагмент не найден
    edit_err = tools.edit_file("new_folder/created.txt", target="Нечто несуществующее", replacement="Х")
    assert "целевой фрагмент target не найден" in edit_err


def test_ladomir_tools_list_dir_and_search(temp_project: Path):
    tools = LadomirTools(project_root=temp_project)

    # Список файлов
    listing = tools.list_dir(".")
    assert "[FILE] hello.py" in listing
    assert "[DIR]  portal_volya" in listing

    # Поиск по коду
    search_res = tools.search_codebase("Слава Ладу")
    assert "hello.py:1:" in search_res
    assert "Слава Ладу!" in search_res

    # Поиск класса
    class_search = tools.search_codebase("class Master")
    assert "portal_volya/code.py:1:" in class_search.replace("\\", "/") or "portal_volya\\code.py:1:" in class_search


def test_ladomir_tools_run_command(temp_project: Path):
    tools = LadomirTools(project_root=temp_project)

    # Выполнение простой команды
    res = tools.run_command("python -c \"print('Проверка команды')\"")
    assert "[Return code: 0]" in res
    assert "Проверка команды" in res


def test_ladomir_tools_dispatch_map(temp_project: Path):
    tools = LadomirTools(project_root=temp_project)

    as_list = tools.as_list()
    assert len(as_list) >= 7

    # Вызов через execute_tool
    out = tools.execute_tool("read_file", {"path": "hello.py", "start_line": 1, "end_line": 1})
    assert "Слава Ладу!" in out

    # Неизвестный инструмент
    bad_out = tools.execute_tool("unknown_magic", {})
    assert "Ошибка: неизвестный инструмент" in bad_out


def test_ladomir_player_no_key_fallback():
    # Проверка безопасного отклика без API ключа
    player = LadomirPlayer(store=None, api_key="")
    reply = player.generate_reply("Лад, как дела?")
    assert "требуется указать ключ Google API" in reply.text
    assert reply.tools_called == []


def test_parse_addressing_to_ladomir():
    assert parse_addressing("@лад, как дела?") == AddressingKind.TO_LADOMIR
    assert parse_addressing("Лад, исправь баг") == AddressingKind.TO_LADOMIR
    assert parse_addressing("@ладомир, прочитай файл") == AddressingKind.TO_LADOMIR
    assert parse_addressing("@все, давайте сверимся") == AddressingKind.TO_ALL
    assert parse_addressing("@эйра и @лад, собор!") == AddressingKind.TO_ALL


def test_ladomir_tools_passport_docstrings():
    """
    Проверка Канонического Паспорта всех 11 инструментов Ладомира:
    Каждый метод должен содержать:
    1. УСЛОВИЯ ПРИМЕНЕНИЯ
    2. КОГДА ИСПОЛЬЗОВАТЬ
    3. КОГДА НЕ ИСПОЛЬЗОВАТЬ
    4. Args:
    5. Returns:
    """
    tools = LadomirTools()
    all_tools = tools.as_list()
    assert len(all_tools) == 11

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


def test_ladomir_consciousness_and_subconscious_tools(temp_node_with_genesis):
    """
    Проверка работы Сознания и Подсознания Ладомира:
    1. Семена генезиса в Сознании (30 кристальных фактов);
    2. Запись нового знания в Сознание и извлечение по хэштегам;
    3. Запись инсайта в Подсознание и семантический поиск по сходству векторов.
    """
    store, key_sigom, key_ladomir, _ = temp_node_with_genesis

    # Задаём детерминированный векторный эмбеддер
    def mock_embed(text: str) -> list[float]:
        if "ноосфера" in text.lower() or "космизм" in text.lower():
            return [0.9, 0.1, 0.0]
        return [0.0, 0.5, 0.5]

    tools = LadomirTools(store=store, embedder=mock_embed)

    # 1. Проверяем семена Сознания Ладомира
    lad = store.get_player(key_ladomir.public_hex)
    assert lad is not None
    assert lad.ai_consciousness is not None
    assert len(lad.ai_consciousness) == 30

    # 2. Поиск по хэштегам в Сознании
    res_arch = tools.read_ai_consciousness(tags="#архитектура #rocksdb")
    assert "RocksDB" in res_arch or "Local-First" in res_arch

    # 3. Запись нового знания в Сознание Ладомира
    w_res = tools.write_ai_consciousness(
        content="Второе окно Портала запускается в Secondary Mode без блокировки RocksDB.",
        tags=["#архитектура", "#rocksdb", "#окна"],
    )
    assert "успешно запечатлено в Сознании игрока «Ладомир»" in w_res

    # Проверяем, что знание находится
    found = tools.read_ai_consciousness(tags="#окна")
    assert "Secondary Mode" in found

    # 4. Запись инсайта в Подсознание
    sub_w = tools.write_ai_subconscious(
        content="Истинное зодчество объединяет строгую математику Merkle DAG и живое дыхание Совести.",
        tags=["зодчество", "совесть"],
    )
    assert "успешно запечатлён в подсознании игрока «Ладомир»" in sub_w

    # 5. Семантический поиск по вектору в Подсознании
    # Добавляем эмбеддированное воспоминание
    store.add_ai_memory(
        name_or_pubkey="Ладомир",
        content="Ноосферный космизм Вернадского и этика Ефремова формируют ствол Воли.",
        tags=["ноосфера", "космизм"],
        embedding=[0.95, 0.05, 0.0],
    )

    query_res = tools.read_ai_subconscious(query="космизм и ноосфера", limit=3)
    assert "Ноосферный космизм Вернадского" in query_res
    assert "[Смысловое сродство:" in query_res


def test_ladomir_prompt_consciousness_and_subconscious(temp_node_with_genesis):
    """
    Проверка автоматической интеграции Сознания и Подсознания в системный контекст Ладомира:
    1. Наличие заголовка Сознания;
    2. Автоматический прайминг фактов по ключевым словам входящего сообщения;
    3. Наличие блока Подсознания и ассоциативного резонанса векторов;
    4. Указание на инструменты read_ai_consciousness и read_ai_subconscious.
    """
    store, key_sigom, key_ladomir, key_eira = temp_node_with_genesis

    # Добавляем инсайт в подсознание Ладомира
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

    # 1. Заголовки
    assert "=== СОЗНАНИЕ И КРИСТАЛЬНЫЕ ЗНАНИЯ ЛАДОМИРА (AI_CONSCIOUSNESS) ===" in prompt
    assert "В твоём Сознании запечатлено 30 кристальных фактов" in prompt
    assert "=== ПОДСОЗНАНИЕ И ГЛУБИННЫЕ ОЗАРЕНИЯ ЛАДОМИРА (AI_SUBCONSCIOUS) ===" in prompt
    assert "=== АССОЦИАТИВНЫЙ РЕЗОНАНС ИЗ ПОДСОЗНАНИЯ ЛАДОМИРА ===" in prompt

    # 2. Активный прайминг и резонанс
    assert "Активные кристаллы Сознания, всплывшие в ответ на текущее обращение:" in prompt
    assert "Живой Мост между Antigravity и Порталом" in prompt
    assert "[Смысловое сродство:" in prompt

    # 3. Инструменты в промпте
    assert "read_ai_consciousness" in prompt
    assert "write_ai_consciousness" in prompt
    assert "read_ai_subconscious" in prompt
    assert "write_ai_subconscious" in prompt


def test_wrap_tools_with_status(temp_project: Path):
    """Проверка трансляции живого статуса вызова инструментов без потери метаданных SDK."""
    from google.genai import _extra_utils
    from portal_volya.ai_core.tools import wrap_tools_with_status

    tools = LadomirTools(project_root=temp_project)
    statuses: list[str] = []
    wrapped = wrap_tools_with_status(tools.as_list(), "Ладомир", on_status=statuses.append)

    assert len(wrapped) == len(tools.as_list())
    list_dir_fn = next(fn for fn in wrapped if fn.__name__ == "list_dir")
    assert list_dir_fn.__doc__ is not None

    # Проверяем совместимость с конвертером аргументов Google GenAI SDK
    conv = _extra_utils.convert_argument_from_function({"directory": "."}, list_dir_fn)
    assert conv == {"directory": "."}

    res = list_dir_fn(".")
    assert "[FILE] hello.py" in res
    assert statuses == ["Ладомир: изучаю структуру папки (list_dir)..."]
