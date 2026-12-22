"""Günlük pay, tek seferlik harcama, bütçe önerisi, kısma planı ve PDF raporu."""

from datetime import date
from decimal import Decimal

from parapusula.enums import TransactionSource
from parapusula.models import Goal, GoalContribution, Transaction
from parapusula.services.allowance import DailyAllowance, daily_allowance, goal_reserve
from parapusula.services.container import build_services
from parapusula.services.forecast import month_end_forecast, typical_variable_spend
from parapusula.services.frames import transactions_to_frame
from parapusula.services.goal_service import compute_progress
from parapusula.services.planning import goal_impacts, plan_cuts, suggest_limits
from parapusula.services.report import printable
from parapusula.storage.memory_repository import MemoryRepository
from tests.conftest import FIXED_TODAY, income, make_tx


def _daily(month: int, days: int, amount: int) -> list[Transaction]:
    return [make_tx(amount, date(2026, month, day)) for day in range(1, days + 1)]


def test_one_off_purchase_does_not_inflate_the_rate() -> None:
    usual = _daily(6, 8, 20000)
    frame = transactions_to_frame([*usual, make_tx(1_250_000, date(2026, 6, 8), "teknoloji")])
    forecast = month_end_forecast(frame, [], date(2026, 6, 8))
    assert forecast.one_off_expense == 1_250_000
    assert forecast.daily_rate == Decimal(20000)
    assert forecast.projected_expense == 30 * 20000 + 1_250_000


def test_one_off_is_found_early_in_month_from_history() -> None:
    frame = transactions_to_frame(
        [*_daily(5, 31, 20000), make_tx(20000, date(2026, 6, 1)), make_tx(900000, date(2026, 6, 6))]
    )
    assert month_end_forecast(frame, [], date(2026, 6, 6)).one_off_expense == 900000


def test_ordinary_large_shopping_stays_in_the_rate() -> None:
    frame = transactions_to_frame([*_daily(6, 10, 20000), make_tx(100000, date(2026, 6, 5))])
    assert month_end_forecast(frame, [], date(2026, 6, 10)).one_off_expense == 0


def test_daily_allowance() -> None:
    frame = transactions_to_frame(
        [
            income(500000, date(2026, 6, 1)),
            make_tx(
                150000,
                date(2026, 6, 1),
                "kira_yurt",
                source=TransactionSource.RECURRING,
                recurring_rule_id="yurt",
            ),
            make_tx(120000, date(2026, 6, 10)),
            make_tx(10000, FIXED_TODAY),
        ]
    )
    forecast = month_end_forecast(frame, [], FIXED_TODAY)
    result = daily_allowance(frame, forecast, [], FIXED_TODAY)
    assert result.available == 220000
    assert result.days_left == 11  # 20-30 Haziran, bugün dahil
    assert result.per_day == 230000 // 11
    assert result.left_today == 230000 // 11 - 10000
    assert not result.is_exhausted


def test_allowance_never_goes_negative() -> None:
    result = DailyAllowance(available=-5000, days_left=3, spent_today=1000, goal_reserve=0)
    assert result.is_exhausted
    assert result.per_day == result.per_day_with_goals == 0


def test_goal_reserve_subtracts_this_months_contribution() -> None:
    goal = Goal("Laptop", 600000, date(2026, 12, 31))
    assert goal_reserve([compute_progress(goal, FIXED_TODAY)], FIXED_TODAY) == 100000
    goal.contributions.append(GoalContribution(date(2026, 6, 5), 40000))
    assert goal_reserve([compute_progress(goal, FIXED_TODAY)], FIXED_TODAY) == 60000
    done = Goal("Bitti", 100, date(2026, 12, 31), [GoalContribution(date(2026, 6, 5), 100)])
    assert goal_reserve([compute_progress(done, FIXED_TODAY)], FIXED_TODAY) == 0


def test_suggest_limits_uses_median_and_cuts_only_variable_part() -> None:
    rows = [
        make_tx(amount, date(2026, month, 3))
        for month, amount in ((3, 100000), (4, 110000), (5, 900000))
    ]
    rows += [
        make_tx(
            200000,
            date(2026, month, 1),
            "kira_yurt",
            source=TransactionSource.RECURRING,
            recurring_rule_id="yurt",
        )
        for month in (3, 4, 5)
    ]
    frame = transactions_to_frame(rows)
    assert suggest_limits(frame, "2026-06") == {"market": 110000, "kira_yurt": 200000}
    reduced = suggest_limits(frame, "2026-06", Decimal("0.10"))
    assert reduced == {"market": 100000, "kira_yurt": 200000}  # 990 ₺ → 1.000 ₺
    assert suggest_limits(frame, "2026-04") == {}  # yalnızca bir ay geçmiş var


def test_plan_cuts_and_goal_impacts() -> None:
    frame = transactions_to_frame(
        [
            *(make_tx(10000, date(2026, 5, day)) for day in range(1, 31)),
            *(make_tx(5000, date(2026, 5, day), "yemek_kafe") for day in range(1, 21)),
            *(make_tx(10000, date(2026, 6, day)) for day in range(1, 21)),
        ]
    )
    typical = typical_variable_spend(frame, "2026-06")
    assert typical == {"market": 300000, "yemek_kafe": 100000}
    forecast = month_end_forecast(frame, [], FIXED_TODAY)
    plan = plan_cuts(typical, {"yemek_kafe": Decimal("0.5")}, forecast)
    assert plan.monthly_saving == 50000
    assert plan.yearly_saving == 600000
    # Günlük hız 100 ₺, 10 gün kaldı; toplam payın 1/8'i kısılıyor.
    assert plan.this_month_saving == 12500
    assert plan.net_after == forecast.projected_net + 12500

    goal = compute_progress(Goal("Laptop", 200000, date(2026, 12, 31)), FIXED_TODAY)
    (impact,) = goal_impacts([goal], plan.monthly_saving)
    assert (impact.months_before, impact.months_after) == (None, 4)


def test_plan_without_history() -> None:
    empty = transactions_to_frame([])
    assert typical_variable_spend(empty, "2026-06") == {}
    plan = plan_cuts({}, {}, month_end_forecast(empty, [], FIXED_TODAY))
    assert plan.monthly_saving == plan.this_month_saving == 0


def test_monthly_report_pdf(memory_repo: MemoryRepository) -> None:
    services = build_services(memory_repo, clock=lambda: FIXED_TODAY)
    services.repo.get_data().transactions[-1].description = "Yurt <ücreti> & 🎉"
    for month in ("2026-05", "2026-06", "2025-01"):  # tam ay, yarım ay, boş ay
        assert services.monthly_report(month).startswith(b"%PDF-")
    assert printable("Yurt <ücreti> 🎉") == "Yurt &lt;ücreti&gt;"
