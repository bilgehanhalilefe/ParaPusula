"""Demo verisi üreteci.

* Tarihler bugüne göre hesaplanır; demo her zaman güncel görünür.
* Sabit seed ile deterministiktir: aynı seed ve aynı gün → birebir aynı veri
  (kimlikler ve zaman damgaları da seed'den üretilir).
* Bilinçli senaryolar: 2 ay önce olağandışı elektronik harcaması, geçen ay
  olağandışı büyük yemek, 3 ay önce bütçesi aşılan eğlence ayı, her ay artan
  ulaşım harcaması, tamamlanmaya yakın ve geride kalan birer hedef.
"""

from datetime import date

from parapusula.app_data import AppData, Settings
from parapusula.config import SCHEMA_VERSION
from parapusula.defaults import SUGGESTED_KEYWORD_RULES, default_categories
from parapusula.demo import amounts as amt
from parapusula.demo.builder_base import EXPENSE, INCOME, DemoBuilderBase
from parapusula.demo.sample_cpi import build_sample_cpi
from parapusula.enums import Frequency, PaymentMethod
from parapusula.exceptions import ValidationError
from parapusula.models import (
    CategorizationRule,
    Goal,
    GoalContribution,
    RecurringRule,
)
from parapusula.services.schedule import occurrences
from parapusula.storage.base import Repository
from parapusula.utils.dates import (
    add_months,
    iter_days,
    month_diff,
    month_end,
    parse_month_key,
)

MIN_MONTHS, MAX_MONTHS = 3, 24

MARKETS = ("Migros", "A101", "BİM", "Şok Market", "Carrefour")
COFFEES = ("Kahve Dünyası", "Starbucks", "Kampüs kafeteryası", "Simit Sarayı")
LUNCHES = ("Yemekhane", "Dönerci", "Yemeksepeti siparişi", "Burger")
WEEKEND_MEALS = ("Arkadaşlarla akşam yemeği", "Getir Yemek siparişi", "Pizza")
COFFEE_LIMIT = 15_000  # kuruş: bunun altındaki yiyecek harcamaları "kahve" olarak adlandırılır
FUN = ("Sinema", "Bowling", "Steam oyun", "Kafe-bar", "Tiyatro")


class _DemoBuilder(DemoBuilderBase):
    """Demo verisini bölüm bölüm oluşturan sınıf."""

    # -- bölümler ----------------------------------------------------------
    def recurring_rules(self) -> list[RecurringRule]:
        """Düzenli kuralları oluşturur ve bugüne kadarki işlemlerini üretir."""
        specs = [(INCOME, *spec) for spec in amt.RECURRING_INCOME]
        specs += [(EXPENSE, *spec) for spec in amt.RECURRING_EXPENSES]
        rules: list[RecurringRule] = []
        for kind, name, category_id, amount_tl, day, method in specs:
            rule = RecurringRule(
                id=self._id(),
                name=name,
                kind=kind,
                amount=amount_tl * 100,
                category_id=category_id,
                frequency=Frequency.MONTHLY,
                day=day,
                start_date=self.start,
                payment_method=PaymentMethod(method),
            )
            for occurrence in occurrences(rule, self.start, self.today):
                self._add(
                    occurrence,
                    category_id,
                    rule.amount,
                    name,
                    kind=kind,
                    method=rule.payment_method,
                    rule_id=rule.id,
                )
                rule.last_generated = occurrence
            rules.append(rule)
        return rules

    def daily_life(self) -> None:
        """Gün gün tekrarlanan alışkanlıklar: market, kafe, yemek, ulaşım, eğlence, iş."""
        for day in iter_days(self.start, self.today):
            weekday = day.weekday()
            weekend = weekday >= 5
            if weekday == amt.MARKET_DAYS[1]:
                self._add(day, "market", self._amount(amt.MARKET), self.rng.choice(MARKETS))
            if (
                weekday == amt.MARKET_DAYS[0]
                and self.rng.random() < amt.MARKET_SECOND_TRIP_PROBABILITY
            ):
                self._add(day, "market", self._amount(amt.MARKET), self.rng.choice(MARKETS))
            if not weekend and self.rng.random() < amt.WEEKDAY_FOOD_PROBABILITY:
                amount = self._amount(amt.WEEKDAY_FOOD)
                names = COFFEES if amount < COFFEE_LIMIT else LUNCHES
                self._add(day, "yemek_kafe", amount, self.rng.choice(names))
            if weekend and self.rng.random() < amt.WEEKEND_FOOD_PROBABILITY:
                self._add(
                    day,
                    "yemek_kafe",
                    self._amount(amt.WEEKEND_FOOD),
                    self.rng.choice(WEEKEND_MEALS),
                )
            if weekend and self.rng.random() < amt.WEEKEND_FUN_PROBABILITY:
                self._add(day, "eglence", self._amount(amt.WEEKEND_FUN), self.rng.choice(FUN))
            if weekday == 0:
                self._add(day, "ulasim", self._amount(amt.TRANSIT_TOPUP), "İstanbulkart dolum")
            if weekday == 6:
                self._add(
                    day,
                    "maas",
                    self._amount(amt.WEEKEND_JOB_PAY),
                    "Hafta sonu kafe işi (yevmiye)",
                    kind=INCOME,
                    method=PaymentMethod.TRANSFER,
                )

    def monthly_extras(self) -> None:
        """Ayda birkaç kez olan harcamalar ve her ay artan taksi kullanımı."""
        for month in [
            add_months(self.start_month, i)
            for i in range(month_diff(self.start_month, self.current_month) + 1)
        ]:
            index = month_diff(self.start_month, month)
            for _ in range(amt.TAXI_GROWTH_PER_MONTH * index):
                self._add(self._random_day(month), "ulasim", self._amount(amt.TAXI), "BiTaksi")
            if self.rng.random() < amt.CLOTHING_PROBABILITY:
                self._add(
                    self._random_day(month),
                    "giyim",
                    self._amount(amt.CLOTHING),
                    self.rng.choice(("LC Waikiki", "Defacto")),
                )
            self._add(
                self._random_day(month),
                "kisisel_bakim",
                self._amount(amt.PERSONAL_CARE),
                self.rng.choice(("Gratis", "Watsons", "Berber")),
            )
            if self.rng.random() < amt.HEALTH_PROBABILITY:
                self._add(self._random_day(month), "saglik", self._amount(amt.HEALTH), "Eczane")
            for _ in range(amt.OTHER_PER_MONTH):
                self._add(
                    self._random_day(month),
                    "diger",
                    self._amount(amt.OTHER),
                    self.rng.choice(("Fotokopi", "Hediye", "Büfe")),
                )
            for tech_day in (7, 21)[: amt.TECH_PER_MONTH]:
                self._add(
                    self._day_in(month, tech_day),
                    "teknoloji",
                    self._amount(amt.TECH_SMALL),
                    self.rng.choice(("USB kablo", "Telefon kılıfı", "Uygulama satın alma")),
                )
            self._add(
                self._random_day(month), "egitim", self._amount(amt.REGULAR_STATIONERY), "Kırtasiye"
            )
            if parse_month_key(month)[1] in amt.TERM_START_MONTHS:
                self._add(
                    self._day_in(month, 3),
                    "egitim",
                    self._amount(amt.TERM_BOOKS),
                    "Dönem başı kitaplar (D&R)",
                )

    def scenarios(self) -> None:
        """Bilinçli yerleştirilen senaryolar (öneri motorunun yakalaması beklenir)."""
        plans = (
            (amt.CONCERT_OVERSPEND, -3, 14),
            (amt.ELECTRONICS_ANOMALY, -2, 12),
            (amt.DINNER_ANOMALY, -1, 18),
        )
        for (description, category_id, amount_tl), offset, day in plans:
            month = add_months(self.current_month, offset)
            self._add(
                self._day_in(month, day),
                category_id,
                amount_tl * 100,
                description,
                method=PaymentMethod.CREDIT_CARD,
            )

    def goals(self) -> list[Goal]:
        """Biri geride, biri tamamlanmaya yakın iki hedef."""
        goals: list[Goal] = []
        for name, target_tl, months_ahead, monthly_tl, count in amt.GOALS:
            contributions = [
                GoalContribution(
                    self._day_in(add_months(self.current_month, -offset), 3), monthly_tl * 100
                )
                for offset in range(count, 0, -1)
            ]
            goals.append(
                Goal(
                    id=self._id(),
                    name=name,
                    target_amount=target_tl * 100,
                    target_date=month_end(add_months(self.current_month, months_ahead)),
                    contributions=contributions,
                )
            )
        return goals

    def categorization_rules(self) -> list[CategorizationRule]:
        """Önerilen anahtar kelime kuralları (deterministik kimliklerle)."""
        return [
            CategorizationRule(id=self._id(), keyword=keyword, category_id=category, priority=prio)
            for keyword, category, prio in SUGGESTED_KEYWORD_RULES
        ]

    def build(self) -> AppData:
        """Bütün bölümleri birleştirip uygulama verisini oluşturur."""
        rules = self.recurring_rules()
        self.daily_life()
        self.monthly_extras()
        self.scenarios()
        budgets = {self.start_month: {key: tl * 100 for key, tl in amt.BUDGETS.items()}}
        return AppData(
            schema_version=SCHEMA_VERSION,
            settings=Settings(),
            categories=default_categories(),
            budgets=budgets,
            transactions=sorted(self.transactions, key=lambda tx: (tx.date, tx.created_at)),
            recurring_rules=rules,
            goals=self.goals(),
            categorization_rules=self.categorization_rules(),
        )


def generate_demo_data(today: date | None = None, months: int = 6, seed: int = 42) -> AppData:
    """Ayşe personası için demo verisi üretir.

    Args:
        today: Verinin biteceği gün (varsayılan: bugün).
        months: Bu aydan geriye kaç tam ay üretileceği (3-24).
        seed: Rastgele sayı üreteci tohumu; aynı seed aynı veriyi verir.

    Raises:
        ValidationError: Ay sayısı geçersizse.
    """
    if not MIN_MONTHS <= months <= MAX_MONTHS:
        raise ValidationError(f"Ay sayısı {MIN_MONTHS} ile {MAX_MONTHS} arasında olmalı.")
    return _DemoBuilder(today or date.today(), months, seed).build()


def install_demo_data(
    repo: Repository, today: date | None = None, months: int = 6, seed: int = 42
) -> AppData:
    """Demo verisini üretip kaydeder ve örnek TÜFE verisini yükler.

    Mevcut veri silinmeden önce yedeklenir: ``JsonRepository`` her kayıttan
    önce eski dosyanın zaman damgalı yedeğini alır.
    """
    data = generate_demo_data(today, months, seed)
    repo.replace_data(data)
    repo.save_cpi(build_sample_cpi())
    return data
