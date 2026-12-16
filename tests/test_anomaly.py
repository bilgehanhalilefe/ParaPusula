"""anomaly modülü testleri: robust z-skoru, IQR geri dönüşü, aylık sapmalar."""

from datetime import date, timedelta

from parapusula.enums import TransactionSource
from parapusula.models import Transaction
from parapusula.services.anomaly import (
    METHOD_IQR,
    METHOD_ROBUST_Z,
    check_outlier,
    detect_monthly_anomalies,
    detect_transaction_anomalies,
)
from parapusula.services.frames import transactions_to_frame
from tests.conftest import make_tx

SMOOTH = [12000, 9500, 15000, 11000, 13500, 10000, 14000, 12500, 9000, 16000, 11500, 13000]


def _history(amounts: list[int], start: date = date(2026, 1, 5)) -> list[Transaction]:
    return [
        make_tx(
            amount, start + timedelta(days=7 * index), "yemek_kafe", description=f"kahve {index}"
        )
        for index, amount in enumerate(amounts)
    ]


def test_catches_planted_outlier() -> None:
    items = _history(SMOOTH)
    big = make_tx(250000, date(2026, 5, 20), "yemek_kafe", description="Doğum günü yemeği")
    frame = transactions_to_frame([*items, big])
    found = detect_transaction_anomalies(frame, date(2026, 5, 1), date(2026, 5, 31))
    assert [item.transaction_id for item in found] == [big.id]
    assert found[0].check.method == METHOD_ROBUST_Z
    assert found[0].check.score is not None
    assert found[0].check.score > 3


def test_no_false_alarm_on_smooth_data() -> None:
    items = _history([*SMOOTH, 15500, 10500])
    frame = transactions_to_frame(items)
    assert detect_transaction_anomalies(frame, date(2026, 1, 1), date(2026, 12, 31)) == []


def test_mad_zero_falls_back_to_iqr() -> None:
    history = [10000] * 10
    check = check_outlier(50000, history)
    assert check is not None
    assert check.method == METHOD_IQR
    assert check.is_outlier
    same = check_outlier(10000, history)
    assert same is not None
    assert not same.is_outlier


def test_requires_minimum_samples() -> None:
    assert check_outlier(999999, SMOOTH[:7]) is None
    frame = transactions_to_frame(
        [*_history(SMOOTH[:7]), make_tx(999999, date(2026, 5, 1), "yemek_kafe")]
    )
    assert detect_transaction_anomalies(frame, date(2026, 1, 1), date(2026, 12, 31)) == []


def test_history_window_and_recurring_exclusion() -> None:
    # Geçmiş 6 aydan eski olduğu için sayılmaz → değerlendirme yapılmaz.
    old = _history(SMOOTH, start=date(2025, 1, 5))
    big = make_tx(250000, date(2026, 5, 20), "yemek_kafe")
    frame = transactions_to_frame([*old, big])
    assert detect_transaction_anomalies(frame, date(2026, 5, 1), date(2026, 5, 31)) == []

    recurring = make_tx(
        250000,
        date(2026, 5, 20),
        "yemek_kafe",
        source=TransactionSource.RECURRING,
        recurring_rule_id="kural",
    )
    frame = transactions_to_frame([*_history(SMOOTH), recurring])
    assert detect_transaction_anomalies(frame, date(2026, 5, 1), date(2026, 5, 31)) == []


def _monthly(totals: list[int], category: str = "market") -> list[Transaction]:
    return [
        make_tx(amount, date(2026, index + 1, 10), category) for index, amount in enumerate(totals)
    ]


def test_monthly_anomaly_flags_two_std_above_mean() -> None:
    frame = transactions_to_frame(_monthly([100000, 110000, 90000, 100000, 105000, 200000]))
    found = detect_monthly_anomalies(frame, ["2026-06"])
    assert len(found) == 1
    assert found[0].category_id == "market"
    assert found[0].total == 200000
    assert found[0].threshold < 200000

    calm = transactions_to_frame(_monthly([100000, 110000, 90000, 100000, 105000, 110000]))
    assert detect_monthly_anomalies(calm, ["2026-06"]) == []


def test_monthly_anomaly_needs_four_months_of_history() -> None:
    frame = transactions_to_frame(_monthly([100000, 100000, 100000, 500000]))
    assert detect_monthly_anomalies(frame, ["2026-04"]) == []
    assert detect_monthly_anomalies(transactions_to_frame([]), ["2026-04"]) == []
    assert detect_monthly_anomalies(frame, ["2027-01"]) == []


def test_monthly_anomaly_with_constant_history_and_new_category() -> None:
    frame = transactions_to_frame(
        [*_monthly([100000] * 5 + [150000]), make_tx(5000, date(2026, 6, 3), "saglik")]
    )
    found = detect_monthly_anomalies(frame, ["2026-06"])
    assert [item.category_id for item in found] == ["market"]  # sağlık geçmişte yok → işaretlenmez


def test_small_but_statistically_extreme_difference_is_not_flagged() -> None:
    # Geçmiş çok sıkışık: medyan 290 ₺, MAD 1 ₺. 384 ₺ için robust z çok yüksek
    # ama tutar medyanın 1,5 katına ulaşmadığı için pratikte önemsizdir.
    tight = [29000, 28900, 29100, 29000, 28800, 29200, 29000, 28900, 29100, 29000]
    check = check_outlier(38400, tight)
    assert check is not None
    assert check.score is not None and check.score > 3.5
    assert not check.is_outlier
    # Medyanın 1,5 katını geçen tutar hem istatistiksel hem pratik olarak olağandışı.
    big = check_outlier(45000, tight)
    assert big is not None and big.is_outlier
