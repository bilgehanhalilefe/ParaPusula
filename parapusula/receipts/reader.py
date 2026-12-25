"""Fişin tutarını, tarihini, mağazasını ve kategorisini bulma.

Tutar tek bir satıra güvenilerek seçilmez. Aynı sayı fişte birkaç kez geçer:
TOPLAM satırı, kart çekimi, "nakit − para üstü", ürünlerin toplamı. Her kanıt
geçtiği sayıya puan verir; en çok puan alan sayı tutardır. En az iki ayrı kanıt
aynı sayıda buluşuyorsa tutar "kesin", yoksa kullanıcıdan bakması istenir.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from parapusula.config import IMPORT_MATCH_DAYS, MANUAL_MATCH_DAYS, MAX_AMOUNT_KURUS
from parapusula.defaults import OTHER_EXPENSE_CATEGORY_ID
from parapusula.enums import PaymentMethod, TransactionKind, TransactionSource
from parapusula.models import Transaction
from parapusula.receipts.invoice_code import parse_invoice_code
from parapusula.receipts.layout import Row, TextBox, group_rows
from parapusula.receipts.shops import (
    could_be_name,
    fuzzy_contains,
    item_category,
    known_brand,
    shop_category,
    tidy_name,
)
from parapusula.receipts.tokens import (
    Label,
    amounts_in,
    dates_in,
    label_of,
    time_in,
    without_numbers,
)
from parapusula.services.categorization import Categorizer
from parapusula.services.common import Clock, system_clock
from parapusula.storage.base import Repository
from parapusula.utils.text import normalize_for_match

HEADER_ROWS = 8
MAX_AGE_DAYS = 3 * 365
MAX_ITEMS = 60
CERTAIN_SCORE = 6.0  # Etiketli tutar (4) + onu doğrulayan en az bir kanıt (2).
MIN_SCORE = 1.0

_WEIGHTS = {
    Label.GRAND_TOTAL: 5.0,
    Label.TOTAL: 4.0,
    Label.CARD: 2.5,
    Label.POS_AMOUNT: 2.0,
    Label.SUBTOTAL: 1.0,
}
_QUANTITY_LINE = re.compile(r"^\s*\d+(?:[.,]\d+)?\s*(?:ad|adet|kg|gr|lt|x|\*)\b.*", re.IGNORECASE)


@dataclass(frozen=True)
class ReceiptItem:
    """Fişteki bir ürün satırı."""

    name: str
    amount: int


@dataclass(frozen=True)
class ReceiptReading:
    """Fişten çıkarılan bilgiler. Okunamayan alan ``None`` kalır."""

    total: int | None
    is_total_certain: bool
    other_totals: list[int]
    day: date | None
    time: str | None
    merchant: str
    category_id: str
    is_category_matched: bool
    payment_method: PaymentMethod | None
    items: list[ReceiptItem] = field(default_factory=list)
    from_code: bool = False
    total_boxes: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class _Line:
    row: Row
    amount: int | None
    label: Label | None


def _lines(rows: list[Row]) -> list[_Line]:
    lines = []
    for row in rows:
        amounts = amounts_in(row.text)
        lines.append(_Line(row, amounts[-1] if amounts else None, label_of(row.text)))
    # "TOPLAM" bir satırda, tutarı hemen altındaki satırda olabilir.
    for index, line in enumerate(lines[:-1]):
        below = lines[index + 1]
        lonely = below.amount is not None and not without_numbers(below.row.text)
        if line.amount is None and line.label is not None and lonely:
            lines[index] = _Line(line.row, below.amount, line.label)
            lines[index + 1] = _Line(below.row, None, None)
    return lines


def _lines_in_order(rows: list[Row]) -> list[_Line] | None:
    """Toplam bölümünde etiketleri ve tutarları sırayla eşler.

    Çok buruşuk kâğıtta sağdaki tutarlar bir satır aşağı kayabilir. Etiket ve
    tutar sayısı eşitse birinci etiket birinci tutarın, ikinci etiket ikincinindir.
    """
    labels = [(index, row, label_of(row.text)) for index, row in enumerate(rows)]
    labelled = [(index, row, label) for index, row, label in labels if label is not None]
    if len(labelled) < 3:
        return None
    first, last = labelled[0][0], labelled[-1][0] + 1
    amounts = [amount for row in rows[first : last + 1] for amount in amounts_in(row.text)]
    if len(amounts) != len(labelled):
        return None
    pairs = zip(labelled, amounts, strict=True)
    return _lines(rows[:first]) + [_Line(row, amount, label) for (_, row, label), amount in pairs]


def _items(lines: list[_Line]) -> list[ReceiptItem]:
    """İlk etiketli tutara kadar olan ürün satırlarını verir."""
    items: list[ReceiptItem] = []
    pending = ""
    for line in lines:
        if line.label is not None and line.amount is not None:
            break
        if dates_in(line.row.text) or _QUANTITY_LINE.match(line.row.text):
            continue
        name = without_numbers(line.row.text)
        if line.amount is None:
            pending = name if could_be_name(name) else ""
            continue
        letters = sum(char.isalpha() for char in name)
        if letters < 2:
            name = pending
        if name and 0 < line.amount <= MAX_AMOUNT_KURUS:
            items.append(ReceiptItem(name=name[:60], amount=line.amount))
        pending = ""
    return items[:MAX_ITEMS]


def _score_totals(lines: list[_Line], items: list[ReceiptItem]) -> dict[int, float]:
    """Her tutar adayına kanıt puanı verir."""
    best: dict[tuple[int, Label], float] = {}
    first: dict[Label, int] = {}
    discounts = 0
    for line in lines:
        if line.label is None or line.amount is None:
            continue
        if line.label is Label.DISCOUNT:
            discounts += abs(line.amount)
            continue
        first.setdefault(line.label, abs(line.amount))
        weight = _WEIGHTS.get(line.label)
        if weight:
            best[(abs(line.amount), line.label)] = weight
    scores: dict[int, float] = defaultdict(float)
    for (amount, _), weight in best.items():
        scores[amount] += weight

    cash, change = first.get(Label.CASH), first.get(Label.CHANGE)
    if cash is not None:
        paid = cash - change if change is not None and change < cash else cash
        scores[paid] += 2.5 if change is not None else 1.5
    subtotal = first.get(Label.SUBTOTAL)
    if subtotal is not None and 0 < discounts < subtotal:
        scores[subtotal - discounts] += 2.5
    if items:
        summed = sum(item.amount for item in items)
        for candidate in {summed, summed - discounts}:
            if candidate in scores:
                scores[candidate] += 2.5
    if not scores:
        loose = [abs(line.amount) for line in lines if line.amount and line.label is not Label.VAT]
        if loose:
            scores[max(loose)] = MIN_SCORE
    return {amount: score for amount, score in scores.items() if 0 < amount <= MAX_AMOUNT_KURUS}


def _boxes_of(total: int, rows: list[Row], lines: list[_Line]) -> list[int]:
    """Tutarın yazdığı satırın parçalarını verir; kullanıcı fotoğrafta orayı görür."""
    ranked = sorted(
        (line for line in lines if line.amount is not None and abs(line.amount) == total),
        key=lambda line: -_WEIGHTS.get(line.label, 0.0) if line.label else 0.0,
    )
    boxes = list(ranked[0].row.boxes) if ranked else []
    if not any(total in amounts_in(box.text) for box in boxes):
        every = (box for row in rows for box in row.boxes)
        boxes += [box for box in every if total in amounts_in(box.text)][:1]
    return [box.index for box in boxes if box.index >= 0]


def _find_day(rows: list[Row], today: date) -> date | None:
    """Fiş tarihini bulur: "TARİH" yazan ya da saatle aynı satırdaki tarih önceliklidir."""
    candidates: list[tuple[int, int, date]] = []
    for index, row in enumerate(rows):
        for day in dates_in(row.text):
            if not today - timedelta(days=MAX_AGE_DAYS) <= day <= today:
                continue
            labelled = "tarih" in normalize_for_match(row.text) or time_in(row.text) is not None
            candidates.append((0 if labelled else 1, index, day))
    return min(candidates)[2] if candidates else None


def _find_time(rows: list[Row]) -> str | None:
    fallback = None
    for row in rows:
        found = time_in(row.text)
        if found is None:
            continue
        if "saat" in normalize_for_match(row.text) or dates_in(row.text):
            return found
        fallback = fallback or found
    return fallback


def _find_merchant(rows: list[Row]) -> str:
    """Üstteki satırlardan mağaza adını seçer: bilinen marka, yoksa büyük yazılı ilk uygun satır."""
    header = rows[:HEADER_ROWS]
    for row in header:
        brand = known_brand(row.text)
        if brand and could_be_name(row.text):
            return brand.name
    names = []
    for index, row in enumerate(header):
        if amounts_in(row.text) or dates_in(row.text):
            break
        if could_be_name(row.text):
            names.append((index, row))
    if not names:
        return ""
    typical = sorted(row.height for row in rows)[len(rows) // 2]
    # Büyük yazı mağaza adının işaretidir; her alt satır biraz puan kaybeder.
    _, chosen = max(names, key=lambda item: min(item[1].height / typical, 2.2) - 0.35 * item[0])
    return tidy_name(chosen.text)[:60]


def _find_payment(rows: list[Row], lines: list[_Line]) -> PaymentMethod | None:
    labels = {line.label for line in lines if line.amount is not None}
    text = " ".join(normalize_for_match(row.text) for row in rows)
    if Label.CARD in labels or "kredi kart" in text or "banka kart" in text:
        is_credit = "kredi kart" in text and "banka/kredi" not in text and "banka kart" not in text
        return PaymentMethod.CREDIT_CARD if is_credit else PaymentMethod.DEBIT_CARD
    return PaymentMethod.CASH if Label.CASH in labels else None


def read_receipt(
    boxes: Sequence[TextBox],
    categorizer: Categorizer,
    category_ids: set[str],
    today: date,
    codes: Sequence[str] = (),
) -> ReceiptReading:
    """Tanınan metin parçalarından fişi çözer.

    Args:
        boxes: Telefonda tanınan metin parçaları.
        categorizer: Kullanıcının kategorilendirme kuralları.
        category_ids: Kullanılabilir gider kategorileri.
        today: Bugünün tarihi (ileri tarihler elenir).
        codes: Fotoğraftaki karekodların metinleri.
    """
    rows = group_rows(boxes)
    # Satır satır okuma ile sırayla eşleme karşılaştırılır; kanıtları daha tutarlı olan seçilir.
    readings = []
    for lines in (_lines(rows), _lines_in_order(rows)):
        if lines is not None:
            items = _items(lines)
            scores = _score_totals(lines, items)
            readings.append((max(scores.values(), default=0.0), lines, items, scores))
    _, lines, items, scores = max(readings, key=lambda reading: reading[0])
    ranked = sorted(scores.items(), key=lambda item: (-item[1], -item[0]))
    total = ranked[0][0] if ranked else None
    certain = bool(ranked) and ranked[0][1] >= CERTAIN_SCORE
    others = [amount for amount, score in ranked[1:4] if score >= 2.0]
    day = _find_day(rows, today)

    invoice = next((code for code in map(parse_invoice_code, codes) if code), None)
    if invoice is not None:
        total, certain, others = invoice.total, True, []
        if invoice.day is not None and invoice.day <= today:
            day = invoice.day

    merchant = _find_merchant(rows)
    header = " ".join(row.text for row in rows[:HEADER_ROWS])
    category_id = _find_category(merchant, header, items, categorizer)
    if category_id not in category_ids:
        category_id = OTHER_EXPENSE_CATEGORY_ID
    return ReceiptReading(
        total=total,
        is_total_certain=certain,
        other_totals=others,
        day=day,
        time=_find_time(rows),
        merchant=merchant,
        category_id=category_id,
        is_category_matched=category_id != OTHER_EXPENSE_CATEGORY_ID,
        payment_method=_find_payment(rows, lines),
        items=items,
        from_code=invoice is not None,
        total_boxes=_boxes_of(total, rows, lines) if total is not None else [],
    )


def _find_category(
    merchant: str, header: str, items: list[ReceiptItem], categorizer: Categorizer
) -> str:
    """Sırayla dener: mağaza adındaki kural, başlıktaki benzer kural, marka, türü, ürünler."""
    match = categorizer.categorize(merchant, TransactionKind.EXPENSE)
    if match.matched:
        return match.category_id
    normalized = normalize_for_match(header)
    for keyword, category_id in categorizer.keywords(TransactionKind.EXPENSE):
        if fuzzy_contains(normalized, keyword):
            return category_id
    brand = known_brand(merchant)
    if brand is not None and brand.category_id != OTHER_EXPENSE_CATEGORY_ID:
        return brand.category_id
    return (
        shop_category(merchant)
        or item_category([(item.name, item.amount) for item in items])
        or OTHER_EXPENSE_CATEGORY_ID
    )


class ReceiptService:
    """Fiş okuma servisi.

    Args:
        repo: Veri deposu.
        clock: "Bugün"ü veren fonksiyon.
    """

    def __init__(self, repo: Repository, clock: Clock = system_clock) -> None:
        self._repo = repo
        self._clock = clock

    def _usable_categories(self) -> set[str]:
        return {
            category.id
            for category in self._repo.get_data().categories
            if category.kind is TransactionKind.EXPENSE and not category.archived
        }

    def _categorizer(self) -> Categorizer:
        data = self._repo.get_data()
        return Categorizer(data.categorization_rules, data.category_map())

    def read(self, boxes: Sequence[TextBox], codes: Sequence[str] = ()) -> ReceiptReading:
        """Fişi kullanıcının kategorileri ve kurallarıyla çözer."""
        return read_receipt(
            boxes, self._categorizer(), self._usable_categories(), self._clock(), codes
        )

    def guess_category(self, description: str) -> str | None:
        """Elle yazılan açıklamadan ("kahve", "Migros") gider kategorisi önerir."""
        items = [ReceiptItem(description, 1)]
        found = _find_category(description, description, items, self._categorizer())
        if found == OTHER_EXPENSE_CATEGORY_ID or found not in self._usable_categories():
            return None
        return found

    def find_similar(self, amount: int, day: date) -> Transaction | None:
        """Aynı harcamanın zaten kayıtlı olup olmadığına bakar.

        Ekstreden gelen kayıt birkaç gün gecikmeli olabilir; elle ya da fişle
        eklenen kayıtta tarih en çok bir gün oynar.
        """
        near = []
        for tx in self._repo.get_data().transactions:
            if tx.kind is not TransactionKind.EXPENSE or tx.amount != amount:
                continue
            is_import = tx.source is TransactionSource.IMPORT
            distance = abs((tx.date - day).days)
            if distance <= (IMPORT_MATCH_DAYS if is_import else MANUAL_MATCH_DAYS):
                near.append((distance, tx.created_at, tx))
        return min(near, key=lambda item: item[:2])[2] if near else None
