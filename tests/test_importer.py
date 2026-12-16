"""İçe aktarma testleri: kodlama/ayırıcı algılama, Türkçe tutarlar, borç/alacak,
mükerrer kontrolü ve kural önceliği."""

import io
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from parapusula.config import SAMPLE_DATA_DIR
from parapusula.defaults import default_app_data, suggested_categorization_rules
from parapusula.enums import TransactionKind, TransactionSource
from parapusula.exceptions import DataImportError, NotFoundError, ValidationError
from parapusula.models import CategorizationRule
from parapusula.services.categorization import CategorizationRuleService, Categorizer
from parapusula.services.csv_reading import detect_delimiter, detect_encoding, read_csv_rows
from parapusula.services.importer import ImportService, compute_import_hash
from parapusula.services.statement_reader import (
    ColumnMapping,
    DateFormat,
    parse_signed_amount,
    parse_statement_date,
    read_statement,
    suggest_mapping,
)
from parapusula.services.transaction_service import TransactionService
from parapusula.storage.memory_repository import MemoryRepository

TODAY = date(2026, 12, 17)
SAMPLE = SAMPLE_DATA_DIR / "ornek_ekstre.csv"
MAPPING = ColumnMapping(date_column="Tarih", description_column="Açıklama", amount_column="Tutar")


def _service(
    rules: list[CategorizationRule] | None = None,
) -> tuple[ImportService, MemoryRepository]:
    data = default_app_data()
    data.categorization_rules = suggested_categorization_rules() if rules is None else rules
    repo = MemoryRepository(data)
    return ImportService(repo, TransactionService(repo), clock=lambda: TODAY), repo


# ---------------------------------------------------------------------------
# Kodlama ve ayırıcı
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Açıklama;Tutar".encode("utf-8-sig"), "utf-8-sig"),
        ("Açıklama;Tutar".encode(), "utf-8"),
        ("Açıklama;€ Tutar".encode("cp1254"), "cp1254"),
        ("Açıklama;Tutar".encode("iso-8859-9"), "iso-8859-9"),
    ],
)
def test_detect_encoding(raw: bytes, expected: str) -> None:
    assert detect_encoding(raw) == expected


def test_turkish_characters_survive_every_encoding() -> None:
    text = "Tarih;Açıklama;Tutar\n01.11.2026;ŞİŞLİ ÇİĞKÖFTE ĞÜÖ;-45,00\n"
    for encoding in ("utf-8", "utf-8-sig", "cp1254", "iso-8859-9"):
        rows, _, delimiter = read_csv_rows(text.encode(encoding))
        assert rows[1][1] == "ŞİŞLİ ÇİĞKÖFTE ĞÜÖ"
        assert delimiter == ";"


def test_detect_delimiter() -> None:
    assert detect_delimiter("a;b\n1;2,5\n") == ";"
    assert detect_delimiter('a,b\n1,"2,5"\n') == ","
    assert detect_delimiter('tarih,aciklama\n01.01.2026,"x;y"\n') == ","
    with pytest.raises(DataImportError):
        detect_delimiter("\n  \n")


# ---------------------------------------------------------------------------
# Okuma ve eşleme
# ---------------------------------------------------------------------------
def test_read_sample_statement_and_suggest_mapping() -> None:
    statement = read_statement(SAMPLE.read_bytes(), "ornek_ekstre.csv")
    assert statement.columns == ["Tarih", "Açıklama", "Tutar", "Bakiye"]
    assert len(statement.rows) == 40
    assert statement.delimiter == ";"
    mapping = suggest_mapping(statement.columns)
    assert mapping is not None
    assert (mapping.date_column, mapping.description_column, mapping.amount_column) == (
        "Tarih",
        "Açıklama",
        "Tutar",
    )
    assert suggest_mapping(["X", "Y"]) is None


def test_read_statement_errors() -> None:
    with pytest.raises(DataImportError, match="csv"):
        read_statement(b"x", "ekstre.pdf")
    with pytest.raises(DataImportError, match="veri yok"):
        read_statement(b"Tarih;Tutar\n", "e.csv")
    with pytest.raises(DataImportError, match="Excel"):
        read_statement(b"bozuk", "e.xlsx")


def test_read_xlsx_with_numbers_and_dates() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["İşlem Tarihi", "Açıklama", "Borç", "Alacak"])
    sheet.append([datetime(2026, 11, 3), "POS MİGROS", 1234.5, None])
    sheet.append([datetime(2026, 11, 4), "KYK BURS", None, 3000])
    sheet.append([None, None, None, None])
    buffer = io.BytesIO()
    workbook.save(buffer)

    statement = read_statement(buffer.getvalue(), "ekstre.xlsx")
    assert statement.rows[0] == ["2026-11-03", "POS MİGROS", "1234,50", ""]
    assert len(statement.rows) == 2
    mapping = suggest_mapping(statement.columns)
    assert mapping is not None
    assert (mapping.debit_column, mapping.credit_column) == ("Borç", "Alacak")

    service, _ = _service()
    preview = service.preview(statement, mapping)
    assert [(row.kind, row.amount, row.category_id) for row in preview] == [
        (TransactionKind.EXPENSE, 123450, "market"),
        (TransactionKind.INCOME, 300000, "burs_kyk"),
    ]


def test_mapping_validation() -> None:
    with pytest.raises(DataImportError, match="Tutar"):
        ColumnMapping("Tarih", "Açıklama").validate(["Tarih", "Açıklama"])
    with pytest.raises(DataImportError, match="yok"):
        ColumnMapping("Tarih", "Açıklama", amount_column="Miktar").validate(["Tarih", "Açıklama"])


@pytest.mark.parametrize(
    ("text", "fmt", "expected"),
    [
        ("03.11.2026", DateFormat.DMY_DOT, date(2026, 11, 3)),
        ("03/11/2026", DateFormat.DMY_SLASH, date(2026, 11, 3)),
        ("2026-11-03", DateFormat.ISO, date(2026, 11, 3)),
        ("2026-11-03", DateFormat.DMY_DOT, date(2026, 11, 3)),
    ],
)
def test_parse_statement_date(text: str, fmt: DateFormat, expected: date) -> None:
    assert parse_statement_date(text, fmt) == expected


def test_parse_statement_date_error() -> None:
    with pytest.raises(ValidationError, match="gg/aa/yyyy"):
        parse_statement_date("11.03.2026", DateFormat.DMY_SLASH)
    assert DateFormat.ISO.label == "yyyy-aa-gg"


def test_parse_signed_amount_variants() -> None:
    single = ColumnMapping("T", "A", amount_column="Tutar")
    assert parse_signed_amount({"Tutar": "-1.234,56"}, single) == -123456
    assert parse_signed_amount({"Tutar": "3.000,00"}, single) == 300000
    inverted = ColumnMapping("T", "A", amount_column="Tutar", invert_sign=True)
    assert parse_signed_amount({"Tutar": "45,90"}, inverted) == -4590

    split = ColumnMapping("T", "A", debit_column="Borç", credit_column="Alacak")
    assert parse_signed_amount({"Borç": "1.250,00", "Alacak": ""}, split) == -125000
    assert parse_signed_amount({"Borç": "", "Alacak": "500"}, split) == 50000
    assert parse_signed_amount({"Borç": "-75,5", "Alacak": ""}, split) == -7550
    with pytest.raises(ValidationError):
        parse_signed_amount({"Borç": "", "Alacak": ""}, split)
    with pytest.raises(ValidationError):
        parse_signed_amount({"Tutar": "on lira"}, single)


# ---------------------------------------------------------------------------
# Kategorilendirme
# ---------------------------------------------------------------------------
def test_rule_priority_and_turkish_normalization() -> None:
    data = default_app_data()
    rules = [
        CategorizationRule("getir", "market", 5, id="r1"),
        CategorizationRule("getir yemek", "yemek_kafe", 20, id="r2"),
        CategorizationRule("MİGROS", "market", 10, id="r3"),
        CategorizationRule("burs", "burs_kyk", 10, id="r4"),
        CategorizationRule("kahve", "yemek_kafe", 10, id="r5"),
        CategorizationRule("kahve dünyası", "eglence", 10, id="r6"),
        CategorizationRule("yok", "silinmis_kategori", 99, id="r7"),
    ]
    categorizer = Categorizer(rules, data.category_map())
    expense = TransactionKind.EXPENSE
    assert categorizer.categorize("GETIR YEMEK SIPARIS", expense).category_id == "yemek_kafe"
    assert categorizer.categorize("GETIR BUYUK", expense).category_id == "market"
    assert categorizer.categorize("pos mıgros kadıköy", expense).rule_id == "r3"
    # Eşit öncelikte daha uzun anahtar kelime kazanır.
    assert categorizer.categorize("KAHVE DUNYASI", expense).category_id == "eglence"
    # Gider kuralı gelir işlemine, gelir kuralı gider işlemine uygulanmaz.
    assert categorizer.categorize("POS BURSA KEBAP", expense).category_id == "diger"
    unmatched = categorizer.categorize("POS YILDIZ BUFE", TransactionKind.INCOME)
    assert unmatched.category_id == "diger_gelir"
    assert not unmatched.matched


def test_categorization_rule_service() -> None:
    repo = MemoryRepository()
    service = CategorizationRuleService(repo)
    rule = service.add("Migros", "market", 10)
    service.add("a101", "market", 30)
    assert [r.keyword for r in service.list_rules()] == ["a101", "Migros"]
    with pytest.raises(ValidationError, match="zaten"):
        service.add("MİGROS", "market")
    with pytest.raises(ValidationError, match="bulunamadı"):
        service.add("x", "yok")
    updated = service.update(rule.id, "migros jet", "market", 15)
    assert service.get(rule.id) == updated
    assert service.categorizer().categorize("MIGROS JET", TransactionKind.EXPENSE).matched
    service.delete(rule.id)
    with pytest.raises(NotFoundError):
        service.get(rule.id)


# ---------------------------------------------------------------------------
# Önizleme, mükerrerler ve kaydetme
# ---------------------------------------------------------------------------
def test_full_import_of_sample_statement() -> None:
    service, repo = _service()
    statement = read_statement(SAMPLE.read_bytes(), "ornek_ekstre.csv")
    preview = service.preview(statement, MAPPING)
    assert len(preview) == 40
    assert all(row.error is None for row in preview)

    by_description = {row.description: row for row in preview}
    assert by_description["GETIR YEMEK"].category_id == "yemek_kafe"
    assert by_description["KYK BURS ODEMESI KREDİ VE YURTLAR"].kind is TransactionKind.INCOME
    assert by_description["POS YILDIZ BUFE"].category_id == "diger"

    result = service.commit(preview)
    assert result.added == 40
    assert result.duplicates == 0
    # Yurt aidatı, büfe, fotokopi ve arkadaştan gelen havale hiçbir kurala uymuyor.
    assert result.uncategorized == 4
    transactions = repo.get_data().transactions
    assert all(tx.source is TransactionSource.IMPORT for tx in transactions)
    # Aynı gün aynı tutarda iki otobüs bileti: ikisi de eklenir.
    buses = [tx for tx in transactions if tx.description == "IETT OTOBUS"]
    assert len(buses) == 3

    # Aynı dosya tekrar yüklenirse bütün satırlar atlanır.
    again = service.preview(statement, MAPPING)
    assert all(row.is_duplicate for row in again)
    second = service.commit(again)
    assert (second.added, second.duplicates) == (0, 40)
    assert len(repo.get_data().transactions) == 40


def test_identical_rows_get_different_hashes() -> None:
    first = compute_import_hash(date(2026, 11, 9), -2700, "IETT OTOBUS", 0)
    second = compute_import_hash(date(2026, 11, 9), -2700, "iett  otobüs", 1)
    assert first != second
    assert first == compute_import_hash(date(2026, 11, 9), -2700, "İETT OTOBÜS", 0)


def test_preview_marks_bad_rows_and_future_dates() -> None:
    service, _ = _service()
    raw = (
        "Tarih;Açıklama;Tutar\n"
        "01.11.2026;POS MIGROS;-10,00\n"
        "32.11.2026;HATALI TARIH;-5,00\n"
        "02.11.2026;HATALI TUTAR;on lira\n"
        "01.01.2027;GELECEK;-5,00\n"
        "03.11.2026;SIFIR;0,00\n"
    ).encode()
    preview = service.preview(read_statement(raw, "e.csv"), MAPPING)
    assert [row.error is None for row in preview] == [True, False, False, False, False]
    assert "İleri" in (preview[3].error or "")
    result = service.commit(preview)
    assert (result.added, result.errors) == (1, 4)


def test_user_corrections_are_used_on_commit() -> None:
    service, repo = _service(rules=[])
    raw = "Tarih;Açıklama;Tutar\n01.11.2026;YURT AIDATI;-2.500,00\n".encode()
    preview = service.preview(read_statement(raw, "e.csv"), MAPPING)
    corrected = [ImportService.with_category(preview[0], "kira_yurt")]
    assert corrected[0].rule_id is None
    assert ImportService.with_category(corrected[0], "kira_yurt") is corrected[0]
    result = service.commit(corrected)
    assert result.uncategorized == 0
    assert repo.get_data().transactions[0].category_id == "kira_yurt"

    # Düzeltmeden kural oluştur: bir sonraki ekstrede otomatik eşleşir.
    CategorizationRuleService(repo).add("yurt aidati", "kira_yurt", 20)
    raw_next = "Tarih;Açıklama;Tutar\n01.12.2026;YURT AİDATI;-2.500,00\n".encode()
    nxt = service.preview(read_statement(raw_next, "e.csv"), MAPPING)
    assert nxt[0].category_id == "kira_yurt"


def test_commit_rejects_wrong_category_kind() -> None:
    service, repo = _service(rules=[])
    raw = "Tarih;Açıklama;Tutar\n01.11.2026;X;-10,00\n".encode()
    preview = service.preview(read_statement(raw, "e.csv"), MAPPING)
    with pytest.raises(ValidationError):
        service.commit([ImportService.with_category(preview[0], "burs_kyk")])
    assert repo.get_data().transactions == []
