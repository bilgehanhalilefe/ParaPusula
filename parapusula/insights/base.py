"""İçgörü veri sınıfı ve kural arayüzü."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from parapusula.insights.context import InsightContext


class Severity(StrEnum):
    """İçgörünün önem derecesi."""

    POSITIVE = "positive"
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"

    @property
    def label(self) -> str:
        """Arayüzde gösterilecek Türkçe ad."""
        return {
            "positive": "Olumlu",
            "info": "Bilgi",
            "warning": "Uyarı",
            "critical": "Kritik",
        }[self.value]

    @property
    def icon(self) -> str:
        """Arayüzde gösterilecek simge."""
        return {"positive": "✅", "info": "💡", "warning": "⚠️", "critical": "🚨"}[self.value]

    @property
    def rank(self) -> int:
        """Sıralamada kullanılan ağırlık (kritik en yüksek)."""
        return {"positive": 0, "info": 1, "warning": 2, "critical": 3}[self.value]


@dataclass(frozen=True)
class Insight:
    """Kullanıcıya gösterilecek tek bir içgörü.

    Attributes:
        id: Tekrarları elemek için kullanılan benzersiz anahtar
            (ör. "budget_exceeded:market").
        title: Kısa başlık.
        message: Doğal Türkçe açıklama.
        severity: Önem derecesi.
        priority: 0-100 arası öncelik; büyük olan önce gösterilir.
        category_id: İlgili kategori (varsa).
        value: İlgili sayısal değer (tutar ya da oran, varsa).
    """

    id: str
    title: str
    message: str
    severity: Severity
    priority: int
    category_id: str | None = None
    value: int | Decimal | None = None


class InsightRule(ABC):
    """Bütün içgörü kurallarının ortak arayüzü (Strategy deseni).

    Alt sınıflar ``rule_id`` ve ``description`` tanımlar ve ``evaluate``
    metodunu gerçekleştirir. Kurallar hesaplama yapmaz; gereken bütün
    özetler ``InsightContext`` içinde önceden hesaplanmış olarak gelir.
    """

    rule_id: ClassVar[str]
    description: ClassVar[str]

    @abstractmethod
    def evaluate(self, context: "InsightContext") -> list[Insight]:
        """Bağlamı değerlendirip sıfır ya da daha fazla içgörü döndürür."""
