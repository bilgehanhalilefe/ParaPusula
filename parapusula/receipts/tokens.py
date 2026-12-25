"""Fiş satırındaki tutar, tarih, saat ve etiketleri tanıma.

Yazı tanıma arada harfleri karıştırır (0 yerine O, 1 yerine I). Buradaki
fonksiyonlar bu karışıklıkları yalnızca sayıların içinde düzeltir ve etiketleri
birebir değil, benzerlikle eşler.
"""

import re
from datetime import date
from difflib import SequenceMatcher
from enum import Enum

from parapusula.exceptions import ValidationError
from parapusula.utils.money import parse_amount
from parapusula.utils.text import normalize_for_match

_DIGIT_LOOKALIKES = str.maketrans({"O": "0", "o": "0", "Q": "0", "I": "1", "l": "1", "|": "1"})
_NUMBERISH = re.compile(r"[\dOoQIl|][\dOoQIl|.,:/\-]*[\dOoQIl|]")
_AMOUNT = re.compile(
    r"(?<![\d.,])(-\s?)?(\d{1,3}(?:[.,]\d{3})+|\d{1,6})\s?[.,]\s?(\d{2})(?![\d]|[.,]\d)"
)
_DATE = re.compile(r"(?<!\d)(\d{1,2})\s?[./\-,]\s?(\d{1,2})\s?[./\-,]\s?(20\d{2}|\d{2})(?!\d)")
_ISO_DATE = re.compile(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)")
_TIME = re.compile(r"(?<!\d)([01]?\d|2[0-3])\s?[:.]\s?([0-5]\d)(?:\s?[:.]\s?[0-5]\d)?(?!\d)")
_NOT_LETTER = re.compile(r"[^a-z]+")


class Label(Enum):
    """Tutar taşıyan satırın ne olduğu."""

    GRAND_TOTAL = "genel toplam"
    TOTAL = "toplam"
    SUBTOTAL = "ara toplam"
    VAT = "kdv"
    DISCOUNT = "indirim"
    CARD = "kart"
    CASH = "nakit"
    CHANGE = "para üstü"
    POS_AMOUNT = "pos tutarı"


# Etiketler harf dışındaki her şey atılmış biçimde karşılaştırılır.
_LABELS: tuple[tuple[Label, tuple[str, ...]], ...] = (
    (
        Label.GRAND_TOTAL,
        (
            "geneltoplam",
            "odenecektutar",
            "odenecek",
            "toplamtutar",
            "odenecektoplam",
            "toplamodeme",
        ),
    ),
    (Label.TOTAL, ("toplam", "toplamtl", "tutartoplam", "satistoplami")),
    (Label.SUBTOTAL, ("aratoplam", "aratop")),
    (
        Label.VAT,
        ("topkdv", "toplamkdv", "kdv", "kdvtoplam", "kdvtoplami", "kdvtutari", "toplamvergi"),
    ),
    (
        Label.DISCOUNT,
        ("indirim", "toplamindirim", "kampanyaindirimi", "iskonto", "kampanya", "indirimtoplami"),
    ),
    (
        Label.CARD,
        (
            "kredikarti",
            "bankakarti",
            "bankakredikarti",
            "kredibankakarti",
            "kart",
            "kartli",
            "yemekkarti",
            "kredi",
            "ykredikarti",
        ),
    ),
    (Label.CASH, ("nakit", "nakitodeme", "pesin", "alinan", "alinannakit")),
    (Label.CHANGE, ("paraustu", "paraust", "iadeedilen", "ustu")),
    (Label.POS_AMOUNT, ("tutar", "islemtutari", "satistutari", "satis")),
)


def clean_numbers(text: str) -> str:
    """Sayıya benzeyen parçalardaki harfleri rakama çevirir: "118,4O" → "118,40"."""

    def fix(match: re.Match[str]) -> str:
        token = match.group(0)
        digits = sum(char.isdigit() for char in token)
        letters = sum(char.isalpha() or char == "|" for char in token)
        return token.translate(_DIGIT_LOOKALIKES) if digits > letters else token

    return _NUMBERISH.sub(fix, text)


def amounts_in(text: str) -> list[int]:
    """Metindeki kuruşlu tutarları sırayla, kuruş cinsinden verir (indirimler eksi)."""
    found = []
    for match in _AMOUNT.finditer(clean_numbers(text)):
        sign, whole, fraction = match.groups()
        try:
            value = parse_amount(f"{re.sub('[.,]', '', whole)},{fraction}")
        except ValidationError:
            continue
        found.append(-value if sign else value)
    return found


def label_of(text: str) -> Label | None:
    """Satırın etiketini benzerlikle bulur; tanınmıyorsa ``None``."""
    letters = _NOT_LETTER.sub("", normalize_for_match(_AMOUNT.sub(" ", clean_numbers(text))))
    letters = re.sub(r"(tl|try|x)$", "", letters) or letters
    if len(letters) < 3:
        return None
    best: tuple[float, Label] | None = None
    for label, words in _LABELS:
        for word in words:
            if abs(len(word) - len(letters)) > 2:
                continue
            ratio = 1.0 if word == letters else SequenceMatcher(None, word, letters).ratio()
            if ratio >= (0.99 if len(word) <= 4 else 0.82) and (best is None or ratio > best[0]):
                best = (ratio, label)
    return best[1] if best else None


def dates_in(text: str) -> list[date]:
    """Metindeki geçerli tarihleri verir (gün.ay.yıl ya da yıl-ay-gün)."""
    cleaned = clean_numbers(text)
    parts = [(int(y), int(m), int(d)) for y, m, d in _ISO_DATE.findall(cleaned)]
    parts += [
        (int(y) if len(y) == 4 else 2000 + int(y), int(m), int(d))
        for d, m, y in _DATE.findall(_ISO_DATE.sub(" ", cleaned))
    ]
    found = []
    for year, month, day in parts:
        try:
            found.append(date(year, month, day))
        except ValueError:
            continue
    return found


def time_in(text: str) -> str | None:
    """Metindeki ilk saati "SS:DD" biçiminde verir."""
    cleaned = _DATE.sub(" ", _ISO_DATE.sub(" ", clean_numbers(text)))
    if "saat" not in normalize_for_match(text):
        cleaned = _AMOUNT.sub(" ", cleaned)
    match = _TIME.search(cleaned)
    return f"{int(match.group(1)):02d}:{match.group(2)}" if match else None


def without_numbers(text: str) -> str:
    """Tutar, KDV oranı ve yıldızları atıp geriye kalan adı verir."""
    name = _AMOUNT.sub(" ", clean_numbers(text))
    name = re.sub(r"[%*#₺]\s?\d{0,2}\b", " ", name)
    # "%10" bazen "810" ya da "910" okunur; satır sonundaki bu kalıntı atılır.
    name = re.sub(r"\s[89](?:0?1|10|20|00)\s*$", " ", name.rstrip() + " ")
    name = re.sub(r"[*₺%]|\bTL\b", " ", name)
    return re.sub(r"\s+", " ", name).strip(" .,:;-_/\\|")
