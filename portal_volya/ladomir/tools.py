"""
Канонические инструменты Зодчего (Инструменты Ладомира) в Портале «Воля».

Позволяют Ладомиру исследовать кодовую базу, читать и точечно править файлы,
запускать тесты платформы, открывать испытательное окно предпросмотра,
а также взаимодействовать со своим двухуровневым разумом (Сознание и Подсознание).

Каждый инструмент снабжён полным Каноническим Паспортом (назначение, условия применения, параметры, результат).
"""

import locale
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Union

from portal_volya.ai_core.tools import AIConsciousnessTools


class LadomirTools(AIConsciousnessTools):
    """Набор инструментов Ладомира (Мастера-Зодчего) для созидания и правки Портала изнутри."""

    def __init__(
        self,
        store: Any = None,
        project_root: Optional[Union[str, Path]] = None,
        embedder: Optional[Callable[[str], List[float]]] = None,
    ) -> None:
        super().__init__(store=store, default_player_name="Ладомир", embedder=embedder)
        if project_root is not None:
            self.project_root = Path(project_root).resolve()
        else:
            # Корень проекта C:\Volya (на три уровня выше portal_volya/ladomir/tools.py)
            self.project_root = Path(__file__).resolve().parent.parent.parent

    def _resolve_path(self, path_str: str) -> Path:
        """Безопасное разрешение пути относительно корня проекта."""
        p = Path(path_str)
        if not p.is_absolute():
            p = (self.project_root / p).resolve()
        else:
            p = p.resolve()
        return p

    def read_file(
        self,
        path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> str:
        """Чтение содержимого файла кодовой базы проекта с номерами строк.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Перед внесением любых изменений в код, для изучения реализации функций,
            классов, тестов, конфигураций или манифестов проекта. Обязательно перед вызовом edit_file.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для поиска строк по всему проекту (для этого есть
            search_codebase). Не использовать для чтения кристаллов Сознания или Подсознания
            (для них использовать read_ai_consciousness и read_ai_subconscious).

        Args:
            path: Относительный путь к файлу от корня проекта C:\\Volya (ОБЯЗАТЕЛЬНЫЙ). Например: 'portal_volya/node.py'.
            start_line: Начальный номер строки (1-based, включительно) (НЕОБЯЗАТЕЛЬНЫЙ).
            end_line: Конечный номер строки (1-based, включительно) (НЕОБЯЗАТЕЛЬНЫЙ).

        Returns:
            Текст файла с префиксами номеров строк или понятное сообщение об ошибке, если файл не найден.
        """
        try:
            full_path = self._resolve_path(path)
            if not full_path.exists():
                return f"Ошибка: файл не найден: {path}"
            if not full_path.is_file():
                return f"Ошибка: путь указывает на директорию, а не файл: {path}"

            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()

            total_lines = len(lines)
            s = max(1, start_line) if start_line is not None else 1
            e = min(total_lines, end_line) if end_line is not None else total_lines

            if s > total_lines:
                return f"В файле всего {total_lines} строк (запрошена строка {s})."

            output = []
            for idx in range(s, e + 1):
                output.append(f"{idx:4d}: {lines[idx - 1]}")

            return "".join(output)
        except Exception as exc:
            return f"Ошибка при чтении файла {path}: {exc}"

    def edit_file(self, path: str, target: str, replacement: str) -> str:
        """Точечная хирургическая замена существующего блока текста в файле проекта на новый блок.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Для аккуратной правки существующего исходного кода, исправления ошибок,
            добавления методов или рефакторинга. Перед вызовом обязательно прочитай файл через read_file,
            чтобы target совпадал символ в символ с оригиналом.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для создания совершенно новых файлов (для этого
            использовать write_file). Не применять вслепую без предварительного чтения фрагмента через read_file.

        Args:
            path: Относительный путь к файлу проекта (ОБЯЗАТЕЛЬНЫЙ). Например: 'portal_volya/triad/engine.py'.
            target: Точный существующий фрагмент текста для замены с учётом всех отступов и переносов строк (ОБЯЗАТЕЛЬНЫЙ).
            replacement: Новый фрагмент текста, который встанет на место target (ОБЯЗАТЕЛЬНЫЙ).

        Returns:
            Подтверждение успешного обновления файла либо диагностическое сообщение о причине ошибки.
        """
        try:
            full_path = self._resolve_path(path)
            if not full_path.exists():
                return f"Ошибка: файл не существует: {path}"

            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()

            occurrences = content.count(target)
            if occurrences == 0:
                return f"Ошибка в edit_file: целевой фрагмент target не найден в {path}."
            if occurrences > 1:
                return (
                    f"Предупреждение: фрагмент target встречается {occurrences} раз(а) в {path}. "
                    "Уточни фрагмент с окружающим контекстом, чтобы замена была однозначной."
                )

            new_content = content.replace(target, replacement, 1)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(new_content)

            return f"Файл {path} успешно обновлён."
        except Exception as exc:
            return f"Ошибка при правке файла {path}: {exc}"

    def write_file(self, path: str, content: str, overwrite: bool = True) -> str:
        """Создание нового файла в проекте или полная перезапись существующего файла.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Для создания новых модулей, тестов, документации или скриптов.
            Автоматически создаёт все недостающие промежуточные папки.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для частичной правки существующего файла (для этого
            строго использовать edit_file, чтобы не затереть окружающий код). Не использовать для сохранения
            инсайтов разума (для них предназначены write_ai_consciousness и write_ai_subconscious).

        Args:
            path: Относительный путь к создаваемому файлу (ОБЯЗАТЕЛЬНЫЙ). Например: 'portal_volya/tests/test_new.py'.
            content: Полный текст содержимого файла (ОБЯЗАТЕЛЬНЫЙ).
            overwrite: Разрешить ли перезапись существующего файла (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию True).

        Returns:
            Отчёт о создании файла с указанием количества записанных символов.
        """
        try:
            full_path = self._resolve_path(path)
            if full_path.exists() and not overwrite:
                return f"Ошибка: файл уже существует и overwrite=False: {path}"

            full_path.parent.mkdir(parents=True, exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(content)

            return f"Файл {path} успешно записан ({len(content)} символов)."
        except Exception as exc:
            return f"Ошибка при записи файла {path}: {exc}"

    def list_dir(self, directory: str = ".", max_entries: int = 50) -> str:
        """Просмотр содержимого директории проекта с фильтрацией служебных файлов.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Для навигации по структуре каталогов проекта, проверки наличия файлов,
            поиска нужного подкаталога или знакомства с архитектурным разбиением модулей.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для чтения содержимого конкретного файла (для этого
            есть read_file). Не использовать для поиска кода по шаблону текста (использовать search_codebase).

        Args:
            directory: Путь к директории относительно корня проекта (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию '.').
            max_entries: Максимальное число выводимых записей (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию 50).

        Returns:
            Список дочерних папок [DIR] и файлов [FILE] в алфавитном порядке.
        """
        try:
            full_path = self._resolve_path(directory)
            if not full_path.exists() or not full_path.is_dir():
                return f"Ошибка: директория не найдена: {directory}"

            items = []
            for entry in sorted(full_path.iterdir()):
                # Пропускаем служебные каталоги
                if entry.name in (".git", "__pycache__", ".pytest_cache", ".rocksdb", ".aider*"):
                    continue
                tag = "[DIR] " if entry.is_dir() else "[FILE]"
                items.append(f"{tag} {entry.name}")

            truncated = ""
            if len(items) > max_entries:
                truncated = f"\n... и ещё {len(items) - max_entries} элементов."
                items = items[:max_entries]

            return "\n".join(items) + truncated
        except Exception as exc:
            return f"Ошибка при получении списка {directory}: {exc}"

    def search_codebase(self, query: str, path: str = ".", file_pattern: str = "*.py") -> str:
        """Поиск текстовых фрагментов, классов, функций или переменных в кодовой базе проекта.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда неизвестно точное имя файла или строка с объявлением класса/метода,
            для поиска использований функции, импортов, констант или мест возникновения ошибок.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для поиска фактов о Манифесте или соратниках
            (для них есть read_ai_consciousness). Не использовать, если путь к файлу уже точно известен
            (сразу читай через read_file).

        Args:
            query: Искомый текст, имя метода, класса или переменной (ОБЯЗАТЕЛЬНЫЙ). Например: 'def ensure_genesis_tree'.
            path: Директория для поиска (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию корень '.').
            file_pattern: Маска расширения файлов (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию '*.py').

        Returns:
            Список совпадений в формате 'путь:строка: контекст' либо сообщение об отсутствии совпадений.
        """
        try:
            full_path = self._resolve_path(path)
            matches = []
            pattern = re.compile(re.escape(query), re.IGNORECASE)

            for root, dirs, files in os.walk(full_path):
                # Исключаем служебные каталоги
                dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".pytest_cache", "storage")]
                for fname in files:
                    if not fname.endswith(file_pattern.replace("*", "")):
                        continue
                    f_path = Path(root) / fname
                    rel_p = f_path.relative_to(self.project_root)
                    try:
                        with open(f_path, "r", encoding="utf-8", errors="ignore") as f:
                            for idx, line in enumerate(f, 1):
                                if pattern.search(line):
                                    clean_line = line.strip()[:140]
                                    matches.append(f"{rel_p}:{idx}: {clean_line}")
                                    if len(matches) >= 30:
                                        return "\n".join(matches) + "\n... (показаны первые 30 совпадений)"
                    except Exception:
                        continue

            if not matches:
                return f"По запросу «{query}» совпадений не найдено."
            return "\n".join(matches)
        except Exception as exc:
            return f"Ошибка при поиске «{query}»: {exc}"

    @staticmethod
    def _decode_command_output(raw: Optional[bytes]) -> str:
        if not raw:
            return ""
        encodings = ["utf-8", locale.getpreferredencoding(False), "cp1251", "cp866"]
        for enc in encodings:
            try:
                return raw.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("utf-8", errors="replace")

    def run_command(self, command: str, timeout_seconds: int = 60) -> str:
        """Выполнение терминальной команды в изолированном окружении проекта (pytest, git, python).

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Для прогона тестов платформы (например, 'pytest portal_volya/tests/'),
            проверки статуса репозитория ('git status -s'), проверки синтаксиса или установки зависимостей.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для запуска долгоживущих серверов или блокирующих команд.
            Не использовать для чтения или правки файлов (для этого строго использовать read_file и edit_file).

        Args:
            command: Строка консольной команды (ОБЯЗАТЕЛЬНЫЙ). Например: 'pytest portal_volya/tests/test_ladomir_tools.py -v'.
            timeout_seconds: Предельное время ожидания завершения команды в секундах (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию 60).

        Returns:
            Код возврата [Return code] и объединённый вывод стандартных потоков stdout и stderr.
        """
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(self.project_root),
                capture_output=True,
                timeout=timeout_seconds,
            )
            out = self._decode_command_output(proc.stdout).strip()
            err = self._decode_command_output(proc.stderr).strip()
            res_lines = [f"[Return code: {proc.returncode}]"]
            if out:
                res_lines.append("=== STDOUT ===")
                res_lines.append(out[-3000:])  # Хвост до 3000 символов
            if err:
                res_lines.append("=== STDERR ===")
                res_lines.append(err[-1500:])
            return "\n".join(res_lines)
        except subprocess.TimeoutExpired:
            return f"Команда прервана по таймауту ({timeout_seconds} сек): {command}"
        except Exception as exc:
            return f"Ошибка при запуске команды «{command}»: {exc}"

    def launch_preview_portal(self) -> str:
        """Запуск второго (испытательного) окна Портала в автономном процессе предпросмотра.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда завершена модификация графического интерфейса, шейдеров или навигации
            и требуется живая визуальная проверка результатов созидания бок о бок с основным окном.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать, если требуется лишь проверить корректность Python-кода
            (для этого быстрее и надёжнее запустить тесты через run_command).

        Args:
            Нет параметров.

        Returns:
            Подтверждение запуска испытательного процесса предпросмотра в отдельном окне.
        """
        try:
            cmd = [sys.executable, "-m", "portal_volya.ui_desktop.run"]
            subprocess.Popen(
                cmd,
                cwd=str(self.project_root),
                creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0,
            )
            return "Второе окно Портала успешно запущено в режиме предпросмотра (отдельный процесс)!"
        except Exception as exc:
            return f"Не удалось запустить второе окно Портала: {exc}"

    def as_list(self) -> List[Callable]:
        """Список методов для регистрации в Google GenAI SDK (Function Calling)."""
        return [
            self.read_file,
            self.edit_file,
            self.write_file,
            self.list_dir,
            self.search_codebase,
            self.run_command,
            self.launch_preview_portal,
            self.read_ai_consciousness,
            self.write_ai_consciousness,
            self.update_ai_consciousness,
            self.read_ai_subconscious,
            self.write_ai_subconscious,
        ]

    def get_dispatch_map(self) -> Dict[str, Callable]:
        """Словарь диспетчеризации по имени функции."""
        return {
            "read_file": self.read_file,
            "edit_file": self.edit_file,
            "write_file": self.write_file,
            "list_dir": self.list_dir,
            "search_codebase": self.search_codebase,
            "run_command": self.run_command,
            "launch_preview_portal": self.launch_preview_portal,
            "read_ai_consciousness": self.read_ai_consciousness,
            "write_ai_consciousness": self.write_ai_consciousness,
            "update_ai_consciousness": self.update_ai_consciousness,
            "read_ai_subconscious": self.read_ai_subconscious,
            "write_ai_subconscious": self.write_ai_subconscious,
        }

    def execute_tool(self, tool_name: str, args: Dict[str, Any]) -> str:
        """Прямой вызов инструмента по имени."""
        dispatch = self.get_dispatch_map()
        if tool_name not in dispatch:
            return f"Ошибка: неизвестный инструмент «{tool_name}»"
        try:
            return str(dispatch[tool_name](**args))
        except Exception as exc:
            return f"Ошибка выполнения инструмента {tool_name}: {exc}"
