"""Servis kapsayıcısı: bütün servisleri tek bir repository ile kurar.

Dependency Injection burada tek yerde yapılır: arayüz yalnızca
``build_services(repo)`` çağırır ve hazır servisleri kullanır. Testlerde aynı
fonksiyona ``MemoryRepository`` ve sabit bir saat verilebilir.
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd

from parapusula.insights import Insight, InsightContext, InsightEngine, build_context
from parapusula.services.allowance import DailyAllowance, daily_allowance
from parapusula.services.budget_service import BudgetService
from parapusula.services.categorization import CategorizationRuleService
from parapusula.services.category_service import CategoryService
from parapusula.services.common import Clock, system_clock
from parapusula.services.forecast import MonthEndForecast, month_end_forecast
from parapusula.services.frames import transactions_to_frame
from parapusula.services.goal_service import GoalService
from parapusula.services.importer import ImportService
from parapusula.services.inflation import InflationService
from parapusula.services.recurring_service import RecurringService
from parapusula.services.report import build_monthly_report
from parapusula.services.transaction_service import TransactionService
from parapusula.storage.base import Repository


@dataclass
class ServiceContainer:
    """Uygulamanın bütün servislerini bir arada tutar."""

    repo: Repository
    clock: Clock
    transactions: TransactionService
    categories: CategoryService
    budgets: BudgetService
    recurring: RecurringService
    goals: GoalService
    rules: CategorizationRuleService
    importer: ImportService
    inflation: InflationService
    engine: InsightEngine

    def today(self) -> date:
        """Uygulamanın "bugün" kabul ettiği gün."""
        return self.clock()

    def frame(self) -> pd.DataFrame:
        """Bütün işlemlerin analiz DataFrame'i."""
        return transactions_to_frame(self.repo.get_data().transactions)

    def has_transactions(self) -> bool:
        """Hiç işlem girilmiş mi."""
        return bool(self.repo.get_data().transactions)

    def insight_context(self, month: str) -> InsightContext:
        """Seçilen ay için öneri motoru bağlamı."""
        return build_context(self.repo.get_data(), self.inflation.get_cpi(), month, self.today())

    def insights(self, month: str) -> list[Insight]:
        """Seçilen ayın içgörüleri (önceliğe göre sıralı)."""
        return self.engine.run(self.insight_context(month))

    def month_end_forecast(self) -> MonthEndForecast:
        """İçinde bulunulan ayın ay sonu tahmini."""
        return month_end_forecast(self.frame(), self.recurring.list_rules(), self.today())

    def daily_allowance(self) -> DailyAllowance:
        """Bugün harcanabilecek pay."""
        return daily_allowance(
            self.frame(), self.month_end_forecast(), self.goals.all_progress(), self.today()
        )

    def monthly_report(self, month: str) -> bytes:
        """Ayın PDF raporu."""
        context = self.insight_context(month)
        return build_monthly_report(context, self.engine.run(context))


def build_services(repo: Repository, clock: Clock = system_clock) -> ServiceContainer:
    """Repository'yi bütün servislere vererek kapsayıcıyı kurar."""
    transactions = TransactionService(repo)
    return ServiceContainer(
        repo=repo,
        clock=clock,
        transactions=transactions,
        categories=CategoryService(repo),
        budgets=BudgetService(repo),
        recurring=RecurringService(repo, clock),
        goals=GoalService(repo, clock),
        rules=CategorizationRuleService(repo),
        importer=ImportService(repo, transactions, clock),
        inflation=InflationService(repo),
        engine=InsightEngine(),
    )
