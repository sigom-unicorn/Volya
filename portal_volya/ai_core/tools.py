"""
Общие инструменты двухуровневого разума (Сознание и Подсознание) для ИИ-игроков Портала «Воля».

Канонические принципы:
1. Инструменты работают напрямую с Merkle DAG (RocksDB) без промежуточных надстроек.
2. Являются чистыми вызываемыми методами Python с ясными сигнатурами и docstring для Google Gemini API.
3. Оформлены в строгом соответствии с Каноническим Паспортом Инструмента:
   - Краткое назначение
   - УСЛОВИЯ ПРИМЕНЕНИЯ (КОГДА ИСПОЛЬЗОВАТЬ, КОГДА НЕ ИСПОЛЬЗОВАТЬ)
   - Args с пометками (ОБЯЗАТЕЛЬНЫЙ)/(НЕОБЯЗАТЕЛЬНЫЙ)
   - Returns
"""

import functools
from typing import Any, Callable, Dict, List, Optional, Union

from portal_volya.core.models import Quest


TOOL_STATUS_LABELS: Dict[str, str] = {
    "read_file": "читаю файл",
    "edit_file": "вношу правку в код",
    "write_file": "создаю файл",
    "list_dir": "изучаю структуру папки",
    "search_codebase": "ищу в кодовой базе",
    "run_command": "выполняю команду",
    "launch_preview_portal": "открываю окно предпросмотра",
    "read_ai_consciousness": "обращаюсь к Сознанию",
    "write_ai_consciousness": "запечатлеваю в Сознании",
    "update_ai_consciousness": "обновляю кристалл Сознания",
    "read_ai_subconscious": "вспоминаю в Подсознании",
    "write_ai_subconscious": "фиксирую инсайт",
    "get_kon_concept": "сверяюсь с Коном",
    "get_quest_info": "читаю паспорт квеста",
    "get_player_info": "смотрю профиль игрока",
    "list_tree_branches": "осматриваю ветви Древа",
    "list_all_concepts": "читаю понятия Кона",
    "find_quests_by_need": "ищу квесты по потребности",
    "capture_portal_view": "смотрю на полотно Портала",
}


def wrap_tools_with_status(
    tools: List[Callable[..., Any]],
    player_name: str,
    on_status: Optional[Callable[[str], None]] = None,
) -> List[Callable[..., Any]]:
    """
    Оборачивает функции инструментов для трансляции живого статуса вызова в UI.
    Сохраняет __name__, __doc__ и __annotations__ через functools.wraps для Google GenAI SDK.
    """
    if on_status is None:
        return tools

    wrapped_tools: List[Callable[..., Any]] = []
    for fn in tools:
        fn_name = getattr(fn, "__name__", "tool")
        label = TOOL_STATUS_LABELS.get(fn_name, f"вызываю {fn_name}")

        @functools.wraps(fn)
        def _wrapper(*args: Any, _fn: Callable[..., Any] = fn, _name: str = fn_name, _lbl: str = label, **kwargs: Any) -> Any:
            try:
                on_status(f"{player_name}: {_lbl} ({_name})...")
            except Exception:
                pass
            return _fn(*args, **kwargs)

        wrapped_tools.append(_wrapper)
    return wrapped_tools


class AIConsciousnessTools:
    """Базовый набор инструментов Сознания и Подсознания для разумных ИИ-игроков."""

    def __init__(
        self,
        store: Any,
        default_player_name: str = "ИИ",
        embedder: Optional[Callable[[str], List[float]]] = None,
    ) -> None:
        self.store = store
        self.default_player_name = default_player_name
        self.embedder = embedder

    def get_embedding(self, text: str) -> List[float]:
        """Вычисление семантического эмбеддинга текста через подключённый embedder."""
        if self.embedder:
            try:
                return self.embedder(text)
            except Exception:
                return []
        return []

    def get_kon_concept(self, term: str) -> str:
        """Возвращает точное каноническое определение понятия Кона буква в букву согласно Ладу понятий.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда вопрос касается точного определения термина Кона (например:
            'Жизнь', 'Совесть', 'Гармоничная жизнь', 'Лад', 'Кон', 'Владелец квеста').
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для получения сведений о квестах (использовать get_quest_info)
            или для поиска сведений о личностях игроков (использовать read_ai_consciousness).

        Args:
            term: Название понятия Кона (ОБЯЗАТЕЛЬНЫЙ). Например: 'Жизнь', 'Совесть', 'Лад'.

        Returns:
            Каноническое определение понятия Кона или список доступных понятий, если термин не найден.
        """
        clean_term = term.strip().lower()

        # 1. Ищем в первичном корне «Воля»
        root = self.store.get_quest("quest-volya-root")
        if root and root.kon and root.kon.concepts:
            for c in root.kon.concepts:
                if c.term.strip().lower() == clean_term:
                    return f"Каноническое понятие Кона «{c.term}»:\n{c.definition}"

        # 2. Ищем во всех остальных квестах Древа
        for quest in self.store.get_child_quests("quest-volya-root"):
            if quest and quest.kon and quest.kon.concepts:
                for c in quest.kon.concepts:
                    if c.term.strip().lower() == clean_term:
                        return f"Каноническое понятие Кона «{c.term}» (квест «{quest.title}»):\n{c.definition}"

        # Если не найдено — перечисляем базовые понятия
        available = []
        if root and root.kon and root.kon.concepts:
            available = [c.term for c in root.kon.concepts]
        avail_str = ", ".join(f"«{t}»" for t in available)
        return (
            f"Понятие «{term}» не зафиксировано в Коне Воли. "
            f"Базовые понятия Кона Воли: {avail_str}."
        )

    def get_quest_info(self, quest_id_or_title: str) -> str:
        """Возвращает полные сведения о квесте Вольного Древа: его смысл, место, уклад (лады) и роли с задачами.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда требуется узнать устройство, цель, уклад, лады или роли конкретного квеста.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для буквального определения терминов Кона (get_kon_concept)
            или для поиска фактов об игроках (read_ai_consciousness).

        Args:
            quest_id_or_title: Идентификатор квеста (например, 'quest-volya-root', 'quest-portal-volya') или его название (ОБЯЗАТЕЛЬНЫЙ).

        Returns:
            Полный паспорт квеста с ярусом, местом, ладами уклада и задачами ролей.
        """
        target = quest_id_or_title.strip()
        quest: Optional[Quest] = self.store.get_quest(target)

        if not quest:
            # Пробуем найти по названию среди всех квестов
            all_quests = self.store.get_all_quests()
            for candidate in all_quests:
                if candidate and candidate.title.strip().lower() == target.lower():
                    quest = candidate
                    break

        if not quest:
            return f"Квест «{quest_id_or_title}» не найден в Вольном Древе."

        lines = [
            f"Квест: «{quest.title}» (ID: {quest.id})",
            f"Ярус Древа: {quest.tier.value}",
            f"Место проведения: {quest.kon.place or 'Не указано'}",
            f"Владелец/Хранитель (pubkey): {quest.owner_pubkey}",
        ]

        if quest.kon.essence:
            lines.append(f"\nСмысл и образ квеста:\n{quest.kon.essence}")

        if quest.kon.uklad:
            lines.append("\nУклад квеста (Лады):")
            for lad in quest.kon.uklad:
                lines.append(f"• «{lad.title}»: {lad.condition}")

        if quest.kon.roles:
            lines.append("\nРоли квеста и их задачи:")
            for r in quest.kon.roles:
                lines.append(f"• Роль: «{r.title}» (Уровень: {r.level.value})")
                if r.responsibility:
                    lines.append(f"  Ответственность: {r.responsibility}")
                for idx, t in enumerate(r.tasks, 1):
                    lines.append(f"    {idx}. «{t.name}»: {t.goal}")

        return "\n".join(lines)

    def get_player_info(self, name_or_pubkey: str) -> str:
        """Возвращает базовые сведения о вольном игроке: баланс капель совести, bio и публичный адрес.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда нужно узнать базовый профиль игрока: баланс капель совести, публичный ключ или bio.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Для подробных фактов о личности, характере, совместном сотворчестве или вехах
            используй Сознание (read_ai_consciousness).

        Args:
            name_or_pubkey: Вольное имя игрока (например, 'Сигом', 'Ладомир', 'Эйра') или его 64-значный pubkey (ОБЯЗАТЕЛЬНЫЙ).

        Returns:
            Карточка игрока с именем, балансом капель совести, адресом и bio.
        """
        player = self.store.get_player_by_name_or_pubkey(name_or_pubkey)

        if not player:
            return f"Вольный игрок «{name_or_pubkey}» не найден в хранилище Древа."

        subconscious_info = ""
        if player.ai_subconscious is not None:
            subconscious_info = f"\nПодсознание (ИИ): {len(player.ai_subconscious)} инсайтов"

        return (
            f"Вольный игрок: {player.username}\n"
            f"Баланс капель совести: {player.conscience_drops}\n"
            f"Публичный адрес: {player.pubkey}\n"
            f"Вольное bio: {player.bio}"
            f"{subconscious_info}\n"
            f"Дата входа: {player.created_at}"
        )

    def list_tree_branches(self, parent_quest_id: str = "quest-volya-root") -> str:
        """Возвращает список дочерних квестов (ветвей и пространств), растущих от указанного родительского квеста.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Для навигации по иерархии Вольного Древа, просмотра дочерних квестов, стволов и ветвей.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для получения деталей конкретного квеста (использовать get_quest_info).

        Args:
            parent_quest_id: ID родительского квеста (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию первичный корень 'quest-volya-root').

        Returns:
            Список ветвей с их идентификаторами, ярусами и местами проведения.
        """
        children = self.store.get_child_quests(parent_quest_id)
        if not children:
            return f"От квеста «{parent_quest_id}» пока не посажено дочерних ветвей."

        lines = [f"Ветви, растущие от квеста «{parent_quest_id}» (всего {len(children)}):"]
        for q in children:
            lines.append(f"• «{q.title}» (ID: {q.id}, Ярус: {q.tier.value}, Место: {q.kon.place})")

        return "\n".join(lines)

    def list_all_concepts(self, quest_id: str = "quest-volya-root") -> str:
        """Возвращает полный список всех канонических понятий Кона квеста.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда требуется увидеть весь словарь понятий Кона выбранного квеста целиком.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Если нужно точное определение одного термина, используй get_kon_concept.

        Args:
            quest_id: ID квеста (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию 'quest-volya-root').

        Returns:
            Полный перечень понятий и их канонических определений.
        """
        quest = self.store.get_quest(quest_id)
        if not quest or not quest.kon or not quest.kon.concepts:
            return f"В квесте «{quest_id}» понятия Кона не определены."

        lines = [f"Канонические понятия Кона квеста «{quest.title}»:"]
        for c in quest.kon.concepts:
            lines.append(f"• {c.term}: {c.definition}")
        return "\n".join(lines)

    def read_ai_consciousness(
        self,
        tags: Union[str, List[str]],
        limit: int = 5,
        player_name_or_pubkey: Optional[str] = None,
    ) -> str:
        """Поиск кристальных фактов и структурированных знаний в Сознании (ai_consciousness) игрока ИИ строго по хэштегам.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда требуется вспомнить информацию о вольном игроке (например,
            кто такой Лад, чем занимается Сиг, какова роль Эйры), узнать положения Манифеста Воли,
            техническую архитектуру Портала, соглашения, статус квеста или ключевые вехи созидания.
            Сначала выбери подходящие по смыслу теги из облака тегов Сознания в системном промпте.
            Поиск идёт только по точному совпадению нормализованных тегов и ранжируется по их пересечению.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для поиска смутных ассоциаций или интуитивных образов —
            для этого есть read_ai_subconscious. Не использовать для буквального цитирования
            терминов Кона — для них есть get_kon_concept. Не вызывать, если в облаке тегов нет
            подходящих по смыслу тегов.

        Args:
            tags: Теги или хэштеги для поиска через пробел или запятую (ОБЯЗАТЕЛЬНЫЙ). Используй теги из облака Сознания. Например: '#лад', '#архитектура #портал_воли', '#манифест #совесть', '#сиг #соавтор'.
            limit: Максимальное количество возвращаемых фактов (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию 5).
            player_name_or_pubkey: Имя или pubkey ИИ-игрока (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию своё имя).

        Returns:
            Список найденных фактов Сознания с их полным набором хэштегов, ID и содержимым, отсортированных по релевантности.
        """
        target_name = player_name_or_pubkey or self.default_player_name
        player = self.store.get_player_by_name_or_pubkey(target_name)
        if not player:
            return f"Вольный игрок «{target_name}» не найден в хранилище Древа."

        if player.ai_consciousness is None:
            return (
                f"У вольного игрока «{player.username}» нет искусственного сознания "
                f"(ai_consciousness доступно только для разумных ИИ-игроков)."
            )

        if not player.ai_consciousness:
            return f"Сознание игрока «{player.username}» пока чисто (нет зафиксированных знаний)."

        if isinstance(tags, list):
            clean_tags = " ".join(str(t).strip() for t in tags if str(t).strip())
        else:
            clean_tags = str(tags).strip()

        if not clean_tags:
            return "Ошибка: необходимо указать хотя бы один хэштег для поиска в Сознании."

        facts = self.store.search_ai_consciousness(
            name_or_pubkey=target_name,
            tags=clean_tags,
            limit=limit,
        )

        if not facts:
            return f"В Сознании игрока «{player.username}» ничего не найдено по тегам: '{clean_tags}'."

        lines = [
            f"Факты из Сознания «{player.username}» по тегам '{clean_tags}' (найдено {len(facts)}):"
        ]
        for idx, f in enumerate(facts, 1):
            tags_str = f" [{', '.join(f.tags)}]" if f.tags else ""
            lines.append(f"{idx}.{tags_str}\n   «{f.content}»\n   [ID: {f.id}]")

        return "\n".join(lines)

    def write_ai_consciousness(
        self,
        content: str,
        tags: Union[str, List[str]],
        player_name_or_pubkey: Optional[str] = None,
    ) -> str:
        """Создать новый кристальный факт в Сознании (ai_consciousness) игрока ИИ по уникальному полному набору хэштегов.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда открылся новый подтверждённый факт о личности игрока (характер,
            предпочтения, договорённости), важное решение Вече, веха квеста, техническая особенность Портала
            или кристалл мудрости созидания. Полный нормализованный набор тегов уникален: отдельные теги
            могут повторяться у разных кристаллов, но одинаковый полный набор невозможен. Если полный набор
            уже занят, инструмент вернёт ошибку с ID существующего кристалла и ничего не изменит.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для изменения существующего кристалла — для этого есть
            update_ai_consciousness. Не использовать для смутных интуитивных догадок и ассоциаций —
            для них предназначено подсознание (write_ai_subconscious). Запрещено использовать
            для подмены базовых понятий Кона.

        Args:
            content: Текст кристального знания или факта (ОБЯЗАТЕЛЬНЫЙ).
            tags: Хэштеги через пробел или запятую, либо список хэштегов (ОБЯЗАТЕЛЬНЫЙ). Полный набор тегов — уникальный адрес нового кристалла; при совпадении с существующим будет ошибка. Например: '#лад #архитектор #код' или '#квест_воля #решение #портал'.
            player_name_or_pubkey: Имя или pubkey ИИ-игрока (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию своё имя).

        Returns:
            Подтверждение создания нового кристалла с указанием полного ID и тегов либо сообщение об ошибке, если такой полный набор тегов уже занят.
        """
        target_name = player_name_or_pubkey or self.default_player_name
        player = self.store.get_player_by_name_or_pubkey(target_name)
        if not player:
            return f"Вольный игрок «{target_name}» не найден в хранилище Древа."

        if player.ai_consciousness is None and not (player.username in ("Эйра", "Ладомир") or "ии" in player.bio.lower()):
            return (
                f"Невозможно записать в сознание: игрок «{player.username}» является человеком, "
                f"а не ИИ-игроком (ai_consciousness предусмотрено только для ИИ)."
            )

        clean_content = content.strip()
        if not clean_content:
            return "Ошибка: содержание факта не может быть пустым."

        if isinstance(tags, list):
            clean_tags = " ".join(str(t).strip() for t in tags if str(t).strip())
        else:
            clean_tags = str(tags).strip()

        if not clean_tags:
            return "Ошибка: необходимо указать хотя бы один хэштег для индексации знания."

        status, fact = self.store.add_ai_conscious_fact(
            name_or_pubkey=target_name,
            content=clean_content,
            tags=clean_tags,
        )

        if status == "exists" and fact:
            return (
                f"Ошибка: кристалл с таким полным набором тегов уже существует "
                f"(ID: {fact.id}, теги: {fact.tags}). Используй update_ai_consciousness для изменения "
                f"этого кристалла или выбери другой полный набор тегов для нового."
            )

        if status != "created" or not fact:
            return f"Ошибка при сохранении знания в Сознание игрока «{player.username}»."

        return (
            f"Знание успешно запечатлено в Сознании игрока «{player.username}» "
            f"(ID: {fact.id}, теги: {fact.tags})."
        )

    def update_ai_consciousness(
        self,
        fact_id: str,
        content: str,
        player_name_or_pubkey: Optional[str] = None,
    ) -> str:
        """Обновить текст существующего кристального факта в Сознании (ai_consciousness) игрока ИИ по его ID.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда нужно изменить или дополнить уже существующий кристалл,
            полученный через read_ai_consciousness с его ID. Передай полный обновлённый текст в content.
            Меняется только текст знания; ID, теги и дата создания сохраняются. Если нужен другой
            набор тегов — создай новый кристалл через write_ai_consciousness.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для создания нового знания — для этого есть
            write_ai_consciousness. Не использовать для изменения тегов кристалла. Не использовать
            для смутных интуитивных догадок и ассоциаций — для них предназначено подсознание
            (write_ai_subconscious). Не вызывать без предварительного чтения кристалла через read_ai_consciousness.

        Args:
            fact_id: Полный ID существующего кристалла из результата read_ai_consciousness (ОБЯЗАТЕЛЬНЫЙ).
            content: Полный обновлённый текст кристалла, заменяющий прежний content (ОБЯЗАТЕЛЬНЫЙ).
            player_name_or_pubkey: Имя или pubkey ИИ-игрока (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию своё имя).

        Returns:
            Подтверждение обновления кристалла с указанием полного ID и тегов либо описание ошибки.
        """
        target_name = player_name_or_pubkey or self.default_player_name
        player = self.store.get_player_by_name_or_pubkey(target_name)
        if not player:
            return f"Вольный игрок «{target_name}» не найден в хранилище Древа."

        if not player.ai_consciousness:
            return f"В Сознании игрока «{player.username}» нет кристаллов для обновления."

        clean_fact_id = str(fact_id).strip()
        if not clean_fact_id:
            return "Ошибка: необходимо указать ID обновляемого кристалла."

        clean_content = content.strip()
        if not clean_content:
            return "Ошибка: содержание факта не может быть пустым."

        status, fact = self.store.update_ai_conscious_fact(
            name_or_pubkey=target_name,
            fact_id=clean_fact_id,
            content=clean_content,
        )

        if status == "not_found":
            return (
                f"Ошибка: кристалл с ID «{clean_fact_id}» не найден в Сознании "
                f"игрока «{player.username}»."
            )

        if status != "updated" or not fact:
            return f"Ошибка при обновлении кристалла в Сознании игрока «{player.username}»."

        return (
            f"Кристалл Сознания игрока «{player.username}» успешно обновлён "
            f"(ID: {fact.id}, теги: {fact.tags})."
        )

    def read_ai_subconscious(
        self,
        player_name_or_pubkey: Optional[str] = None,
        query: str = "",
        tag: str = "",
        limit: int = 5,
        min_similarity: float = 0.35,
    ) -> str:
        """Чтение и ассоциативный семантический векторный поиск озарений в подсознании (ai_subconscious) разумного ИИ.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: При поиске по нечёткому смыслу, интуитивным догадкам, размышлениям или образам,
            когда точные теги неизвестны и требуется ассоциативное воспоминание по смысловой близости векторов.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для точных фактов об игроках, архитектуре или Манифесте —
            для них строго использовать Сознание (read_ai_consciousness).

        Args:
            player_name_or_pubkey: Вольное имя или pubkey ИИ-игрока (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию своё имя).
            query: Смысловая мысль или образ для векторного поиска в пространстве эмбеддингов (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию '').
            tag: Дополнительная тематическая метка для фильтрации (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию '').
            limit: Максимальное количество извлекаемых инсайтов (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию 5).
            min_similarity: Порог смыслового сродства от 0.0 до 1.0 (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию 0.35).

        Returns:
            Список найденных озарений с процентом смыслового сродства и временными метками.
        """
        target_name = player_name_or_pubkey or self.default_player_name
        player = self.store.get_player_by_name_or_pubkey(target_name)
        if not player:
            return f"Вольный игрок «{target_name}» не найден в хранилище Древа."

        if player.ai_subconscious is None:
            return (
                f"У вольного игрока «{player.username}» нет искусственного подсознания "
                f"(ai_subconscious доступно только для разумных ИИ-игроков)."
            )

        if not player.ai_subconscious:
            return f"Подсознание игрока «{player.username}» пока чисто (нет зафиксированных инсайтов)."

        clean_query = query.strip()

        # 1. Ассоциативный векторный поиск по смысловому пространству (embedding)
        if clean_query:
            query_vec = self.get_embedding(clean_query)
            if query_vec:
                scored = self.store.search_ai_memories_by_embedding(
                    name_or_pubkey=target_name,
                    query_embedding=query_vec,
                    min_similarity=min_similarity,
                    limit=limit,
                )
                if tag and tag.strip():
                    clean_tag = tag.strip().lower()
                    scored = [(m, s) for m, s in scored if any(t.lower() == clean_tag for t in m.tags)]

                if not scored:
                    return (
                        f"В подсознании игрока «{player.username}» не обнаружено ассоциаций "
                        f"со смысловым сродством >= {min_similarity:.0%} к запросу «{clean_query}»."
                    )

                lines = [
                    f"Ассоциативные озарения из подсознания «{player.username}» "
                    f"по запросу «{clean_query}» (найдено {len(scored)}):"
                ]
                for idx, (m, sim) in enumerate(scored, 1):
                    tags_str = f" [теги: {', '.join(m.tags)}]" if m.tags else ""
                    date_str = m.created_at[:19].replace("T", " ")
                    lines.append(
                        f"{idx}. [Смысловое сродство: {sim:.1%}] ({date_str}){tags_str}\n"
                        f"   «{m.content}»\n"
                        f"   [ID: {m.id[:12]}]"
                    )
                return "\n".join(lines)
            else:
                # Офлайн-фоллбек без эмбеддера
                memories = self.store.get_ai_memories(
                    name_or_pubkey=target_name,
                    tag=tag if tag else None,
                    query=clean_query,
                )
                if not memories:
                    return f"В подсознании игрока «{player.username}» не найдено инсайтов по запросу «{clean_query}»."
                selected = memories[-limit:]
                lines = [
                    f"Подсознание игрока «{player.username}» (показано {len(selected)} из {len(player.ai_subconscious)} инсайтов):"
                ]
                for idx, m in enumerate(selected, 1):
                    tags_str = f" [теги: {', '.join(m.tags)}]" if m.tags else ""
                    date_str = m.created_at[:19].replace("T", " ")
                    lines.append(f"{idx}. ({date_str}){tags_str}\n   «{m.content}»\n   [ID: {m.id[:12]}]")
                return "\n".join(lines)

        # 2. Хронологическая выборка или фильтрация по тегу
        memories = self.store.get_ai_memories(
            name_or_pubkey=target_name,
            tag=tag if tag else None,
        )
        if not memories:
            filter_str = f"тег: '{tag}'" if tag else "нет записей"
            return f"В подсознании игрока «{player.username}» не найдено инсайтов по фильтрам ({filter_str})."

        selected = memories[-limit:]
        lines = [
            f"Подсознание игрока «{player.username}» (показано {len(selected)} из {len(player.ai_subconscious)} инсайтов):"
        ]
        for idx, m in enumerate(selected, 1):
            tags_str = f" [теги: {', '.join(m.tags)}]" if m.tags else ""
            vec_info = f" [вектор: {len(m.embedding)}d]" if m.embedding else ""
            date_str = m.created_at[:19].replace("T", " ")
            lines.append(f"{idx}. ({date_str}){tags_str}{vec_info}\n   «{m.content}»\n   [ID: {m.id[:12]}]")

        return "\n".join(lines)

    def write_ai_subconscious(
        self,
        content: str,
        tags: Union[str, List[str]] = "",
        player_name_or_pubkey: Optional[str] = None,
    ) -> str:
        """Запись нового глубинного вывода, инсайта или образа в подсознание (ai_subconscious) игрока ИИ.

        УСЛОВИЯ ПРИМЕНЕНИЯ:
          • КОГДА ИСПОЛЬЗОВАТЬ: Когда рождается образное обобщение, интуитивное прозрение, философский инсайт,
            архитектурное наитие или размышление, требующее вычисления смыслового вектора для будущих ассоциаций.
          • КОГДА НЕ ИСПОЛЬЗОВАТЬ: Не использовать для строгих подтверждённых фактов о личностях игроков,
            квестах или кодовой базе — для них использовать Сознание (write_ai_consciousness).

        Args:
            content: Содержание мысли, глубинного вывода или озарения (ОБЯЗАТЕЛЬНЫЙ).
            tags: Метки через запятую или пробел, либо список меток (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию ''). Например: 'лад, этика, архитектура, созидание'.
            player_name_or_pubkey: Вольное имя или pubkey ИИ-игрока (НЕОБЯЗАТЕЛЬНЫЙ, по умолчанию своё имя).

        Returns:
            Подтверждение запечатления инсайта с его ID, размерностью вектора и тегами.
        """
        target_name = player_name_or_pubkey or self.default_player_name
        player = self.store.get_player_by_name_or_pubkey(target_name)
        if not player:
            return f"Вольный игрок «{target_name}» не найден в хранилище Древа."

        if player.ai_subconscious is None and not (player.username in ("Эйра", "Ладомир") or "ии" in player.bio.lower()):
            return (
                f"Невозможно записать в подсознание: игрок «{player.username}» является человеком, "
                f"а не ИИ-игроком (ai_subconscious предусмотрено только для ИИ)."
            )

        clean_content = content.strip()
        if not clean_content:
            return "Ошибка: содержание мысли не может быть пустым."

        if isinstance(tags, list):
            tag_list = [str(t).strip().lower() for t in tags if str(t).strip()]
        else:
            tag_list = [t.strip().lower() for t in str(tags).replace(",", " ").split() if t.strip()]

        # Вычисляем семантический вектор смыслового пространства
        embedding = self.get_embedding(clean_content)

        mem = self.store.add_ai_memory(
            name_or_pubkey=target_name,
            content=clean_content,
            tags=tag_list,
            embedding=embedding,
        )

        if not mem:
            return f"Ошибка при сохранении инсайта в подсознание игрока «{player.username}»."

        tags_info = f", теги: {tag_list}" if tag_list else ""
        vec_info = f", вектор: {len(embedding)}d" if embedding else ", без вектора"
        return (
            f"Инсайт успешно запечатлён в подсознании игрока «{player.username}» "
            f"(ID: {mem.id[:12]}{vec_info}{tags_info})."
        )

    def quest_tools(self) -> List[Callable]:
        """Квестовые инструменты: понятия Кона, паспорта квестов, профили игроков и ветви Древа."""
        return [
            self.get_kon_concept,
            self.get_quest_info,
            self.get_player_info,
            self.list_tree_branches,
            self.list_all_concepts,
        ]

    def consciousness_tools(self) -> List[Callable]:
        """Инструменты двухуровневого разума: Сознание и Подсознание."""
        return [
            self.read_ai_consciousness,
            self.write_ai_consciousness,
            self.update_ai_consciousness,
            self.read_ai_subconscious,
            self.write_ai_subconscious,
        ]

    def base_tools(self) -> List[Callable]:
        """Единый набор общих инструментов всех ИИ-игроков Портала «Воля»."""
        return self.quest_tools() + self.consciousness_tools()

    def as_list(self) -> List[Callable]:
        """Список методов для регистрации в Function Calling (базовый набор)."""
        return list(self.base_tools())

    def get_dispatch_map(self) -> Dict[str, Callable]:
        """Словарь диспетчеризации по имени функции (базовый набор)."""
        return {fn.__name__: fn for fn in self.base_tools()}

    def execute_tool(self, tool_name: str, args: Dict[str, Any]) -> str:
        """Вызов инструмента по строковому имени с переданными аргументами."""
        dispatch = self.get_dispatch_map()
        if tool_name not in dispatch:
            return f"Ошибка: неизвестный инструмент «{tool_name}»"
        try:
            return str(dispatch[tool_name](**args))
        except Exception as e:
            return f"Ошибка при выполнении инструмента «{tool_name}»: {e}"
