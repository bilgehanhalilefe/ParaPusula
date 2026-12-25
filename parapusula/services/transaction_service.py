"""İşlem servisi: ekleme, düzenleme, silme, listeleme ve dışa aktarma."""

import logging
from datetime import date

from parapusula.config import MIN_YEAR
from parapusula.enums import PaymentMethod, TransactionKind, TransactionSource
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import Transaction
from parapusula.services.csv_export import transactions_to_csv
from parapusula.services.transaction_filter import Totals, TransactionFilter, compute_totals
from parapusula.storage.base import Repository
from parapusula.validation import now_iso

logger = logging.getLogger(__name__)


class TransactionService:
    """İşlemlerle ilgili iş kuralları.

    Args:
        repo: Veri deposu (Dependency Injection).
    """

    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    # ------------------------------------------------------------------
    # Doğrulama
    # ------------------------------------------------------------------
    def _check_category(
        self, category_id: str, kind: TransactionKind, *, allow_archived: bool
    ) -> None:
        """Kategorinin var olduğunu, türünün uyduğunu ve (gerekirse) arşivde olmadığını denetler."""
        category = self._repo.get_data().category_map().get(category_id)
        if category is None:
            raise ValidationError("Seçilen kategori bulunamadı.")
        if category.kind is not kind:
            raise ValidationError(
                f"'{category.name}' bir {category.kind.label.lower()} kategorisi; "
                f"{kind.label.lower()} işleminde kullanılamaz."
            )
        if category.archived and not allow_archived:
            raise ValidationError(f"'{category.name}' kategorisi arşivlenmiş.")

    # ------------------------------------------------------------------
    # Yazma
    # ------------------------------------------------------------------
    @staticmethod
    def _check_day(day: date) -> None:
        """Yılı eksik ya da yanlış yazılmış tarihi (0206 gibi) reddeder."""
        if day.year < MIN_YEAR:
            raise ValidationError(f"Tarih {MIN_YEAR} yılından önce olamaz.")

    def add(
        self,
        *,
        kind: TransactionKind,
        amount: int,
        day: date,
        category_id: str,
        description: str = "",
        payment_method: PaymentMethod = PaymentMethod.DEBIT_CARD,
    ) -> Transaction:
        """Elle girilen yeni bir işlem ekler ve kaydeder.

        Raises:
            ValidationError: Alanlar ya da kategori geçersizse (hiçbir şey kaydedilmez).
        """
        self._check_category(category_id, kind, allow_archived=False)
        self._check_day(day)
        tx = Transaction(
            kind=kind,
            amount=amount,
            date=day,
            category_id=category_id,
            description=description,
            payment_method=payment_method,
            source=TransactionSource.MANUAL,
        )
        self._repo.get_data().transactions.append(tx)
        self._repo.save()
        logger.info("İşlem eklendi: %s (%s kuruş)", tx.id, tx.amount)
        return tx

    def add_many(self, transactions: list[Transaction]) -> int:
        """Hazırlanmış işlemleri (içe aktarma, düzenli işlemler) tek kayıtta ekler.

        Arşivlenmiş kategoriler burada kabul edilir; çünkü geçmişe ait
        işlemler arşivlenmiş bir kategoriye ait olabilir.

        Returns:
            Eklenen işlem sayısı.
        """
        for tx in transactions:
            self._check_category(tx.category_id, tx.kind, allow_archived=True)
        if transactions:
            self._repo.get_data().transactions.extend(transactions)
            self._repo.save()
        return len(transactions)

    def update(
        self,
        transaction_id: str,
        *,
        kind: TransactionKind,
        amount: int,
        day: date,
        category_id: str,
        description: str,
        payment_method: PaymentMethod,
    ) -> Transaction:
        """İşlemi günceller. Kaynağı, düzenli kural bağlantısı ve oluşturulma zamanı korunur.

        Raises:
            NotFoundError: İşlem yoksa.
            ValidationError: Yeni değerler geçersizse (eski işlem olduğu gibi kalır).
        """
        current = self.get(transaction_id)
        # Arşivlenmiş bir kategori ancak işlem zaten o kategorideyse korunabilir.
        self._check_category(category_id, kind, allow_archived=category_id == current.category_id)
        if day != current.date:
            self._check_day(day)
        updated = Transaction(
            id=current.id,
            kind=kind,
            amount=amount,
            date=day,
            category_id=category_id,
            description=description,
            payment_method=payment_method,
            source=current.source,
            recurring_rule_id=current.recurring_rule_id,
            import_hash=current.import_hash,
            created_at=current.created_at,
            updated_at=now_iso(),
        )
        transactions = self._repo.get_data().transactions
        position = next(i for i, tx in enumerate(transactions) if tx is current)
        transactions[position] = updated
        self._repo.save()
        return updated

    def delete(self, transaction_id: str) -> None:
        """İşlemi siler.

        Raises:
            NotFoundError: İşlem yoksa.
        """
        tx = self.get(transaction_id)
        self._repo.get_data().transactions.remove(tx)
        self._repo.save()
        logger.info("İşlem silindi: %s", transaction_id)

    # ------------------------------------------------------------------
    # Okuma
    # ------------------------------------------------------------------
    def get(self, transaction_id: str) -> Transaction:
        """Kimliği verilen işlemi döndürür.

        Raises:
            NotFoundError: İşlem yoksa.
        """
        for tx in self._repo.get_data().transactions:
            if tx.id == transaction_id:
                return tx
        raise NotFoundError("İşlem bulunamadı; silinmiş olabilir.")

    def list_transactions(self, criteria: TransactionFilter | None = None) -> list[Transaction]:
        """İşlemleri yeniden eskiye sıralı listeler; isteğe bağlı olarak süzer."""
        items = self._repo.get_data().transactions
        if criteria is not None:
            items = [tx for tx in items if criteria.matches(tx)]
        return sorted(items, key=lambda tx: (tx.date, tx.created_at), reverse=True)

    def all_transactions(self) -> list[Transaction]:
        """Bütün işlemleri (sırasız, kopya liste) verir."""
        return list(self._repo.get_data().transactions)

    def recent(self, count: int) -> list[Transaction]:
        """En yeni ``count`` işlemi verir."""
        return self.list_transactions()[:count]

    def totals(self, transactions: list[Transaction]) -> Totals:
        """İşlem listesinin gelir/gider/net toplamlarını verir."""
        return compute_totals(transactions)

    def existing_import_hashes(self) -> set[str]:
        """Daha önce içe aktarılmış işlemlerin özet (hash) değerlerini verir."""
        return {tx.import_hash for tx in self._repo.get_data().transactions if tx.import_hash}

    def export_csv(self, transactions: list[Transaction]) -> bytes:
        """İşlemleri Türkçe Excel uyumlu CSV olarak verir."""
        return transactions_to_csv(transactions, self._repo.get_data().category_map())
