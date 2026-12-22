"""Para ayrıştırma, dönüştürme ve biçimlendirme.

Tutarlar uygulama boyunca kuruş cinsinden ``int`` olarak saklanır
(45050 = 450,50 ₺). Hesaplamalarda ``decimal.Decimal`` kullanılır; ``float``
para hesabında kullanılmaz çünkü ikili kayan noktada 0.1 + 0.2 ≠ 0.3'tür.
``locale`` modülüne güvenilmez (işletim sistemine göre farklı davranır);
Türkçe biçimlendirme burada elle yapılır.
"""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from parapusula.exceptions import ValidationError

KURUS_PER_LIRA = 100
CURRENCY_SYMBOL = "₺"

_THOUSANDS_WITH_DOT = re.compile(r"^\d{1,3}(\.\d{3})+$", re.ASCII)
_DIGITS = re.compile(r"^\d+$", re.ASCII)
_SPACES = re.compile(r"[\s  ]+")


def _grouping_is_valid(integer_part: str, separator: str) -> bool:
    """Tam sayı kısmının geçerli bir binlik gruplama olup olmadığını denetler."""
    pattern = r"^\d{1,3}(" + re.escape(separator) + r"\d{3})*$"
    return re.match(pattern, integer_part) is not None


def _split_number(text: str) -> tuple[str, str]:
    """Normalize edilmiş sayı metnini tam ve ondalık kısımlara ayırır.

    Kurallar:
        * Hem nokta hem virgül varsa sondaki ondalık ayırıcıdır.
        * Yalnızca virgül varsa ondalıktır.
        * Yalnızca nokta varsa ve sayı geçerli bir binlik gruplamaysa
          ("1.234") binlik ayırıcıdır, değilse ("12.50") ondalıktır.
    """
    has_dot = "." in text
    has_comma = "," in text

    if has_dot and has_comma:
        decimal_sep = "," if text.rfind(",") > text.rfind(".") else "."
        thousands_sep = "." if decimal_sep == "," else ","
        if text.count(decimal_sep) != 1:
            raise ValidationError(f"'{text}' geçerli bir tutar değil.")
        integer_part, fraction = text.split(decimal_sep)
        if not _grouping_is_valid(integer_part, thousands_sep):
            raise ValidationError(f"'{text}' tutarındaki binlik ayırıcılar hatalı.")
        return integer_part.replace(thousands_sep, ""), fraction

    if has_comma:
        if text.count(",") != 1:
            raise ValidationError(f"'{text}' tutarında birden fazla virgül var.")
        integer_part, fraction = text.split(",")
        return integer_part, fraction

    if has_dot:
        if _THOUSANDS_WITH_DOT.match(text):
            return text.replace(".", ""), ""
        if text.count(".") != 1:
            raise ValidationError(f"'{text}' tutarındaki noktalar hatalı.")
        integer_part, fraction = text.split(".")
        return integer_part, fraction

    return text, ""


def parse_amount(text: str, *, allow_negative: bool = False) -> int:
    """Kullanıcının yazdığı tutarı kuruşa çevirir.

    Kabul edilen biçimler: "1234", "1234,5", "1.234,56", "1234.56",
    "1 234,56". Sondaki "₺" ya da "TL" yok sayılır.

    Args:
        text: Ayrıştırılacak metin.
        allow_negative: Eksi işaretli tutarlara izin verilip verilmeyeceği
            (banka ekstresi içe aktarırken gerekir).

    Returns:
        Kuruş cinsinden tutar.

    Raises:
        ValidationError: Metin geçerli bir tutar değilse.
    """
    if text is None:
        raise ValidationError("Tutar boş olamaz.")
    cleaned = str(text).strip()
    cleaned = re.sub(r"(?i)(₺|\bTL\b|\bTRY\b)", "", cleaned)
    cleaned = _SPACES.sub("", cleaned)
    if not cleaned:
        raise ValidationError("Tutar boş olamaz.")

    cleaned = cleaned.replace("−", "-").replace("–", "-")
    if cleaned.startswith("(") and cleaned.endswith(")"):
        # Muhasebe yazımı: (100,00) eksi 100 demektir.
        cleaned = "-" + cleaned[1:-1]

    sign = 1
    if cleaned[0] in "+-":
        sign = -1 if cleaned[0] == "-" else 1
        cleaned = cleaned[1:]
    elif cleaned.endswith("-"):
        # Bazı banka ekstreleri borcu "123,45-" biçiminde yazar.
        sign = -1
        cleaned = cleaned[:-1]

    if not cleaned or not re.match(r"^[\d.,]+$", cleaned, re.ASCII):
        raise ValidationError(f"'{text}' geçerli bir tutar değil. Örnek: 1.234,56")

    integer_part, fraction = _split_number(cleaned)
    if not _DIGITS.match(integer_part):
        raise ValidationError(f"'{text}' geçerli bir tutar değil. Örnek: 1.234,56")
    if fraction and not _DIGITS.match(fraction):
        raise ValidationError(f"'{text}' tutarının ondalık kısmı hatalı.")
    if len(fraction) > 2:
        raise ValidationError(f"'{text}' tutarında en fazla 2 ondalık basamak olabilir.")
    if "," in cleaned and not fraction:
        raise ValidationError(f"'{text}' tutarında virgülden sonra rakam yok.")

    kurus = int(integer_part) * KURUS_PER_LIRA + int(fraction.ljust(2, "0") or "0")
    if sign < 0 and not allow_negative:
        raise ValidationError("Tutar eksi olamaz; gelir mi gider mi olduğunu tür alanı belirler.")
    return sign * kurus


def kurus_to_decimal(kurus: int) -> Decimal:
    """Kuruşu TL cinsinden ``Decimal`` değere çevirir (45050 → Decimal('450.50'))."""
    return (Decimal(kurus) / KURUS_PER_LIRA).quantize(Decimal("0.01"))


def round_to_kurus(value: Decimal) -> int:
    """Kuruş cinsinden ``Decimal`` değeri en yakın tam kuruşa yuvarlar.

    Yuvarlama "yarım yukarı" (ROUND_HALF_UP) kuralıyla yapılır: 0,5 kuruş
    1 kuruşa yuvarlanır. Bu, Türkiye'de alışılmış ticari yuvarlamadır.
    """
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def decimal_lira_to_kurus(value: Decimal) -> int:
    """TL cinsinden ``Decimal`` değeri kuruşa çevirir (Decimal('1.005') → 101)."""
    try:
        return round_to_kurus(Decimal(value) * KURUS_PER_LIRA)
    except (InvalidOperation, TypeError) as exc:
        raise ValidationError(f"'{value}' geçerli bir tutar değil.") from exc


def to_display_float(kurus: int) -> float:
    """Kuruşu yalnızca grafik çizimi için TL cinsinden ``float`` değere çevirir.

    Bu fonksiyonun sonucu hiçbir hesapta kullanılmamalıdır.
    """
    return kurus / KURUS_PER_LIRA


def _group_thousands(digits: str) -> str:
    """'1234567' → '1.234.567'."""
    groups: list[str] = []
    while len(digits) > 3:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    groups.insert(0, digits)
    return ".".join(groups)


def format_amount(kurus: int, *, symbol: bool = True, signed: bool = False) -> str:
    """Kuruşu Türkçe para biçiminde yazar: 123456 → "1.234,56 ₺".

    Args:
        kurus: Kuruş cinsinden tutar (eksi olabilir).
        symbol: Sona "₺" eklensin mi.
        signed: Artı tutarların başına "+" konsun mu.
    """
    negative = kurus < 0
    absolute = abs(int(kurus))
    lira, kurus_part = divmod(absolute, KURUS_PER_LIRA)
    text = f"{_group_thousands(str(lira))},{kurus_part:02d}"
    if negative:
        text = "-" + text
    elif signed and absolute > 0:
        text = "+" + text
    if symbol:
        text = f"{text} {CURRENCY_SYMBOL}"
    return text


def format_amount_short(kurus: int) -> str:
    """Kuruşsuz kısa gösterim: 123456 → "1.235 ₺" (kartlar ve grafikler için)."""
    lira = round_to_kurus(Decimal(kurus) / KURUS_PER_LIRA)
    sign = "-" if lira < 0 else ""
    return f"{sign}{_group_thousands(str(abs(lira)))} {CURRENCY_SYMBOL}"


def format_percent(ratio: Decimal | None, *, decimals: int = 0, signed: bool = False) -> str:
    """Oranı Türkçe yüzde biçiminde yazar: Decimal('0.35') → "%35".

    Türkçede yüzde işareti sayıdan önce gelir. Eksi oranlar "-%12" biçimindedir.
    ``None`` için "—" döner (hesaplanamayan oranlar).
    """
    if ratio is None:
        return "—"
    percent = (Decimal(ratio) * 100).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    sign = ""
    if percent < 0:
        sign = "-"
    elif signed and percent > 0:
        sign = "+"
    number = f"{abs(percent):.{decimals}f}".replace(".", ",")
    return f"{sign}%{number}"


def safe_ratio(numerator: int | Decimal, denominator: int | Decimal) -> Decimal | None:
    """İki sayının oranını ``Decimal`` olarak verir; payda 0 ise ``None`` döner."""
    if denominator == 0:
        return None
    return Decimal(numerator) / Decimal(denominator)


def amount_input_text(kurus: int) -> str:
    """Tutarı form alanına yazılacak biçime çevirir: 123456 → "1234,56"."""
    lira, kurus_part = divmod(abs(int(kurus)), KURUS_PER_LIRA)
    return f"{lira},{kurus_part:02d}"
