"""Türkçe metin normalizasyonu.

Python'un ``str.lower()`` fonksiyonu Türkçede hatalı çalışır:

* ``"İ".lower()`` → ``"i̇"`` (i + birleşik nokta: iki karakter, tuhaf görünür)
* ``"I".lower()`` → ``"i"`` (Türkçede doğrusu ``"ı"``)

Bu yüzden küçültmeden önce İ → i ve I → ı dönüşümü elle yapılır. Arama ve
anahtar kelime eşleştirmede ayrıca Türkçe harfler ASCII karşılıklarına
indirgenir; böylece "MIGROS", "MİGROS" ve "Migros" aynı şekilde eşleşir.
"""

import re
import unicodedata

_UPPER_TO_LOWER = str.maketrans({"İ": "i", "I": "ı"})
_LOWER_TO_UPPER = str.maketrans({"i": "İ", "ı": "I"})
_ASCII_FOLD = str.maketrans(
    {
        "ı": "i",
        "ş": "s",
        "ğ": "g",
        "ü": "u",
        "ö": "o",
        "ç": "c",
        "â": "a",
        "î": "i",
        "û": "u",
    }
)
_WHITESPACE = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def turkish_lower(text: str) -> str:
    """Metni Türkçe kurallarına göre küçük harfe çevirir.

    Örnek: "IŞIK İZMİR" → "ışık izmir".
    """
    return text.translate(_UPPER_TO_LOWER).lower()


def turkish_upper(text: str) -> str:
    """Metni Türkçe kurallarına göre büyük harfe çevirir.

    Örnek: "ışık izmir" → "IŞIK İZMİR".
    """
    return text.translate(_LOWER_TO_UPPER).upper()


def normalize_for_match(text: str | None) -> str:
    """Metni arama ve eşleştirme için normalize eder.

    Adımlar: Türkçe küçültme → Türkçe harflerin ASCII karşılığına indirgenmesi
    → kalan aksanların atılması → boşlukların teke indirilmesi.

    Örnek: "  MİGROS  Kadıköy " → "migros kadikoy".
    """
    if not text:
        return ""
    lowered = turkish_lower(str(text)).translate(_ASCII_FOLD)
    # Kalan birleşik aksan işaretlerini (ör. "i̇" içindeki nokta) temizle.
    decomposed = unicodedata.normalize("NFKD", lowered)
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    return _WHITESPACE.sub(" ", stripped).strip()


def contains_normalized(haystack: str | None, needle: str | None) -> bool:
    """Normalize edilmiş ``needle`` metninin ``haystack`` içinde geçip geçmediğini söyler."""
    normalized_needle = normalize_for_match(needle)
    if not normalized_needle:
        return True
    return normalized_needle in normalize_for_match(haystack)


def slugify(text: str) -> str:
    """Metinden okunabilir kısa bir kimlik üretir: "Yemek & Kafe" → "yemek_kafe"."""
    normalized = normalize_for_match(text)
    return _NON_ALNUM.sub("_", normalized).strip("_")
