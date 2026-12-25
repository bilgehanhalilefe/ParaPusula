"""Banka ekstresi içe aktarma: önizleme, mükerrer kontrolü ve kaydetme.

Mükerrer kontrolü:
    import_hash = sha256(tarih | tutar | normalize açıklama | tekrar sırası)

"Tekrar sırası", aynı dosyada birebir aynı (tarih, tutar, açıklama) satırlar
arasında satırın kaçıncı olduğudur (0, 1, 2...). Böylece:

* Aynı dosya tekrar yüklenirse bütün satırların özeti zaten kayıtlı olduğu
  için hepsi atlanır.
* Tek bir ekstrede aynı gün aynı tutarda iki otobüs bileti gibi birebir aynı
  iki satır varsa özetleri farklı olur (sıra 0 ve 1) ve ikisi de eklenir.

Uygulamada zaten olan kayıtlar: Yurt ücreti hem düzenli ödeme kuralından hem
ekstreden gelebilir. Tür ve tutarı aynı, tarihi yakın bir kayıt varsa satır
"zaten var" sayılır ve varsayılan olarak eklenmez; kullanıcı önizlemede yine de
ekleyebilir. Eklenmeyen satırın özeti var olan kayda yazılır, böylece aynı
ekstre bir daha yüklendiğinde satır doğrudan mükerrer görünür.
"""

import hashlib
import logging
from dataclasses import dataclass, replace
from datetime import date

from parapusula.config import IMPORT_MATCH_DAYS, MANUAL_MATCH_DAYS, MAX_DESCRIPTION_LENGTH
from parapusula.defaults import OTHER_EXPENSE_CATEGORY_ID, OTHER_INCOME_CATEGORY_ID
from parapusula.enums import PaymentMethod, TransactionKind, TransactionSource
from parapusula.exceptions import ParaPusulaError, ValidationError
from parapusula.models import Transaction
from parapusula.services.categorization import Categorizer
from parapusula.services.common import Clock, system_clock
from parapusula.services.statement_reader import (
    ColumnMapping,
    RawStatement,
    parse_signed_amount,
    parse_statement_date,
)
from parapusula.services.transaction_service import TransactionService
from parapusula.storage.base import Repository
from parapusula.utils.text import normalize_for_match

logger = logging.getLogger(__name__)

UNCATEGORIZED_IDS = frozenset({OTHER_EXPENSE_CATEGORY_ID, OTHER_INCOME_CATEGORY_ID})


@dataclass(frozen=True)
class PreviewRow:
    """Önizleme tablosundaki bir satır.

    Hatalı satırlarda ``error`` doludur ve tarih/tutar alanları boş olabilir.
    """

    row_number: int
    date: date | None
    description: str
    amount: int
    kind: TransactionKind | None
    category_id: str | None
    rule_id: str | None
    import_hash: str | None
    is_duplicate: bool
    error: str | None = None
    matched_id: str | None = None
    matched_name: str | None = None
    selected: bool = True

    @property
    def importable(self) -> bool:
        """Satır eklenebilir mi (hatasız ve mükerrer değil)."""
        return self.error is None and not self.is_duplicate

    @property
    def will_import(self) -> bool:
        """Kaydedildiğinde bu satır yeni bir işlem olarak eklenecek mi."""
        return self.importable and self.selected


@dataclass(frozen=True)
class ImportResult:
    """İçe aktarmanın sonuç özeti."""

    added: int
    duplicates: int
    uncategorized: int
    errors: int
    matched: int = 0


def compute_import_hash(day: date, signed_amount: int, description: str, occurrence: int) -> str:
    """İşlemin içe aktarma özetini (sha256) hesaplar."""
    key = f"{day.isoformat()}|{signed_amount}|{normalize_for_match(description)}|{occurrence}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _error_row(row_number: int, description: str, message: str) -> PreviewRow:
    return PreviewRow(row_number, None, description, 0, None, None, None, None, False, message)


def build_preview(
    statement: RawStatement,
    mapping: ColumnMapping,
    categorizer: Categorizer,
    existing_hashes: set[str],
    today: date,
) -> list[PreviewRow]:
    """Ham tabloyu eşlemeye göre ayrıştırır, kategorilendirir ve mükerrerleri işaretler."""
    mapping.validate(statement.columns)
    occurrences: dict[tuple[date, int, str], int] = {}
    preview: list[PreviewRow] = []
    for index, cells in enumerate(statement.rows, start=statement.first_row_number):
        row = dict(zip(statement.columns, cells, strict=True))
        # Excel hücresindeki satır sonları tek boşluğa iner.
        description = " ".join(row[mapping.description_column].split())[:MAX_DESCRIPTION_LENGTH]
        try:
            day = parse_statement_date(row[mapping.date_column], mapping.date_format)
            signed = parse_signed_amount(row, mapping)
            if day > today:
                raise ValidationError("İleri tarihli satır.")
        except ParaPusulaError as exc:
            preview.append(_error_row(index, description, exc.user_message))
            continue
        key = (day, signed, normalize_for_match(description))
        occurrence = occurrences.get(key, 0)
        occurrences[key] = occurrence + 1
        digest = compute_import_hash(day, signed, description, occurrence)
        kind = TransactionKind.INCOME if signed > 0 else TransactionKind.EXPENSE
        match = categorizer.categorize(description, kind)
        preview.append(
            PreviewRow(
                row_number=index,
                date=day,
                description=description,
                amount=abs(signed),
                kind=kind,
                category_id=match.category_id,
                rule_id=match.rule_id,
                import_hash=digest,
                is_duplicate=digest in existing_hashes,
            )
        )
    return preview


def match_existing(rows: list[PreviewRow], transactions: list[Transaction]) -> list[PreviewRow]:
    """Uygulamada elle, fişle ya da düzenli ödemeyle zaten kayıtlı satırları işaretler.

    Eşleşme bire birdir: elle girilmiş tek bir otobüs bileti, ekstredeki aynı
    tutarlı iki biletten yalnızca birini karşılar. En yakın tarihli çift önce eşleşir.
    """
    tolerance = {
        TransactionSource.RECURRING: IMPORT_MATCH_DAYS,
        TransactionSource.MANUAL: MANUAL_MATCH_DAYS,
        # Kart harcaması ekstreye birkaç gün sonra düşebilir.
        TransactionSource.RECEIPT: IMPORT_MATCH_DAYS,
    }
    pairs = sorted(
        (
            (abs((tx.date - row.date).days), index, position)
            for index, row in enumerate(rows)
            if row.importable and row.date is not None
            for position, tx in enumerate(transactions)
            if tx.source in tolerance
            and tx.import_hash is None
            and tx.kind is row.kind
            and tx.amount == row.amount
            and abs((tx.date - row.date).days) <= tolerance[tx.source]
        ),
    )
    result = list(rows)
    used_rows: set[int] = set()
    used_transactions: set[int] = set()
    for _, index, position in pairs:
        if index in used_rows or position in used_transactions:
            continue
        used_rows.add(index)
        used_transactions.add(position)
        tx = transactions[position]
        result[index] = replace(
            rows[index],
            matched_id=tx.id,
            matched_name=tx.description or tx.source.label,
            selected=False,
        )
    return result


class ImportService:
    """Ekstre içe aktarma servisi.

    Args:
        repo: Veri deposu.
        transactions: İşlem servisi (Dependency Injection).
        clock: "Bugün"ü veren fonksiyon.
    """

    def __init__(
        self, repo: Repository, transactions: TransactionService, clock: Clock = system_clock
    ) -> None:
        self._repo = repo
        self._transactions = transactions
        self._clock = clock

    def preview(self, statement: RawStatement, mapping: ColumnMapping) -> list[PreviewRow]:
        """Önizleme satırlarını üretir."""
        data = self._repo.get_data()
        categorizer = Categorizer(data.categorization_rules, data.category_map())
        rows = build_preview(
            statement,
            mapping,
            categorizer,
            self._transactions.existing_import_hashes(),
            self._clock(),
        )
        return match_existing(rows, data.transactions)

    @staticmethod
    def with_category(row: PreviewRow, category_id: str) -> PreviewRow:
        """Kullanıcının önizlemede düzelttiği kategoriyle satırın kopyasını verir."""
        if category_id == row.category_id:
            return row
        return replace(row, category_id=category_id, rule_id=None)

    @staticmethod
    def with_selection(row: PreviewRow, selected: bool) -> PreviewRow:
        """Kullanıcının önizlemedeki "Ekle" seçimiyle satırın kopyasını verir."""
        return replace(row, selected=selected)

    def commit(self, rows: list[PreviewRow]) -> ImportResult:
        """Eklenebilir satırları tek kayıtta işlem olarak ekler.

        Mükerrer kontrolü kaydetme anında bir kez daha yapılır (önizleme ile
        kaydetme arasında aynı dosya başka bir sekmede eklenmiş olabilir).

        Raises:
            ValidationError: Bir satırın kategorisi türüyle uyumsuzsa (hiçbir şey eklenmez).
        """
        existing = self._transactions.existing_import_hashes()
        new_transactions: list[Transaction] = []
        duplicates = sum(1 for row in rows if row.is_duplicate)
        matched = 0
        by_id = {tx.id: tx for tx in self._repo.get_data().transactions}
        for row in rows:
            if not row.importable:
                continue
            if not row.selected:
                known = by_id.get(row.matched_id or "")
                if known is not None and known.import_hash is None:
                    known.import_hash = row.import_hash
                    matched += 1
                continue
            if row.import_hash in existing:
                duplicates += 1
                continue
            new_transactions.append(
                Transaction(
                    kind=row.kind or TransactionKind.EXPENSE,
                    amount=row.amount,
                    date=row.date or self._clock(),
                    category_id=row.category_id or OTHER_EXPENSE_CATEGORY_ID,
                    description=row.description,
                    payment_method=PaymentMethod.DEBIT_CARD,
                    source=TransactionSource.IMPORT,
                    import_hash=row.import_hash,
                )
            )
        self._transactions.add_many(new_transactions)
        if matched and not new_transactions:
            self._repo.save()
        result = ImportResult(
            added=len(new_transactions),
            duplicates=duplicates,
            uncategorized=sum(1 for tx in new_transactions if tx.category_id in UNCATEGORIZED_IDS),
            errors=sum(1 for row in rows if row.error),
            matched=matched,
        )
        logger.info("Ekstre içe aktarıldı: %s", result)
        return result
