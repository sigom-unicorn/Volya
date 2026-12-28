"""
Скрипт создания превью прозрачного окна Потока сотворчества (FlowWindow):
случайный фон из вертикальных волнистых лент, капли, поле ввода с вложениями.

Запуск: python -m portal_volya.tests.render_flow_previews
"""

import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from portal_volya.core.models import DropKind, FlowDrop
from portal_volya.node import VolyaNode
from portal_volya.ui_desktop.quest_tree import QuestTreeHUD


def _render_window(window, output_path: Path, backdrop=QColor(22, 28, 48)) -> None:
    pixmap = QPixmap(window.size())
    pixmap.fill(Qt.GlobalColor.transparent)
    window.render(pixmap)
    canvas = QImage(window.size(), QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(backdrop)
    painter = QPainter(canvas)
    painter.drawPixmap(0, 0, pixmap)
    painter.end()
    canvas.save(str(output_path))


def capture_screenshots() -> None:
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)

    out_dir = Path(tempfile.gettempdir()) / "volya_flow_previews"
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        node = VolyaNode(node_dir=tmp_dir, default_username="Сиг")
        node.register_me(created_at="2026-11-11T12:00:00Z")
        node.dag_store.assign_player_role(
            node.identity.pubkey,
            "quest-volya-root",
            "Вольный игрок",
            assigned_at="2026-11-11T12:00:00Z",
        )
        flow = node.create_quest_flow("quest-volya-root", "Поток о ладах")
        node.add_drop(
            quest_id="quest-volya-root",
            flow_id=flow.id,
            kind=DropKind.TEXT,
            content="Мир дому нашему! Как ладится сотворчество в квесте «Воля»?",
            created_at="2026-11-11T12:01:00Z",
        )

        hud = QuestTreeHUD(node)
        hud.resize(1200, 800)
        hud.has_selected_quest = True
        hud.set_active_quest("quest-volya-root")
        hud.show()
        hud.open_flow(flow.id)
        window = hud._flow_window
        window.resize(760, 640)

        eira_drop = FlowDrop(
            id="drop-eira-sample",
            quest_id="quest-volya-root",
            flow_id=flow.id,
            kind=DropKind.TEXT,
            author_pubkey="eira-companion-pk",
            author_name="Эйра",
            content=(
                "Здравствуй, Сиг! Лад в квесте «Воля» крепнет. "
                "Древо отзывается на каждое искреннее намерение."
            ),
            created_at="2026-11-11T12:02:00Z",
            signature="sig-eira",
        )
        window._active_flow_drops.append(eira_drop)
        window._scroll_to_flow_bottom()
        window.update()
        app.processEvents()
        _render_window(window, out_dir / "flow_window_preview.png")

        # Вариант с вложением-скриншотом и многострочным вводом
        window.text_edit.setPlainText("Совесть — это компас душевного пути...")
        sample_image = QImage(48, 32, QImage.Format.Format_ARGB32)
        sample_image.fill(QColor(99, 102, 241))
        window.add_image_attachment(sample_image)
        window.update()
        app.processEvents()
        _render_window(window, out_dir / "flow_window_attachment_preview.png")

        hud.close_active_flow()
        app.processEvents()
        node.close()
        print(f"PREVIEWS_SAVED: {out_dir}")


if __name__ == "__main__":
    capture_screenshots()
