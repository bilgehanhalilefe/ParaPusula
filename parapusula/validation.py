"""Doğrulama yardımcıları.

İki düzeyde doğrulama yapılır:

1. Alan düzeyi (bu modülün ilk yarısı): modeller oluşturulurken tek bir
   alanın kurallara uyup uymadığı denetlenir (tutar > 0, açıklama ≤ 200 vb.).
2. Bütünlük düzeyi (``validate_app_data``): birden çok kaydı ilgilendiren
   kurallar denetlenir (işlemin kategorisi var mı, türleri uyumlu mu vb.).
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, TypeVar

from parapusula.config import MAX_AMOUNT_KURUS, MAX_NAME_LENGTH
from parapusula.exceptions import ValidationError
from parapusula.utils import clock
from parapusula.utils.dates import is_valid_month_key, parse_iso_date
from parapusula.utils.money import format_amount

if TYPE_CHECKING:
    from parapusula.app_data import AppData

EnumT = TypeVar("EnumT", bound=StrEnum)


def new_id() -> str:
    """Yeni bir uuid4 kimliği üretir."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """Şu anı saniye hassasiyetinde ISO 8601 metni olarak verir."""
    return clock.now().isoformat(timespec="seconds")


def validate_amount(amount: Any, field_name: str = "Tutar") -> int:
    """Kuruş cinsinden tutarı doğrular: tam sayı, sıfırdan büyük, üst sınırın altında.

    Raises:
        ValidationError: Kurallardan biri sağlanmazsa.
    """
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise ValidationError(f"{field_name} kuruş cinsinden tam sayı olmalı.")
    if amount <= 0:
        raise ValidationError(f"{field_name} sıfırdan büyük olmalı.")
    if amount > MAX_AMOUNT_KURUS:
        raise ValidationError(f"{field_name} en fazla {format_amount(MAX_AMOUNT_KURUS)} olabilir.")
    return amount


def validate_name(name: Any, field_name: str = "Ad", max_length: int = MAX_NAME_LENGTH) -> str:
    """Baştaki/sondaki boşlukları atılmış, boş olmayan ve uzunluk sınırını aşmayan ad döndürür."""
    text = str(name or "").strip()
    if not text:
        raise ValidationError(f"{field_name} boş olamaz.")
    if len(text) > max_length:
        raise ValidationError(f"{field_name} en fazla {max_length} karakter olabilir.")
    return text


def as_date(value: Any, field_name: str) -> date:
    """Tarih ya da ISO metnini ``date`` değerine çevirir."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return parse_iso_date(value)
    raise ValidationError(f"{field_name} geçerli bir tarih değil.")


def as_optional_date(value: Any, field_name: str) -> date | None:
    """Boş değerler için ``None``, diğerleri için ``as_date`` sonucunu verir."""
    return None if value in (None, "") else as_date(value, field_name)


def as_enum(enum_type: type[EnumT], value: Any, field_name: str) -> EnumT:
    """Metni ya da enum değerini verilen enum türüne çevirir."""
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ValidationError(f"{field_name} için '{value}' geçerli bir değer değil.") from exc


def ensure_not_future(day: date, field_name: str) -> date:
    """Tarihin bugünden sonra olmadığını denetler."""
    if day > clock.today():
        raise ValidationError(f"{field_name} ileri bir tarih olamaz.")
    return day


# ---------------------------------------------------------------------------
# Bütünlük doğrulaması
# ---------------------------------------------------------------------------
def _check_unique(ids: list[str], label: str) -> None:
    seen: set[str] = set()
    for item_id in ids:
        if item_id in seen:
            raise ValidationError(f"Aynı kimliğe sahip birden fazla {label} var: {item_id}")
        seen.add(item_id)


def validate_app_data(data: "AppData") -> None:
    """Verinin bütününün tutarlı olduğunu denetler.

    Denetimler: kimlikler benzersiz; işlemler, düzenli kurallar, bütçeler ve
    kategorilendirme kuralları var olan kategorilere bağlı; işlem türü ile
    kategori türü uyumlu; bütçe ayları ve tutarları geçerli.

    Raises:
        ValidationError: İlk bulunan tutarsızlıkta.
    """
    categories = data.category_map()
    _check_unique([category.id for category in data.categories], "kategori")
    _check_unique([tx.id for tx in data.transactions], "işlem")
    _check_unique([rule.id for rule in data.recurring_rules], "düzenli işlem")
    _check_unique([goal.id for goal in data.goals], "hedef")
    _check_unique([rule.id for rule in data.categorization_rules], "kategorilendirme kuralı")

    for transaction in data.transactions:
        category = categories.get(transaction.category_id)
        if category is None:
            raise ValidationError(
                f"'{transaction.description or transaction.id}' işleminin kategorisi bulunamadı."
            )
        if category.kind is not transaction.kind:
            raise ValidationError(
                f"'{transaction.description or transaction.id}' işleminin türü "
                f"'{category.name}' kategorisinin türüyle uyumlu değil."
            )

    for rule in data.recurring_rules:
        category = categories.get(rule.category_id)
        if category is None or category.kind is not rule.kind:
            raise ValidationError(f"'{rule.name}' düzenli işleminin kategorisi geçersiz.")

    for month, limits in data.budgets.items():
        if not is_valid_month_key(month):
            raise ValidationError(f"Bütçede geçersiz ay anahtarı: {month}")
        for category_id, limit in limits.items():
            if category_id not in categories:
                raise ValidationError(f"{month} bütçesinde bilinmeyen kategori: {category_id}")
            validate_amount(limit, "Bütçe limiti")

    for rule in data.categorization_rules:
        if rule.category_id not in categories:
            raise ValidationError(f"'{rule.keyword}' kuralının kategorisi bulunamadı.")
