"""Fiş okuma testleri: satır dizme, tutar, tarih, mağaza, kategori ve karekod."""

import json
import math
from datetime import date, timedelta

import pytest

from parapusula.defaults import default_app_data, suggested_categorization_rules
from parapusula.enums import PaymentMethod, TransactionKind, TransactionSource
from parapusula.models import CategorizationRule, Transaction
from parapusula.receipts import ReceiptService, TextBox
from parapusula.receipts.invoice_code import parse_invoice_code
from parapusula.receipts.layout import group_rows
from parapusula.receipts.shops import tidy_name
from parapusula.receipts.tokens import Label, amounts_in, dates_in, label_of, time_in
from parapusula.services.container import build_services
from parapusula.storage.memory_repository import MemoryRepository

TODAY = date(2026, 6, 20)
MARKET = [
    ("GÜNEŞ MARKET LTD. ŞTİ.",),
    ("ÜNİVERSİTE CAD. NO: 7",),
    ("ÇANKAYA V.D. 1234567890",),
    ("TARİH: 18.06.2026", "SAAT: 18:42"),
    ("FİŞ NO: 0045",),
    ("EKMEK 250 G %01", "*12,50"),
    ("SÜT 1 L %01", "*44,90"),
    ("ŞAMPUAN %20", "*61,00"),
    ("TOPKDV", "*10,73"),
    ("TOPLAM", "*118,40"),
    ("KREDİ KARTI", "*118,40"),
    ("EKÜ NO: 0001", "Z NO: 0091"),
]


def boxes(rows, *, tilt=0.0, first_scale=1.0):
    """Satırları fotoğraftaki gibi yerleştirir; ``tilt`` derece cinsinden eğimdir."""
    angle = math.radians(tilt)
    result = []
    for index, cells in enumerate(rows):
        for column, text in enumerate(cells):
            height = 30 * (first_scale if index == 0 else 1)
            width = 16 * len(text) * (first_scale if index == 0 else 1)
            x = 100 + width / 2 if column == 0 else 900 - width / 2
            y = 100 + 44 * index
            result.append(
                TextBox(
                    text,
                    cx=x * math.cos(angle) - y * math.sin(angle),
                    cy=x * math.sin(angle) + y * math.cos(angle),
                    width=width,
                    height=height,
                    angle=angle,
                )
            )
    return result


@pytest.fixture
def repo():
    data = default_app_data()
    data.categorization_rules = suggested_categorization_rules()
    return MemoryRepository(data)


@pytest.fixture
def receipts(repo):
    return ReceiptService(repo, lambda: TODAY)


def replaced(old, *new):
    return [row for item in MARKET for row in ((item,) if item[0] != old else new)]


# ----------------------------------------------------------------------
# Bütün fiş
# ----------------------------------------------------------------------
def test_reads_a_whole_receipt(receipts):
    reading = receipts.read(boxes(MARKET))
    assert reading.total == 11840
    assert reading.is_total_certain
    assert reading.day == date(2026, 6, 18)
    assert reading.time == "18:42"
    assert reading.merchant == "Güneş Market"
    assert reading.category_id == "market"
    assert reading.payment_method is PaymentMethod.CREDIT_CARD
    assert [(item.name, item.amount) for item in reading.items] == [
        ("EKMEK 250 G", 1250),
        ("SÜT 1 L", 4490),
        ("ŞAMPUAN", 6100),
    ]


@pytest.mark.parametrize("tilt", [-12, -5, 5, 12])
def test_tilted_photo_keeps_amounts_on_their_own_row(receipts, tilt):
    reading = receipts.read(boxes(MARKET, tilt=tilt))
    assert reading.total == 11840
    assert reading.is_total_certain
    assert reading.day == date(2026, 6, 18)


def test_rows_are_ordered_top_to_bottom():
    rows = group_rows(boxes(MARKET, tilt=8))
    assert [row.text for row in rows][:2] == ["GÜNEŞ MARKET LTD. ŞTİ.", "ÜNİVERSİTE CAD. NO: 7"]
    assert rows[9].text == "TOPLAM *118,40"


def test_total_is_not_confused_with_subtotal_or_cash_given(receipts):
    rows = replaced(
        "TOPLAM",
        ("ARA TOPLAM", "*128,40"),
        ("İNDİRİM", "-10,00"),
        ("TOPLAM", "*118,40"),
    )
    rows = [row for row in rows if row[0] != "KREDİ KARTI"]
    rows[-1:-1] = [("NAKİT", "*200,00"), ("PARA ÜSTÜ", "*81,60")]
    reading = receipts.read(boxes(rows))
    assert reading.total == 11840
    assert reading.is_total_certain
    assert reading.payment_method is PaymentMethod.CASH


def test_unreadable_total_label_is_recovered_from_other_evidence(receipts):
    reading = receipts.read(boxes(replaced("TOPLAM", ("T0#L~", "*118,40"))))
    assert reading.total == 11840


def test_conflicting_amounts_are_offered_instead_of_claiming_certainty(receipts):
    rows = [
        row
        for row in replaced("TOPLAM", ("TOPLAM", "*113,40"))
        if len(row) == 1 or "%" not in row[0]
    ]
    reading = receipts.read(boxes(rows))
    assert reading.total == 11340
    assert not reading.is_total_certain
    assert reading.other_totals == [11840]


def test_crumpled_receipt_with_amounts_slipped_one_row(receipts):
    head, tail = MARKET[:8], ("EKÜ NO: 0001",)
    labels = ["TOPKDV", "TOPLAM", "NAKİT", "PARA ÜSTÜ"]
    amounts = ["*10,73", "*118,40", "*200,00", "*81,60"]
    slipped = [(labels[0],), *zip(labels[1:], amounts[:-1], strict=True)]
    items = boxes([*head, *slipped, tail])
    items.append(TextBox(amounts[-1], cx=850, cy=100 + 44 * 12 - 6, width=90, height=30))
    reading = receipts.read(items)
    assert reading.total == 11840
    assert reading.is_total_certain


def test_empty_photo_gives_nothing(receipts):
    reading = receipts.read([])
    assert reading.total is None
    assert not reading.is_total_certain
    assert reading.day is None
    assert reading.category_id == "diger"


def test_future_and_ancient_dates_are_ignored(receipts):
    future = receipts.read(
        boxes(replaced("TARİH: 18.06.2026", ("TARİH: 18.06.2027", "SAAT: 18:42")))
    )
    ancient = receipts.read(
        boxes(replaced("TARİH: 18.06.2026", ("TARİH: 18.06.2006", "SAAT: 18:42")))
    )
    assert future.day is None
    assert ancient.day is None


# ----------------------------------------------------------------------
# Kategori
# ----------------------------------------------------------------------
def test_users_own_rule_wins(repo, receipts):
    repo.get_data().categorization_rules.append(
        CategorizationRule(keyword="güneş market", category_id="yemek_kafe", priority=50)
    )
    assert receipts.read(boxes(MARKET)).category_id == "yemek_kafe"


@pytest.mark.parametrize(
    ("name", "item", "category_id"),
    [
        ("ÖZLEM ECZANESİ", "BANT", "saglik"),
        ("M1GROS TİCARET A.Ş.", "SÜT", "market"),
        ("KAHVE DÜNYASI", "SU", "yemek_kafe"),
        ("OPET PETROLCÜLÜK A.Ş.", "CAM SUYU", "ulasim"),
        ("YILMAZLAR LTD. ŞTİ.", "TÜKENMEZ KALEM", "egitim"),
        ("YILMAZLAR LTD. ŞTİ.", "XQZ", "diger"),
    ],
)
def test_category_from_shop_then_items(receipts, name, item, category_id):
    rows = [(name,), *MARKET[1:5], (item, "*118,40"), *MARKET[8:]]
    assert receipts.read(boxes(rows)).category_id == category_id


def test_archived_category_is_never_suggested(repo, receipts):
    repo.get_data().category_map()["market"].archived = True
    assert receipts.read(boxes(MARKET)).category_id == "diger"


# ----------------------------------------------------------------------
# Parçalar
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("*118,40", [11840]),
        ("1.118,40 TL", [111840]),
        ("118.4O", [11840]),
        ("* 1 18,40", [1840]),
        ("-10,00", [-1000]),
        ("*92, 41", [9241]),
        ("FİŞ NO: 0045", []),
        ("18.06.2026", []),
        ("%10 *70,00", [7000]),
        ("2 AD X 24,95 *49,90", [2495, 4990]),
    ],
)
def test_amounts_in(text, expected):
    assert amounts_in(text) == expected


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("TOPLAM *118,40", Label.TOTAL),
        ("T0PLAM 118,40", Label.TOTAL),
        ("GENEL TOPLAM", Label.GRAND_TOTAL),
        ("ARA TOPLAM", Label.SUBTOTAL),
        ("TOPKDV", Label.VAT),
        ("TOPLAM KDV *10,73", Label.VAT),
        ("KREDI KARTI", Label.CARD),
        ("PARA ÜSTU", Label.CHANGE),
        ("EKMEK", None),
        ("", None),
    ],
)
def test_label_of(text, label):
    assert label_of(text) is label


def test_dates_and_times():
    assert dates_in("TARİH 03/12/25") == [date(2025, 12, 3)]
    assert dates_in("31.02.2026") == []
    assert dates_in("2026-05-04") == [date(2026, 5, 4)]
    assert time_in("SAAT: 9.05") == "09:05"
    assert time_in("TUTAR 18,42") is None


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("ÖZLEM ECZANESİ LTD. ŞTİ.", "Özlem Eczanesi"),
        ("SÜTAŞ SAN. VE TİC. A.Ş.", "Sütaş"),
        ("D&R KITAP MÜZIK", "D&R Kitap Müzik"),
        ("ÜNLÜ PİDE VE LAHMACUN", "Ünlü Pide ve Lahmacun"),
    ],
)
def test_tidy_name(raw, name):
    assert tidy_name(raw) == name


# ----------------------------------------------------------------------
# e-Arşiv karekodu
# ----------------------------------------------------------------------
def invoice(**changes):
    fields = {
        "vkntckn": "1234567890",
        "senaryo": "EARSIVFATURA",
        "tarih": "2026-06-17",
        "parabirimi": "TRY",
        "vergidahil": "1250.50",
        "odenecek": "1250.50",
    }
    return json.dumps({**fields, **changes})


def test_invoice_code_overrides_the_printed_text(receipts):
    reading = receipts.read(boxes(MARKET), codes=["https://ornek.com", invoice()])
    assert reading.total == 125050
    assert reading.is_total_certain
    assert reading.from_code
    assert reading.day == date(2026, 6, 17)


@pytest.mark.parametrize(
    ("value", "expected"), [("1000.00", 100000), ("1.000", 100), (99.9, 9990), ("1.000,00", 100000)]
)
def test_invoice_amount_formats(value, expected):
    assert parse_invoice_code(invoice(odenecek=value)).total == expected


@pytest.mark.parametrize(
    "text",
    ["", "merhaba", "[1, 2]", '{"a": 1}', "[" * 5000, invoice(parabirimi="USD"), "12"],
)
def test_other_codes_are_ignored(text):
    assert parse_invoice_code(text) is None


# ----------------------------------------------------------------------
# Çift kayıt
# ----------------------------------------------------------------------
def expense(amount, day, source):
    return Transaction(
        kind=TransactionKind.EXPENSE, amount=amount, date=day, category_id="market", source=source
    )


def test_find_similar_looks_further_back_for_bank_rows(repo, receipts):
    day = date(2026, 6, 18)
    repo.get_data().transactions = [
        expense(11840, day + timedelta(days=2), TransactionSource.IMPORT)
    ]
    assert receipts.find_similar(11840, day) is not None
    assert receipts.find_similar(11841, day) is None
    repo.get_data().transactions = [
        expense(11840, day + timedelta(days=2), TransactionSource.MANUAL)
    ]
    assert receipts.find_similar(11840, day) is None


def test_statement_row_matches_a_receipt_saved_two_days_earlier(repo):
    from parapusula.services.statement_reader import read_statement, suggest_mapping

    services = build_services(repo, lambda: TODAY)
    repo.get_data().transactions = [expense(11840, date(2026, 6, 16), TransactionSource.RECEIPT)]
    raw = "Tarih;Açıklama;Tutar\n18.06.2026;GUNES MARKET;-118,40\n".encode()
    statement = read_statement(raw, "ekstre.csv")
    rows = services.importer.preview(statement, suggest_mapping(statement.columns))
    assert rows[0].matched_id is not None
    assert not rows[0].will_import
