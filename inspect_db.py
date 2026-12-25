"""
Обозреватель базы Портала Воли — только просмотр.

Показывает:
  • Древо Merkle DAG напрямую из семейства dag_nodes (связи по parents);
  • сырую базу RocksDB: колоночные семейства → ключи;
  • значения ключей, декодированные по моделям Портала Воли
    (Quest, Player, DagNode, FlowDrop, QuestFlow, FlowSummary и др.)
    с вкладками «Модель», «JSON» и «Hex-дамп».

Запуск:
    python inspect_db.py
    python inspect_db.py путь_к_dag.rocksdb

База открывается в режиме RocksDB Secondary (только чтение), поэтому
просмотр безопасен даже при запущенном Портале Воли и ничего не изменяет
в данных.
"""

from __future__ import annotations

import html
import json
import shutil
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import ormsgpack
from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from rocksdict import AccessType, Options, Rdict

from portal_volya.core.models import (
    DagNode,
    FlowDrop,
    FlowSummary,
    Kon,
    Player,
    Quest,
    QuestFlow,
)


DEFAULT_DB_PATH = Path(__file__).resolve().parent / "portal_volya" / "storage" / "dag.rocksdb"
PAGE_SIZE = 500
DAG_NODE_LIMIT = 5000
MAX_HEX_PREVIEW = 64 * 1024
SETTINGS_ORG = "VolyaRocksDBViewer"
SETTINGS_APP = "VolyaRocksDBViewer"


# ---------------------------------------------------------------------
# Чтение произвольной RocksDB (только чтение, Secondary)
# ---------------------------------------------------------------------

class RocksDBReader:
    """Открывает RocksDB в режиме Secondary и читает данные без записи."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db: Optional[Rdict] = None
        self.cf_names: list[str] = []
        self._temp_dir: Optional[str] = None

        if not db_path.exists():
            raise FileNotFoundError(f"Путь не найден: {db_path}")
        if not db_path.is_dir():
            raise NotADirectoryError(f"Ожидается папка с базой RocksDB: {db_path}")

        try:
            names = list(Rdict.list_cf(str(db_path)))
        except Exception as exc:
            raise RuntimeError(
                "Не удалось прочитать список колоночных семейств. "
                "Похоже, это не база RocksDB или она повреждена."
            ) from exc
        if not names:
            raise RuntimeError("В базе не найдено ни одного колоночного семейства.")

        names.sort(key=lambda n: (n != "default", n.lower()))
        self.cf_names = names

        temp_dir = tempfile.mkdtemp(prefix="rocksdb_viewer_sec_")
        try:
            db = Rdict(
                str(db_path),
                options=Options(),
                column_families={name: Options() for name in names},
                access_type=AccessType.secondary(temp_dir),
            )
        except Exception:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise

        self.db = db
        self._temp_dir = temp_dir

    def close(self) -> None:
        if self.db is not None:
            try:
                self.db.close()
            except Exception:
                pass
            self.db = None
        if self._temp_dir:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None

    def _cf(self, name: str):
        assert self.db is not None
        return self.db.get_column_family(name)

    def estimate_keys(self, cf_name: str) -> int:
        try:
            value = self._cf(cf_name).property_int_value("rocksdb.estimate-num-keys")
            return int(value or 0)
        except Exception:
            return 0

    def load_keys(
        self,
        cf_name: str,
        query: str = "",
        offset: int = 0,
        limit: int = PAGE_SIZE,
    ) -> tuple[list[bytes], bool]:
        cf = self._cf(cf_name)
        q = query.strip().lower()
        keys: list[bytes] = []
        skipped = 0
        more = False

        for key in cf.keys():
            if q:
                text = key.decode("utf-8", errors="replace").lower()
                if q not in text and q not in key.hex():
                    continue
            if skipped < offset:
                skipped += 1
                continue
            if len(keys) < limit:
                keys.append(bytes(key))
            else:
                more = True
                break
        return keys, more

    def get_value(self, cf_name: str, key: bytes) -> Optional[bytes]:
        try:
            value = self._cf(cf_name)[key]
        except KeyError:
            return None
        if value is None:
            return None
        return bytes(value)


# ---------------------------------------------------------------------
# Декодирование записей по моделям Портала Воли
# ---------------------------------------------------------------------

@dataclass
class DecodedRecord:
    raw: bytes
    kind: str = "binary"          # model | json | text | binary
    model: Any = None
    model_name: str = ""
    data: Any = None
    text: Optional[str] = None
    json_text: str = ""
    error: str = ""


def _json_default(value: Any) -> Any:
    if isinstance(value, bytes):
        return "0x" + value.hex()
    return str(value)


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=_json_default)


def _model_to_json(model: Any) -> str:
    if isinstance(model, list):
        items = [
            item.model_dump(mode="json") if hasattr(item, "model_dump") else item
            for item in model
        ]
        return _json_dumps(items)
    if hasattr(model, "model_dump"):
        return _json_dumps(model.model_dump(mode="json"))
    return _json_dumps(model)


def _is_printable_text(text: str) -> bool:
    return all(ch.isprintable() or ch in "\t\r\n" for ch in text)


PORTAL_CFS = {
    "quests",
    "players",
    "dag_nodes",
    "flow_drops",
    "flow_meta",
    "flow_summaries",
    "tree_links",
    "flow_links",
}


def decode_record(cf_name: str, key: bytes, raw: bytes) -> DecodedRecord:
    rec = DecodedRecord(raw=raw)
    if cf_name == "blobs":
        return rec

    key_str = key.decode("utf-8", errors="replace")
    unpacked: Any = None
    unpack_error: Optional[Exception] = None
    if cf_name in PORTAL_CFS and raw:
        try:
            unpacked = ormsgpack.unpackb(raw)
        except Exception as exc:
            unpack_error = exc

    model: Any = None
    model_name = ""
    data: Any = None
    text: Optional[str] = None
    kind = "binary"
    error = ""

    try:
        if cf_name == "quests":
            if unpacked is None:
                raise ValueError(unpack_error or "пустое значение")
            model = Quest(**unpacked)
            model_name = "Quest"
        elif cf_name == "players":
            if unpacked is None:
                raise ValueError(unpack_error or "пустое значение")
            model = Player(**unpacked)
            model_name = "Player"
        elif cf_name == "dag_nodes":
            if unpacked is None:
                raise ValueError(unpack_error or "пустое значение")
            model = DagNode(**unpacked)
            model_name = "DagNode"
        elif cf_name == "flow_drops":
            if unpacked is None:
                raise ValueError(unpack_error or "пустое значение")
            model = FlowDrop(**unpacked)
            model_name = "FlowDrop"
        elif cf_name == "flow_meta":
            if key_str.startswith("quest_flows:"):
                data = unpacked
                kind = "json"
            else:
                if unpacked is None:
                    raise ValueError(unpack_error or "пустое значение")
                model = QuestFlow(**unpacked)
                model_name = "QuestFlow"
        elif cf_name == "flow_summaries":
            if unpacked is None:
                raise ValueError(unpack_error or "пустое значение")
            model = [FlowSummary(**item) for item in unpacked]
            model_name = "list[FlowSummary]"
        elif cf_name in ("tree_links", "flow_links"):
            data = unpacked
            kind = "json"
        elif cf_name == "dag_meta":
            text = raw.decode("utf-8", errors="replace")
            kind = "text"
        elif unpacked is not None:
            data = unpacked
            kind = "json"
        elif raw:
            try:
                candidate = raw.decode("utf-8")
                if _is_printable_text(candidate):
                    text = candidate
                    kind = "text"
            except UnicodeDecodeError:
                pass
    except Exception as exc:
        error = str(exc)
        if unpacked is not None:
            data = unpacked
            kind = "json"
        elif raw:
            try:
                candidate = raw.decode("utf-8")
                if _is_printable_text(candidate):
                    text = candidate
                    kind = "text"
            except UnicodeDecodeError:
                pass

    if model is not None:
        rec.kind = "model"
        rec.model = model
        rec.model_name = model_name
        rec.json_text = _model_to_json(model)
    elif data is not None:
        rec.kind = "json"
        rec.data = data
        rec.json_text = _json_dumps(data)
        rec.error = error
    elif text is not None:
        rec.kind = "text"
        rec.text = text
        try:
            rec.json_text = json.dumps(
                json.loads(text), ensure_ascii=False, indent=2
            )
        except Exception:
            rec.json_text = text
        rec.error = error
    else:
        rec.kind = "binary"
        rec.error = error
    return rec


# ---------------------------------------------------------------------
# HTML-представление моделей Портала
# ---------------------------------------------------------------------

def esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


def multiline(value: object) -> str:
    return esc(value).replace("\n", "<br>")


def wrap_hex(value: str) -> str:
    if len(value) <= 24:
        return esc(value)
    chunks = [value[i:i + 8] for i in range(0, len(value), 8)]
    return '<span style="font-family: Consolas, monospace;">' + " ".join(
        esc(c) for c in chunks
    ) + "</span>"


def card(title_html: str, body_html: str, accent: str = "#f2d488") -> str:
    return (
        '<table width="100%" cellspacing="0" cellpadding="10" '
        'style="margin-bottom:8px;">'
        '<tr><td bgcolor="#112435">'
        f'<span style="color:{accent}; font-weight:600;">{title_html}</span>'
        f'<br>{body_html}'
        "</td></tr></table>"
    )


def section(title: str) -> str:
    return (
        '<h2 style="color:#8fc3e8; font-size:13pt; margin:16px 0 6px 0;">'
        f"{esc(title)}</h2>"
    )


def pill(text: str, color: str = "#9bd0f0", bg: str = "#16354a") -> str:
    return (
        f'<span style="background-color:{bg}; color:{color}; '
        'padding:2px 7px; font-size:9.5pt;">'
        f"{esc(text)}</span>"
    )


def render_pre_html(text: str) -> str:
    return (
        '<pre style="white-space: pre-wrap; color:#d7e3ee; '
        'font-family: Consolas, monospace; font-size:10pt;">'
        f"{esc(text)}</pre>"
    )


def render_roles_html(roles) -> str:
    if not roles:
        return '<p style="color:#8ea6bb;">Ролей в Коне нет.</p>'
    parts = []
    for role in roles:
        body = (
            f'{pill("Уровень совести: " + role.level.value)}'
            f'<br><span style="color:#8ea6bb;">Ответственность:</span> '
            f'{multiline(role.responsibility or "—")}'
        )
        if role.tasks:
            task_lines = []
            for idx, task in enumerate(role.tasks, 1):
                alg = (
                    f'<br><span style="color:#8ea6bb;">Алгоритм:</span> '
                    f"{multiline(task.algorithm)}"
                    if task.algorithm else ""
                )
                task_lines.append(
                    f"{idx}. <b>{esc(task.name)}</b> — {esc(task.goal)}{alg}"
                )
            body += "<br><br><b>Задачи:</b><br>" + "<br>".join(task_lines)
        parts.append(card(esc(role.title), body))
    return "".join(parts)


def render_kon_body_html(kon: Kon) -> str:
    parts: list[str] = []
    if kon.essence:
        parts.append(section("Смысл и образ"))
        parts.append(f'<p style="line-height:135%;">{multiline(kon.essence)}</p>')

    parts.append(section(f"Уклад — {len(kon.uklad)} ладов"))
    if kon.uklad:
        for lad in kon.uklad:
            parts.append(card(esc(lad.title), multiline(lad.condition)))
    else:
        parts.append('<p style="color:#8ea6bb;">Ладов в Укладе нет.</p>')

    parts.append(section(f"Роли — {len(kon.roles)}"))
    parts.append(render_roles_html(kon.roles))

    parts.append(section(f"Понятия — {len(kon.concepts)}"))
    if kon.concepts:
        for concept in kon.concepts:
            parts.append(
                card(esc(concept.term), multiline(concept.definition), "#b9dcf5")
            )
    else:
        parts.append('<p style="color:#8ea6bb;">Понятий в Коне нет.</p>')
    return "".join(parts)


def render_quest_html(quest: Quest) -> str:
    status = "В игре" if quest.is_active else "Завершён"
    status_color = "#8bd6a4" if quest.is_active else "#a9b8c6"
    parts: list[str] = [
        f'<h1 style="color:#f2d488; font-size:20pt; margin:0 0 4px 0;">{esc(quest.title)}</h1>',
        f'<div style="color:#8ea6bb; font-size:10pt;">Модель Quest &nbsp;•&nbsp; '
        f'{esc(quest.tier.value)} &nbsp;•&nbsp; '
        f'<span style="color:{status_color};">{esc(status)}</span></div>',
    ]
    meta = [
        ("ID квеста", esc(quest.id)),
        ("Родитель", esc(quest.parent_quest_id or "—")),
        ("Владелец", wrap_hex(quest.owner_pubkey)),
        ("Создан", esc(quest.created_at)),
        ("Место", esc(quest.kon.place or "Не указано")),
        ("Версия Кона", esc(quest.kon.version)),
        ("Завершён", esc(quest.finished_at or "—")),
        ("Логотип", esc(quest.logo or "—")),
    ]
    rows = []
    for i in range(0, len(meta), 2):
        cells = []
        for label, value in meta[i:i + 2]:
            cells.append(
                '<td width="50%" bgcolor="#112435">'
                f'<span style="color:#8ea6bb; font-size:9pt;">{esc(label)}</span><br>'
                f"<span>{value}</span></td>"
            )
        while len(cells) < 2:
            cells.append('<td width="50%"></td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    parts.append(
        '<table width="100%" cellspacing="4" cellpadding="8" style="margin-top:8px;">'
        + "".join(rows) + "</table>"
    )
    parts.append(render_kon_body_html(quest.kon))
    return "".join(parts)


def render_player_html(player: Player) -> str:
    parts: list[str] = [
        f'<h1 style="color:#f2d488; font-size:20pt; margin:0 0 4px 0;">{esc(player.username)}</h1>',
        '<div style="color:#8ea6bb; font-size:10pt;">Модель Player &nbsp;•&nbsp; '
        'вольный игрок</div>',
    ]
    parts.append(
        '<table width="100%" cellspacing="4" cellpadding="8" style="margin-top:8px;">'
        '<tr>'
        '<td width="50%" bgcolor="#112435"><span style="color:#8ea6bb; font-size:9pt;">Капли совести</span><br>'
        f'<span style="color:#f2d488; font-size:16pt; font-weight:700;">{player.conscience_drops}</span></td>'
        '<td width="50%" bgcolor="#112435"><span style="color:#8ea6bb; font-size:9pt;">Создан</span><br>'
        f"<span>{esc(player.created_at)}</span></td>"
        "</tr>"
        '<tr><td colspan="2" bgcolor="#112435"><span style="color:#8ea6bb; font-size:9pt;">Публичный ключ (Ed25519)</span><br>'
        f"{wrap_hex(player.pubkey)}</td></tr>"
        '<tr><td colspan="2" bgcolor="#112435"><span style="color:#8ea6bb; font-size:9pt;">Аватар</span><br>'
        f"<span>{esc(player.avatar_hash or '—')}</span></td></tr>"
        "</table>"
    )
    if player.bio:
        parts.append(section("О себе"))
        parts.append(f'<p style="line-height:135%;">{multiline(player.bio)}</p>')

    parts.append(section(f"Роли — {len(player.roles)}"))
    if player.roles:
        for assignment in player.roles:
            body = (
                f'<span style="color:#8ea6bb;">Роль:</span> <b>{esc(assignment.role_title)}</b><br>'
                f'<span style="color:#8ea6bb;">Квест:</span> {esc(assignment.quest_id)}<br>'
                f'<span style="color:#8ea6bb;">Назначена:</span> {esc(assignment.assigned_at)}'
            )
            parts.append(card(esc(assignment.quest_id), body, "#b9dcf5"))
    else:
        parts.append('<p style="color:#8ea6bb;">Ролей нет.</p>')

    facts = player.ai_consciousness or []
    parts.append(section(f"Сознание — {len(facts)} кристаллов"))
    if facts:
        for fact in facts:
            tags = " ".join(pill(tag, "#9fc7e8", "#15344b") for tag in fact.tags)
            body = multiline(fact.content)
            if tags:
                body += f'<br><span style="font-size:9pt;">{tags}</span>'
            parts.append(card(esc(fact.created_at), body))
    else:
        parts.append('<p style="color:#8ea6bb;">Кристаллов сознания нет.</p>')

    memories = player.ai_subconscious or []
    parts.append(section(f"Подсознание — {len(memories)} записей"))
    if memories:
        for memory in memories:
            tags = " ".join(pill(tag, "#b8d8ef", "#15344b") for tag in memory.tags)
            body = multiline(memory.content)
            if tags:
                body += f'<br><span style="font-size:9pt;">{tags}</span>'
            parts.append(card(esc(memory.created_at), body, "#9fc7e8"))
    else:
        parts.append('<p style="color:#8ea6bb;">Записей подсознания нет.</p>')
    return "".join(parts)


def render_flowdrop_html(drop: FlowDrop) -> str:
    parts: list[str] = [
        f'<h1 style="color:#f2d488; font-size:18pt; margin:0 0 4px 0;">{esc(drop.kind.value)}</h1>',
        f'<div style="color:#8ea6bb; font-size:10pt;">Модель FlowDrop &nbsp;•&nbsp; '
        f'{esc(drop.flow_kind.value)}</div>',
    ]
    meta = [
        ("ID", esc(drop.id)),
        ("Квест", esc(drop.quest_id)),
        ("Поток", esc(drop.flow_id)),
        ("Автор", f"{esc(drop.author_name)}<br>{wrap_hex(drop.author_pubkey)}"),
        ("Создана", esc(drop.created_at)),
        ("Медиа-хэш", esc(drop.media_hash or "—")),
        ("Родительская капля", esc(drop.parent_drop_id or "—")),
        ("Получатели", esc(", ".join(drop.recipients) or "—")),
    ]
    rows = []
    for i in range(0, len(meta), 2):
        cells = []
        for label, value in meta[i:i + 2]:
            cells.append(
                '<td width="50%" bgcolor="#112435">'
                f'<span style="color:#8ea6bb; font-size:9pt;">{esc(label)}</span><br>'
                f"<span>{value}</span></td>"
            )
        while len(cells) < 2:
            cells.append('<td width="50%"></td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    parts.append(
        '<table width="100%" cellspacing="4" cellpadding="8" style="margin-top:8px;">'
        + "".join(rows) + "</table>"
    )
    parts.append(section("Содержание"))
    parts.append(f'<p style="line-height:135%;">{multiline(drop.content)}</p>')
    if drop.details:
        parts.append(section("Детали"))
        parts.append(render_pre_html(_json_dumps(drop.details)))
    return "".join(parts)


def render_questflow_html(flow: QuestFlow) -> str:
    parts: list[str] = [
        f'<h1 style="color:#f2d488; font-size:18pt; margin:0 0 4px 0;">{esc(flow.title)}</h1>',
        f'<div style="color:#8ea6bb; font-size:10pt;">Модель QuestFlow &nbsp;•&nbsp; '
        f'{esc(flow.kind.value)}</div>',
    ]
    meta = [
        ("ID потока", esc(flow.id)),
        ("Квест", esc(flow.quest_id or "—")),
        ("Инициатор", wrap_hex(flow.initiator_pubkey)),
        ("Создан", esc(flow.created_at)),
        ("Обновлён", esc(flow.updated_at)),
        ("Участников", esc(len(flow.participants))),
        ("Капель", esc(len(flow.drops))),
        ("Сводок", esc(len(flow.summaries))),
    ]
    rows = []
    for i in range(0, len(meta), 2):
        cells = []
        for label, value in meta[i:i + 2]:
            cells.append(
                '<td width="50%" bgcolor="#112435">'
                f'<span style="color:#8ea6bb; font-size:9pt;">{esc(label)}</span><br>'
                f"<span>{value}</span></td>"
            )
        while len(cells) < 2:
            cells.append('<td width="50%"></td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    parts.append(
        '<table width="100%" cellspacing="4" cellpadding="8" style="margin-top:8px;">'
        + "".join(rows) + "</table>"
    )
    if flow.participants:
        parts.append(section("Участники"))
        parts.append(
            "<br>".join(wrap_hex(pk) for pk in flow.participants)
        )
    if flow.drops:
        parts.append(section(f"Капли — {len(flow.drops)}"))
        for drop in flow.drops[:50]:
            parts.append(card(esc(drop.kind.value), multiline(drop.content)))
        if len(flow.drops) > 50:
            parts.append(
                f'<p style="color:#8ea6bb;">…и ещё {len(flow.drops) - 50} капель.</p>'
            )
    if flow.summaries:
        parts.append(section(f"Сводки — {len(flow.summaries)}"))
        for summary in flow.summaries:
            parts.append(card(esc(summary.created_at), multiline(summary.summary), "#b9dcf5"))
    return "".join(parts)


def render_summaries_html(summaries: list[FlowSummary]) -> str:
    parts = [
        f'<h1 style="color:#f2d488; font-size:18pt; margin:0 0 4px 0;">Сводки потока</h1>',
        f'<div style="color:#8ea6bb; font-size:10pt;">Модель list[FlowSummary] &nbsp;•&nbsp; '
        f"{len(summaries)} записей</div>",
    ]
    for summary in summaries:
        body = (
            f"{multiline(summary.summary)}<br><br>"
            f'<span style="color:#8ea6bb;">Последняя капля:</span> '
            f"{esc(summary.last_drop_id)}"
        )
        parts.append(card(esc(summary.created_at), body))
    return "".join(parts)


def render_dag_node_html(node: DagNode) -> str:
    type_value = node.node_type.value
    parts: list[str] = [
        f'<h1 style="color:#f2d488; font-size:20pt; margin:0 0 4px 0;">Узел DAG: {esc(node_label(node))}</h1>',
        f'<div style="color:#8ea6bb; font-size:10pt;">Модель DagNode &nbsp;•&nbsp; '
        f'{pill(type_value)}</div>',
    ]
    parents_html = (
        "<br>".join(wrap_hex(p) for p in node.parents)
        if node.parents else "—"
    )
    meta = [
        ("ID узла", wrap_hex(node.id)),
        ("Тип узла", esc(type_value)),
        ("Автор", wrap_hex(node.author_pubkey)),
        ("Создан", esc(node.created_at)),
        ("Родители", parents_html),
        ("Подпись", wrap_hex(node.signature)),
    ]
    rows = []
    for i in range(0, len(meta), 2):
        cells = []
        for label, value in meta[i:i + 2]:
            cells.append(
                '<td width="50%" bgcolor="#112435">'
                f'<span style="color:#8ea6bb; font-size:9pt;">{esc(label)}</span><br>'
                f"<span>{value}</span></td>"
            )
        while len(cells) < 2:
            cells.append('<td width="50%"></td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    parts.append(
        '<table width="100%" cellspacing="4" cellpadding="8" style="margin-top:8px;">'
        + "".join(rows) + "</table>"
    )
    parts.append(section("Payload — декодировано по модели Портала"))
    try:
        if type_value == "QUEST":
            parts.append(render_quest_html(Quest(**node.payload)))
        elif type_value == "PLAYER":
            parts.append(render_player_html(Player(**node.payload)))
        elif type_value == "DROP":
            parts.append(render_flowdrop_html(FlowDrop(**node.payload)))
        elif type_value == "VECHE_RESULT":
            quest_id = node.payload.get("quest_id", "—")
            parts.append(f'<p><b>Квест Вече:</b> {esc(quest_id)}</p>')
            new_kon = node.payload.get("new_kon")
            if new_kon:
                parts.append(render_kon_body_html(Kon(**new_kon)))
            else:
                parts.append(render_pre_html(_json_dumps(node.payload)))
        else:
            parts.append(render_pre_html(_json_dumps(node.payload)))
    except Exception as exc:
        parts.append(
            f'<p style="color:#e7a97a;">Не удалось разобрать payload '
            f"по модели: {esc(exc)}</p>"
        )
        parts.append(render_pre_html(_json_dumps(node.payload)))
    return "".join(parts)


def render_links_html(name: str, links: list[Any]) -> str:
    parts = [
        f'<h1 style="color:#f2d488; font-size:18pt; margin:0 0 4px 0;">{esc(name)}</h1>',
        f'<div style="color:#8ea6bb; font-size:10pt;">Ссылки: {len(links)}</div>',
    ]
    if links:
        items = "<br>".join(esc(link) for link in links)
        parts.append(card("Дочерние ID", items, "#b9dcf5"))
    else:
        parts.append('<p style="color:#8ea6bb;">Ссылок нет.</p>')
    return "".join(parts)


def build_model_html(rec: DecodedRecord, cf_name: str = "") -> str:
    if rec.error:
        prefix = (
            f'<p style="color:#e7a97a;">Не удалось разобрать по модели: '
            f"{esc(rec.error)}</p>"
        )
    else:
        prefix = ""

    if rec.kind == "model":
        if isinstance(rec.model, DagNode):
            return prefix + render_dag_node_html(rec.model)
        if isinstance(rec.model, Quest):
            return prefix + render_quest_html(rec.model)
        if isinstance(rec.model, Player):
            return prefix + render_player_html(rec.model)
        if isinstance(rec.model, FlowDrop):
            return prefix + render_flowdrop_html(rec.model)
        if isinstance(rec.model, QuestFlow):
            return prefix + render_questflow_html(rec.model)
        if isinstance(rec.model, list) and all(
            isinstance(x, FlowSummary) for x in rec.model
        ):
            return prefix + render_summaries_html(rec.model)
        return prefix + render_pre_html(_model_to_json(rec.model))

    if rec.kind == "json":
        data = rec.data
        if isinstance(data, list) and all(isinstance(x, str) for x in data):
            return prefix + render_links_html(cf_name or "Ссылки", data)
        return prefix + render_pre_html(rec.json_text or _json_dumps(data))

    if rec.kind == "text":
        return prefix + render_pre_html(rec.text or "")
    if rec.kind == "binary":
        message = f"Двоичные данные ({len(rec.raw)} байт)."
        if cf_name == "blobs":
            message += " Это блоб хранилища."
        message += " Подробный просмотр байтов — на вкладке «Hex-дамп»."
        return f'<p style="color:#8ea6bb;">{esc(message)}</p>'
    return prefix + render_pre_html(rec.json_text)


# ---------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------

def bytes_preview(raw: bytes, limit: int = 96) -> str:
    if not raw:
        return "(пустой ключ)"
    try:
        text = raw.decode("utf-8")
        if _is_printable_text(text):
            shown = text.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
            if len(shown) > limit:
                shown = shown[: limit - 1] + "…"
            return shown
    except UnicodeDecodeError:
        pass
    hx = raw.hex()
    if len(hx) > limit * 2:
        hx = hx[: limit * 2] + "…"
    return "0x" + hx


def render_key_full(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8")
        if _is_printable_text(text):
            return text
    except UnicodeDecodeError:
        pass
    return hexdump(raw)


def hexdump(data: bytes, limit: int = MAX_HEX_PREVIEW) -> str:
    if not data:
        return "(пустые данные)"
    shown = data[:limit]
    lines: list[str] = []
    for offset in range(0, len(shown), 16):
        chunk = shown[offset:offset + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{offset:08x}  {hex_part:<47}  |{ascii_part}|")
    if len(data) > limit:
        lines.append(f"\n… Показано {limit} байт из {len(data)} байт.")
    return "\n".join(lines)


def node_label(node: DagNode) -> str:
    payload = node.payload
    ntype = node.node_type.value
    if ntype == "QUEST":
        return str(payload.get("title") or payload.get("id") or node.id[:12])
    if ntype == "PLAYER":
        return str(payload.get("username") or payload.get("pubkey") or node.id[:12])
    if ntype == "DROP":
        content = str(payload.get("content") or "")
        kind = str(payload.get("kind") or "Капля")
        short = content[:48] + ("…" if len(content) > 48 else "")
        return f"{kind}: {short}" if short else str(kind)
    if ntype == "VECHE_RESULT":
        return f"Вече: {payload.get('quest_id') or node.id[:12]}"
    return node.id[:12]


def dag_node_type_label(node: DagNode) -> str:
    return node.node_type.value


def node_order_key(node: DagNode) -> tuple:
    ntype = node.node_type.value
    is_root_quest = 0 if (
        ntype == "QUEST" and not node.payload.get("parent_quest_id")
    ) else 1
    type_order = {"QUEST": 0, "VECHE_RESULT": 1, "PLAYER": 2, "DROP": 3}.get(ntype, 9)
    return (is_root_quest, type_order, node_label(node).lower())


# ---------------------------------------------------------------------
# Интерфейс
# ---------------------------------------------------------------------

class RocksDBViewerWindow(QMainWindow):
    def __init__(self, initial_path: Optional[Path] = None) -> None:
        super().__init__()
        self.reader: Optional[RocksDBReader] = None
        self.current_cf: Optional[str] = None
        self.current_dag_id: Optional[str] = None
        self._cf_items: dict[str, QTreeWidgetItem] = {}
        self._dag_items: dict[str, QTreeWidgetItem] = {}
        self._dag_nodes: dict[str, DagNode] = {}
        self._dag_truncated = False
        self._loaded_cfs: set[str] = set()
        self._current_keys: list[bytes] = []
        self._has_more = False
        self._settings = QSettings(SETTINGS_ORG, SETTINGS_APP)

        self.setWindowTitle("Воля — Обозреватель базы и Древа DAG (только просмотр)")
        self.resize(1420, 880)
        self.setMinimumSize(1080, 700)
        self._build_ui()
        self._apply_style()

        QShortcut(QKeySequence("F5"), self).activated.connect(self.refresh_current)
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self.choose_database)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._reload_current_cf_for_search)

        if initial_path is not None:
            self.open_database(initial_path)
        else:
            saved = self._settings.value("last_path", "", str)
            if saved and Path(saved).exists():
                self.open_database(Path(saved))
            else:
                self._show_welcome()

    # -------------------------- построение UI --------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(20, 16, 20, 12)
        outer.setSpacing(12)

        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        app_title = QLabel("Обозреватель базы Воли")
        app_title.setObjectName("appTitle")
        self.path_label = QLabel("База не открыта")
        self.path_label.setObjectName("appSubtitle")
        self.path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        title_col.addWidget(app_title)
        title_col.addWidget(self.path_label)

        badge = QLabel("ТОЛЬКО ПРОСМОТР")
        badge.setObjectName("readonlyBadge")

        open_btn = QPushButton("Открыть базу…")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.setToolTip("Выбрать папку с базой RocksDB (Ctrl+O)")
        open_btn.clicked.connect(self.choose_database)

        refresh_btn = QPushButton("Обновить  F5")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(self.refresh_current)

        header.addLayout(title_col)
        header.addStretch(1)
        header.addWidget(badge)
        header.addWidget(open_btn)
        header.addWidget(refresh_btn)
        outer.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Левая панель: дерево DAG + сырая RocksDB
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 6, 0)
        left_layout.setSpacing(8)
        left_layout.addWidget(self._section_label("Дерево базы и Древо DAG"))

        self.key_search = QLineEdit()
        self.key_search.setPlaceholderText(
            "Поиск по ключам сырого семейства (текст или hex)…"
        )
        self.key_search.setClearButtonEnabled(True)
        self.key_search.textChanged.connect(lambda: self._search_timer.start())
        left_layout.addWidget(self.key_search)

        self.tree_info = QLabel("Откройте базу RocksDB")
        self.tree_info.setObjectName("mutedLabel")
        self.tree_info.setWordWrap(True)
        left_layout.addWidget(self.tree_info)

        self.db_tree = QTreeWidget()
        self.db_tree.setColumnCount(2)
        self.db_tree.setHeaderLabels(["Древо DAG / семейства / ключи", "Тип / Ключей / Б"])
        self.db_tree.setAlternatingRowColors(True)
        self.db_tree.setUniformRowHeights(True)
        self.db_tree.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        tree_header = self.db_tree.header()
        tree_header.setStretchLastSection(False)
        tree_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree_header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.db_tree.currentItemChanged.connect(self._on_tree_current_changed)
        self.db_tree.itemExpanded.connect(self._on_tree_item_expanded)
        left_layout.addWidget(self.db_tree, 1)

        more_row = QHBoxLayout()
        more_row.addStretch(1)
        self.more_btn = QPushButton("Показать ещё")
        self.more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more_btn.clicked.connect(
            lambda: self._load_cf_keys(self.current_cf, reset=False)
        )
        self.more_btn.setVisible(False)
        more_row.addWidget(self.more_btn)
        left_layout.addLayout(more_row)

        # Правая панель: ключ и значение
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(6, 0, 0, 0)
        right_layout.setSpacing(8)

        self.meta_label = QLabel("Выберите узел в дереве слева")
        self.meta_label.setObjectName("metaLabel")
        self.meta_label.setWordWrap(True)
        right_layout.addWidget(self.meta_label)

        self.key_section_label = self._section_label("Ключ / ID узла")
        right_layout.addWidget(self.key_section_label)
        self.key_view = self._make_code_view()
        self.key_view.setMaximumHeight(82)
        right_layout.addWidget(self.key_view)

        self.value_tabs = QTabWidget()
        self.model_view = QTextBrowser()
        self.model_view.setOpenLinks(False)
        self.model_view.setOpenExternalLinks(False)
        self.model_view.setReadOnly(True)
        self.model_view.document().setDefaultStyleSheet(
            "body { color:#d7e3ee; font-family:'Segoe UI'; font-size:10.5pt; }"
            "p { margin:4px 0; }"
        )
        self.json_view = self._make_code_view()
        self.hex_view = self._make_code_view()
        self.hex_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.value_tabs.addTab(self.model_view, "Модель")
        self.value_tabs.addTab(self.json_view, "JSON")
        self.value_tabs.addTab(self.hex_view, "Hex-дамп")
        right_layout.addWidget(self.value_tabs, 1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([500, 880])
        outer.addWidget(splitter, 1)

        self.footer = QLabel("")
        self.footer.setObjectName("footer")
        outer.addWidget(self.footer)

    def _section_label(self, text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("sectionLabel")
        return label

    def _make_code_view(self) -> QPlainTextEdit:
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(10)
        view.setFont(font)
        return view

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget#root { background: #08121c; }
            QLabel { color: #d7e3ee; }
            QLabel#appTitle { color: #f2d488; font-size: 24px; font-weight: 700; }
            QLabel#appSubtitle { color: #7f98ae; font-size: 11px; }
            QLabel#readonlyBadge {
                background: #16354a; color: #9bd0f0;
                border: 1px solid #2a5677; border-radius: 9px;
                padding: 5px 10px; font-size: 10px; font-weight: 600;
            }
            QLabel#sectionLabel {
                color: #8fc3e8; font-size: 10px; font-weight: 700;
                letter-spacing: 1px; padding: 2px 0;
            }
            QLabel#metaLabel { color: #a9bdd0; font-size: 11px; }
            QLabel#mutedLabel { color: #7f98ae; font-size: 10px; }
            QPushButton {
                background: #1a3850; color: #e8f1f8;
                border: 1px solid #2c5677; border-radius: 8px;
                padding: 8px 14px; font-weight: 600;
            }
            QPushButton:hover { background: #234b68; border-color: #4f8ab3; }
            QPushButton:pressed { background: #143047; }
            QPushButton:disabled { color: #60798d; background: #122636; }
            QTreeWidget {
                background: #0d1b29; color: #d7e3ee;
                border: 1px solid #1e3b54; border-radius: 8px;
                alternate-background-color: #102335; outline: 0;
            }
            QTreeWidget::item { padding: 4px 3px; }
            QTreeWidget::item:selected { background: #1f4766; color: #ffffff; }
            QHeaderView::section {
                background: #122a3e; color: #f2d488; border: none;
                border-right: 1px solid #1e3b54; border-bottom: 1px solid #1e3b54;
                padding: 7px 8px; font-weight: 600;
            }
            QLineEdit {
                background: #0d1b29; color: #d7e3ee;
                border: 1px solid #1e3b54; border-radius: 8px;
                padding: 7px 10px; selection-background-color: #2a5a7e;
            }
            QLineEdit:focus { border-color: #5b9bc4; }
            QPlainTextEdit, QTextBrowser {
                background: #0d1b29; color: #d7e3ee;
                border: 1px solid #1e3b54; border-radius: 8px;
                padding: 6px; selection-background-color: #2a5a7e;
            }
            QSplitter::handle { background: #163147; width: 2px; }
            QTabWidget::pane {
                border: 1px solid #1e3b54; border-radius: 8px;
                background: #0b1926; top: -1px;
            }
            QTabBar::tab {
                background: #0f2030; color: #93aec4;
                border: 1px solid #1e3b54; border-bottom: none;
                padding: 7px 16px; margin-right: 4px;
                border-top-left-radius: 8px; border-top-right-radius: 8px;
                font-weight: 600;
            }
            QTabBar::tab:selected { background: #17324a; color: #f2d488; }
            QLabel#footer { color: #6f879c; font-size: 10px; }
            QScrollBar:vertical { background: #0b1926; width: 10px; margin: 0; }
            QScrollBar::handle:vertical {
                background: #27506e; border-radius: 5px; min-height: 24px;
            }
            QScrollBar:horizontal { background: #0b1926; height: 10px; margin: 0; }
            QScrollBar::handle:horizontal {
                background: #27506e; border-radius: 5px; min-width: 24px;
            }
            QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
            """
        )

    # --------------------------- открытие базы -------------------------

    def choose_database(self) -> None:
        start_dir = ""
        if self.reader is not None:
            start_dir = str(self.reader.db_path.parent)
        elif self.path_label.text() not in ("", "База не открыта"):
            start_dir = self.path_label.text()
        else:
            saved = self._settings.value("last_path", "", str)
            if saved:
                start_dir = str(Path(saved).parent)
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Выберите папку с базой RocksDB",
            start_dir,
        )
        if chosen:
            self.open_database(Path(chosen))

    def open_database(
        self,
        db_path: Path,
        select_cf: Optional[str] = None,
        select_dag_id: Optional[str] = None,
    ) -> None:
        db_path = db_path.expanduser().resolve()
        try:
            new_reader = RocksDBReader(db_path)
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Не удалось открыть базу",
                f"Не удалось открыть RocksDB только для чтения:\n{db_path}\n\n{exc}",
            )
            if self.reader is None:
                self._show_welcome()
            return

        if self.reader is not None:
            self.reader.close()
        self.reader = new_reader
        self.current_cf = None
        self.current_dag_id = None
        self._cf_items = {}
        self._dag_items = {}
        self._dag_nodes = {}
        self._dag_truncated = False
        self._loaded_cfs = set()
        self._current_keys = []
        self._has_more = False

        self.path_label.setText(str(db_path))
        self._settings.setValue("last_path", str(db_path))
        self._clear_details()
        self.key_search.blockSignals(True)
        self.key_search.clear()
        self.key_search.blockSignals(False)
        self._populate_tree(select_cf, select_dag_id)
        self.footer.setText(
            f"Только чтение (RocksDB Secondary)  •  Колоночных семейств: "
            f"{len(new_reader.cf_names)}  •  {db_path}"
        )

    def refresh_current(self) -> None:
        if self.reader is None:
            self.choose_database()
            return
        path = self.reader.db_path
        selected_cf = self.current_cf
        selected_dag = self.current_dag_id
        self.open_database(path, select_cf=selected_cf, select_dag_id=selected_dag)

    def _show_welcome(self) -> None:
        self.path_label.setText("База не открыта")
        self.db_tree.clear()
        self.tree_info.setText("Нажмите «Открыть базу…» и выберите папку RocksDB")
        self.more_btn.setVisible(False)
        self.meta_label.setText(
            "Просмотр Древа Merkle DAG и сырой базы RocksDB. Только чтение."
        )
        self.key_view.clear()
        self.model_view.clear()
        self.json_view.clear()
        self.hex_view.clear()
        self.footer.setText("")

    # ------------------------------- дерево ----------------------------

    def _load_dag_nodes(self) -> None:
        self._dag_nodes = {}
        self._dag_truncated = False
        if self.reader is None or "dag_nodes" not in self.reader.cf_names:
            return
        keys, more = self.reader.load_keys("dag_nodes", limit=DAG_NODE_LIMIT)
        self._dag_truncated = more
        for key in keys:
            raw = self.reader.get_value("dag_nodes", key)
            if raw is None:
                continue
            try:
                node = DagNode(**ormsgpack.unpackb(raw))
            except Exception:
                continue
            self._dag_nodes[node.id] = node

    def _populate_tree(
        self,
        select_cf: Optional[str] = None,
        select_dag_id: Optional[str] = None,
    ) -> None:
        assert self.reader is not None
        self._load_dag_nodes()

        self.db_tree.blockSignals(True)
        self.db_tree.clear()
        self._cf_items = {}
        self._dag_items = {}

        dag_section: Optional[QTreeWidgetItem] = None
        ordered_dag_ids: list[str] = []

        if "dag_nodes" in self.reader.cf_names:
            count_label = (
                f"{len(self._dag_nodes)}" + ("+" if self._dag_truncated else "")
            )
            dag_section = QTreeWidgetItem(["Древо DAG", f"{count_label} узл."])
            dag_section.setData(0, Qt.ItemDataRole.UserRole, ("dag_section", None))
            dag_section.setToolTip(
                0,
                "Узлы Merkle DAG из семейства dag_nodes. "
                "Иерархия построена по полю parents.",
            )
            self.db_tree.addTopLevelItem(dag_section)
            self._build_dag_children(dag_section, ordered_dag_ids)
            dag_section.setExpanded(True)

        raw_section = QTreeWidgetItem(
            ["Сырая база RocksDB", f"{len(self.reader.cf_names)} CF"]
        )
        raw_section.setData(0, Qt.ItemDataRole.UserRole, ("raw_root", None))
        raw_section.setToolTip(0, "Колоночные семейства и ключи как они лежат в RocksDB")
        self.db_tree.addTopLevelItem(raw_section)

        counts: dict[str, int] = {}
        for name in self.reader.cf_names:
            count = self.reader.estimate_keys(name)
            counts[name] = count
            cf_item = QTreeWidgetItem([name, str(count)])
            cf_item.setData(0, Qt.ItemDataRole.UserRole, ("cf", name))
            cf_item.setToolTip(
                0, f"Колоночное семейство: {name}\nПримерно ключей: {count}"
            )
            placeholder = QTreeWidgetItem(["…", ""])
            placeholder.setData(0, Qt.ItemDataRole.UserRole, ("placeholder", None))
            placeholder.setFlags(placeholder.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            cf_item.addChild(placeholder)
            raw_section.addChild(cf_item)
            self._cf_items[name] = cf_item
        raw_section.setExpanded(True)
        self.db_tree.blockSignals(False)

        # Выбор начального узла
        target_item: Optional[QTreeWidgetItem] = None
        if select_dag_id and select_dag_id in self._dag_items:
            target_item = self._dag_items[select_dag_id]
        elif self._dag_items:
            root_quest_id = next(
                (
                    nid for nid, node in self._dag_nodes.items()
                    if node.node_type.value == "QUEST"
                    and not node.payload.get("parent_quest_id")
                ),
                None,
            )
            target_item = (
                self._dag_items.get(root_quest_id)
                or self._dag_items[ordered_dag_ids[0]]
            )
        elif select_cf and select_cf in self._cf_items:
            target_item = self._cf_items[select_cf]
        elif self.reader.cf_names:
            if select_cf and select_cf in self._cf_items:
                target = select_cf
            elif counts.get("default", 0) > 0:
                target = "default"
            else:
                non_empty = [
                    name for name in self.reader.cf_names if counts.get(name, 0) > 0
                ]
                target = non_empty[0] if non_empty else self.reader.cf_names[0]
            target_item = self._cf_items[target]

        if target_item is not None:
            parent = target_item.parent()
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()
            self.db_tree.setCurrentItem(target_item)

    def _build_dag_children(
        self,
        dag_section: QTreeWidgetItem,
        ordered_ids: list[str],
    ) -> None:
        if not self._dag_nodes:
            return

        children_map: dict[str, list[DagNode]] = defaultdict(list)
        roots: list[DagNode] = []
        for node in self._dag_nodes.values():
            known_parents = [
                p for p in node.parents
                if p in self._dag_nodes and p != node.id
            ]
            if known_parents:
                children_map[known_parents[0]].append(node)
            else:
                roots.append(node)

        roots.sort(key=node_order_key)
        for parent_children in children_map.values():
            parent_children.sort(key=node_order_key)

        visited: set[str] = set()

        def add_node(
            node: DagNode,
            parent_item: QTreeWidgetItem,
            path: set[str],
        ) -> None:
            if node.id in path:
                return
            item = QTreeWidgetItem(
                [node_label(node), dag_node_type_label(node)]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, ("dag_node", node.id))
            missing = [p for p in node.parents if p not in self._dag_nodes]
            tip_lines = [
                f"Тип: {node.node_type.value}",
                f"ID: {node.id}",
                f"Родители: {', '.join(node.parents) if node.parents else '—'}",
            ]
            if missing:
                tip_lines.append(
                    "Родители вне выборки: " + ", ".join(missing)
                )
            item.setToolTip(0, "\n".join(tip_lines))
            parent_item.addChild(item)
            self._dag_items[node.id] = item
            ordered_ids.append(node.id)
            visited.add(node.id)
            path.add(node.id)
            for child in children_map.get(node.id, []):
                if child.id not in visited:
                    add_node(child, item, path)
            path.remove(node.id)

        for root in roots:
            if root.id not in visited:
                add_node(root, dag_section, set())

        # Если в графе есть цикл без корня — всё равно покажем все узлы
        leftovers = sorted(
            (node for node in self._dag_nodes.values() if node.id not in visited),
            key=node_order_key,
        )
        for node in leftovers:
            if node.id not in visited:
                add_node(node, dag_section, set())

    def _item_kind(self, item: Optional[QTreeWidgetItem]) -> tuple[str, Optional[object]]:
        if item is None:
            return ("none", None)
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(data, tuple) and len(data) == 2:
            return (str(data[0]), data[1])
        return ("none", None)

    def _on_tree_current_changed(
        self,
        current: Optional[QTreeWidgetItem],
        _previous: Optional[QTreeWidgetItem],
    ) -> None:
        kind, value = self._item_kind(current)
        if kind == "dag_node" and isinstance(value, str):
            self._select_dag_node(value)
        elif kind == "dag_section":
            self.current_cf = None
            self.current_dag_id = None
            self._show_dag_section_details()
        elif kind == "raw_root":
            self.current_cf = None
            self.current_dag_id = None
            self._show_raw_root_details()
        elif kind == "cf" and isinstance(value, str):
            self.current_dag_id = None
            self._activate_cf(value)
        elif kind == "key" and isinstance(value, bytes):
            self.current_dag_id = None
            parent = current.parent() if current is not None else None
            cf_name = None
            if parent is not None:
                p_kind, p_value = self._item_kind(parent)
                if p_kind == "cf" and isinstance(p_value, str):
                    cf_name = p_value
            self._show_key(cf_name or self.current_cf, value)

    def _on_tree_item_expanded(self, item: QTreeWidgetItem) -> None:
        kind, value = self._item_kind(item)
        if kind == "cf" and isinstance(value, str):
            if value not in self._loaded_cfs:
                self._activate_cf(value)

    def _activate_cf(self, cf_name: str, keep_selection: bool = False) -> None:
        if self.reader is None or cf_name not in self._cf_items:
            return
        self.current_cf = cf_name
        self.current_dag_id = None
        self.key_search.setPlaceholderText(
            f"Поиск по ключам «{cf_name}» (текст или hex)…"
        )
        if cf_name not in self._loaded_cfs:
            self._load_cf_keys(cf_name, reset=True)
        if not keep_selection:
            self._show_cf_details(cf_name)
            cf_item = self._cf_items[cf_name]
            self.db_tree.blockSignals(True)
            self.db_tree.setCurrentItem(cf_item)
            self.db_tree.blockSignals(False)

    def _load_cf_keys(self, cf_name: Optional[str], reset: bool) -> None:
        if (
            self.reader is None
            or cf_name is None
            or cf_name not in self._cf_items
        ):
            return

        cf_item = self._cf_items[cf_name]
        query = self.key_search.text()

        if reset:
            self.current_cf = cf_name
            self._current_keys = []
            self._loaded_cfs.discard(cf_name)
            self.db_tree.blockSignals(True)
            cf_item.takeChildren()
            self.db_tree.setCurrentItem(cf_item)
            self.db_tree.blockSignals(False)

        offset = 0 if reset else len(self._current_keys)
        try:
            keys, more = self.reader.load_keys(
                cf_name,
                query=query,
                offset=offset,
                limit=PAGE_SIZE,
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Ошибка чтения ключей",
                f"Не удалось прочитать ключи семейства «{cf_name}»:\n{exc}",
            )
            return

        self._current_keys.extend(keys)
        self._has_more = more

        for key in keys:
            key_item = QTreeWidgetItem([bytes_preview(key), f"{len(key)} Б"])
            key_item.setData(0, Qt.ItemDataRole.UserRole, ("key", key))
            key_item.setToolTip(0, bytes_preview(key, limit=300))
            cf_item.addChild(key_item)

        if reset:
            self._loaded_cfs.add(cf_name)

        if not query.strip():
            total = self.reader.estimate_keys(cf_name)
            info = f"«{cf_name}»: показано {len(self._current_keys)} из ~{total}"
        else:
            info = f"«{cf_name}»: найдено и показано {len(self._current_keys)}"
        if more:
            info += "  •  есть ещё"
        self.tree_info.setText(info)
        self.more_btn.setVisible(more)

        if not self._current_keys and reset:
            self._show_cf_details(cf_name)
            self.tree_info.setText(
                f"«{cf_name}»: ничего не найдено"
                if query.strip()
                else f"«{cf_name}»: ключей нет"
            )

    def _reload_current_cf_for_search(self) -> None:
        if self.current_cf is None or self.current_cf not in self._cf_items:
            return
        cf_name = self.current_cf
        cf_item = self._cf_items[cf_name]
        self._load_cf_keys(cf_name, reset=True)
        cf_item.setExpanded(True)
        self._show_cf_details(cf_name)
        if self._current_keys:
            self.db_tree.blockSignals(True)
            self.db_tree.setCurrentItem(cf_item)
            self.db_tree.blockSignals(False)

    # --------------------------- просмотр данных -----------------------

    def _render_record(
        self,
        rec: DecodedRecord,
        key_bytes: bytes,
        meta_text: str,
        cf_name: str = "",
    ) -> None:
        self.meta_label.setText(meta_text)
        self.key_view.setPlainText(render_key_full(key_bytes))
        self.model_view.setHtml(build_model_html(rec, cf_name))
        if rec.kind == "binary" or not rec.json_text:
            self.json_view.setPlainText(
                "JSON недоступен: двоичные данные или пустое значение."
            )
        else:
            self.json_view.setPlainText(rec.json_text)
        self.hex_view.setPlainText(hexdump(rec.raw))
        self.model_view.verticalScrollBar().setValue(0)
        self.json_view.verticalScrollBar().setValue(0)
        self.hex_view.verticalScrollBar().setValue(0)
        self.value_tabs.setCurrentIndex(0)

    def _select_dag_node(self, node_id: str) -> None:
        node = self._dag_nodes.get(node_id)
        if node is None or self.reader is None:
            return
        self.current_cf = None
        self.current_dag_id = node_id
        self._has_more = False
        self.more_btn.setVisible(False)
        self.key_search.setPlaceholderText(
            "Поиск по ключам сырой базы (выберите семейство в «Сырая база RocksDB»)…"
        )
        raw_key = node_id.encode("utf-8")
        raw = self.reader.get_value("dag_nodes", raw_key) or b""
        rec = DecodedRecord(
            raw=raw,
            kind="model",
            model=node,
            model_name="DagNode",
            json_text=_model_to_json(node),
        )
        meta = (
            f"Древо DAG  •  {node.node_type.value}  •  «{node_label(node)}»  •  "
            f"ID: {node.id[:16]}…  •  Родителей: {len(node.parents)}"
        )
        self.tree_info.setText(
            f"Древо DAG: {len(self._dag_nodes)} узлов  •  "
            f"выбран {node.node_type.value} «{node_label(node)}»"
        )
        self._render_record(rec, raw_key, meta, cf_name="dag_nodes")

    def _show_dag_section_details(self) -> None:
        types: dict[str, int] = defaultdict(int)
        for node in self._dag_nodes.values():
            types[node.node_type.value] += 1
        type_rows = "".join(
            f"<tr><td bgcolor='#112435'>{esc(t)}</td>"
            f"<td align='right' bgcolor='#112435'>{count}</td></tr>"
            for t, count in sorted(types.items())
        )
        body = (
            f'<h1 style="color:#f2d488; font-size:20pt; margin:0 0 4px 0;">Древо DAG</h1>'
            f'<p style="color:#8ea6bb;">Узлов: {len(self._dag_nodes)}'
            + (" (загружены не все)" if self._dag_truncated else "")
            + "</p>"
            "<table width='100%' cellspacing='4' cellpadding='8'>"
            + type_rows
            + "</table>"
            "<p style='color:#8ea6bb;'>Связи построены по полю parents узлов "
            "из семейства dag_nodes. Выберите узел, чтобы увидеть его модель.</p>"
        )
        self.meta_label.setText("Древо Merkle DAG (семейство dag_nodes)")
        self.key_view.clear()
        self.model_view.setHtml(body)
        self.json_view.clear()
        self.hex_view.clear()
        self.more_btn.setVisible(False)
        self.tree_info.setText(
            f"Древо DAG: {len(self._dag_nodes)} узлов"
            + (" (показаны первые)" if self._dag_truncated else "")
        )

    def _show_raw_root_details(self) -> None:
        if self.reader is None:
            return
        rows = []
        for name in self.reader.cf_names:
            rows.append(
                "<tr>"
                f"<td bgcolor='#112435'>{esc(name)}</td>"
                f"<td align='right' bgcolor='#112435'>{self.reader.estimate_keys(name)}</td>"
                "</tr>"
            )
        body = (
            f'<h1 style="color:#f2d488; font-size:20pt; margin:0 0 4px 0;">Сырая база RocksDB</h1>'
            f'<p style="color:#8ea6bb;">{esc(self.reader.db_path)}</p>'
            "<table width='100%' cellspacing='4' cellpadding='8'>"
            + "".join(rows)
            + "</table>"
        )
        self.meta_label.setText(f"Сырая база RocksDB: {self.reader.db_path}")
        self.key_view.clear()
        self.model_view.setHtml(body)
        self.json_view.clear()
        self.hex_view.clear()
        self.more_btn.setVisible(False)
        self.tree_info.setText(
            f"Сырая база RocksDB: {len(self.reader.cf_names)} колоночных семейств"
        )

    def _show_cf_details(self, cf_name: str) -> None:
        if self.reader is None:
            return
        self.meta_label.setText(
            f"Колоночное семейство: {cf_name}   •   "
            f"Ключей (оценка): ~{self.reader.estimate_keys(cf_name)}   •   "
            f"Ключ / значение: выберите ключ в дереве"
        )
        self.key_view.clear()
        self.model_view.setHtml(
            f'<h1 style="color:#f2d488; font-size:18pt; margin:0 0 4px 0;">{esc(cf_name)}</h1>'
            "<p style='color:#8ea6bb;'>Выберите ключ в дереве слева, чтобы увидеть "
            "значение, декодированное по моделям Портала Воли.</p>"
        )
        self.json_view.clear()
        self.hex_view.clear()
        self.value_tabs.setCurrentIndex(0)

    def _show_key(self, cf_name: Optional[str], key: bytes) -> None:
        if self.reader is None or cf_name is None:
            return
        self.current_cf = cf_name
        self.current_dag_id = None
        raw = self.reader.get_value(cf_name, key) or b""
        rec = decode_record(cf_name, key, raw)
        model_note = (
            f"   •   Модель: {rec.model_name}"
            if rec.model_name else ""
        )
        meta = (
            f"Семейство: {cf_name}   •   "
            f"Ключ: {len(key)} Б   •   Значение: {len(raw)} Б{model_note}"
        )
        self._render_record(rec, key, meta, cf_name=cf_name)
        self.more_btn.setVisible(self._has_more and self.current_cf == cf_name)

    def _clear_details(self) -> None:
        self.meta_label.setText("Выберите узел в дереве слева")
        self.key_view.clear()
        self.model_view.clear()
        self.json_view.clear()
        self.hex_view.clear()
        self.more_btn.setVisible(False)

    # ------------------------------ закрытие ---------------------------

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if self.reader is not None:
            self.reader.close()
            self.reader = None
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Обозреватель базы Воли")
    if len(sys.argv) > 1:
        initial = Path(sys.argv[1]).expanduser()
    elif DEFAULT_DB_PATH.exists():
        initial = DEFAULT_DB_PATH
    else:
        initial = None
    window = RocksDBViewerWindow(initial)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
