"""Harcama değişimi ve harcama içeriğiyle ilgili kurallar.

1. Kategoride anlamlı artış        2. Kategoride anlamlı düşüş
10. Ayın en büyük harcaması         11. Olağandışı harcama
15. "Diğer" kategorisinin payı
"""

from decimal import Decimal

from parapusula.config import (
    INSIGHT_CATEGORY_CHANGE_RATIO,
    INSIGHT_CATEGORY_MIN_SHARE,
    INSIGHT_MAX_ANOMALIES,
    INSIGHT_OTHER_CATEGORY_SHARE,
)
from parapusula.defaults import OTHER_EXPENSE_CATEGORY_ID
from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import register_rule
from parapusula.utils.dates import format_date
from parapusula.utils.money import format_amount, format_percent


@register_rule
class CategoryIncreaseRule(InsightRule):
    """Artış ≥ %25 ve artış tutarı ≥ bu ayın toplam giderinin %3'ü ise uyarır."""

    rule_id = "category_increase"
    description = "Kategoride anlamlı harcama artışı"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Her kategorinin bu ayki giderini karşılaştırma dönemiyle kıyaslar."""
        total_expense = context.summary.expense
        insights: list[Insight] = []
        for category_id, current in context.expense_by_category.items():
            previous = context.previous_expense_by_category.get(category_id, 0)
            if previous <= 0:
                continue
            ratio = Decimal(current - previous) / Decimal(previous)
            increase = current - previous
            if ratio < INSIGHT_CATEGORY_CHANGE_RATIO:
                continue
            if Decimal(increase) < INSIGHT_CATEGORY_MIN_SHARE * total_expense:
                continue
            name = context.category_name(category_id)
            insights.append(
                Insight(
                    id=f"{self.rule_id}:{category_id}",
                    title=f"{name}: harcama arttı",
                    message=(
                        f"{name} kategorisinde harcama {context.comparison_label} "
                        f"{format_percent(ratio)} arttı ({format_amount(previous)} → "
                        f"{format_amount(current)}). Bu kategoriye bir göz atmak isteyebilirsin."
                    ),
                    severity=Severity.WARNING,
                    priority=70,
                    category_id=category_id,
                    value=ratio,
                )
            )
        return insights


@register_rule
class CategoryDecreaseRule(InsightRule):
    """Düşüş ≥ %25 ve düşüş tutarı ≥ geçen ayın toplam giderinin %3'ü ise olumlu not düşer."""

    rule_id = "category_decrease"
    description = "Kategoride anlamlı harcama düşüşü"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Her kategoride karşılaştırma dönemine göre anlamlı düşüş arar."""
        previous_total = context.previous_summary.expense
        insights: list[Insight] = []
        for category_id, previous in context.previous_expense_by_category.items():
            current = context.expense_by_category.get(category_id, 0)
            if previous <= 0 or current >= previous:
                continue
            decrease = previous - current
            ratio = Decimal(decrease) / Decimal(previous)
            if ratio < INSIGHT_CATEGORY_CHANGE_RATIO:
                continue
            if Decimal(decrease) < INSIGHT_CATEGORY_MIN_SHARE * previous_total:
                continue
            name = context.category_name(category_id)
            insights.append(
                Insight(
                    id=f"{self.rule_id}:{category_id}",
                    title=f"{name}: harcama azaldı",
                    message=(
                        f"{name} kategorisinde harcama {context.comparison_label} "
                        f"{format_percent(ratio)} azaldı. Bu, {format_amount(decrease)} "
                        "cebinde kalmış demek."
                    ),
                    severity=Severity.POSITIVE,
                    priority=35,
                    category_id=category_id,
                    value=ratio,
                )
            )
        return insights


@register_rule
class LargestExpenseRule(InsightRule):
    """Ayın düzenli olmayan en büyük harcamasını gösterir."""

    rule_id = "largest_expense"
    description = "Ayın en büyük harcaması"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Ayın düzenli olmayan giderleri arasından en büyüğünü seçer."""
        frame = context.month_frame
        variable = frame[(frame["kind"] == "expense") & (~frame["is_recurring"])]
        if variable.empty:
            return []
        row = variable.sort_values(["amount", "date"], ascending=[False, False]).iloc[0]
        category_id = str(row["category_id"])
        description = str(row["description"] or "Açıklamasız harcama")
        return [
            Insight(
                id=self.rule_id,
                title="Ayın en büyük harcaması",
                message=(
                    f"Bu ayın en büyük harcaması {format_date(row['date'].date())} tarihli "
                    f"“{description}” ({context.category_name(category_id)}): "
                    f"{format_amount(int(row['amount']))}."
                ),
                severity=Severity.INFO,
                priority=30,
                category_id=category_id,
                value=int(row["amount"]),
            )
        ]


@register_rule
class UnusualSpendingRule(InsightRule):
    """Olağandışı işlemleri (en fazla 3) ve olağandışı yüksek kategori toplamlarını bildirir."""

    rule_id = "unusual_spending"
    description = "Olağandışı harcama"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Bağlamdaki işlem ve kategori-ay anomalilerini içgörüye çevirir."""
        insights: list[Insight] = []
        for anomaly in context.transaction_anomalies[:INSIGHT_MAX_ANOMALIES]:
            name = context.category_name(anomaly.category_id)
            label = anomaly.description or "Açıklamasız harcama"
            insights.append(
                Insight(
                    id=f"{self.rule_id}:tx:{anomaly.transaction_id}",
                    title=f"Olağandışı harcama: {name}",
                    message=(
                        f"{format_date(anomaly.date)} tarihli “{label}” harcaması "
                        f"({format_amount(anomaly.amount)}), {name} kategorisindeki olağan "
                        f"harcamalarının çok üstünde (son 6 ayın medyanı: "
                        f"{format_amount(int(anomaly.check.median))})."
                    ),
                    severity=Severity.WARNING,
                    priority=80,
                    category_id=anomaly.category_id,
                    value=anomaly.amount,
                )
            )
        for monthly in context.monthly_anomalies:
            name = context.category_name(monthly.category_id)
            insights.append(
                Insight(
                    id=f"{self.rule_id}:month:{monthly.category_id}",
                    title=f"{name}: alışılmadık yüksek ay",
                    message=(
                        f"{name} kategorisinde bu ayın toplamı ({format_amount(monthly.total)}), "
                        f"önceki ayların ortalamasının ({format_amount(int(monthly.mean))}) "
                        "belirgin biçimde üstünde."
                    ),
                    severity=Severity.WARNING,
                    priority=72,
                    category_id=monthly.category_id,
                    value=monthly.total,
                )
            )
        return insights


@register_rule
class OtherCategoryShareRule(InsightRule):
    """ "Diğer" kategorisinin payı ≥ %15 ise kategorilendirme önerir."""

    rule_id = "other_category_share"
    description = "“Diğer” kategorisinin payı yüksek"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Diğer kategorisinin toplam gider içindeki payını hesaplar."""
        total_expense = context.summary.expense
        other = context.expense_by_category.get(OTHER_EXPENSE_CATEGORY_ID, 0)
        if total_expense <= 0 or other <= 0:
            return []
        share = Decimal(other) / Decimal(total_expense)
        if share < INSIGHT_OTHER_CATEGORY_SHARE:
            return []
        return [
            Insight(
                id=self.rule_id,
                title="Kategorisiz harcamalar fazla",
                message=(
                    f"Bu ayki giderlerin {format_percent(share)} kadarı “Diğer” kategorisinde "
                    f"({format_amount(other)}). Bu harcamaları doğru kategorilere taşırsan "
                    "analizler daha anlamlı olur; ekstre içe aktarırken anahtar kelime "
                    "kuralları da ekleyebilirsin."
                ),
                severity=Severity.INFO,
                priority=40,
                category_id=OTHER_EXPENSE_CATEGORY_ID,
                value=share,
            )
        ]
