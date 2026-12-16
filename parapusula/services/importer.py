"""Banka ekstresi içe aktarma: önizleme, mükerrer kontrolü ve kaydetme.

Mükerrer kontrolü:
    import_hash = sha256(tarih | tutar | normalize açıklama | tekrar sırası)

"Tekrar sırası", aynı dosyada birebir aynı (tarih, tutar, açıklama) satırlar
arasında satırın kaçıncı olduğudur (0, 1, 2...). Böylece:

* Aynı dosya tekrar yüklenirse bütün satırların özeti zaten kayıtlı olduğu
  için hepsi atlanır.
* Tek bir ekstrede aynı gün aynı tutarda iki otobüs bileti gibi birebir aynı
  iki satır varsa özetleri farklı olur (sıra 0 ve 1) ve ikisi de eklenir.
"""

import hashlib
import logging
from dataclasses import dataclass, replace
from datetime import date

from parapusula.config import MAX_DESCRIPTION_LENGTH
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

    @property
    def importable(self) -> bool:
        """Satır eklenebilir mi (hatasız ve mükerrer değil)."""
        return self.error is None and not self.is_duplicate


@dataclass(frozen=True)
class ImportResult:
    """İçe aktarmanın sonuç özeti."""

    added: int
    duplicates: int
    uncategorized: int
    errors: int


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
    for index, cells in enumerate(statement.rows, start=2):
        row = dict(zip(statement.columns, cells, strict=True))
        description = row[mapping.description_column].strip()[:MAX_DESCRIPTION_LENGTH]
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
        return build_preview(
            statement,
            mapping,
            categorizer,
            self._transactions.existing_import_hashes(),
            self._clock(),
        )

    @staticmethod
    def with_category(row: PreviewRow, category_id: str) -> PreviewRow:
        """Kullanıcının önizlemede düzelttiği kategoriyle satırın kopyasını verir."""
        if category_id == row.category_id:
            return row
        return replace(row, category_id=category_id, rule_id=None)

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
        for row in rows:
            if not row.importable:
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
        result = ImportResult(
            added=len(new_transactions),
            duplicates=duplicates,
            uncategorized=sum(1 for tx in new_transactions if tx.category_id in UNCATEGORIZED_IDS),
            errors=sum(1 for row in rows if row.error),
        )
        logger.info("Ekstre içe aktarıldı: %s", result)
        return result
