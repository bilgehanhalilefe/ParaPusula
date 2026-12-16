"""Enflasyon düzeltmesi ve TÜFE verisinin yönetimi.

Formül: reel tutar = nominal × TÜFE[baz ay] / TÜFE[ay]

Yani her ayın harcaması "baz ayın fiyatlarıyla" ifade edilir. Varsayılan baz
ay, TÜFE verisi bulunan en son aydır. TÜFE değeri olmayan aylar hesaba
katılmaz ve kullanıcıya not düşülür. Resmî veriler uygulamada uydurulmaz:
kullanıcı TÜİK'in aylık endeks değerlerini elle girer ya da CSV'den aktarır.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from parapusula.app_data import CpiData
from parapusula.exceptions import DataImportError, ParaPusulaError, ValidationError
from parapusula.services.analysis import compute_change
from parapusula.services.csv_reading import read_csv_rows
from parapusula.storage.base import Repository
from parapusula.utils.dates import format_month, parse_month_key
from parapusula.utils.money import format_percent, parse_amount, round_to_kurus
from parapusula.utils.text import normalize_for_match


@dataclass(frozen=True)
class RealPoint:
    """Bir ayın nominal ve reel gideri (kuruş)."""

    month: str
    nominal: int
    real: int | None


@dataclass(frozen=True)
class RealSeries:
    """Nominal ve reel aylık seri."""

    base_month: str | None
    points: list[RealPoint]
    missing_months: list[str]


@dataclass(frozen=True)
class RealChange:
    """İlk ve son ay arasındaki nominal ve reel değişim."""

    first_month: str
    last_month: str
    nominal_change: Decimal | None
    real_change: Decimal | None


def real_amount(
    nominal: int, month: str, base_month: str, values: dict[str, Decimal]
) -> int | None:
    """Nominal tutarı baz ayın fiyatlarına çevirir; TÜFE değeri yoksa ``None``."""
    if month not in values or base_month not in values:
        return None
    return round_to_kurus(Decimal(nominal) * values[base_month] / values[month])


def default_base_month(cpi: CpiData) -> str | None:
    """TÜFE verisi bulunan en son ay."""
    return max(cpi.values) if cpi.values else None


def build_real_series(
    monthly_nominal: dict[str, int], cpi: CpiData, base_month: str | None = None
) -> RealSeries:
    """Aylık nominal toplamlardan reel seri üretir.

    Args:
        monthly_nominal: Ay → nominal gider (kuruş), eskiden yeniye.
        cpi: TÜFE verisi.
        base_month: Baz ay; verilmezse TÜFE verisi olan en son ay.
    """
    base = base_month or default_base_month(cpi)
    points: list[RealPoint] = []
    missing: list[str] = []
    for month, nominal in monthly_nominal.items():
        real = real_amount(nominal, month, base, cpi.values) if base else None
        if real is None:
            missing.append(month)
        points.append(RealPoint(month, nominal, real))
    return RealSeries(base_month=base, points=points, missing_months=missing)


def real_change(series: RealSeries) -> RealChange | None:
    """TÜFE verisi olan ilk ve son ay arasındaki nominal ve reel değişimi hesaplar."""
    valid = [point for point in series.points if point.real is not None]
    if len(valid) < 2:
        return None
    first, last = valid[0], valid[-1]
    return RealChange(
        first_month=first.month,
        last_month=last.month,
        nominal_change=compute_change(last.nominal, first.nominal).ratio,
        real_change=compute_change(last.real or 0, first.real or 0).ratio,
    )


def _direction(ratio: Decimal | None) -> str:
    if ratio is None:
        return "hesaplanamadı"
    if ratio > 0:
        return f"{format_percent(ratio, decimals=1)} arttı"
    if ratio < 0:
        return f"{format_percent(-ratio, decimals=1)} azaldı"
    return "değişmedi"


def describe_real_change(change: RealChange) -> str:
    """Değişimi doğal Türkçe bir cümleyle anlatır.

    Örnek: "Ocak 2026 – Haziran 2026 arasında aylık gider nominalde %20,0 arttı,
    reelde %5,2 azaldı."
    """
    return (
        f"{format_month(change.first_month)} – {format_month(change.last_month)} arasında "
        f"aylık gider nominalde {_direction(change.nominal_change)}, "
        f"reelde {_direction(change.real_change)}."
    )


# ---------------------------------------------------------------------------
# TÜFE verisinin yönetimi
# ---------------------------------------------------------------------------
_MONTH_DOT_YEAR = re.compile(r"^(\d{1,2})[./](\d{4})$")
_YEAR_SLASH_MONTH = re.compile(r"^(\d{4})[/.](\d{1,2})$")


def parse_cpi_month(text: str) -> str:
    """ "2026-01", "2026/01", "01.2026" ya da "1/2026" biçimindeki ayı "YYYY-MM" yapar."""
    value = text.strip()
    match = _MONTH_DOT_YEAR.match(value)
    if match:
        value = f"{match.group(2)}-{int(match.group(1)):02d}"
    match = _YEAR_SLASH_MONTH.match(value)
    if match:
        value = f"{match.group(1)}-{int(match.group(2)):02d}"
    parse_month_key(value)
    return value


def parse_cpi_value(text: str) -> Decimal:
    """ "3.012,45" ya da "3012.45" biçimindeki endeksi ``Decimal`` yapar (en fazla 2 ondalık)."""
    try:
        hundredths = parse_amount(text)
    except ValidationError as exc:
        raise ValidationError(f"'{text}' geçerli bir endeks değeri değil.") from exc
    if hundredths <= 0:
        raise ValidationError("Endeks değeri sıfırdan büyük olmalı.")
    return Decimal(hundredths) / 100


class InflationService:
    """TÜFE verisini okuyan, değiştiren ve içe aktaran servis.

    Args:
        repo: Veri deposu.
    """

    def __init__(self, repo: Repository) -> None:
        self._repo = repo
        self._cpi: CpiData | None = None

    def get_cpi(self) -> CpiData:
        """TÜFE verisini verir (ilk çağrıda yükler)."""
        if self._cpi is None:
            self._cpi = self._repo.load_cpi()
        return self._cpi

    def set_values(self, values: dict[str, Decimal], source: str = "TÜİK") -> CpiData:
        """Bütün endeks değerlerini kullanıcının girdikleriyle değiştirir.

        Kullanıcı veri girdiği anda veri artık "örnek" değildir.

        Raises:
            ValidationError: Ay ya da değer geçersizse.
        """
        cpi = CpiData.from_dict({"source": source, "is_sample": False, "values": values})
        self._repo.save_cpi(cpi)
        self._cpi = cpi
        return cpi

    def import_csv(self, raw: bytes) -> int:
        """ "ay;endeks" sütunlu CSV'den TÜFE değerlerini ekler ya da günceller.

        Mevcut değerler korunur, dosyadaki aylar üzerine yazılır. Örnek veri
        kullanılıyorsa örnek değerler atılır.

        Returns:
            İçe aktarılan ay sayısı.

        Raises:
            DataImportError: Dosya okunamazsa ya da satırlar hatalıysa.
        """
        rows, _, _ = read_csv_rows(raw)
        header = [normalize_for_match(cell) for cell in rows[0]]
        if "ay" not in header or "endeks" not in header:
            raise DataImportError("CSV dosyasında 'ay' ve 'endeks' sütunları olmalı.")
        month_col, value_col = header.index("ay"), header.index("endeks")
        imported: dict[str, Decimal] = {}
        for line_no, row in enumerate(rows[1:], start=2):
            try:
                imported[parse_cpi_month(row[month_col])] = parse_cpi_value(row[value_col])
            except (IndexError, ParaPusulaError) as exc:
                raise DataImportError(f"{line_no}. satır okunamadı.") from exc
        if not imported:
            raise DataImportError("Dosyada TÜFE değeri bulunamadı.")
        current = self.get_cpi()
        values = {} if current.is_sample else dict(current.values)
        values.update(imported)
        self.set_values(values, source="TÜİK")
        return len(imported)
