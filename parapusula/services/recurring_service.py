"""Düzenli işlem servisi: kurallar, vadesi gelen işlemlerin üretimi ve sabit gider yükü.

İdempotentlik: ``generate_due`` kaç kez çağrılırsa çağrılsın aynı işlem iki
kez oluşmaz. Her kural en son hangi tarihe kadar üretildiğini
``last_generated`` alanında tutar; üretim bu tarihten sonraki günden başlar.
Ek bir güvenlik olarak aynı kural ve aynı tarihli bir işlem zaten varsa
yeniden üretilmez.

Durdurulup yeniden açılan kural, durduğu dönem için geriye dönük işlem
üretmez. Ekstreden gelmiş bir işlem zaten bu ödemeyse yenisi oluşturulmaz,
var olan işlem kurala bağlanır.
"""

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd

from parapusula.config import IMPORT_MATCH_DAYS, MAX_RECURRING_PAST_YEARS
from parapusula.enums import Frequency, PaymentMethod, TransactionKind, TransactionSource
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import RecurringRule, Transaction
from parapusula.services.analysis import average_monthly_income
from parapusula.services.common import Clock, system_clock
from parapusula.services.frames import transactions_to_frame
from parapusula.services.schedule import monthly_equivalent, occurrences
from parapusula.storage.base import Repository
from parapusula.utils.dates import month_key
from parapusula.utils.money import round_to_kurus, safe_ratio

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UpcomingPayment:
    """Önümüzdeki günlerde vadesi gelecek bir düzenli işlem."""

    day: date
    rule: RecurringRule


@dataclass(frozen=True)
class FixedCostLoad:
    """Aktif düzenli giderlerin aylık toplamı ve ortalama gelire oranı."""

    monthly_total: int
    average_income: int

    @property
    def ratio(self) -> Decimal | None:
        """Sabit gider / ortalama gelir; gelir yoksa ``None``."""
        return safe_ratio(self.monthly_total, self.average_income)


class RecurringService:
    """Düzenli işlemlerle ilgili iş kuralları.

    Args:
        repo: Veri deposu.
        clock: "Bugün"ü veren fonksiyon (testlerde sabitlenir).
    """

    def __init__(self, repo: Repository, clock: Clock = system_clock) -> None:
        self._repo = repo
        self._clock = clock

    # ------------------------------------------------------------------
    # Kural yönetimi
    # ------------------------------------------------------------------
    def list_rules(self) -> list[RecurringRule]:
        """Kuralları ada göre sıralı verir."""
        return sorted(self._repo.get_data().recurring_rules, key=lambda rule: rule.name.lower())

    def get(self, rule_id: str) -> RecurringRule:
        """Kimliği verilen kuralı döndürür.

        Raises:
            NotFoundError: Kural yoksa.
        """
        for rule in self._repo.get_data().recurring_rules:
            if rule.id == rule_id:
                return rule
        raise NotFoundError("Düzenli işlem bulunamadı.")

    def _check_category(self, category_id: str, kind: TransactionKind) -> None:
        category = self._repo.get_data().category_map().get(category_id)
        if category is None or category.kind is not kind:
            raise ValidationError("Düzenli işlemin kategorisi, türüyle uyumlu olmalı.")

    def _check_start(self, start_date: date) -> None:
        """Çok eski başlangıcı reddeder: yanlış yazılmış bir yıl binlerce kayıt üretirdi."""
        if self._clock() - start_date > timedelta(days=366 * MAX_RECURRING_PAST_YEARS):
            raise ValidationError(
                f"Başlangıç en fazla {MAX_RECURRING_PAST_YEARS} yıl öncesi olabilir. "
                "Yılı kontrol et."
            )

    def add(
        self,
        *,
        name: str,
        kind: TransactionKind,
        amount: int,
        category_id: str,
        frequency: Frequency,
        day: int,
        start_date: date,
        end_date: date | None = None,
        payment_method: PaymentMethod = PaymentMethod.DEBIT_CARD,
        active: bool = True,
    ) -> RecurringRule:
        """Yeni düzenli işlem kuralı ekler."""
        self._check_category(category_id, kind)
        self._check_start(start_date)
        rule = RecurringRule(
            name=name,
            kind=kind,
            amount=amount,
            category_id=category_id,
            frequency=frequency,
            day=day,
            start_date=start_date,
            end_date=end_date,
            active=active,
            payment_method=payment_method,
        )
        self._repo.get_data().recurring_rules.append(rule)
        self._repo.save()
        return rule

    def update(self, rule_id: str, **changes: object) -> RecurringRule:
        """Kuralı günceller. ``last_generated`` korunur; böylece geçmiş yeniden üretilmez.

        Args:
            rule_id: Kural kimliği.
            **changes: Değişecek alanlar (name, kind, amount, category_id,
                frequency, day, start_date, end_date, active, payment_method).
        """
        allowed = {
            "name",
            "kind",
            "amount",
            "category_id",
            "frequency",
            "day",
            "start_date",
            "end_date",
            "active",
            "payment_method",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise ValidationError(f"Bilinmeyen alan: {', '.join(sorted(unknown))}")
        current = self.get(rule_id)
        merged = {**current.to_dict(), **changes, "id": current.id}
        updated = RecurringRule(**{key: merged[key] for key in merged})
        self._check_category(updated.category_id, updated.kind)
        if updated.start_date != current.start_date:
            self._check_start(updated.start_date)
        if updated.active and not current.active:
            # Durdurulduğu dönemin ödemeleri yapılmadı; üretim bugünden devam eder.
            yesterday = self._clock() - timedelta(days=1)
            updated.last_generated = max(updated.last_generated or yesterday, yesterday)
        rules = self._repo.get_data().recurring_rules
        rules[rules.index(current)] = updated
        self._repo.save()
        return updated

    def delete(self, rule_id: str) -> None:
        """Kuralı siler. Daha önce üretilmiş işlemler silinmez, geçmişte kalır."""
        rule = self.get(rule_id)
        self._repo.get_data().recurring_rules.remove(rule)
        for tx in self._repo.get_data().transactions:
            if tx.recurring_rule_id == rule_id:
                tx.recurring_rule_id = None
        self._repo.save()

    # ------------------------------------------------------------------
    # Üretim
    # ------------------------------------------------------------------
    def generate_due(self, today: date | None = None) -> list[Transaction]:
        """Bugüne kadar vadesi gelmiş ve henüz üretilmemiş işlemleri oluşturur.

        Returns:
            Oluşturulan işlemler (hiç yoksa boş liste; bu durumda kayıt yapılmaz).
        """
        today = today or self._clock()
        data = self._repo.get_data()
        existing = {
            (tx.recurring_rule_id, tx.date) for tx in data.transactions if tx.recurring_rule_id
        }
        created: list[Transaction] = []
        unlinked = [
            tx
            for tx in data.transactions
            if tx.source is TransactionSource.IMPORT and tx.recurring_rule_id is None
        ]
        changed = False
        for rule in data.recurring_rules:
            if not rule.active:
                continue
            start = (
                rule.last_generated + timedelta(days=1) if rule.last_generated else rule.start_date
            )
            for day in occurrences(rule, start, today):
                imported = _matching_import(rule, day, unlinked)
                if (rule.id, day) in existing:
                    pass
                elif imported is not None:
                    imported.recurring_rule_id = rule.id
                    unlinked.remove(imported)
                else:
                    created.append(self._build_transaction(rule, day))
                rule.last_generated = day
                changed = True
        if changed:
            data.transactions.extend(created)
            self._repo.save()
            logger.info("%d düzenli işlem üretildi.", len(created))
        return created

    @staticmethod
    def _build_transaction(rule: RecurringRule, day: date) -> Transaction:
        return Transaction(
            kind=rule.kind,
            amount=rule.amount,
            date=day,
            category_id=rule.category_id,
            description=rule.name,
            payment_method=rule.payment_method,
            source=TransactionSource.RECURRING,
            recurring_rule_id=rule.id,
        )

    # ------------------------------------------------------------------
    # Raporlar
    # ------------------------------------------------------------------
    def upcoming(self, days: int, today: date | None = None) -> list[UpcomingPayment]:
        """Yarından itibaren ``days`` gün içinde vadesi gelecek aktif işlemleri verir."""
        today = today or self._clock()
        start, end = today + timedelta(days=1), today + timedelta(days=days)
        items = [
            UpcomingPayment(day=day, rule=rule)
            for rule in self._repo.get_data().recurring_rules
            if rule.active
            for day in occurrences(rule, start, end)
        ]
        return sorted(items, key=lambda item: (item.day, item.rule.name))

    def fixed_cost_load(self, today: date | None = None) -> FixedCostLoad:
        """Aktif düzenli giderlerin aylık karşılığı ve ortalama gelire oranı."""
        data = self._repo.get_data()
        return compute_fixed_cost_load(
            data.recurring_rules, transactions_to_frame(data.transactions), today or self._clock()
        )


def _matching_import(
    rule: RecurringRule, day: date, imported: list[Transaction]
) -> Transaction | None:
    """Kuralın ``day`` tarihli ödemesi olabilecek, ekstreden gelmiş en yakın tarihli işlem."""
    candidates = [
        tx
        for tx in imported
        if tx.kind is rule.kind
        and tx.amount == rule.amount
        and abs((tx.date - day).days) <= IMPORT_MATCH_DAYS
    ]
    return min(candidates, key=lambda tx: abs((tx.date - day).days), default=None)


def compute_fixed_cost_load(
    rules: list[RecurringRule], frame: pd.DataFrame, today: date
) -> FixedCostLoad:
    """Aktif ve bitmemiş düzenli giderlerin aylık karşılığını ve ortalama gelire oranını hesaplar.

    Aylık karşılık: aylık kural = tutar; haftalık = tutar × 52 / 12; yıllık = tutar / 12.
    """
    monthly = sum(
        (
            monthly_equivalent(rule)
            for rule in rules
            if rule.active
            and rule.kind is TransactionKind.EXPENSE
            and (rule.end_date is None or rule.end_date >= today)
        ),
        start=Decimal(0),
    )
    return FixedCostLoad(
        monthly_total=round_to_kurus(monthly),
        average_income=average_monthly_income(frame, month_key(today)),
    )
