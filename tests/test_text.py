"""utils/text.py testleri: Türkçe büyük/küçük harf ve eşleştirme normalizasyonu."""

import pytest

from parapusula.utils.text import (
    contains_normalized,
    normalize_for_match,
    slugify,
    turkish_lower,
    turkish_upper,
)


def test_python_lower_is_wrong_for_turkish() -> None:
    # Sorunun kendisini belgeleyen test: Python'un lower() fonksiyonu
    # "İ" harfini iki karakterlik "i̇" dizisine çeviriyor.
    assert len("İ".lower()) == 2
    assert "I".lower() == "i"


def test_turkish_lower_handles_dotted_and_dotless_i() -> None:
    assert turkish_lower("İ") == "i"
    assert turkish_lower("I") == "ı"
    assert turkish_lower("IŞIK İZMİR") == "ışık izmir"
    assert turkish_lower("ÇĞÖŞÜ") == "çğöşü"


def test_turkish_upper_handles_dotted_and_dotless_i() -> None:
    assert turkish_upper("i") == "İ"
    assert turkish_upper("ı") == "I"
    assert turkish_upper("ışık izmir") == "IŞIK İZMİR"


@pytest.mark.parametrize("variant", ["MIGROS", "MİGROS", "Migros", "migros", "  MiGrOs  "])
def test_all_migros_variants_normalize_to_same(variant: str) -> None:
    assert normalize_for_match(variant) == "migros"


def test_normalize_folds_turkish_letters_and_spaces() -> None:
    assert normalize_for_match("Şişli  Çağlayan\tÖğütücü") == "sisli caglayan ogutucu"
    assert normalize_for_match("Kâğıt") == "kagit"
    assert normalize_for_match(None) == ""
    assert normalize_for_match("") == ""


def test_contains_normalized() -> None:
    assert contains_normalized("POS ALIŞVERİŞ MİGROS KADIKÖY", "migros")
    assert contains_normalized("Kahve Dünyası", "KAHVE DUNYASI")
    assert not contains_normalized("Getir", "migros")
    assert contains_normalized("herhangi", "")


def test_slugify() -> None:
    assert slugify("Yemek & Kafe") == "yemek_kafe"
    assert slugify("  Eğitim / Kırtasiye ") == "egitim_kirtasiye"
    assert slugify("İŞ") == "is"
