"""Aylık raporu tek dosyalık PDF olarak üretir.

Rapor uygulamadaki hesapların aynısını kullanır; burada yeni bir hesap
yapılmaz, yalnızca sayfaya dizilir. Yazı tipi projeyle birlikte gelir, çünkü
PDF'in yerleşik yazı tiplerinde "ğ", "ş", "ı" ve "₺" yoktur.
"""

import io
from html import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from parapusula.config import FONT_DIR
from parapusula.insights import InsightContext, Severity
from parapusula.insights.base import Insight
from parapusula.services.analysis import MonthlySummary, compute_change, top_expenses
from parapusula.utils.dates import format_date, format_month, month_end, month_start, previous_month
from parapusula.utils.money import format_amount, format_percent, safe_ratio

REGULAR, BOLD = "Archivo", "Archivo-Bold"
INK, MUTED, RULE = HexColor("#17203A"), HexColor("#5B6478"), HexColor("#D5DAE3")
BLUE, RED, TRACK = HexColor("#2447B8"), HexColor("#C2263A"), HexColor("#E9ECF2")
CONTENT_WIDTH = A4[0] - 40 * mm
FRAME_PADDING = 6  # reportlab çerçevesinin kendi iç boşluğu (punto)
TOP_EXPENSE_COUNT = 8
SEVERITY_LABELS = {
    Severity.CRITICAL: "Kritik",
    Severity.WARNING: "Uyarı",
    Severity.INFO: "Bilgi",
    Severity.POSITIVE: "Olumlu",
}


def _register_fonts() -> None:
    for name, file in ((REGULAR, "Archivo-Regular.ttf"), (BOLD, "Archivo-Bold.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))


def _style(name: str, size: float, font: str = REGULAR, **extra: object) -> ParagraphStyle:
    options = {"leading": size * 1.4, "textColor": INK, **extra}
    return ParagraphStyle(name, fontName=font, fontSize=size, **options)


BODY = _style("body", 9.5)
SMALL = _style("small", 8.5, textColor=MUTED)
RIGHT = _style("right", 9.5, alignment=TA_RIGHT)
RIGHT_BOLD = _style("right-bold", 9.5, BOLD, alignment=TA_RIGHT)
STRONG = _style("strong", 9.5, BOLD)
TITLE = _style("title", 22, BOLD, leading=26)
HEADING = _style("heading", 12.5, BOLD, spaceBefore=16, spaceAfter=5)
FIGURE = _style("figure", 15, BOLD, leading=19)


def printable(text: str) -> str:
    """Yazı tipinde karşılığı olmayan karakterleri (ör. emoji) atar ve metni kaçırır."""
    glyphs = pdfmetrics.getFont(REGULAR).face.charToGlyph
    return escape("".join(char for char in text if ord(char) in glyphs).strip())


class _Bar(Flowable):
    """Tablo hücresine çizilen yatay oran çubuğu."""

    def __init__(self, ratio: float, color: HexColor) -> None:
        super().__init__()
        self.ratio, self.color = min(max(ratio, 0.0), 1.0), color

    def wrap(self, available_width: float, _height: float) -> tuple[float, float]:
        self.width, self.height = available_width, 7
        return self.width, self.height

    def draw(self) -> None:
        self.canv.setFillColor(TRACK)
        self.canv.rect(0, 0, self.width, 5, stroke=0, fill=1)
        self.canv.setFillColor(self.color)
        self.canv.rect(0, 0, self.width * self.ratio, 5, stroke=0, fill=1)


def _table(rows: list[list[object]], widths: list[float]) -> Table:
    table = Table(rows, colWidths=[CONTENT_WIDTH * w for w in widths], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEBELOW", (0, 0), (-1, 0), 0.9, INK),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
                ("LEFTPADDING", (0, 0), (0, -1), 0),
                ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    return table


def _head(*labels: str) -> list[object]:
    first, *rest = labels
    return [Paragraph(first, STRONG), *(Paragraph(label, RIGHT_BOLD) for label in rest)]


def _change(current: int, previous: int) -> str:
    change = compute_change(current, previous)
    return f"önceki döneme göre {format_percent(change.ratio, signed=True)}" if change.ratio else ""


def _summary(summary: MonthlySummary, previous: MonthlySummary) -> Table:
    net_color = "#C2263A" if summary.net < 0 else "#17203A"
    cells = [
        ("Gelir", format_amount(summary.income), _change(summary.income, previous.income)),
        ("Gider", format_amount(summary.expense), _change(summary.expense, previous.expense)),
        (
            "Kalan",
            f'<font color="{net_color}">{format_amount(summary.net, signed=True)}</font>',
            f"tasarruf oranı {format_percent(summary.savings_rate)}"
            if summary.savings_rate is not None
            else "",
        ),
    ]
    row = [[Paragraph(a, SMALL), Paragraph(b, FIGURE), Paragraph(c, SMALL)] for a, b, c in cells]
    table = Table([row], colWidths=[CONTENT_WIDTH / 3] * 3)
    table.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, 0), 1.4, INK),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _categories(context: InsightContext) -> Table:
    items = sorted(context.expense_by_category.items(), key=lambda item: item[1], reverse=True)
    largest = items[0][1]
    rows: list[list[object]] = [
        [Paragraph("Kategori", STRONG), *_head("", "Tutar", "Pay")],
    ]
    for category_id, amount in items:
        rows.append(
            [
                Paragraph(printable(context.category_name(category_id)), BODY),
                _Bar(amount / largest, BLUE),
                Paragraph(format_amount(amount), RIGHT),
                Paragraph(format_percent(safe_ratio(amount, context.summary.expense)), RIGHT),
            ]
        )
    return _table(rows, [0.27, 0.40, 0.21, 0.12])


def _budgets(context: InsightContext) -> Table:
    rows: list[list[object]] = [_head("Kategori", "Limit", "Harcanan", "Kalan", "Kullanım")]
    for status in context.budget_statuses:
        color = ' color="#C2263A"' if status.remaining < 0 else ""
        rows.append(
            [
                Paragraph(printable(context.category_name(status.category_id)), BODY),
                Paragraph(format_amount(status.limit), RIGHT),
                Paragraph(format_amount(status.spent), RIGHT),
                Paragraph(f"<font{color}>{format_amount(status.remaining)}</font>", RIGHT),
                Paragraph(format_percent(status.ratio), RIGHT),
            ]
        )
    return _table(rows, [0.28, 0.2, 0.2, 0.19, 0.13])


def _largest(context: InsightContext) -> Table | None:
    end = min(month_end(context.month), context.today)
    top = top_expenses(context.frame, month_start(context.month), end, TOP_EXPENSE_COUNT)
    if top.empty:
        return None
    rows: list[list[object]] = [
        [*(Paragraph(x, STRONG) for x in ("Tarih", "Açıklama", "Kategori")), _head("", "Tutar")[1]]
    ]
    for item in top.itertuples():
        rows.append(
            [
                Paragraph(format_date(item.date.date()), BODY),
                Paragraph(printable(item.description) or "Açıklama yok", BODY),
                Paragraph(printable(context.category_name(item.category_id)), BODY),
                Paragraph(format_amount(int(item.amount)), RIGHT),
            ]
        )
    return _table(rows, [0.15, 0.40, 0.25, 0.20])


def _footer(canvas: Canvas, document: SimpleDocTemplate) -> None:
    canvas.saveState()
    canvas.setFont(REGULAR, 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 11 * mm, "ParaPusula aylık rapor")
    canvas.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Sayfa {document.page}")
    canvas.restoreState()


def build_monthly_report(context: InsightContext, insights: list[Insight]) -> bytes:
    """Ayın raporunu PDF baytları olarak verir.

    Args:
        context: Ayın hazır özetleri (öneri motorunun kullandığı bağlam).
        insights: O ayın önerileri.
    """
    _register_fonts()
    buffer = io.BytesIO()
    title = f"{format_month(context.month)} raporu"
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm - FRAME_PADDING,
        rightMargin=20 * mm - FRAME_PADDING,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=title,
        author="ParaPusula",
    )
    period = (
        f"Ay henüz bitmedi: {format_date(context.today)} itibarıyla. Karşılaştırma "
        f"{format_month(previous_month(context.month))} ayının aynı günlerine göredir."
        if context.is_current_month
        else f"Hazırlanma tarihi {format_date(context.today)}."
    )
    story: list[Flowable] = [
        Paragraph(title, TITLE),
        Paragraph(period, SMALL),
        Spacer(1, 12),
        _summary(context.summary, context.previous_summary),
    ]

    def section(heading: str, *content: Flowable) -> None:
        # Başlık, altındaki tablodan ayrı sayfada kalmasın.
        story.append(KeepTogether([Paragraph(heading, HEADING), *content]))

    if context.forecast is not None:
        forecast = context.forecast
        verdict = "açık" if forecast.projected_net < 0 else "artı"
        section(
            "Ay sonu tahmini",
            Paragraph(
                f"Bugünkü hızla ay sonunda {format_amount(abs(forecast.projected_net))} {verdict} "
                f"bekleniyor. Tahmini toplam gider {format_amount(forecast.projected_expense)}, "
                f"kalan gün {forecast.remaining_days}.",
                BODY,
            ),
        )
    if context.expense_by_category:
        section("Harcamaların dağılımı", _categories(context))
    if context.budget_statuses:
        section("Bütçeler", _budgets(context))
    largest = _largest(context)
    if largest is not None:
        section("En büyük harcamalar", largest)
    for index, insight in enumerate(insights):
        text = (
            f'<font name="{BOLD}">{SEVERITY_LABELS[insight.severity]}: '
            f"{printable(insight.title)}</font><br/>{printable(insight.message)}"
        )
        block = [Paragraph(text, BODY), Spacer(1, 6)]
        story.append(
            KeepTogether([Paragraph("Öneriler", HEADING), *block] if index == 0 else block)
        )
    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
