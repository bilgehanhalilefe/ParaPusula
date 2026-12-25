"""Modellerde kullanılan sayımlar (enum).

Değerler JSON'a yazılan İngilizce anahtarlardır; ``label`` özelliği arayüzde
gösterilen Türkçe adı verir.
"""

from enum import StrEnum


class TransactionKind(StrEnum):
    """İşlem türü: gelir ya da gider. Tutarın yönünü bu alan belirler."""

    INCOME = "income"
    EXPENSE = "expense"

    @property
    def label(self) -> str:
        """Arayüzde gösterilecek Türkçe ad."""
        return "Gelir" if self is TransactionKind.INCOME else "Gider"


class PaymentMethod(StrEnum):
    """Ödeme yöntemi."""

    CASH = "cash"
    DEBIT_CARD = "debit_card"
    CREDIT_CARD = "credit_card"
    TRANSFER = "transfer"

    @property
    def label(self) -> str:
        """Arayüzde gösterilecek Türkçe ad."""
        labels = {
            "cash": "Nakit",
            "debit_card": "Banka kartı",
            "credit_card": "Kredi kartı",
            "transfer": "Havale/EFT",
        }
        return labels[self.value]


class TransactionSource(StrEnum):
    """İşlemin nereden geldiği."""

    MANUAL = "manual"
    RECURRING = "recurring"
    IMPORT = "import"
    RECEIPT = "receipt"

    @property
    def label(self) -> str:
        """Arayüzde gösterilecek Türkçe ad."""
        return {
            "manual": "Elle",
            "recurring": "Düzenli",
            "import": "İçe aktarma",
            "receipt": "Fiş",
        }[self.value]


class Frequency(StrEnum):
    """Düzenli işlemin sıklığı."""

    MONTHLY = "monthly"
    WEEKLY = "weekly"
    YEARLY = "yearly"

    @property
    def label(self) -> str:
        """Arayüzde gösterilecek Türkçe ad."""
        return {"monthly": "Aylık", "weekly": "Haftalık", "yearly": "Yıllık"}[self.value]
