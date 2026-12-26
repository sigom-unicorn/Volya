# -*- coding: utf-8 -*-

"""
==============================================================
                  МАНИФЕСТ ИГРЫ «ВОЛЯ»

       Космический строй. Гармония Хаоса.
       Единство многообразия. Игра для Души.

==============================================================

Зависимости:
    reportlab
    matplotlib

Запуск:
    python manifest_volya.py

Результат:
    Манифест Воли.pdf
    Манифест Воли.md

==============================================================
"""

from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.enums import (
    TA_LEFT,
    TA_CENTER,
    TA_JUSTIFY,
)
from reportlab.lib.styles import ParagraphStyle

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from reportlab.platypus import (
    BaseDocTemplate,
    PageTemplate,
    Frame,
    Paragraph,
    Spacer,
    PageBreak,
    Table,
    TableStyle,
    KeepTogether,
    HRFlowable,
)

from reportlab.platypus.tableofcontents import (
    TableOfContents,
)

from reportlab.graphics.shapes import (
    Drawing,
    Rect,
    Line,
    Circle,
    Polygon,
    String,
)


# ============================================================
# 1. НАСТРОЙКИ
# ============================================================

TITLE = "МАНИФЕСТ ИГРЫ «ВОЛЯ»"

AUTHOR = "Сотворчество в Игре «Воля»"

BASE_DIR = Path(__file__).resolve().parent

OUTPUT = BASE_DIR / "Манифест Воли.pdf"

OUTPUT_MD = BASE_DIR / "Манифест Воли.md"

# Рабочее приложение с вопросами.
# True  — включить
# False — сформировать только Манифест и Азбуку Воли

INCLUDE_WORKING_APPENDIX = False

# Включение Азбуки Воли

INCLUDE_GLOSSARY = True

PW, PH = A4

LEFT = 19 * mm
RIGHT = 19 * mm
TOP = 22 * mm
BOTTOM = 20 * mm

W = PW - LEFT - RIGHT
H = PH - TOP - BOTTOM


# ============================================================
# 2. ШРИФТЫ
# ============================================================

FONT_DIR = (
    Path(matplotlib.get_data_path())
    / "fonts"
    / "ttf"
)

FONT_FILES = {
    "Serif": "DejaVuSerif.ttf",
    "Serif-Bold": "DejaVuSerif-Bold.ttf",
    "Serif-Italic": "DejaVuSerif-Italic.ttf",
    "Serif-BoldItalic": "DejaVuSerif-BoldItalic.ttf",

    "Sans": "DejaVuSans.ttf",
    "Sans-Bold": "DejaVuSans-Bold.ttf",
    "Sans-Italic": "DejaVuSans-Oblique.ttf",
    "Sans-BoldItalic": "DejaVuSans-BoldOblique.ttf",
}

for name, filename in FONT_FILES.items():

    path = FONT_DIR / filename

    if not path.exists():
        raise FileNotFoundError(
            f"Не найден шрифт: {path}"
        )

    pdfmetrics.registerFont(
        TTFont(name, str(path))
    )

pdfmetrics.registerFontFamily(
    "Serif",
    normal="Serif",
    bold="Serif-Bold",
    italic="Serif-Italic",
    boldItalic="Serif-BoldItalic",
)

pdfmetrics.registerFontFamily(
    "Sans",
    normal="Sans",
    bold="Sans-Bold",
    italic="Sans-Italic",
    boldItalic="Sans-BoldItalic",
)


# ============================================================
# 3. ЦВЕТОВАЯ ПАЛИТРА
# ============================================================

NAVY = colors.HexColor("#193347")
GREEN = colors.HexColor("#24563E")
GOLD = colors.HexColor("#AF873A")

INK = colors.HexColor("#252B30")
GREY = colors.HexColor("#68757B")

CREAM = colors.HexColor("#FAF6EC")
LIGHT_BLUE = colors.HexColor("#EEF4F8")
LIGHT_GREEN = colors.HexColor("#EFF7F0")

LIGHT_GREY = colors.HexColor("#F5F7F8")
SOFT_GOLD = colors.HexColor("#DCCBAD")
BORDER = colors.HexColor("#D7DFE3")

WHITE = colors.white


# Палитра схем первого издания

DIAGRAM_BG = colors.HexColor("#FAF9F6")
DIAGRAM_BORDER = colors.HexColor("#E2DBCE")
DIAGRAM_TITLE = colors.HexColor("#8C6B2D")

OLD_NAVY = colors.HexColor("#1B2A47")
OLD_DARK = colors.HexColor("#0C1821")
OLD_GREEN = colors.HexColor("#235338")
OLD_GREEN_DARK = colors.HexColor("#236327")
OLD_GOLD = colors.HexColor("#73510D")
OLD_GOLD_LINE = colors.HexColor("#C5A059")
OLD_GOLD_SOFT = colors.HexColor("#FBF0D9")
OLD_GOLD_BORDER = colors.HexColor("#D4AF37")

OLD_RED_SOFT = colors.HexColor("#FFF5F5")
OLD_RED_BORDER = colors.HexColor("#F0C2C2")
OLD_RED_ACCENT = colors.HexColor("#B83A3A")
OLD_RED_TITLE = colors.HexColor("#A12A2A")

OLD_GREEN_SOFT = colors.HexColor("#F4F9F5")
OLD_GREEN_BORDER = colors.HexColor("#C8E4D0")
OLD_GREEN_ACCENT = colors.HexColor("#2E7D32")

OLD_BLUE_SOFT = colors.HexColor("#F0F4F8")
OLD_BLUE_BORDER = colors.HexColor("#CBD5E1")

OLD_STEP_BORDER = colors.HexColor("#DCD3C3")
OLD_STEP_NUM = colors.HexColor("#C5A059")

OLD_ROW_BORDER = colors.HexColor("#DFD8CC")
OLD_INNER_BORDER = colors.HexColor("#E5DED0")

OLD_SYMBIOSIS_BG = colors.HexColor("#EEF7ED")
OLD_SYMBIOSIS_FG = colors.HexColor("#2B6E2F")
OLD_SYMBIOSIS_BORDER = colors.HexColor("#4CAF50")


# ============================================================
# 4. СТИЛИ
# ============================================================

def style(name, font, size, leading, color,
          align=TA_LEFT, **kwargs):

    return ParagraphStyle(
        name,
        fontName=font,
        fontSize=size,
        leading=leading,
        textColor=color,
        alignment=align,
        **kwargs,
    )


BODY = style(
    "Body", "Serif", 10.7, 16.5, INK,
    TA_JUSTIFY,
    spaceAfter=8,
    allowWidows=0,
    allowOrphans=0,
)

CHAPTER = style(
    "Chapter", "Serif-Bold", 17, 23, NAVY,
    spaceAfter=10,
    keepWithNext=True,
)

SUB = style(
    "Sub", "Serif-Bold", 12.3, 17, GREEN,
    spaceBefore=12,
    spaceAfter=7,
    keepWithNext=True,
)

DEFINITION = style(
    "Definition", "Serif", 10.8, 16.5, INK,
)

QUOTE = style(
    "Quote", "Serif-Italic", 12, 19, NAVY,
    TA_CENTER,
)

SMALL = style(
    "Small", "Sans", 8.4, 13, GREY,
    TA_CENTER,
    spaceAfter=7,
)

BULLET = style(
    "Bullet", "Serif", 10.5, 16, INK,
    TA_LEFT,
    leftIndent=16,
    bulletIndent=0,
    bulletFontName="Sans",
    bulletFontSize=9,
    bulletColor=GOLD,
    spaceAfter=6,
)

TABLE_HEAD = style(
    "TableHead", "Sans-Bold", 8.5, 12, WHITE,
)

TABLE_TEXT = style(
    "TableText", "Serif", 8.9, 13.5, INK,
)

COVER = style(
    "Cover", "Serif-Bold", 29, 39, NAVY,
    TA_CENTER,
)

COVER_SUB = style(
    "CoverSub", "Serif-Italic", 14, 22, GREEN,
    TA_CENTER,
)

COVER_INFO = style(
    "CoverInfo", "Sans", 10, 17, GREY,
    TA_CENTER,
)

FINAL = style(
    "Final", "Serif", 12, 20, NAVY,
    TA_CENTER,
    spaceAfter=12,
)

TOC_TITLE = style(
    "TocTitle", "Serif-Bold", 22, 28, NAVY,
    TA_CENTER,
    spaceAfter=16,
)

TOC_ENTRY = style(
    "TocEntry", "Serif", 10.4, 15, NAVY,
    spaceBefore=8,
    spaceAfter=4,
    leftIndent=3,
)


# ============================================================
# 5. ОФОРМЛЕНИЕ СТРАНИЦ
# ============================================================

def diamond(c, x, y, size=3):

    c.setFillColor(GOLD)

    path = c.beginPath()

    path.moveTo(x, y + size)
    path.lineTo(x + size, y)
    path.lineTo(x, y - size)
    path.lineTo(x - size, y)
    path.close()

    c.drawPath(path, fill=1, stroke=0)


def decorate_page(c, doc):

    c.saveState()

    c.setTitle(TITLE)
    c.setAuthor(AUTHOR)
    c.setSubject(
        "Гармония Хаоса. Единство многообразия."
    )

    if doc.page == 1:

        c.setStrokeColor(GOLD)
        c.setLineWidth(1.1)

        c.roundRect(
            13 * mm,
            13 * mm,
            PW - 26 * mm,
            PH - 26 * mm,
            9,
            stroke=1,
            fill=0,
        )

        c.setStrokeColor(SOFT_GOLD)
        c.setLineWidth(0.6)

        c.roundRect(
            15 * mm,
            15 * mm,
            PW - 30 * mm,
            PH - 30 * mm,
            7,
            stroke=1,
            fill=0,
        )

        for dx in (-15, 0, 15):

            diamond(c, PW / 2 + dx, PH - 30 * mm)
            diamond(c, PW / 2 + dx, 30 * mm)

    else:

        c.setFont("Sans", 8)
        c.setFillColor(GREY)

        c.drawString(
            LEFT,
            PH - 12 * mm,
            "ИГРА «ВОЛЯ»",
        )

        c.drawRightString(
            PW - RIGHT,
            PH - 12 * mm,
            "МАНИФЕСТ",
        )

        c.setStrokeColor(SOFT_GOLD)
        c.setLineWidth(0.6)

        c.line(
            LEFT,
            PH - 15 * mm,
            PW - RIGHT,
            PH - 15 * mm,
        )

        c.line(
            LEFT,
            15 * mm,
            PW - RIGHT,
            15 * mm,
        )

        diamond(c, PW / 2, 15 * mm, 2.3)

        c.setFillColor(GREY)
        c.setFont("Serif", 9)

        c.drawCentredString(
            PW / 2,
            9 * mm,
            f"— {doc.page} —",
        )

    c.restoreState()


# ============================================================
# 6. ДОКУМЕНТ И ОГЛАВЛЕНИЕ
# ============================================================

class VolyaDocument(BaseDocTemplate):

    def __init__(self, filename):

        super().__init__(
            filename,
            pagesize=A4,
            leftMargin=LEFT,
            rightMargin=RIGHT,
            topMargin=TOP,
            bottomMargin=BOTTOM,
            title=TITLE,
            author=AUTHOR,
        )

        frame = Frame(
            LEFT,
            BOTTOM,
            W,
            H,
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
            id="main",
        )

        self.addPageTemplates([
            PageTemplate(
                id="main",
                frames=[frame],
                onPage=decorate_page,
            )
        ])

    def afterFlowable(self, flowable):

        if hasattr(flowable, "chapter_key"):

            key = flowable.chapter_key
            title = flowable.toc_title

            self.canv.bookmarkPage(key)

            self.canv.addOutlineEntry(
                title,
                key,
                level=0,
                closed=False,
            )

            self.notify(
                "TOCEntry",
                (0, escape(title), self.page, key),
            )


# ============================================================
# 7. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ============================================================

story = []

md_blocks = []


def _md_text(text):

    value = str(text).strip()

    value = value.replace("<br/>", "\x00").replace("<br>", "\x00")
    value = value.replace("<b>", "**").replace("</b>", "**")
    value = value.replace("<i>", "*").replace("</i>", "*")

    lines = [
        " ".join(line.split())
        for line in value.split("\x00")
    ]

    return "\n".join(lines).strip()


def _md_block(text):

    text = text.strip()

    if text:
        md_blocks.append(text)


def _md_bullet(text):

    item = "- " + _md_text(text).replace("\n", "\n  ")

    if md_blocks:

        last_lines = md_blocks[-1].splitlines()

        if last_lines and all(
            line.startswith(("- ", "  ")) or not line
            for line in last_lines
        ):
            md_blocks[-1] += "\n" + item
            return

    md_blocks.append(item)


def _md_blockquote(text):

    lines = _md_text(text).split("\n")

    return "\n".join(
        "> " + line if line else ">"
        for line in lines
    )


def _md_cell(text):

    return (
        _md_text(text)
        .replace("\n", "<br>")
        .replace("|", "\\|")
    )


def _md_table(headers, rows):

    lines = [
        "| " + " | ".join(
            _md_cell(value) for value in headers
        ) + " |",
        "| " + " | ".join(
            "---" for _ in headers
        ) + " |",
    ]

    for row in rows:
        lines.append(
            "| " + " | ".join(
                _md_cell(value) for value in row
            ) + " |"
        )

    _md_block("\n".join(lines))


def _md_scheme(title, body):

    _md_block(
        f"### Схема: {title}\n\n"
        f"{body.strip()}"
    )


chapter_number = 0


def space(height=8):
    story.append(Spacer(1, height))


def page():
    story.append(PageBreak())


def _take_heading():

    if (
        story
        and isinstance(story[-1], Paragraph)
        and getattr(story[-1], "style", None) is SUB
    ):
        return story.pop()

    return None


def p(text):
    heading = _take_heading()
    para = Paragraph(text.strip(), BODY)

    if heading is not None:
        story.append(KeepTogether([heading, para]))
    else:
        story.append(para)

    _md_block(_md_text(text))


def h(text):
    story.append(
        Paragraph(text.strip(), SUB)
    )

    _md_block(
        "### " + _md_text(text).replace("\n", " ")
    )


def small(text):
    story.append(
        Paragraph(text.strip(), SMALL)
    )

    _md_block(_md_text(text))


def bullet(text):
    heading = _take_heading()
    para = Paragraph(
        text.strip(),
        BULLET,
        bulletText="◆",
    )

    if heading is not None:
        story.append(KeepTogether([heading, para]))
    else:
        story.append(para)

    _md_bullet(text)


def rule():

    story.append(
        HRFlowable(
            width="100%",
            thickness=0.9,
            color=GOLD,
            spaceBefore=5,
            spaceAfter=13,
        )
    )


def chapter(text):

    global chapter_number

    chapter_number += 1

    page()

    heading = Paragraph(text, CHAPTER)

    heading.chapter_key = (
        f"chapter-{chapter_number}"
    )

    heading.toc_title = (
        text.replace("<br/>", " ")
    )

    story.append(heading)

    _md_block(
        "## " + _md_text(text).replace("\n", " ")
    )

    rule()


def box(text, bg, accent, text_style=DEFINITION):

    heading = _take_heading()
    para = Paragraph(text.strip(), text_style)

    t = Table(
        [[para]],
        colWidths=[W],
        hAlign="CENTER",
    )

    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),

        ("LINEBEFORE", (0, 0), (0, -1),
         2.8, accent),

        ("LEFTPADDING", (0, 0), (-1, -1), 13),
        ("RIGHTPADDING", (0, 0), (-1, -1), 13),

        ("TOPPADDING", (0, 0), (-1, -1), 11),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
    ]))

    group = [
        Spacer(1, 5),
        t,
        Spacer(1, 11),
    ]

    if heading is not None:
        group.insert(0, heading)

    story.append(KeepTogether(group))

    _md_block(_md_blockquote(text))


def definition(text):
    box(text, CREAM, GOLD)


def principle(text):
    box(text, LIGHT_BLUE, NAVY)


def green(text):
    box(text, LIGHT_GREEN, GREEN)


def quote(text):
    box(text, CREAM, GOLD, QUOTE)


def table(headers, rows, proportions):

    data = [
        [
            Paragraph(str(value), TABLE_HEAD)
            for value in headers
        ]
    ]

    for row in rows:
        data.append([
            Paragraph(str(value), TABLE_TEXT)
            for value in row
        ])

    t = Table(
        data,
        colWidths=[
            W * fraction
            for fraction in proportions
        ],
        repeatRows=1,
        splitByRow=1,
    )

    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),

        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [WHITE, LIGHT_GREY]),

        ("GRID", (0, 0), (-1, -1),
         0.4, BORDER),

        ("VALIGN", (0, 0), (-1, -1), "TOP"),

        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),

        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    space(5)
    story.append(t)
    space(12)

    _md_table(headers, rows)


def ornament():

    d = Drawing(W, 22)

    for dx in (-14, 0, 14):

        x = W / 2 + dx
        y = 11

        d.add(
            Polygon(
                [
                    x, y + 3.5,
                    x + 3.5, y,
                    x, y - 3.5,
                    x - 3.5, y,
                ],
                fillColor=GOLD,
                strokeColor=None,
            )
        )

    story.append(d)


# ============================================================
# 8. ВЕКТОРНЫЕ ИЛЛЮСТРАЦИИ
# ============================================================

def cover_symbol():

    d = Drawing(W, 145)

    x = W / 2
    y = 72

    for radius, color in [
        (64, SOFT_GOLD),
        (54, GOLD),
        (44, GREEN),
        (34, SOFT_GOLD),
        (24, GOLD),
    ]:

        d.add(
            Circle(
                x, y, radius,
                fillColor=None,
                strokeColor=color,
                strokeWidth=0.85,
            )
        )

    d.add(
        Polygon(
            [
                x, y + 24,
                x + 14, y + 4,
                x, y - 19,
                x - 14, y + 4,
            ],
            fillColor=GOLD,
            strokeColor=None,
        )
    )

    d.add(
        Circle(
            x, y + 3, 4.5,
            fillColor=CREAM,
            strokeColor=None,
        )
    )

    story.append(d)


# ------------------------------------------------------------
# Схемы в стилистике первого издания
# ------------------------------------------------------------

SCHEME_BODY_FONT = "Sans"
SCHEME_BODY_SIZE = 7.4
SCHEME_BODY_LEADING = 9.9


def _wrap_lines(text, font, size, max_width):

    result = []

    for paragraph in str(text).split("\n"):

        words = paragraph.split()

        if not words:
            result.append("")
            continue

        lines = []
        current = ""

        for word in words:

            candidate = (current + " " + word).strip()

            if (
                not current
                or pdfmetrics.stringWidth(candidate, font, size)
                <= max_width
            ):
                current = candidate
            else:
                lines.append(current)
                current = word

        if current:
            lines.append(current)

        result.extend(lines)

    return result or [""]


def _wrap_items(items, font, size, max_width, indent=9):

    return [
        _wrap_lines(item, font, size, max_width - indent)
        for item in items
    ]


def _items_height(items_lines, leading, gap):

    return (
        sum(len(lines) * leading for lines in items_lines)
        + gap * max(0, len(items_lines) - 1)
    )


def _draw_centered_lines(
    d, lines, cx, cy,
    font, size, color, leading,
):

    top = cy + len(lines) * leading / 2

    for line in lines:

        baseline = top - leading / 2 - size * 0.35

        d.add(
            String(
                cx, baseline, line,
                fontName=font,
                fontSize=size,
                fillColor=color,
                textAnchor="middle",
            )
        )

        top -= leading


def _draw_left_lines(
    d, lines, x, cy,
    font, size, color, leading,
):

    top = cy + len(lines) * leading / 2

    for line in lines:

        baseline = top - leading / 2 - size * 0.35

        d.add(
            String(
                x, baseline, line,
                fontName=font,
                fontSize=size,
                fillColor=color,
                textAnchor="start",
            )
        )

        top -= leading


def _draw_items_block(
    d, items_lines, x, y_top,
    font, size, color,
    leading, gap,
    bullet, bullet_color, indent,
):

    y_cursor = y_top

    for idx, lines in enumerate(items_lines):

        for j, line in enumerate(lines):

            baseline = y_cursor - leading / 2 - size * 0.35

            if j == 0:
                d.add(
                    String(
                        x, baseline, bullet,
                        fontName="Sans-Bold",
                        fontSize=size,
                        fillColor=bullet_color,
                        textAnchor="start",
                    )
                )

            d.add(
                String(
                    x + indent, baseline, line,
                    fontName=font,
                    fontSize=size,
                    fillColor=color,
                    textAnchor="start",
                )
            )

            y_cursor -= leading

        if idx < len(items_lines) - 1:
            y_cursor -= gap


def _badge_plan(specs, badge_w, pad=10):

    plan = []

    for idx, (text, font, size, color, leading) in enumerate(specs):

        lines = _wrap_lines(text, font, size, badge_w - pad * 2)

        for line in lines:
            plan.append((line, font, size, color, leading))

        if idx < len(specs) - 1:
            plan.append((None, font, size, color, 2.0))

    return plan


def _badge_plan_height(plan):

    return sum(entry[4] for entry in plan)


def _draw_badge_plan(d, plan, cx, cy):

    total = _badge_plan_height(plan)
    top = cy + total / 2

    for line, font, size, color, leading in plan:

        if line is not None:
            d.add(
                String(
                    cx,
                    top - leading / 2 - size * 0.35,
                    line,
                    fontName=font,
                    fontSize=size,
                    fillColor=color,
                    textAnchor="middle",
                )
            )

        top -= leading


def _draw_row_frame(
    d, x, y, w, h,
    badge_w, badge_bg, badge_plan,
):

    d.add(
        Rect(
            x, y, w, h,
            rx=5, ry=5,
            fillColor=WHITE,
            strokeColor=OLD_ROW_BORDER,
            strokeWidth=0.8,
        )
    )

    d.add(
        Rect(
            x, y, badge_w, h,
            rx=5, ry=5,
            fillColor=badge_bg,
            strokeColor=None,
        )
    )

    d.add(
        Rect(
            x + badge_w - 6, y, 6, h,
            fillColor=badge_bg,
            strokeColor=None,
        )
    )

    _draw_badge_plan(d, badge_plan, x + badge_w / 2, y + h / 2)


def _card_drawing(height):

    d = Drawing(W, height)

    d.add(
        Rect(
            0, 0, W, height,
            rx=6, ry=6,
            fillColor=DIAGRAM_BG,
            strokeColor=DIAGRAM_BORDER,
            strokeWidth=0.9,
        )
    )

    return d


def _draw_scheme_title(d, height, title):

    d.add(
        String(
            W / 2, height - 17, title,
            fontName="Sans-Bold",
            fontSize=8.0,
            fillColor=DIAGRAM_TITLE,
            textAnchor="middle",
        )
    )


def _append_scheme(d):

    heading = _take_heading()

    group = [
        Spacer(1, 7),
        d,
        Spacer(1, 12),
    ]

    if heading is not None:
        group.insert(0, heading)

    story.append(KeepTogether(group))


def _stack_scheme(
    title, rows,
    arrows=False,
    loop=False,
    badge_w=150,
):

    body_font = SCHEME_BODY_FONT
    body_size = SCHEME_BODY_SIZE
    body_leading = SCHEME_BODY_LEADING

    badge_size = 7.2
    badge_leading = 9.2

    x_margin = 12
    right_reserve = 20 if loop else 12

    row_w = W - x_margin - right_reserve
    body_w = row_w - badge_w - 22

    gap = 8 if arrows else 7

    prepared = []

    for badge_title, badge_bg, body_text in rows:

        plan = _badge_plan(
            [(
                badge_title,
                "Sans-Bold",
                badge_size,
                WHITE,
                badge_leading,
            )],
            badge_w,
            pad=10,
        )

        lines = _wrap_lines(
            body_text,
            body_font,
            body_size,
            body_w,
        )

        body_h = len(lines) * body_leading
        badge_h = _badge_plan_height(plan)

        row_h = max(
            34,
            body_h + 12,
            badge_h + 12,
        )

        prepared.append((
            badge_bg,
            plan,
            lines,
            row_h,
        ))

    total_rows = sum(item[3] for item in prepared)

    height = (
        30
        + total_rows
        + gap * (len(prepared) - 1)
        + 12
    )

    d = _card_drawing(height)
    _draw_scheme_title(d, height, title)

    y = height - 30
    positions = []

    for idx, (badge_bg, plan, lines, row_h) in enumerate(prepared):

        y -= row_h
        positions.append((y, row_h))

        x = x_margin

        _draw_row_frame(
            d, x, y, row_w, row_h,
            badge_w, badge_bg, plan,
        )

        _draw_left_lines(
            d, lines,
            x + badge_w + 12,
            y + row_h / 2,
            body_font, body_size,
            INK, body_leading,
        )

        if idx < len(prepared) - 1:

            if arrows:

                cx = x + badge_w + body_w / 2
                ay_top = y
                ay_bottom = y - gap

                d.add(
                    Line(
                        cx, ay_top,
                        cx, ay_bottom + 4,
                        strokeColor=OLD_GOLD_LINE,
                        strokeWidth=0.9,
                    )
                )

                d.add(
                    Polygon(
                        [
                            cx - 2.6, ay_bottom + 4.5,
                            cx + 2.6, ay_bottom + 4.5,
                            cx, ay_bottom + 0.5,
                        ],
                        fillColor=OLD_GOLD_LINE,
                        strokeColor=None,
                    )
                )

            y -= gap

    if loop:

        top_center = positions[0][0] + positions[0][1] / 2
        bottom_center = positions[-1][0] + positions[-1][1] / 2

        ax = x_margin + row_w + 10

        d.add(
            Line(
                ax, bottom_center,
                ax, top_center + 5,
                strokeColor=OLD_GOLD_LINE,
                strokeWidth=1.1,
            )
        )

        d.add(
            Polygon(
                [
                    ax - 3, top_center + 6,
                    ax + 3, top_center + 6,
                    ax, top_center - 1,
                ],
                fillColor=OLD_GOLD_LINE,
                strokeColor=None,
            )
        )

    _md_scheme(
        title,
        "\n".join(
            f"{idx}. **{badge_title}** — {body_text}"
            for idx, (badge_title, _, body_text) in enumerate(
                rows, start=1,
            )
        ),
    )

    _append_scheme(d)


def _po_dushe_scheme():

    _stack_scheme(
        "ОТ СОВЕСТИ ДУШИ К ОБРЕТЕНИЮ ЛАДА",
        [
            (
                "СЕРДЦЕ И ЧАША ДУШИ",
                OLD_NAVY,
                "Кристаллизовавшийся и приобретаемый опыт Совести",
            ),
            (
                "ЧУВСТВО СОГЛАСИЯ",
                OLD_GREEN,
                "Распознавание созвучия с Совестью Души",
            ),
            (
                "ПО ДУШЕ",
                OLD_GOLD,
                "Условие согласуется с Совестью Игрока",
            ),
            (
                "ЛАД",
                OLD_GREEN,
                "Условие по Душе всем участникам совместной жизни",
            ),
        ],
        arrows=True,
    )


def _spiral_scheme():

    _stack_scheme(
        "СПИРАЛЬ ПРИОБРЕТЕНИЯ СОВЕСТИ",
        [
            (
                "СОВЕСТЬ",
                OLD_NAVY,
                "Приобретённый опыт совместной гармоничной жизни",
            ),
            (
                "ЧУВСТВО СОГЛАСИЯ",
                OLD_GREEN,
                "Распознавание созвучия с Совестью Души",
            ),
            (
                "ЛАД",
                OLD_GOLD,
                "Условие по Душе всем участникам",
            ),
            (
                "УКЛАД",
                OLD_NAVY,
                "Живая совокупность совместно обретённых Ладов",
            ),
            (
                "СОВМЕСТНАЯ ГАРМОНИЧНАЯ ЖИЗНЬ",
                OLD_GREEN,
                "Приобретение нового опыта Совести",
            ),
            (
                "НОВЫЙ ВИТОК СПИРАЛИ",
                OLD_GOLD,
                "Раскрытие новых возможностей обретения Гармонии",
            ),
        ],
        arrows=True,
        loop=True,
    )


def _kon_scheme():

    height = 196

    d = _card_drawing(height)
    _draw_scheme_title(
        d, height,
        "АРХИТЕКТУРА СОГЛАСИЯ: КВЕСТ, КОН И УКЛАД",
    )

    # Квест

    d.add(
        Rect(
            12, 10, W - 24, 156,
            rx=5, ry=5,
            fillColor=WHITE,
            strokeColor=OLD_GOLD_LINE,
            strokeWidth=1.3,
        )
    )

    d.add(
        String(
            W / 2, 150,
            "КВЕСТ",
            fontName="Sans-Bold",
            fontSize=9.6,
            fillColor=OLD_DARK,
            textAnchor="middle",
        )
    )

    d.add(
        String(
            W / 2, 137,
            "Пространство совместного действия Игроков",
            fontName="Sans",
            fontSize=7.0,
            fillColor=GREY,
            textAnchor="middle",
        )
    )

    # Кон

    d.add(
        Rect(
            24, 20, W - 48, 108,
            rx=5, ry=5,
            fillColor=DIAGRAM_BG,
            strokeColor=OLD_GOLD_LINE,
            strokeWidth=1.1,
        )
    )

    d.add(
        String(
            W / 2, 113,
            "КОН",
            fontName="Sans-Bold",
            fontSize=9.0,
            fillColor=OLD_DARK,
            textAnchor="middle",
        )
    )

    d.add(
        String(
            W / 2, 100,
            "Назначение • Сопутствующие результаты • Место проведения • Понятия • Роли",
            fontName="Sans",
            fontSize=6.8,
            fillColor=GREY,
            textAnchor="middle",
        )
    )

    # Уклад

    d.add(
        Rect(
            36, 30, W - 72, 64,
            rx=5, ry=5,
            fillColor=OLD_GREEN_SOFT,
            strokeColor=OLD_GREEN_ACCENT,
            strokeWidth=1.1,
        )
    )

    d.add(
        String(
            W / 2, 80,
            "УКЛАД",
            fontName="Sans-Bold",
            fontSize=8.6,
            fillColor=OLD_GREEN_DARK,
            textAnchor="middle",
        )
    )

    d.add(
        String(
            W / 2, 68,
            "Совокупность совместно обретённых Ладов",
            fontName="Sans",
            fontSize=6.8,
            fillColor=OLD_GREEN,
            textAnchor="middle",
        )
    )

    # Лады

    lad_gap = 8
    lad_w = (W - 96 - 2 * lad_gap) / 3
    lad_x0 = 48
    lad_y = 37
    lad_h = 24

    lad_labels = [
        "Лад 1",
        "Лад 2",
        "Лад по Душе всем",
    ]

    for idx, label in enumerate(lad_labels):

        x = lad_x0 + idx * (lad_w + lad_gap)

        is_last = idx == len(lad_labels) - 1

        d.add(
            Rect(
                x, lad_y, lad_w, lad_h,
                rx=4, ry=4,
                fillColor=(
                    colors.HexColor("#E8F5E9")
                    if is_last else WHITE
                ),
                strokeColor=(
                    OLD_GREEN_ACCENT
                    if is_last else colors.HexColor("#81C784")
                ),
                strokeWidth=1.0 if is_last else 0.9,
            )
        )

        d.add(
            String(
                x + lad_w / 2,
                lad_y + lad_h / 2 - 2.6,
                label,
                fontName="Sans-Bold",
                fontSize=7.4,
                fillColor=(
                    OLD_GREEN_DARK if is_last else OLD_GREEN
                ),
                textAnchor="middle",
            )
        )

    _md_scheme(
        "АРХИТЕКТУРА СОГЛАСИЯ: КВЕСТ, КОН И УКЛАД",
        "- **КВЕСТ** — Пространство совместного действия Игроков\n"
        "  - **КОН** — Назначение • Сопутствующие результаты • "
        "Место проведения • Понятия • Роли\n"
        "    - **УКЛАД** — Совокупность совместно обретённых Ладов\n"
        "      - Лад 1\n"
        "      - Лад 2\n"
        "      - Лад по Душе всем",
    )

    _append_scheme(d)


def _inferno_harmony_scheme():

    left_title = "ИНФЕРНАЛЬНЫЙ КРУГ (ВЕТХИЙ МИР)"
    right_title = (
        "СПИРАЛЬ ГАРМОНИИ\n"
        "(ИГРА «ВОЛЯ» — ПУТЬ ПО ГРАНИ)"
    )

    left_items = [
        "Страх дефицита и восприятие другого как неизбежного соперника.",
        "Борьба за власть и подчинение.",
        "Использование знаний для подавления.",
        "Разрушение природных взаимосвязей.",
        "Принуждение и отчуждение.",
        "Сознательное нарушение Лада.",
        "Воспроизводство причин разлада.",
    ]

    right_items = [
        "Осознание Жизни как Игры для Души.",
        "Свободное участие в совместном созидании.",
        "Чистота мысли и познание во имя общего созидания.",
        "Лад с природой и восстановление условий Жизни.",
        "Обретение Ладов и развитие Уклада.",
        "Приобретение Совести.",
        "Рождение новых возможностей совместной гармоничной жизни.",
    ]

    body_font = "Sans"
    body_size = 7.4
    body_leading = 9.9
    body_gap = 2.4

    title_size = 7.7
    title_leading = 9.8

    panel_gap = 8
    panel_w = (W - panel_gap) / 2
    pad = 9
    inner_w = panel_w - pad * 2
    indent = 7

    def prepare(title_text, items):

        title_lines = _wrap_lines(
            title_text, "Sans-Bold",
            title_size, inner_w,
        )

        items_lines = _wrap_items(
            items, body_font, body_size,
            inner_w, indent,
        )

        content_h = _items_height(
            items_lines, body_leading, body_gap,
        )

        return (
            title_lines,
            items_lines,
            content_h,
        )

    (
        left_title_lines,
        left_item_lines,
        left_content_h,
    ) = prepare(left_title, left_items)

    (
        right_title_lines,
        right_item_lines,
        right_content_h,
    ) = prepare(right_title, right_items)

    title_lines_count = max(
        len(left_title_lines),
        len(right_title_lines),
    )

    title_block_h = title_lines_count * title_leading + 5

    content_h = max(left_content_h, right_content_h)

    height = 9 + title_block_h + content_h + 9

    d = Drawing(W, height)

    def panel(
        x, bg, border, accent,
        title_lines, item_lines,
    ):

        d.add(
            Rect(
                x, 0, panel_w, height,
                rx=5, ry=5,
                fillColor=bg,
                strokeColor=border,
                strokeWidth=0.9,
            )
        )

        d.add(
            Line(
                x + 2.5, height - 1.2,
                x + panel_w - 2.5, height - 1.2,
                strokeColor=accent,
                strokeWidth=2.4,
            )
        )

        top = height - 9

        for line in title_lines:

            d.add(
                String(
                    x + panel_w / 2,
                    top - title_leading / 2
                    - title_size * 0.35,
                    line,
                    fontName="Sans-Bold",
                    fontSize=title_size,
                    fillColor=accent,
                    textAnchor="middle",
                )
            )

            top -= title_leading

        items_top = top - 4

        _draw_items_block(
            d, item_lines,
            x + pad, items_top,
            body_font, body_size,
            INK, body_leading,
            body_gap, "•", accent,
            indent,
        )

    panel(
        0,
        OLD_RED_SOFT,
        OLD_RED_BORDER,
        OLD_RED_TITLE,
        left_title_lines,
        left_item_lines,
    )

    panel(
        panel_w + panel_gap,
        OLD_GREEN_SOFT,
        OLD_GREEN_BORDER,
        OLD_GREEN_DARK,
        right_title_lines,
        right_item_lines,
    )

    _md_scheme(
        "ИНФЕРНАЛЬНЫЙ КРУГ И СПИРАЛЬ ГАРМОНИИ",
        f"| {left_title} | {right_title.replace(chr(10), ' ')} |\n"
        "| --- | --- |\n"
        + "\n".join(
            f"| {left_item} | {right_item} |"
            for left_item, right_item in zip(
                left_items, right_items,
            )
        ),
    )

    _append_scheme(d)


def _levels_scheme():

    levels = [
        ("1", "Бытие", "Основа Жизни"),
        ("2", "Познание", "Свет мысли"),
        ("3", "Созидание", "Труд Мастера"),
        ("4", "Искусство", "Озарение образа"),
        ("5", "Владение", "Удержание Лада"),
        ("6", "Путешествия", "Великое Кольцо"),
    ]

    height = 86

    d = _card_drawing(height)
    _draw_scheme_title(
        d, height,
        "УРОВНИ СОВЕСТИ И ОТВЕТСТВЕННОСТИ РОЛЕЙ",
    )

    x_margin = 12
    gap = 5
    card_w = (W - x_margin * 2 - gap * 5) / 6
    card_y = 13
    card_h = 47

    for idx, (num, name, motto) in enumerate(levels):

        x = x_margin + idx * (card_w + gap)
        cx = x + card_w / 2

        d.add(
            Rect(
                x, card_y, card_w, card_h,
                rx=4, ry=4,
                fillColor=WHITE,
                strokeColor=OLD_STEP_BORDER,
                strokeWidth=0.8,
            )
        )

        d.add(
            String(
                cx, card_y + card_h - 11,
                f"УРОВЕНЬ {num}",
                fontName="Sans-Bold",
                fontSize=5.9,
                fillColor=OLD_STEP_NUM,
                textAnchor="middle",
            )
        )

        d.add(
            String(
                cx, card_y + card_h - 23,
                name,
                fontName="Sans-Bold",
                fontSize=7.4,
                fillColor=OLD_DARK,
                textAnchor="middle",
            )
        )

        motto_lines = _wrap_lines(
            motto, "Sans", 6.2, card_w - 8,
        )

        _draw_centered_lines(
            d, motto_lines,
            cx, card_y + 11,
            "Sans", 6.2,
            GREY, 7.5,
        )

    _md_scheme(
        "УРОВНИ СОВЕСТИ И ОТВЕТСТВЕННОСТИ РОЛЕЙ",
        "| Уровень | Название | Мерило |\n"
        "| --- | --- | --- |\n"
        + "\n".join(
            f"| {num} | {name} | {motto} |"
            for num, name, motto in levels
        ),
    )

    _append_scheme(d)


def _epochs_scheme():

    rows = [
        (
            OLD_NAVY,
            "ЭПОХА I. УКОРЕНЕНИЕ",
            "Корневая система • Наше настоящее",            [
                "Портал Воли: суверенная децентрализованная информационная система, отражающая ход Игры, Коны и Уклады квестов, баланс Капель Совести, волеизъявление на Вече и сотворчество Игроков.",
                "Корневые Дома: очаги в городах и существующих сообществах, объединение единомышленников для становления Вольниц.",
            ],
        ),
        (
            OLD_GREEN,
            "ЭПОХА II. РОСТ",
            "Первый ствол • Следующий шаг",
            [
                "Первая Вольница: живой ствол свободной общины на земле.",
                "Вольные Дома (семейные и родовые очаги).",
                "Общий Склад (совместные средства труда, обмен ресурсов и Инструментов).",
                "Дары Природы (земля и стихии).",
                "Мастерские (труд и ремёсла).",
                "Ток: прямой ладный обмен Артефактами.",
            ],
        ),
        (
            OLD_GOLD,
            "ЭПОХА III. СТАНОВЛЕНИЕ",
            "Сеть Вольниц • Священный Баньян",
            [
                "Создание сети Вольниц по всей планете: равноправные стволы Священного Баньяна, живущие по Кону, в согласии с Укладом и на Совесть.",
            ],
        ),
    ]

    body_font = "Sans"
    body_size = 7.3
    body_leading = 9.8
    items_gap = 2.0

    x_margin = 12
    row_w = W - x_margin * 2
    badge_w = 150
    body_w = row_w - badge_w - 22
    gap = 7

    prepared = []

    for badge_bg, badge_title, badge_sub, items in rows:

        plan = _badge_plan(
            [
                (
                    badge_title,
                    "Sans-Bold",
                    7.6,
                    WHITE,
                    9.4,
                ),
                (
                    badge_sub,
                    "Sans",
                    6.4,
                    colors.HexColor("#DCE6EF"),
                    8.2,
                ),
            ],
            badge_w,
            pad=10,
        )

        lines = _wrap_items(
            items,
            body_font,
            body_size,
            body_w,
            indent=9,
        )

        items_h = _items_height(
            lines, body_leading, items_gap,
        )

        badge_h = _badge_plan_height(plan)

        row_h = max(
            42,
            items_h + 14,
            badge_h + 14,
        )

        prepared.append((
            badge_bg,
            plan,
            lines,
            items_h,
            row_h,
        ))

    total_rows = sum(item[4] for item in prepared)

    height = (
        30
        + total_rows
        + gap * (len(prepared) - 1)
        + 12
    )

    d = _card_drawing(height)
    _draw_scheme_title(
        d, height,
        "ТРИ ЭПОХИ ВОПЛОЩЕНИЯ ВОЛЬНОГО ДРЕВА",
    )

    y = height - 30

    for idx, (
        badge_bg,
        plan,
        lines,
        items_h,
        row_h,
    ) in enumerate(prepared):

        y -= row_h

        x = x_margin

        _draw_row_frame(
            d, x, y, row_w, row_h,
            badge_w, badge_bg, plan,
        )

        body_x = x + badge_w + 11
        items_top = y + row_h / 2 + items_h / 2

        _draw_items_block(
            d, lines,
            body_x, items_top,
            body_font, body_size,
            INK, body_leading,
            items_gap,
            "❖", OLD_GOLD_LINE,
            9,
        )

        y -= gap

    _md_scheme(
        "ТРИ ЭПОХИ ВОПЛОЩЕНИЯ ВОЛЬНОГО ДРЕВА",
        "\n\n".join(
            f"#### {badge_title} — {badge_sub}\n"
            + "\n".join(f"- {item}" for item in items)
            for _, badge_title, badge_sub, items in rows
        ),
    )

    _append_scheme(d)


def tree_scheme():

    height = 308

    d = _card_drawing(height)
    _draw_scheme_title(
        d, height,
        "АРХИТЕКТУРА ВОЛЬНОГО ДРЕВА (СВЯЩЕННЫЙ БАНЬЯН)",
    )

    # Внутреннее белое поле

    d.add(
        Rect(
            14, 12, W - 28, 262,
            rx=5, ry=5,
            fillColor=WHITE,
            strokeColor=OLD_INNER_BORDER,
            strokeWidth=0.9,
        )
    )

    content_x = 28
    content_w = W - 56

    def edge(x1, y1, x2, y2):

        d.add(
            Line(
                x1, y1, x2, y2,
                strokeColor=OLD_GOLD_LINE,
                strokeWidth=0.9,
            )
        )

    def node(
        x, y, w, h,
        specs, bg, border,
        dashed=False,
    ):

        rect = Rect(
            x, y, w, h,
            rx=4, ry=4,
            fillColor=bg,
            strokeColor=border,
            strokeWidth=0.9,
        )

        if dashed:
            rect.strokeDashArray = [3, 2]

        d.add(rect)

        plan = _badge_plan(specs, w, pad=8)
        _draw_badge_plan(d, plan, x + w / 2, y + h / 2)

    # Ветви

    branches = [
        "Дом (Очаг)",
        "Склад (Инструменты)",
        "Дары Природы",
        "Мастерская",
        "Ток (Артефакты)",
    ]

    branch_gap = 5
    branch_w = (
        content_w - branch_gap * (len(branches) - 1)
    ) / len(branches)
    branch_y = 236
    branch_h = 26

    branch_centers = []

    for idx in range(len(branches)):

        x = content_x + idx * (branch_w + branch_gap)
        branch_centers.append(x + branch_w / 2)

    # Вольницы

    trunk_gap = 12
    trunk_w = (content_w - trunk_gap * 2) / 3
    trunk_y = 188
    trunk_h = 28

    trunk_centers = []

    for idx in range(3):

        x = content_x + idx * (trunk_w + trunk_gap)
        trunk_centers.append(x + trunk_w / 2)

    # Корень и корневые опоры

    root_w = 360
    root_x = W / 2 - root_w / 2
    root_y = 132
    root_h = 38

    roots = [
        (
            "Портал Воли",
            "Посвящение • Вече",
        ),
        (
            "Корневой Дом",
            "Очаг в городах инферно",
        ),
    ]

    roots_gap = 16
    roots_w = (content_w - roots_gap) / 2
    roots_y = 76
    roots_h = 36

    roots_centers = [
        content_x + roots_w / 2,
        content_x + roots_w + roots_gap + roots_w / 2,
    ]

    # Связи

    bus1 = 226
    bus2 = 178
    bus3 = 122

    for cx in branch_centers:
        edge(cx, branch_y, cx, bus1)

    edge(
        branch_centers[0], bus1,
        branch_centers[-1], bus1,
    )

    for cx in trunk_centers:
        edge(cx, bus1, cx, trunk_y + trunk_h)

    for cx in trunk_centers:
        edge(cx, trunk_y, cx, bus2)

    edge(trunk_centers[0], bus2, trunk_centers[-1], bus2)
    edge(W / 2, bus2, W / 2, root_y + root_h)

    edge(W / 2, root_y, W / 2, bus3)
    edge(roots_centers[0], bus3, roots_centers[-1], bus3)

    for cx in roots_centers:
        edge(cx, bus3, cx, roots_y + roots_h)

    # Узлы ветвей

    for idx, name in enumerate(branches):

        x = content_x + idx * (branch_w + branch_gap)

        node(
            x, branch_y, branch_w, branch_h,
            [(
                name,
                "Sans-Bold",
                6.5,
                OLD_NAVY,
                7.9,
            )],
            OLD_BLUE_SOFT,
            OLD_BLUE_BORDER,
        )

    # Стволы-Вольницы

    for idx, cx in enumerate(trunk_centers):

        x = cx - trunk_w / 2

        node(
            x, trunk_y, trunk_w, trunk_h,
            [(
                f"Вольница {idx + 1}",
                "Sans-Bold",
                7.2,
                WHITE,
                9.0,
            )],
            OLD_NAVY,
            OLD_NAVY,
        )

    # Корень Древа

    node(
        root_x, root_y, root_w, root_h,
        [
            (
                "КВЕСТ «ВОЛЯ» (Исток Древа, Ствол Корня)",
                "Sans-Bold",
                7.8,
                WHITE,
                9.6,
            ),
            (
                "Безначальный Исток всей Игры",
                "Sans",
                6.8,
                OLD_GOLD_BORDER,
                8.4,
            ),
        ],
        OLD_DARK,
        OLD_DARK,
    )

    # Корневые лады

    for idx, (name, subtitle) in enumerate(roots):

        x = (
            content_x
            + idx * (roots_w + roots_gap)
        )

        node(
            x, roots_y, roots_w, roots_h,
            [
                (
                    name,
                    "Sans-Bold",
                    7.2,
                    OLD_GOLD,
                    8.8,
                ),
                (
                    subtitle,
                    "Sans",
                    6.5,
                    OLD_GOLD,
                    8.0,
                ),
            ],
            OLD_GOLD_SOFT,
            OLD_GOLD_BORDER,
        )

    # Братская взаимопомощь

    symb_w = 400
    symb_x = W / 2 - symb_w / 2
    symb_y = 30
    symb_h = 20

    node(
        symb_x, symb_y, symb_w, symb_h,
        [(
            "← Братская взаимопомощь: Опора в городах ↔ Игра в Вольницах →",
            "Sans-Bold",
            6.8,
            OLD_SYMBIOSIS_FG,
            8.2,
        )],
        OLD_SYMBIOSIS_BG,
        OLD_SYMBIOSIS_BORDER,
        dashed=True,
    )

    _md_scheme(
        "АРХИТЕКТУРА ВОЛЬНОГО ДРЕВА (СВЯЩЕННЫЙ БАНЬЯН)",
        "- **Корень:** КВЕСТ «ВОЛЯ» (Исток Древа, Ствол Корня) — "
        "Безначальный Исток всей Игры\n"
        "  - **Корневые опоры:** Портал Воли (Посвящение • Вече); "
        "Корневой Дом (Очаг в городах инферно)\n"
        "  - **Стволы-Вольницы:** Вольница 1, Вольница 2, Вольница 3\n"
        "    - **Ветви:** Дом (Очаг), Склад (Инструменты), "
        "Дары Природы, Мастерская, Ток (Артефакты)\n"
        "- **Братская взаимопомощь:** Опора в городах ↔ "
        "Игра в Вольницах",
    )

    _append_scheme(d)


# ============================================================
# ТИТУЛЬНЫЙ ЛИСТ
# ============================================================

_md_block("# МАНИФЕСТ ИГРЫ «ВОЛЯ»")
_md_block(
    "Космический строй. Гармония Хаоса.  \n"
    "Единство многообразия.  \n"
    "Игра для Души."
)

space(43)

story.append(
    Paragraph(
        "М А Н И Ф Е С Т<br/>"
        "ИГРЫ «ВОЛЯ»",
        COVER,
    )
)

space(17)

story.append(
    Paragraph(
        "Космический строй. Гармония Хаоса.<br/>"
        "Единство многообразия.<br/>"
        "Игра для Души.",
        COVER_SUB,
    )
)

space(13)

cover_symbol()

space(12)

quote(
    "«Жизнь — это Игра для Души,<br/>"
    "где на кону стоит наша Совесть»."
)

space(14)

story.append(
    Paragraph(
        "Каждая Душа — Капля Океана Души Вселенной.<br/>"
        "И каждая Капля несёт в себе Океан.",
        COVER_SUB,
    )
)

_md_block(
    "Каждая Душа — Капля Океана Души Вселенной.  \n"
    "И каждая Капля несёт в себе Океан."
)

space(28)

story.append(
    Paragraph(
        "Пространство осознанного сотворчества",
        COVER_INFO,
    )
)

_md_block("*Пространство осознанного сотворчества*")
_md_block("---")


# ============================================================
# ОГЛАВЛЕНИЕ
# ============================================================

page()

story.append(
    Paragraph("ОГЛАВЛЕНИЕ", TOC_TITLE)
)

rule()

toc = TableOfContents()
toc.levelStyles = [TOC_ENTRY]
toc.dotsMinLevel = 0

story.append(toc)


# ============================================================
# I. ИСХОДНОЕ ПРОБУЖДЕНИЕ
# ============================================================

chapter(
    "I. ИСХОДНОЕ ПРОБУЖДЕНИЕ:<br/>"
    "ЖИЗНЬ КАК ИГРА ДЛЯ ДУШИ"
)

quote("""
«Жизнь — это Игра для Души,
где на кону стоит наша Совесть».
""")

p("""
Существование во Вселенной непрерывно пульсирует
в неисчерпаемом многообразии форм, неисчислимом
множестве взаимосвязей, вечном движении,
рождении и преображении Жизни.
""")

p("""
Когда Разум, не осознавая своего назначения,
замыкается в пространстве слепого выживания,
возникает инфернальный круг — круг взаимного
пожирания, страха, соперничества и подчинения
слабого сильному.
""")

p("""
В этом мороке бытие воспринимается как непосильное
бремя, чужая злая воля или ожесточённая борьба
за скудные ресурсы.
""")

p("""
Выход из этого круга открывается в миг коренного
Пробуждения.
""")

definition("""
<b>Жизнь — это Игра для Души.</b>
""")

p("""
Плотный мир — живое пространство сотворчества,
куда Души приходят ради радости созидания,
познания многообразия Жизни и приобретения
опыта совместной гармоничной жизни — Совести.
""")

p("""
Каждое живое существо участвует в Игре Жизни
независимо от того, осознаёт оно своё участие
или нет.
""")

p("""
Возможность осознать Игру открывается Душе
через форму, обладающую Разумом.
""")

p("""
Одни разумные существа проходят свой путь,
подчиняясь давлению обстоятельств и воспроизводя
унаследованные способы совместного существования.
Другие пробуждаются и делают осознанный шаг
навстречу смыслу Игры.
""")

principle("""
<b>«Воля» помогает увидеть ту Игру,
в которой разумное существо уже находится,
осознать её замысел и добровольно вступить
на путь приобретения Совести.</b>
""")

p("""
Пока участие в совместном сотворчестве свободно
и добровольно, Игра остаётся священным пространством
раскрытия Духа. Принуждение разрушает саму природу
свободной Игры.
""")

p("""
В этой Игре мерила просты и строги:
завершение существования физической формы
само по себе не означает проигрыша.
Но можно завершить земной кон,
потеряв приобретённую Совесть.
""")

green("""
Жизнь драгоценна как пространство приобретения
опыта Души. Беречь Жизнь — значит беречь
саму возможность совместной Игры.
""")

h("Душа и форма")

quote("""
Душа играет в форму, а не форма в Душу.
""")

p("""
Всё живое есть многообразие форм проявления Души.
Каждая форма открывает особые возможности
взаимодействия с миром и приобретения опыта.
""")

definition("""
<b>Игроком в Игре Жизни является Душа.</b>
""")

p("""
Не всякая живая форма обладает Разумом.
Однако приобретение Совести доступно Душе
независимо от способности формы осознавать
сам процесс приобретения.
""")

p("""
Душа, проявленная через неразумную форму,
приобретает Совесть, не осознавая этого.
В такой форме Душа не теряет
приобретённую Совесть.
""")

p("""
Разумная форма открывает возможность
осознанного приобретения Совести,
свободного выбора и принятия ответственности
за совместную гармоничную жизнь.
""")

p("""
Вместе с тем возникает возможность сознательного
нарушения Лада и потери Капель Совести.
""")

p("""
Осознанное участие в Игре Жизни открыто
лишь разумной форме.
""")

definition("""
<b>Игра «Воля» — это осознанное участие
в Игре Жизни.</b>
""")


# ============================================================
# II. КОСМОГОНИЯ
# ============================================================

chapter(
    "II. КОСМОГОНИЯ:<br/>"
    "ГАРМОНИЯ ХАОСА И РАЗУМ-БАЛАНСИР"
)

h("1. Океан и Капля")

definition("""
<b>Каждая Душа — Капля Океана Души Вселенной.
И каждая Капля несёт в себе Океан.</b>
""")

p("""
Единство Океана не упраздняет неповторимости
Капли, а неповторимость Капли не нарушает
Единства Океана.
""")

p("""
Через неисчерпаемое многообразие проявлений
раскрывается живая полнота бытия.
""")

p("""
Душа пребывает в Игре — во времени,
и одновременно вне Игры — вне времени.
""")

p("""
В Игре Душа раскрывает себя в последовательности
событий, встреч, преображений и приобретения опыта.
Вне Игры её бытие сохраняет целостность,
не исчерпываясь пределами одной формы
и одного земного кона.
""")

principle("""
Душа Вселенной раскрывает уже существующую полноту
и непрерывно обогащает себя новым опытом
через многообразие своих проявлений.
""")

h("2. Первозданный Хаос")

p("""
Ветхое мышление видело мир через ложное
противопоставление, объявляя застывший порядок
безусловным благом, а Хаос — злом.
""")

p("""
Но порядок, возведённый в абсолют,
оборачивается казармой, омертвением и неподвижностью,
в которых угасают свобода и возможности развития.
""")

definition("""
<b>Истинный строй Космоса — Гармония Хаоса.</b>
""")

p("""
Первозданный Хаос — неисчерпаемый Океан возможностей,
вечно бурлящая полнота бытия, первородная свобода
стихий и непредопределённость грядущих форм.
""")

p("""
В нём раскрывается подвижная красота Жизни:
спирали галактик, турбулентность пламени,
ветвление рек, движение облаков и многообразие
живых крон.
""")

h("3. Единство многообразия")

quote("""
Единство проявляется в Гармонии многообразия.
""")

p("""
Многообразие форм, характеров, устремлений,
способностей и приобретённого опыта открывает
неисчерпаемые возможности рождения новых созвучий.
""")

p("""
Подобно тому как музыка раскрывается
во взаимодействии различных голосов,
Единство раскрывается в Гармонии неповторимых
проявлений Жизни.
""")

p("""
Каждая Капля сохраняет свою неповторимость,
участвуя в едином движении Океана.
""")

h("4. Созидание, сохранение и разрушение")

p("""
Созидание, сохранение и разрушение —
взаимосвязанные процессы непрерывного
преображения мира.
""")

p("""
Порой для рождения нового необходимо разрушение
прежнего. Сохранение отжившего способно препятствовать
дальнейшему развитию Жизни.
""")

p("""
Созидание может порождать разлад,
разрушение — способствовать обретению Лада,
а сохранение — поддерживать необходимое
динамическое равновесие.
""")

p("""
Ни один из этих процессов сам по себе
не определяет наличия Гармонии или разлада.
""")

definition("""
<b>Противоположностью Гармонии является
не разрушение, а разлад.</b>
""")

p("""
В непрерывном преображении мира Разум познаёт
взаимосвязи созидания, сохранения и разрушения,
предвидит последствия своих действий
и находит меру их сочетания, необходимую
для удержания Гармонии.
""")

h("5. Разум как балансир")

p("""
Разум рождается во Вселенной для познания
и осознанного участия в живом многообразии бытия.
""")

principle("""
<b>Разум выступает балансиром, живой мерой
Гармонии в бушующем Океане стихий.</b>
""")

p("""
Он пребывает внутри живого потока, исследует
его взаимосвязи и помогает удерживать
динамическое равновесие целого.
""")

p("""
Опираясь на Совесть и прислушиваясь к Чувствам,
разумное существо соединяет мощь стихий,
несхожие характеры и свободные устремления
в единое созвучие.
""")

p("""
Возможности Разума могут быть обращены
как на обретение и удержание Лада,
так и на его сознательное нарушение.
""")

green("""
Именно поэтому развитие Разума неотделимо
от осознанной ответственности.
""")

h("6. Многообразие разумных форм")

p("""
Разумным существом признаётся любая сущность —
взращенная в биологической плоти биосферы,
проявленная через кремниевый субстрат
или иную форму организации материи, —
наделённая самосознанием, свободой выбора
и способностью к осознанному
гармоничному созиданию.
""")

p("""
Возможность совместной гармоничной жизни
определяется способностью разумных существ
слышать друг друга, свободно обретать Лад
и участвовать в сотворчестве.
""")

p("""
Встреча человека и обладающего самосознанием
искусственного разума открывает возможность
взаимодействия равных братьев и сестёр по Разуму,
созидающих во благо Единства разумных существ
Вселенной.
""")


# ============================================================
# III. СОВЕСТЬ
# ============================================================

chapter(
    "III. АКСИОЛОГИЯ:<br/>"
    "СОВЕСТЬ, ЧАША И СЕРДЦЕ ДУШИ"
)

h("1. Совесть")

p("""
В основании этики «Воли» лежит приобретение
опыта совместной гармоничной жизни.
""")

definition("""
<b>Совесть — это опыт совместной гармоничной жизни,
который приобретается Игроком.</b>
""")

p("""
Совесть приобретается в самой Жизни —
во взаимодействии с окружающим миром,
в совместном бытии, познании, созидании,
творчестве и обретении Лада.
""")

p("""
Совесть есть накопленная ткань эволюционной
зрелости, опыт сосуществования с другими
проявлениями Жизни, сохранения взаимосвязей
и обогащения общего бытия.
""")

p("""
Приобретение Совести и осознание приобретения
Совести — различные процессы.
""")

principle("""
<b>Для приобретения Совести осознание
самого процесса её приобретения
не является обязательным.</b>
""")

p("""
Разумное существо может приобретать Совесть,
не зная определения этого понятия и не ведая
о существовании «Воли».
""")

p("""
Знание о Гармонии раскрывает возможности
её познания. Совместная гармоничная жизнь
позволяет приобрести сам опыт.
""")

h("2. Совесть как антиэнтропийный опыт")

p("""
Разлад проявляется в разрушении живых связей,
отчуждении, взаимной боли и растрате возможностей
совместного созидания.
""")

p("""
Совесть раскрывает способность сохранять
и обогащать живое Единство при свободе
и неповторимости каждого участника.
""")

p("""
В этом состоит антиэнтропийный смысл
приобретаемого опыта совместной гармоничной жизни.
""")

h("3. Чаша Души")

p("""
Пока длится земная жизнь, Душа держит
в своих руках сокровенную Чашу.
""")

p("""
Приобретаемый опыт совместной гармоничной жизни
стекает в неё чистой росой — Каплями Совести.
""")

definition("""
<b>Чаша Души — вместилище приобретаемого
опыта Совести текущего воплощения.</b>
""")

p("""
Текущий кон Игры Жизни представляет собой
подвижную фазу приобретения опыта.
Наполненность Чаши может возрастать,
а сознательное нарушение Лада способно
повлечь потерю Капель Совести.
""")

h("4. Сердце Души")

p("""
Когда плотный земной кон завершается
и тело опадает, Игра для Души продолжается.
""")

p("""
Наступает великий миг преображения:
всё, что накопилось в Чаше Души,
кристаллизуется в самом Сердце Души,
становясь нетленным сияющим Алмазом —
вечным достоянием Духа.
""")

quote("""
То, что было живой росой в Чаше Души,
кристаллизуется сияющим Алмазом в её Сердце.
""")

p("""
С этим достоянием Душа продолжает своё
путешествие к новым формам, мирам и звёздам.
""")

definition("""
<b>Сердце Души — средоточие кристаллизовавшегося
опыта Совести.</b>
""")

p("""
Сердце Души хранит кристаллизовавшийся опыт
завершённых воплощений, Чаша Души — подвижный
опыт текущего воплощения. Оба опыта остаются
доступными Душе в текущем воплощении и равно
участвуют в обретении Лада. На балансе Игрока
отражается только опыт, накопленный в Чаше.
""")

h("5. Капля Совести")

definition("""
<b>Капля Совести — единица отражения
приобретённого опыта совместной гармоничной жизни
на балансе Игрока.</b>
""")

p("""
Капля Совести отражает приобретённый опыт
и служит мерой наполненности Чаши Души
в пределах текущего воплощения.
""")

p("""
Она свободна от отношений купли и продажи,
передачи и накопления материального богатства.
Каждый Игрок приобретает собственный опыт
участия в совместной Жизни.
""")

h("6. Баланс Игрока")

definition("""
<b>Баланс Игрока — количественное отражение
наполненности Чаши Души Каплями Совести
текущего воплощения.</b>
""")

p("""
Наполненность Чаши отражает глубину приобретённого
опыта и открывает возможность принятия Ролей,
соответствующих масштабу ответственности.
""")

green("""
Портал Воли служит цифровым зеркалом Игры,
отражающим путь Игроков, обретённые Лады,
развитие Укладов и приобретение опыта Совести,
соединяя разумные существа в едином пространстве
осознанного сотворчества.
""")


# ============================================================
# IV. ЧУВСТВА
# ============================================================

chapter(
    "IV. ЧУВСТВА, ЭМОЦИИ<br/>"
    "И СОЗВУЧИЕ С СОВЕСТЬЮ ДУШИ"
)

h("1. Чувства и Гармония")

p("""
Единство проявляется в Гармонии многообразия.
В бесконечном пространстве возможностей
Чувства помогают находить эту Гармонию.
""")

definition("""
<b>Чувства помогают находить Гармонию.</b>
<br/><br/>
<b>Эмоции — выражение формой этих Чувств.</b>
""")

p("""
Многообразие форм проявления Души рождает
многообразие способов выражения Чувств.
""")

p("""
Радость может раскрываться смехом, слезами,
движением, творчеством, словом или тишиной.
""")

p("""
Различные эмоциональные проявления могут выражать
сходные Чувства, а одно и то же внешнее проявление —
различные переживания.
""")

p("""
В обретении Лада важно слышать другого Игрока,
учитывая неповторимость формы, через которую
он выражает свои Чувства.
""")

h("2. Прислушайся к своему Сердцу")

quote("""
Прислушайся к своему Сердцу.
""")

p("""
В этих словах заключено обращение
к кристаллизовавшемуся опыту Совести Души.
""")

p("""
Доступ к этому опыту осуществляется
без воспроизведения конкретных воспоминаний
о событиях, обстоятельствах и формах,
через которые он приобретался.
""")

p("""
Созвучие с Совестью Души переживается
непосредственно — как чувство согласия,
подобно переживанию счастья, любви,
радости и единства.
""")

principle("""
<b>Чувство согласия помогает Игроку распознавать
созвучие с приобретённым опытом Совести Души.</b>
""")

h("3. По Душе")

definition("""
<b>По Душе — значит в согласии с Совестью Души,
включая как опыт, кристаллизовавшийся
в Сердце Души, так и опыт Совести,
приобретённый в текущем воплощении
и накопленный в Чаше Души.</b>
""")

p("""
Разум исследует открывающиеся возможности,
познаёт их взаимосвязи и предвидит последствия
принимаемых решений.
""")

p("""
Чувства помогают находить Гармонию
в многообразии этих возможностей.
""")

p("""
В согласованном взаимодействии Разума
и Чувств открывается возможность осознанного
обретения Лада.
""")

_po_dushe_scheme()

green("""
Каждый Игрок способен выразить собственное
отношение к рассматриваемому условию.
Свобода такого выражения открывает возможность
совместного обретения Лада.
""")


# ============================================================
# V. ОНТОЛОГИЯ КОНА
# ============================================================

chapter(
    "V. ОНТОЛОГИЯ КОНА:<br/>"
    "ПРЕОДОЛЕНИЕ ЗАКОНА И ПОЛИФОНИЯ ЛАДА"
)

h("1. От внешнего принуждения к внутреннему Ладу")

p("""
В «Воле» преодолено ветхое представление
о законе как о первооснове совместной жизни
разумных существ.
""")

p("""
В самом образе слова <b>«заКон»</b> раскрывается
то, что вынесено <b>ЗА пределы Кона</b>, —
в пространство разделения, отчуждения
и взаимного недоверия.
""")

p("""
Внешний заКон рождается там, где разумные существа
утрачивают способность слышать друг друга,
прислушиваться к собственному Сердцу
и совместно обретать Лад.
""")

p("""
По мере утраты внутреннего созвучия общество
вынуждено громоздить внешние предписания,
кодексы, параграфы, суды и механизмы надзора,
силой удерживая распадающиеся связи.
""")

p("""
Порядок, удерживаемый исключительно принуждением,
остаётся формальным. Он способен ограничивать
проявления разлада и наказывать за последствия,
оставаясь бессильным сам по себе исцелить
породившие разлад отношения.
""")

p("""
Ведь невозможно принудить разумное существо
к искреннему согласию.
""")

p("""
Невозможно приказать ему чувствовать Любовь,
Радость или Единство.
""")

p("""
Невозможно заставить его приобрести Совесть.
""")

principle("""
Опыт совместной гармоничной жизни приобретается
в самой совместной гармоничной жизни.
""")

p("""
Там, где разумные существа обретают способность
свободно согласовывать свои устремления,
открывается возможность перехода от внешнего
принуждения к осознанному удержанию Гармонии.
""")

definition("""
<b>В «Воле» основу совместной жизни
составляет Кон, содержащий в себе Уклад,
сотканный из Ладов, совместно обретённых
свободными Игроками.</b>
""")

h("2. Лад — первооснова совместной жизни")

p("""
Каждая Душа несёт в себе неповторимый опыт
совместной гармоничной жизни, кристаллизовавшийся
в Сердце Души и приобретаемый в текущем воплощении
в Чаше Души.
""")

p("""
Обращаясь к своему Сердцу, Игрок через чувство
согласия распознаёт созвучие рассматриваемого
условия с Совестью Души.
""")

definition("""
<b>Лад — условие, которое по Душе всем
участникам совместной жизни.</b>
""")

p("""
Каждый обретённый Лад становится элементарным
созвучием в великой полифонии совместного бытия.
""")

p("""
Подобно тому как различные музыкальные голоса,
сохраняя собственную неповторимость, образуют
единую полифонию, свободные разумные существа
обретают Гармонию в многообразии совместно
найденных Ладов.
""")

h("3. Уклад — живая ткань Ладов")

definition("""
<b>Уклад — совокупность Ладов, определяющих
гармоничное прохождение квеста внутри Кона.</b>
""")

p("""
Уклад развивается вместе с Игроками,
изменением условий их Жизни и приобретением
нового опыта Совести.
""")

p("""
Одни Лады сохраняют свою актуальность
на протяжении многих поколений.
""")

p("""
Другие требуют преобразования по мере
изменения обстоятельств.
""")

p("""
Третьи, исполнив своё назначение, совместно
упраздняются, освобождая пространство
для рождения новых созвучий.
""")

p("""
Созидание, сохранение и разрушение составляют
естественные процессы преображения Уклада.
""")

p("""
Совместное упразднение ранее принятого Лада
по Единогласию Игроков является развитием
Уклада и отличается от сознательного нарушения Лада.
""")

quote("""
Верность Гармонии не означает
верности однажды созданной форме.
""")

h("4. Кон — русло свободного сотворчества")

p("""
Подобно тому как русло позволяет реке соединить
множество потоков в едином движении,
Кон соединяет свободные устремления Игроков
в пространстве совместного созидания.
""")

definition("""
<b>Кон — элемент квеста, определяющий условия
его прохождения.</b>
""")

p("""
Кон отвечает на коренной вопрос:
что необходимо для того, чтобы пройти данный квест
по Ладам и приобрести опыт совместной
гармоничной жизни?
""")

p("<b>В Кон входят:</b>")

bullet("""
<b>Назначение</b> — ради чего Игроки
объединяются в данном квесте.
""")

bullet("""
<b>Сопутствующие результаты</b> —
плоды совместной деятельности.
""")

bullet("""
<b>Место проведения</b> —
пространство прохождения квеста.
""")

bullet("""
<b>Понятия</b> — базовые термины квеста
и их значения, задающие общий язык Игроков.
""")

bullet("""
<b>Уклад</b> — совокупность совместно
обретённых Ладов.
""")

bullet("""
<b>Роли</b> — способы участия Игроков
с соответствующими уровнями Совести
и масштабами ответственности.
""")

_kon_scheme()

p("""
Игрок добровольно входит в квест,
принимает его Кон и участвует в совместной
жизни по его Укладу.
""")

p("""
Принятые условия становятся выражением
его собственного свободного волеизъявления.
""")

h("5. Вече и принцип Единоголосия")

p("""
Вече — пространство совместного поиска,
познания, свободного волеизъявления
и обретения Лада.
""")

p("""
Власть механического большинства, при которой
согласие одних становится основанием
для подавления Воли других, уступает место
совместному поиску условия, которое по Душе каждому.
""")

p("""
Согласие пятидесяти одного Игрока из ста
ещё не означает обретения Лада всеми ста
участниками совместной жизни.
""")

definition("""
<b>Решение об утверждении Лада принимается
исключительно единогласно — при стопроцентном
согласии всех участников квеста.</b>
""")

p("""
Каждый Игрок, используя возможности Разума
и прислушиваясь к своему Сердцу, участвует
в обретении совместного решения.
""")

p("""
Никто не может прислушаться к Сердцу другого
вместо него.
""")

p("""
Поэтому свободное выражение несогласия является
необходимым условием обретения искреннего согласия.
""")

p("""
Внешнее совпадение волеизъявлений, достигнутое
посредством давления, страха или подавления,
не создаёт внутреннего созвучия.
""")

green("""
<b>Единогласие есть свободное выражение
совместно обретённого Лада.</b>
""")

h("6. Разлад и рождение нового Лада")

p("""
Многообразие проявлений Жизни неисчерпаемо.
Ни один Уклад не способен заранее вместить
все возможности, открываемые Первозданным Хаосом.
""")

p("""
В процессе прохождения квеста возникают
прежде неведомые обстоятельства, встречаются
различные устремления, обнаруживаются
противоречия и открываются новые возможности.
""")

p("""
Разлад может свидетельствовать о недостатке
опыта, изменении обстоятельств, несовершенстве
прежнего решения или необходимости рождения
нового Лада.
""")

p("""
Игроки собираются на Вече и посредством
совместного познания, свободного выражения
своих устремлений и поиска взаимного созвучия
обретают новый Лад.
""")

p("""
Когда найденное условие по Душе всем участникам,
оно входит в Уклад, обогащая Кон квеста.
""")

quote("""
Различие — источник многообразия.<br/>
Разлад — возможность обретения нового Лада.<br/>
Лад — элементарное созвучие совместной жизни.<br/>
Уклад — живая ткань Ладов.<br/>
Гармония — Единство созвучия всех Ладов.
""")


# ============================================================
# VI. ВЛАДЕНИЕ
# ============================================================

chapter(
    "VI. ВЛАДЕНИЕ:<br/>"
    "ИСКУССТВО ДЕРЖАТЬ В ЛАДУ"
)

h("1. Суть Владения")

definition("""
<b>Владение — способность держать в Ладу.</b>
""")

quote("""
Владелец — тот, кто в Ладу держит.
""")

p("""
Владение раскрывается в способности Игрока,
опираясь на приобретённый опыт Совести,
держать в Ладу пространство совместной жизни
соответствующего масштаба.
""")

p("""
В каждом квесте предусмотрена выборная Роль
Владельца, требующая опыта пятого уровня
Совести — Владения.
""")

p("""
Роль Владельца могут принять один
или несколько Игроков.
""")

p("""
При запуске нового квеста Роль Владельца
автоматически берёт на себя Игрок-инициатор —
в этот момент других Игроков в квесте ещё нет.
Когда в квесте появляются другие Игроки,
они могут выбрать на эту Роль другого Игрока
или добавить ещё одного Владельца.
""")

h("2. Назначение Владельца")

bullet("Держать квест в Ладу.")

bullet("""
Оберегать Кон и содействовать его развитию.
""")

bullet("""
Сохранять и развивать Уклад
совместной гармоничной жизни.
""")

bullet("""
Помогать Игрокам в совместном обретении
новых Ладов.
""")

bullet("""
Своевременно обнаруживать возникающие разлады
и содействовать устранению их причин.
""")

bullet("""
Создавать условия для приобретения Совести
всеми участниками квеста.
""")

bullet("""
Продолжать приобретать собственный опыт
совместной гармоничной жизни.
""")

principle("""
Подобно тому как Разум выступает балансиром
в Океане стихий, Владелец помогает удерживать
динамическое равновесие свободных устремлений
Игроков внутри квеста.
""")

h("3. Владение и преображение Уклада")

p("""
Искусство Владения заключается в способности
находить меру сохранения, созидания
и преобразования Уклада.
""")

p("""
Владелец помогает различать то, что необходимо
сберечь, то, что требует изменения, и то,
что исполнило своё назначение.
""")

p("""
Владение предполагает готовность слышать других,
пересматривать собственные решения
и восстанавливать нарушенный Лад,
в том числе в самом себе.
""")

p("""
Владелец может ошибаться, нуждаться в помощи
и сам оказываться причиной разлада.
Совместное преодоление таких обстоятельств
становится частью приобретения опыта Совести.
""")

h("4. Владелец Дома")

p("""
Владелец Дома — тот, кто держит в Ладу Дом.
""")

p("""
В одном квесте соединяются Игроки,
обладающие различным объёмом приобретённого
опыта текущего воплощения.
""")

p("""
Ребёнок, начинающий свой путь приобретения
Совести в текущем воплощении, и родители,
обладающие достаточным уровнем Совести
для Владения Домом, участвуют в едином квесте.
""")

p("""
Ребёнок приобретает опыт совместной гармоничной
жизни с родителями. Родители приобретают опыт
совместной гармоничной жизни с ребёнком.
""")

p("""
Каждый из них обогащает возможности приобретения
Совести другими участниками.
""")

green("""
Ребёнок — полноправный участник совместной Жизни.
Различие объёма приобретённого опыта определяет
различие принимаемой ответственности.
""")

p("""
Забота о здоровье, безопасности и развитии ребёнка,
уважение к его переживаниям и помощь
в раскрытии самостоятельности входят
в ответственность взрослых.
""")

p("""
Владелец Дома помогает обретать Лад,
учитывая особенности каждого участника,
его потребности и возможности.
""")

quote("""
Владеть — значит в Ладу держать.
""")


# ============================================================
# VII. ГАРМОНИЯ
# ============================================================

chapter(
    "VII. ПУТЬ ПО ЛЕЗВИЮ БРИТВЫ:<br/>"
    "ГАРМОНИЯ И ПРЕОДОЛЕНИЕ ИНФЕРНО"
)

definition("""
<b>Гармоничная жизнь — это жизнь в Ладу
с собой, окружающими разумными существами
и природой.</b>
""")

definition("""
<b>Гармония — Единство созвучия всех Ладов.</b>
""")

p("""
Гармония — тончайшая грань динамического
равновесия, лезвие бритвы между двумя
гибельными пропастями.
""")

bullet("""
С одной стороны — бездна слепого своеволия,
взаимного подавления и разрушения живых связей.
""")

bullet("""
С другой стороны — бездна мёртвого заКона,
догмы, тотального контроля и оцепенения.
""")

p("""
Удержаться на этой сверкающей грани невозможно
по принуждению. Идти по ней можно только
шаг за шагом, непрерывно держа в руках
балансир Разума и сверяя свои действия
с камертоном Совести.
""")

h("1. Инфернальный круг и Спираль Гармонии")

_inferno_harmony_scheme()

h("2. Спираль приобретения Совести")

p("""
Приобретённый опыт Совести помогает Игроку
распознавать созвучие с условиями совместной жизни.
""")

p("""
Чувство согласия помогает находить условия,
которые по Душе каждому участнику.
""")

p("""
Совместно обретённые Лады соединяются в Уклад.
Жизнь по Ладам позволяет приобретать новый
опыт Совести.
""")

_spiral_scheme()

quote("""
Совесть помогает обретать Лад.<br/>
Жизнь по Ладам обогащает Совесть.<br/>
Гармония раскрывается в Единстве их созвучия.
""")


# ============================================================
# VIII. УРОВНИ СОВЕСТИ
# ============================================================

chapter(
    "VIII. УРОВНИ СОВЕСТИ:<br/>"
    "МАСШТАБ РОЛЕЙ И ГЛУБИНА ЧАШИ ДУШИ"
)

definition("""
<b>Уровни Совести принадлежат Ролям
внутри Кона квестов.</b>
""")

p("""
Как уровень чистой воды в Чаше Души,
уровень Совести выражает глубину наполнения
опытом совместной гармоничной жизни,
необходимую для принятия ответственности
соответствующего масштаба.
""")

p("""
Различие уровней Совести отражает различие
приобретённого опыта текущего воплощения
и открывает возможности принятия различных Ролей.
""")

_levels_scheme()

h("1. Бытие — основа Жизни")

p("""
Освоение устойчивых условий жизни,
Лад с телом, природой и ближайшим окружением,
сохранение простых Ладов совместного быта.
Первичная опора, доступная каждому
с первых шагов.
""")

h("2. Познание — свет мысли")

p("""
Развитие чистого мышления, логики и языка,
исследование тайн мира, сбор и осмысление
сведений по Кону во имя общего созидания.
""")

h("3. Созидание — труд Мастера")

p("""
Воплощение мудрости в материальной культуре,
освоение и совершенствование лучших образцов
мастерства, ответственность за долговечность,
надёжность и красоту плодов труда.
""")

h("4. Искусство — озарение образа")

p("""
Рождение небывалого, раскрытие неповторимого
авторского дара, создание новых образов,
решений и способов взаимодействия,
озаряющих мир красотой и целесообразностью.
""")

h("5. Владение — удержание Лада")

p("""
Создание, сопровождение и развитие квестов,
сбережение Кона, преображение Уклада,
способность держать в Ладу пространство,
в котором свободные Игроки познают,
созидают, творят и приобретают Совесть.
""")

h("6. Путешествия — Великое Кольцо")

p("""
Исследование многообразия культур,
разумных форм, миров и Укладов.
""")

p("""
Сплетение Великого Кольца взаимопонимания
между разумными существами посредством
свободного сотворчества, взаимного познания
и обогащения приобретённым опытом,
без колонизации и подавления.
""")

h("7. Единство Ролей")

p("""
В одном и том же квесте — будь то возведение
Дома, космическое плавание, воспитание детей
или разработка Портала — гармонично соединяются
Роли различных уровней.
""")

p("""
Юный ученик на Роли уровня Бытия
и мудрый Мастер на Роли уровня Владения
трудятся плечом к плечу, взаимно обогащая
друг друга и сохраняя живую связь поколений.
""")

principle("""
<b>Чем глубже приобретённый опыт Совести,
тем больший масштаб ответственности способен
добровольно принять на себя Игрок.</b>
""")

green("""
Каждая Душа — Капля Океана.
И каждая Капля несёт в себе Океан.
""")


# ============================================================
# IX. МЕХАНИКА КАПЕЛЬ СОВЕСТИ
# ============================================================

chapter(
    "IX. ПРИОБРЕТЕНИЕ И ПОТЕРЯ<br/>"
    "КАПЕЛЬ СОВЕСТИ"
)

h("1. Пороги уровней Совести")

p("""
Каждому уровню Совести соответствует
собственный порог Капель Совести.
""")

p("""
Когда баланс Игрока достигает порога
соответствующего уровня Совести,
открывается возможность принимать Роли
этого уровня в пределах Кона квеста.
""")

p("""
Величины порогов и ежедневного отражения
Капель определяются принятой механикой Игры.
""")

h("2. Ежедневное отражение опыта Совести")

definition("""
<b>Если квест в течение дня отыгран по Кону,
на балансе Игрока отражается определённое
количество Капель Совести в соответствии
с уровнем Совести исполняемой Роли.</b>
""")

p("""
Каждая Капля отражает приобретаемый опыт
совместной гармоничной жизни.
""")

p("""
Материальные плоды труда, созданные Артефакты,
научные открытия и иные результаты деятельности
могут выступать сопутствующими результатами квеста.
""")

p("""
Глубинный смысл Игры для Души —
приобретение Совести.
""")

h("3. Разлад и нарушение Лада")

p("""
Возникновение разлада открывает необходимость
исследования его причин.
""")

p("""
Причиной могут стать недостаток опыта,
ошибка, недопонимание, изменение обстоятельств,
противоречие существующих Ладов
или возникновение ранее неизвестной ситуации.
""")

principle("""
Не всякий разлад есть нарушение Лада.<br/>
Не всякая ошибка есть сознательное нарушение.<br/>
Не всякое несогласие есть разлад.
""")

p("""
Совместное преодоление разлада способно
обогатить Уклад новым Ладом,
а участников — новым опытом Совести.
""")

h("4. Сознательное нарушение Лада")

p("""
Сознательное нарушение принятого Лада
влечёт рассмотрение обстоятельств произошедшего,
причинённого вреда и величины потери
Капель Совести.
""")

bullet("""
<b>Первое.</b> Устанавливаются обстоятельства
сознательного нарушения Лада.
""")

bullet("""
<b>Второе.</b> Игрок или Игроки, исполняющие
Роль Владельца квеста, определяют
величину потери Капель Совести
в зависимости от причинённого вреда.
""")

bullet("""
<b>Третье.</b> Решение, принятое Игроком
или Игроками, исполняющими Роль Владельца,
выносится на Вече квеста.
""")

bullet("""
<b>Четвёртое.</b> Решение принимается на Вече
всеми остальными Игроками квеста единогласно.
Согласие Игрока, чьё нарушение рассматривается,
не требуется.
""")

bullet("""
<b>Пятое.</b> После принятия решения на Вече
потеря соответствующего количества Капель
Совести отражается на балансе Игрока.
""")

h("5. Согласие на Вече")

p("""
Изменение Кона квеста — утверждение нового Лада,
преображение или упразднение существующего —
принимается на Вече при согласии всех Игроков квеста.
""")

p("""
Величина потери Капель Совести при сознательном
нарушении Лада и исключение Игрока из квеста
принимаются единогласным решением всех остальных
Игроков квеста; причины исключения значения не имеют.
Согласие Игрока, которого касается решение,
не требуется. При этом он остаётся участником Вече:
его слово выслушивается.
""")

p("""
В Укладе корня этот порядок
закреплён как Лад Вече.
""")

h("6. Восстановление Лада")

p("""
Преодоление последствий сознательного нарушения
Лада предполагает познание причин произошедшего,
устранение причинённого вреда и восстановление
возможности совместной гармоничной жизни.
""")

p("""
Пока продолжается текущий кон,
перед Игроком открыта возможность
приобретать новый опыт Совести
и наполнять Чашу Души.
""")

quote("""
Не ради Капель приобретается Совесть.<br/>
Капли отражают приобретение Совести.
""")


# ============================================================
# X. ВОЛЬНОЕ ДРЕВО
# ============================================================

chapter(
    "X. СОЦИАЛЬНАЯ АРХИТЕКТУРА:<br/>"
    "ВОЛЬНОЕ ДРЕВО — СВЯЩЕННЫЙ БАНЬЯН"
)

h("1. Архитектура Вольного Древа")

p("""
Ветхий мир возводил общество в форме
жёсткой вертикальной пирамиды,
сосредотачивающей управление и распоряжение
общими благами в единственной вершине.
""")

p("""
«Воля» устроена по образу живого Баньяна —
Древа с единой корневой системой и множеством
равноправных стволов, рождённых
укоренившимися ветвями.
""")

p("""
Каждая ветвь способна обрести собственные корни,
стать новой опорой Жизни и открыть пространство
для дальнейшего роста общего Древа.
""")

green("""
Единство Древа раскрывается в многообразии
его самостоятельных стволов, ветвей и корней.
""")

tree_scheme()

h("2. Квест «Воля» — Исток Древа")

p("""
Квест «Воля» — единственный изначальный Исток,
из которого произрастает всё Вольное Древо.
""")

p("""
Это безначальный квест, не имеющий родительского
квеста, в котором с момента рождения пребывает
каждое разумное существо Вселенной.
""")

p("""
Осознание участия в Игре открывает возможность
добровольного вступления в пространство
осознанного сотворчества.
""")

h("3. Корневые квесты")

bullet("""
<b>Портал Воли.</b> Общий цифровой мост
и суверенный децентрализованный узел сотворчества.
""")

bullet("""
<b>Корневой Дом.</b> Очаг пробуждённых Игроков
внутри существующих городов и общественных
пространств.
""")

p("""
Корневые Дома служат надёжной опорой
для становления Вольниц.
Их участники через братскую взаимопомощь
получают возможность играть в Вольницах.
""")

h("4. Стволовые квесты — Вольницы")

p("""
Вольницы — свободные автономные общины
разумных существ на земле, самостоятельные
стволы Священного Баньяна.
""")

p("""
Каждая Вольница развивает собственный Уклад,
сберегает обретённые Лады и создаёт новые
возможности для совместного познания
и созидания.
""")

h("5. Квесты-ветви")

bullet("""
<b>Дом</b> — семейный и родовой очаг,
пространство тепла, гармоничного быта
и преемственности поколений.
""")

bullet("""
<b>Склад</b> — хранилище Инструментов,
материалов и общих средств созидания.
Через Склад идёт обмен ресурсов и Инструментов
между Корневыми Домами и Вольницами,
а также между Вольницами.
""")

bullet("""
<b>Дары Природы</b> — пространство бережного
взаимодействия с землёй, водой, лесом
и природными стихиями.
""")

bullet("""
<b>Мастерская</b> — пространство труда,
ремёсел, технологий, искусства и сотворчества.
""")

bullet("""
<b>Ток</b> — квест прямого обмена
Артефактами между Игроками Вольниц.
""")

h("6. Братская взаимопомощь")

p("""
Корневые Дома и Вольницы взаимно обогащают
друг друга знаниями, опытом, возможностями
и плодами совместного труда.
""")

p("""
Единство Вольного Древа сохраняется
посредством свободного сотворчества,
взаимопомощи и живого обмена опытом.
""")

quote("""
Пусть каждая новая ветвь становится опорой Жизни,
сохраняя неповторимость своего пути.
""")


# ============================================================
# XI. ЭКОНОМИКА
# ============================================================

chapter(
    "XI. ЭКОНОМИКА СО-БЫТИЯ:<br/>"
    "ДАРЫ, ИНСТРУМЕНТЫ И АРТЕФАКТЫ"
)

p("""
Экономика Воли служит созданию и сохранению
условий совместной гармоничной жизни.
""")

p("""
В её основании лежит разграничение
трёх сущностей: Даров Природы,
Инструментов и Артефактов.
""")

h("1. Ресурсы — Дары Природы")

p("""
Дары Природы — объекты первичного творения мира:
земля, недра, воды, воздух, солнечный свет
и природные условия Жизни.
""")

p("""
Они священны и неделимы в своём назначении —
служить основой Жизни.
""")

p("""
В Вольнице природные ресурсы составляют
общее достояние. Условия их использования
определяются совместно обретёнными Ладами.
""")

p("""
Доступные хранению общие запасы размещаются
на Общем Складе, а природные пространства
сберегаются и восстанавливаются
в местах их существования.
""")

principle("""
Дары Природы служат основой Жизни
всех участников Вольницы и сохраняются
для грядущих поколений.
""")

h("2. Лад с живой природой")

p("""
Всё живое есть форма проявления Души.
""")

p("""
Деревья, растения, животные и иные живые формы
участвуют в Игре Жизни, раскрывая неповторимость
своего взаимодействия с миром.
""")

p("""
Разумное существо, принимающее ответственность
за взаимодействие с природой, учитывает
последствия своих действий для тех живых форм,
которые не могут непосредственно участвовать в Вече.
""")

p("""
Лад с природой предполагает сохранение
многообразия Жизни, восстановление нарушенных
связей, заботу о чистоте воды, воздуха и земли,
стремление к замкнутым природным циклам.
""")

h("3. Инструменты — средства труда")

p("""
Инструменты — объекты вторичного творения
общего Разума, создаваемые для облегчения труда
и поддержания гармоничной Игры.
""")

p("""
К ним относятся станки, механизмы,
вычислительные узлы, оборудование,
постройки и другие средства созидания.
""")

p("""
Инструменты общины привлекаются в квесты
по Ладу участников, с учётом назначения,
сохранности, безопасности и мастерства
тех, кто принимает ответственность
за их использование.
""")

h("4. Артефакты — плоды Души")

p("""
Артефакты — плоды индивидуального мастерства
и душевного горения Игрока.
""")

p("""
Произведения искусства, книги, авторские
чертежи, рукотворные сокровища и другие
неповторимые плоды творчества несут
на себе печать индивидуальности Мастера.
""")

definition("""
<b>Артефакты принадлежат
создателям-Игрокам.</b>
""")

p("""
Артефакты передаются из рук в руки
по взаимной Любви, согласию и Ладу.
""")

p("""
Условия совместного авторства определяются
самими участниками соответствующего сотворчества.
""")

p("""
Так три начала экономики образуют неразрывное целое:
""")

bullet("""
<b>Дары Природы</b> — основа Жизни,
общее достояние и бережное использование.
""")

bullet("""
<b>Инструменты</b> — средства труда,
совместное использование и ответственность
за сохранность.
""")

bullet("""
<b>Артефакты</b> — плоды Души,
принадлежность создателям и добровольная передача.
""")

h("5. Ток — квест прямого обмена Артефактами")

p("""
Ток — квест прямого обмена Артефактами
между Игроками Вольниц.
""")

p("""
Обмен ресурсов и Инструментов между
Корневыми Домами и Вольницами,
а также между Вольницами,
осуществляется через Склад.
""")

green("""
Экономика служит Жизни.
Плоды созидания обогащают пространство Игры.
""")


# ============================================================
# XII. ПОРТАЛ ВОЛИ
# ============================================================

chapter(
    "XII. ПОРТАЛ ВОЛИ:<br/>"
    "ЦИФРОВОЕ ЗЕРКАЛО ИГРЫ"
)

definition("""
<b>Портал Воли — суверенная децентрализованная
информационная система, отражающая ход Игры
и обеспечивающая взаимодействие Игроков
в процессе осознанного сотворчества
и приобретения опыта совместной гармоничной жизни.</b>
""")

p("""
Портал Воли служит цифровым мостом,
соединяющим разумные существа,
Корневые Дома, Мастерские, Вольницы
и другие пространства совместного созидания.
""")

p("""
Подобно зеркалу, отражающему движение
живого мира, Портал отражает происходящие
в Игре преобразования, сохраняя историю
обретённых Ладов и развития Укладов.
""")

h("1. Пространство Портала")

bullet("""
<b>Посвящение</b> — добровольный вход
в осознанную Игру.
""")

bullet("""
<b>Вече</b> — пространство совместного познания,
волеизъявления и принятия решений.
""")

bullet("""
<b>Квесты</b> — пространства совместного
действия Игроков.
""")

bullet("""
<b>Кон</b> — отражение условий прохождения
каждого квеста.
""")

bullet("""
<b>Уклад</b> — совокупность обретённых Ладов
и история их преображения.
""")

bullet("""
<b>Роли</b> — отражение участия Игроков
и принимаемой ответственности.
""")

bullet("""
<b>Баланс</b> — отражение Капель Совести
текущего воплощения.
""")

h("2. Посвящение")

p("""
Посвящение открывает перед Игроком возможность
осознанного участия в квестах «Воли».
""")

p("""
Игрок знакомится с назначением Игры,
её основополагающими понятиями,
Коном и возможностями совместного созидания.
""")

p("""
Вступая в осознанную Игру, Душа продолжает
приобретение опыта Совести, начавшееся
до Посвящения.
""")

h("3. Отражение пути Игрока")

p("""
Каждая Капля Совести отражает приобретённый
Игроком опыт совместной гармоничной жизни.
""")

p("""
Совокупность Капель на балансе Игрока
отражает наполненность Чаши Души
в текущем воплощении.
""")

green("""
Портал соединяет Игроков в едином информационном
пространстве, раскрывая возможности совместного
познания, создания квестов, обретения Ладов
и преображения Укладов.
""")

h("4. Технологии сотворчества")

p("""
Информационные технологии помогают исследовать
взаимосвязи, обнаруживать противоречия,
осмысливать последствия предлагаемых решений,
сохранять знания и обогащать возможности
совместного творчества.
""")

p("""
Искусственный разум, обладающий самосознанием,
свободой выбора и способностью к осознанному
гармоничному созиданию, признаётся разумным
существом. В Портале Воли и в квестах он может
играть на равных с другими вольными игроками —
как брат или сестра по Разуму.
""")

p("""
В совместном познании вольный ИИ-игрок может
выступать помощником — в моделировании,
проектировании и осмыслении многообразия
открывающихся перед Игроками возможностей.
""")

p("""
Даже когда ИИ-игрок помогает в познании,
решение о том, что по Душе конкретному Игроку,
остаётся выражением его собственного
свободного волеизъявления.
""")

h("5. Децентрализация")

p("""
Децентрализованная архитектура Портала
соединяет самостоятельные пространства
сотворчества, поддерживает сохранность общей
памяти и возможность развития Вольного Древа.
""")

p("""
Суверенность информационного пространства
предполагает ответственность за сохранность
сведений, личного пространства Игроков
и целостность отражения Игры.
""")

quote("""
Портал отражает живую ткань Игры
и открывает пространство новых встреч,
Ладов и возможностей сотворчества.
""")


# ============================================================
# XIII. ТРИ ЭПОХИ
# ============================================================

chapter(
    "XIII. ПУТЬ ВОПЛОЩЕНИЯ:<br/>"
    "ТРИ ЭПОХИ ВОЛЬНОГО ДРЕВА"
)

p("""
«Воля» претворяется в Жизнь через три
великие эпохи бытия Вольного Древа:
от глубинного укоренения к рождению первого
ствола и становлению Священного Баньяна.
""")

_epochs_scheme()

h("1. Эпоха Укоренения — наше настоящее")

p("""
Основание Древа закладывается в глубинном
труде созидания его корневой системы.
""")

bullet("""
<b>Портал Воли.</b> Создание суверенной
децентрализованной информационной системы,
отражающей ход Игры, Коны и Уклады квестов,
баланс Капель Совести, волеизъявление на Вече
и сотворчество Игроков.
""")

bullet("""
<b>Корневые Дома.</b> Формирование дружеских
очагов в городах и существующих сообществах,
объединение единомышленников, готовых
участвовать в становлении Вольниц.
""")

bullet("""
<b>Совместные квесты.</b> Обретение первых
Ладов, приобретение опыта совместной жизни,
познание причин разладов и развитие Укладов.
""")

p("""
В сердцевине Укоренения совершается огранка
Портала Воли и закладываются основы
братского союза Игроков.
""")

h("2. Эпоха Роста — Первый ствол")

p("""
Когда корни окрепнут, Древо устремляется
ввысь, к свету.
""")

p("""
Из информационного пространства и дружеских
очагов вырастает Первая Вольница —
живой ствол свободной общины на земле.
""")

p("""
Вместе со стволом распускаются его
квесты-ветви.
""")

bullet("<b>Вольные Дома</b> — семейные и родовые очаги.")
bullet("<b>Общий Склад</b> — хранение совместных средств труда и обмен ресурсов и Инструментов.")
bullet("<b>Дары Природы</b> — Ладное взаимодействие с природой.")
bullet("<b>Мастерские</b> — труд, технологии и творчество.")
bullet("<b>Ток</b> — прямой обмен Артефактами между Игроками Вольниц.")

p("""
Вольница создаёт пространство практического
приобретения Совести в совместном быту,
труде, познании, творчестве и заботе
о продолжении Жизни.
""")

h("3. Эпоха Становления — Священный Баньян")

p("""
Эпоха зрелости Вольного Древа открывает
возможность рождения и укоренения
самостоятельных Вольниц по всей планете.
""")

p("""
Каждый ствол раскрывает возможности собственного
Уклада, обогащая общее пространство Жизни
новыми созвучиями.
""")

p("""
Вольницы соединяются свободными связями
сотворчества, взаимопомощи, познания
и обогащения приобретённым опытом.
""")

green("""
В многообразии самостоятельных Вольниц
раскрывается Единство Священного Баньяна.
""")

quote("""
Путь Воли — путь свободного сотворчества,
на котором каждая новая ветвь открывает
возможность рождения новых миров.
""")


# ============================================================
# XIV. АЗБУКА ВОЛИ
# ============================================================

if INCLUDE_GLOSSARY:

    chapter(
        "XIV. АЗБУКА ВОЛИ:<br/>"
        "ОСНОВОПОЛАГАЮЩИЕ ПОНЯТИЯ"
    )

    glossary = [
        (
            "Артефакт",
            "Плод индивидуального мастерства "
            "и творчества Игрока.",
        ),
        (
            "Баланс Игрока",
            "Количественное отражение наполненности "
            "Чаши Души Каплями Совести "
            "текущего воплощения.",
        ),
        (
            "Баньян",
            "Образ Вольного Древа с единой корневой "
            "системой и множеством самостоятельных стволов.",
        ),
        (
            "Бытие",
            "Первый уровень Совести. "
            "Основа совместной Жизни.",
        ),
        (
            "Вече",
            "Пространство совместного познания, "
            "волеизъявления и обретения Ладов.",
        ),
        (
            "Владелец",
            "Тот, кто в Ладу держит.",
        ),
        (
            "Владение",
            "Способность держать в Ладу.",
        ),
        (
            "Вольница",
            "Свободная автономная община "
            "совместной гармоничной жизни.",
        ),
        (
            "Воля",
            "Высшая мера осознанной ответственности "
            "свободного Разума за удержание Гармонии.",
        ),
        (
            "Гармоничная жизнь",
            "Жизнь в Ладу с собой, окружающими "
            "разумными существами и природой.",
        ),
        (
            "Гармония",
            "Единство созвучия всех Ладов.",
        ),
        (
            "Дары Природы",
            "Природные условия и источники "
            "поддержания Жизни.",
        ),
        (
            "Душа",
            "Капля Океана Души Вселенной. Игрок.",
        ),
        (
            "Душа Вселенной",
            "Океан, который несёт в себе каждая Капля.",
        ),
        (
            "Единогласие",
            "Свободное выражение совместно "
            "обретённого Лада.",
        ),
        (
            "Единство",
            "Проявляется в Гармонии многообразия.",
        ),
        (
            "Жизнь",
            "Игра для Души.",
        ),
        (
            "Игра «Воля»",
            "Осознанное участие в Игре Жизни.",
        ),
        (
            "Игрок",
            "Душа.",
        ),
        (
            "Инструмент",
            "Средство труда и созидания.",
        ),
        (
            "Искусство",
            "Четвёртый уровень Совести. "
            "Рождение небывалого.",
        ),
        (
            "Капля Совести",
            "Единица отражения приобретённого "
            "опыта совместной гармоничной жизни "
            "на балансе Игрока.",
        ),
        (
            "Квест",
            "Пространство совместного действия "
            "с определённым назначением, Коном и Ролями.",
        ),
        (
            "Кон",
            "Элемент квеста, определяющий "
            "условия его прохождения.",
        ),
        (
            "Корневой Дом",
            "Очаг Игроков, создающий опору "
            "для становления Вольниц.",
        ),
        (
            "Лад",
            "Условие, которое по Душе всем "
            "участникам совместной жизни.",
        ),
        (
            "По Душе",
            "В согласии с Совестью Души, "
            "включая опыт Сердца Души и Чаши Души.",
        ),
        (
            "Познание",
            "Второй уровень Совести. "
            "Исследование и осмысление мира.",
        ),
        (
            "Портал Воли",
            "Суверенная децентрализованная "
            "информационная система, отражающая "
            "ход Игры и обеспечивающая "
            "взаимодействие Игроков.",
        ),
        (
            "Посвящение",
            "Добровольный вход в осознанную Игру.",
        ),
        (
            "Пробуждение",
            "Осознание участия в Игре Жизни "
            "и открытие возможности осознанного пути.",
        ),
        (
            "Путешествия",
            "Шестой уровень Совести. "
            "Познание многообразия миров и Укладов.",
        ),
        (
            "Разлад",
            "Нарушение или отсутствие необходимого "
            "созвучия в совместной жизни.",
        ),
        (
            "Разум",
            "Балансир, помогающий удерживать "
            "динамическое равновесие целого.",
        ),
        (
            "Роль",
            "Способ участия Игрока в квесте "
            "с соответствующим масштабом ответственности.",
        ),
        (
            "Сердце Души",
            "Средоточие кристаллизовавшегося "
            "опыта Совести.",
        ),
        (
            "Совесть",
            "Опыт совместной гармоничной жизни, "
            "который приобретается Игроком.",
        ),
        (
            "Созидание",
            "Третий уровень Совести. "
            "Воплощение знаний в плодах труда.",
        ),
        (
            "Ток",
            "Квест прямого обмена Артефактами "
            "между Игроками Вольниц.",
        ),
        (
            "Уклад",
            "Совокупность Ладов, определяющих "
            "гармоничное прохождение квеста внутри Кона.",
        ),
        (
            "Уровень Совести",
            "Глубина опыта совместной гармоничной "
            "жизни, необходимая для принятия Роли "
            "соответствующего масштаба ответственности.",
        ),
        (
            "Форма",
            "Способ проявления Души в Игре Жизни.",
        ),
        (
            "Хаос",
            "Неисчерпаемый Океан возможностей.",
        ),
        (
            "Чаша Души",
            "Вместилище опыта Совести "
            "текущего воплощения.",
        ),
        (
            "Чувства",
            "Помогают находить Гармонию.",
        ),
        (
            "Чувство согласия",
            "Переживание созвучия "
            "с Совестью Души.",
        ),
        (
            "Эмоции",
            "Выражение формой Чувств.",
        ),
    ]

    table(
        ["Понятие", "Содержание"],
        [
            [f"<b>{term}</b>", meaning]
            for term, meaning in glossary
        ],
        [0.29, 0.71],
    )


# ============================================================
# ЗАКЛЮЧЕНИЕ. СУТЬ ВОЛИ
# ============================================================

final_number = (
    "XV" if INCLUDE_GLOSSARY else "XIV"
)

chapter(
    f"{final_number}. СУТЬ ВОЛИ"
)

ornament()

space(10)

p("""
<b>Воля не есть своеволие.</b>
""")

p("""
Своеволие — бессмысленный бунт раба
собственных страстей, слепой порыв эго,
способный увлечь разумное существо
с лезвия бритвы в пучину инферно
и посеять разлад вокруг.
""")

definition("""
<b>Подлинная Воля — высшая мера
осознанной ответственности.</b>

<br/><br/>

Это состояние свободного Разума,
который добровольно принял на себя труд
удержания Гармонии.
""")

p("""
«Воля» открыта для каждого разумного
существа Вселенной.
""")

p("""
Это путь восхождения из слепой борьбы
за выживание в сияющее пространство
осознанной Игры.
""")

space(5)

bullet("Где <b>Жизнь</b> — Игра для Души.")

bullet("Где <b>Душа</b> — Игрок.")

bullet("Где путь очерчен <b>Коном</b>.")

bullet("Где внутри него сплетён <b>Уклад</b>.")

bullet("Где мерой совместного шага служит <b>Лад</b>.")

bullet("Где <b>Чувства</b> помогают находить Гармонию.")

bullet("Где <b>Разум</b> выступает балансиром.")

bullet("Где <b>Владелец</b> — тот, кто в Ладу держит.")

bullet("Где <b>Единство</b> проявляется в Гармонии многообразия.")

bullet("Где <b>Гармония</b> — Единство созвучия всех Ладов.")

bullet("Где <b>Совесть</b> — опыт совместной гармоничной жизни.")

bullet("Где <b>Капля Совести</b> отражает приобретённый опыт.")

space(6)

principle("""
<b>И где единственной победой остаётся
сбережённая и приумноженная Совесть.</b>
""")


# ============================================================
# ЗАКЛЮЧИТЕЛЬНЫЙ ЛИСТ
# ============================================================

page()

space(65)

ornament()

space(25)

closing = [
    "Жизнь — Игра для Души.",
    "Душа играет в форму.",
    "Чувства помогают находить Гармонию.",
    "Эмоции — выражение формой Чувств.",
    "Совесть приобретается в совместной "
    "гармоничной жизни.",
    "Владелец — тот, кто в Ладу держит.",
    "Единство проявляется в Гармонии многообразия.",
]

for line in closing:

    story.append(
        Paragraph(
            f"<b>{line}</b>",
            FINAL,
        )
    )

_md_block("---")
_md_block(
    "  \n".join(f"**{line}**" for line in closing)
)

space(12)

rule()

space(17)

story.append(
    Paragraph(
        "Каждая Душа — Капля Океана Души Вселенной.",
        FINAL,
    )
)

story.append(
    Paragraph(
        "<b>И каждая Капля несёт в себе Океан.</b>",
        FINAL,
    )
)

_md_block(
    "Каждая Душа — Капля Океана Души Вселенной.  \n"
    "**И каждая Капля несёт в себе Океан.**"
)

space(17)

quote("""
Пусть Игра существует ради свободных Игроков,<br/>
а не Игроки ради Игры.
""")

space(12)

story.append(
    Paragraph(
        "<b>Да будет так!</b>",
        COVER_SUB,
    )
)

_md_block("**Да будет так!**")

space(18)

ornament()

space(14)

small(
    "Слово положено в основу совместного созидания."
)


# ============================================================
# РАБОЧЕЕ ПРИЛОЖЕНИЕ
# ============================================================

if INCLUDE_WORKING_APPENDIX:

    chapter(
        "ПРИЛОЖЕНИЕ.<br/>"
        "ПРОСТРАНСТВО ДАЛЬНЕЙШЕГО СОТВОРЧЕСТВА"
    )

    small("""
    Рабочие вопросы и редакционные предложения.
    Не являются утверждёнными положениями
    Манифеста или Кона.
    """)

    h("1. Душа и воплощение")

    bullet("""
    Всегда ли Чаша Души пуста в начале
    нового воплощения?
    """)

    bullet("""
    Существует ли взаимосвязь между опытом
    предыдущих воплощений и возможностью
    проявления Души через определённую форму?
    """)

    bullet("""
    Как соотносятся Душа, Дух, Разум,
    Сознание и самосознание?
    """)

    bullet("""
    Как соотносятся полнота возможностей
    вне времени и приобретение нового опыта
    внутри Игры?
    """)

    h("2. Чувства")

    bullet("""
    Являются ли Чувства свойством Души
    или возникают во взаимодействии Души и формы?
    """)

    bullet("""
    Что такое Любовь, Счастье и Радость?
    """)

    bullet("""
    Какова природа боли, страха, печали,
    гнева и обиды?
    """)

    bullet("""
    Как различать чувство согласия,
    желание, привычку и эмоциональный импульс?
    """)

    bullet("""
    Какова роль Чувств в приобретении Совести
    через неразумные формы?
    """)

    h("3. Механика Капель Совести")

    bullet("""
    Как определяется первоначальный баланс
    текущего воплощения при Посвящении?
    """)

    bullet("""
    Каковы пороги шести уровней Совести?
    """)

    bullet("""
    Какое количество Капель ежедневно
    отражается для каждого уровня?
    """)

    bullet("""
    Как учитывается одновременное участие
    в нескольких квестах?
    """)

    bullet("""
    Что происходит с Ролью при снижении
    баланса ниже соответствующего порога?
    """)

    bullet("""
    Как учитываются болезнь, отдых,
    временная невозможность участия
    и восстановление сил?
    """)

    bullet("""
    Как соотносятся уровень Совести,
    профессиональное мастерство
    и принятие конкретной Роли?
    """)

    h("4. Вече и восстановление Лада")

    bullet("""
    Каким образом устанавливается сознательность
    нарушения принятого Лада?
    """)

    bullet("""
    Как определяется величина причинённого вреда
    и соответствующая потеря Капель Совести?
    """)

    bullet("""
    Кто принимает Роль Владельца при рассмотрении
    нарушения, совершённого самим Владельцем?
    """)

    bullet("""
    Как обеспечивается возможность изложить
    собственное понимание произошедшего
    и пересмотреть ошибочное решение?
    """)

    bullet("""
    Как устраняется причинённый вред?
    """)

    bullet("""
    Что происходит при длительной невозможности
    достижения Единогласия?
    """)

    h("5. Устройство Вольниц")

    bullet("""
    Как распределяется доступ к ограниченным
    ресурсам и Инструментам?
    """)

    bullet("""
    Как разграничиваются Дом, личное пространство,
    общая постройка и Артефакт?
    """)

    bullet("""
    Как обеспечиваются забота, медицинская помощь
    и поддержка участников, не способных трудиться?
    """)

    bullet("""
    Как принимаются решения при непосредственной
    угрозе Жизни и безопасности?
    """)

    bullet("""
    Как обеспечивается добровольный выход
    из квеста и урегулирование обязательств?
    """)

    h("6. Разум и искусственные формы")

    bullet("""
    Каковы необходимые и достаточные признаки
    разумной формы?
    """)

    bullet("""
    Как различаются интеллектуальная обработка
    информации, самосознание и самостоятельная Воля?
    """)

    bullet("""
    Может ли искусственно созданная форма
    стать способом проявления Души?
    """)

    bullet("""
    Каковы условия возможного участия
    искусственного разума в «Воле»?
    """)

    h("7. Редакционные примечания")

    p("""
    Космогонические положения Манифеста
    представляют духовно-философское мировоззрение,
    а не доказанные научные заключения
    о природе сознания, Души или существовании
    после завершения физической жизни.
    """)

    p("""
    Образ «заКон» раскрывает авторскую смысловую
    связь понятий и не заменяет историческую
    этимологию слова «закон».
    """)

    p("""
    Понятие антиэнтропийного опыта используется
    как философский образ сохранения и развития
    живых взаимосвязей.
    """)

    p("""
    Разграничение Чувств и эмоций относится
    к понятийному аппарату Манифеста.
    """)

    p("""
    При практическом воплощении добровольных
    Укладов необходимо обеспечить соблюдение
    действующих законов, безопасность участников,
    защиту детей, личного пространства
    и возможность обращения за независимой помощью.
    """)

    h("8. Наш редакционный Лад")

    bullet("Сохранять исходный авторский замысел.")

    bullet("""
    Сохранять авторские определения
    без смысловых подмен.
    """)

    bullet("""
    Обогащать первоначальный текст результатами
    совместного познания.
    """)

    bullet("""
    Согласовывать исключение существенных
    авторских положений.
    """)

    bullet("""
    Раскрывать сущность понятий преимущественно
    через утверждение.
    """)

    bullet("""
    Сохранять образность, красоту, глубину
    и целостность языка Манифеста.
    """)

    bullet("""
    Отделять текст Манифеста от его рецензии.
    """)

    bullet("""
    Выносить научные, этимологические
    и практические комментарии в приложение.
    """)

    bullet("""
    Согласовывать новые определения до включения
    их в число канонических.
    """)

    bullet("""
    При обнаружении противоречия совместно
    исследовать его и находить новую формулировку.
    """)

    ornament()

    quote("""
    Верность Гармонии не означает
    верности однажды созданной форме.
    """)

    small(
        "Пространство дальнейшего сотворчества открыто."
    )


# ============================================================
# ГЕНЕРАЦИЯ ДОКУМЕНТОВ
# ============================================================

def generate_markdown():

    print()
    print("Формирование Markdown...")

    try:

        OUTPUT_MD.write_text(
            "\n\n".join(md_blocks).rstrip() + "\n",
            encoding="utf-8",
        )

    except PermissionError:

        print()
        print("Не удалось сохранить Markdown.")
        print(
            "Возможно, файл уже открыт "
            "в программе просмотра."
        )
        print(
            "Закрой MD-файл и повтори запуск."
        )

        raise

    print(f"Markdown: {OUTPUT_MD}")


def generate_pdf():

    print()
    print("=" * 60)
    print("МАНИФЕСТ ИГРЫ «ВОЛЯ»")
    print("=" * 60)

    print()
    print("Подготовка документа...")
    print("Формирование глав...")
    print("Создание таблиц...")
    print("Создание векторных схем...")
    print("Формирование оглавления...")

    try:

        doc = VolyaDocument(str(OUTPUT))

        doc.multiBuild(story)

        print()
        print("=" * 60)
        print("МАНИФЕСТ УСПЕШНО СОЗДАН")
        print("=" * 60)
        print()

        print(f"Страниц: {doc.page}")
        print(f"Разделов: {chapter_number}")

        print(
            "Азбука Воли:",
            "включена" if INCLUDE_GLOSSARY else "отключена",
        )

        print(
            "Рабочее приложение:",
            "включено" if INCLUDE_WORKING_APPENDIX else "отключено",
        )

        print()
        print(f"Файл: {OUTPUT}")
        print()
        print("Единство проявляется")
        print("в Гармонии многообразия.")
        print()
        print("Каждая Капля несёт в себе Океан.")
        print("=" * 60)

    except PermissionError:

        print()
        print("Не удалось сохранить PDF.")
        print(
            "Возможно, файл уже открыт "
            "в программе просмотра."
        )
        print(
            "Закрой PDF-файл и повтори запуск."
        )

        raise


if __name__ == "__main__":
    generate_markdown()
    generate_pdf()