"""Mağaza adını düzeltme ve fişin içeriğinden kategori tahmini."""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from parapusula.utils.text import normalize_for_match, turkish_lower, turkish_upper


@dataclass(frozen=True)
class Brand:
    """Tanınan bir marka: aranan normalize ad, okunaklı yazımı ve olağan kategorisi."""

    keyword: str
    name: str
    category_id: str


BRANDS: tuple[Brand, ...] = (
    Brand("migros", "Migros", "market"),
    Brand("a101", "A101", "market"),
    Brand("yeni magazacilik", "A101", "market"),
    Brand("bim birlesik", "BİM", "market"),
    Brand("sok market", "ŞOK", "market"),
    Brand("carrefour", "CarrefourSA", "market"),
    Brand("file market", "File Market", "market"),
    Brand("macrocenter", "Macrocenter", "market"),
    Brand("tarim kredi", "Tarım Kredi Market", "market"),
    Brand("starbucks", "Starbucks", "yemek_kafe"),
    Brand("kahve dunyasi", "Kahve Dünyası", "yemek_kafe"),
    Brand("espressolab", "Espressolab", "yemek_kafe"),
    Brand("simit sarayi", "Simit Sarayı", "yemek_kafe"),
    Brand("burger king", "Burger King", "yemek_kafe"),
    Brand("mcdonald", "McDonald's", "yemek_kafe"),
    Brand("dominos", "Domino's", "yemek_kafe"),
    Brand("popeyes", "Popeyes", "yemek_kafe"),
    Brand("gratis", "Gratis", "kisisel_bakim"),
    Brand("watsons", "Watsons", "kisisel_bakim"),
    Brand("rossmann", "Rossmann", "kisisel_bakim"),
    Brand("teknosa", "Teknosa", "teknoloji"),
    Brand("mediamarkt", "MediaMarkt", "teknoloji"),
    Brand("media markt", "MediaMarkt", "teknoloji"),
    Brand("vatan bilgisayar", "Vatan Bilgisayar", "teknoloji"),
    Brand("lc waikiki", "LC Waikiki", "giyim"),
    Brand("defacto", "DeFacto", "giyim"),
    Brand("koton", "Koton", "giyim"),
    Brand("decathlon", "Decathlon", "giyim"),
    Brand("ikea", "IKEA", "diger"),
    Brand("d&r", "D&R", "egitim"),
    Brand("opet", "Opet", "ulasim"),
    Brand("shell", "Shell", "ulasim"),
    Brand("petrol ofisi", "Petrol Ofisi", "ulasim"),
)

# Mağazanın türünü söyleyen kelimeler (normalize edilmiş): kategori kimliği → kelimeler.
# fmt: off
SHOP_WORDS: dict[str, tuple[str, ...]] = {
    "yemek_kafe": (
        "kahve", "kafe", "cafe", "coffee", "simit", "pide", "lahmacun", "kebap", "doner", "bufe",
        "lokanta", "restoran", "restaurant", "pastane", "borek", "firin", "kofte", "corba",
        "pizza", "burger", "tatli", "dondurma", "yemek", "cay evi", "kantin",
    ),
    "market": (
        "market", "bakkal", "manav", "kasap", "sarkuteri", "kuruyemis",
    ),
    "saglik": (
        "eczane", "hastane", "poliklinik", "optik", "medikal",
    ),
    "egitim": (
        "kirtasiye", "kitabevi", "kitap", "fotokopi", "copy",
    ),
    "kisisel_bakim": (
        "kuafor", "berber", "kozmetik", "parfumeri",
    ),
    "ulasim": (
        "petrol", "otopark", "akaryakit", "turizm", "taksi",
    ),
    "giyim": (
        "giyim", "tekstil", "ayakkabi", "tuhafiye", "butik",
    ),
    "eglence": (
        "sinema", "tiyatro", "bowling", "oyun salonu",
    ),
    "teknoloji": (
        "bilgisayar", "elektronik", "telekom", "iletisim",
    ),
}
# fmt: on

# Yazı tanıma noktalı harfleri kaçırabilir ("KITAP MÜZIK"); sık geçen kelimelerin doğrusu.
_SPELLING_WORDS = """
Eczanesi Kitap Kitabevi Müzik Simit Dünyası Kırtasiye Pide Lahmacun Büfe Döner Köfte Çiğköfte
Fırın Fırını Pastanesi Lokantası Restoran Kahve Kahvesi Kafe Çay Bahçesi Evi Market Süpermarket
Hipermarket Kasap Manav Şarküteri Kuruyemiş Kampüs Üniversite Üniversitesi Yemekhanesi Kantin
Kantini Köşe Güneş Yıldız İstanbul Ankara İzmir Eskişehir Kuaför Berber Kozmetik Parfümeri Giyim
Ayakkabı Otopark Petrol Çiçekçilik Tatlı Börek Tuhafiye Bilgisayar İletişim Elektronik Optik
Sinema Bilet Halk Ekmek Şube Şubesi
"""
SPELLINGS: dict[str, str] = {normalize_for_match(word): word for word in _SPELLING_WORDS.split()}

# Fişteki ürünlerden kategori: kategori kimliği → ürün adında aranan kelimeler.
# fmt: off
ITEM_WORDS: dict[str, tuple[str, ...]] = {
    "yemek_kafe": (
        "kahve", "latte", "americano", "espresso", "cappuccino", "tost", "doner", "durum",
        "lahmacun", "pide", "kebap", "kofte", "corba", "menu", "pizza", "hamburger", "ayran",
        "servis", "garson", "adana", "iskender", "pogaca", "borek", "kunefe", "baklava",
    ),
    "market": (
        "ekmek", "sut", "yumurta", "peynir", "makarna", "domates", "patates", "sogan", "yogurt",
        "deterjan", "havlu", "poset", "pirinc", "zeytin", "bulgur", "un ", "seker", "salca",
        "muz", "elma", "tavuk", "kiyma", "biskuvi", "cips", "cikolata", "maden suyu",
    ),
    "egitim": (
        "kalem", "defter", "fotokopi", "kitap", "silgi", "cetvel", "dosya", "cikti", "spiral",
    ),
    "saglik": (
        "ilac", "recete", "katilim payi", "vitamin", "parol", "surup", "tablet", "maske",
    ),
    "kisisel_bakim": (
        "sampuan", "sabun", "dis macunu", "deodorant", "krem", "parfum", "ruj", "tiras", "ped ",
    ),
    "ulasim": (
        "kursunsuz", "motorin", "benzin", "dolum", "bilet", "otopark", "akaryakit", "hgs",
    ),
    "giyim": (
        "pantolon", "gomlek", "ayakkabi", "corap", "kazak", "tisort", "t-shirt", "mont",
        "elbise",
    ),
    "eglence": (
        "sinema", "bowling", "bilardo", "konser",
    ),
}
# fmt: on

# Mağaza adı olamayacak satırlar: karşılama, belge adı, adres, vergi bilgisi.
_NOT_A_NAME = re.compile(
    r"hos ?geldi|tesekkur|iyi gunler|bilgi fisi|satis fisi|mali degeri|e-?arsiv|fatura|"
    r"\bfis\b|fis no|\btarih\b|\bsaat\b|\bkasa\b|kasiyer|\bmah\b|\bmah[.]|mahalle|"
    r"\bcad\b|\bcad[.]|cadde|\bsok\b[. ]*(no|\d)|sokak|\bsk[.]|\bblv|bulvar|\bno ?[:.]|\bkat ?[:.]|"
    r"\bv[.]? ?d\b|vergi|\bvkn\b|\btckn\b|\bmersis\b|\btel\b|telefon|www|http|@|[.]com|"
    r"^t[.]?c[.]?$|\bnusha|musteri|isyeri|terminal|\bsube(si)?\s*:?$|toptan|yurtici"
)
_COMPANY_SUFFIX = re.compile(
    r"\b(a[. ]?s|as|ltd|sti|san|tic|ticaret|limited|sirketi|anonim|paz|pazarlama|ith|ihr|"
    r"ithalat|ihracat|sanayi|gida|insaat|ins|turizm|tur|hizmetleri|hizm|isletmeleri|isl|"
    r"isletmeciligi|magazalar|magazacilik|marketler|petrolculuk|"
    r"dis|ic|mad|nak|tem|teks|tekstil|urunleri|urun|mamulleri)\b[.,]*"
)


def _starts_a_word(text: str, word: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(word)}", text) is not None


def fuzzy_contains(text: str, keyword: str) -> bool:
    """Normalize metinde anahtar kelimeyi arar; uzun kelimelerde bir harf hatasını hoş görür."""
    if keyword in text:
        # "bim" gibi kısa kelimeler başka bir kelimenin içinde sayılmaz.
        starts_word = re.search(rf"(?<![a-z0-9]){re.escape(keyword)}", text)
        return len(keyword) > 4 or starts_word is not None
    if len(keyword) < 6:
        return False
    size = len(keyword)
    windows = (text[start : start + size] for start in range(max(len(text) - size + 1, 0)))
    return any(
        window[0] == keyword[0] and SequenceMatcher(None, window, keyword).ratio() >= 0.86
        for window in windows
    )


def known_brand(text: str) -> Brand | None:
    """Metinde geçen bilinen markayı verir."""
    normalized = normalize_for_match(text)
    return next((brand for brand in BRANDS if fuzzy_contains(normalized, brand.keyword)), None)


def could_be_name(text: str) -> bool:
    """Satırın mağaza adı olabilecek kadar harf taşıyıp taşımadığını söyler."""
    normalized = normalize_for_match(text)
    letters = sum(char.isalpha() for char in normalized)
    digits = sum(char.isdigit() for char in normalized)
    return letters >= 3 and letters > 2 * digits and not _NOT_A_NAME.search(normalized)


def _title(word: str) -> str:
    if not any(char.isalpha() for char in word) or "&" in word:
        return word
    folded = normalize_for_match(word)
    if folded in {"ve", "ile"}:
        return turkish_lower(word)
    if folded in SPELLINGS:
        return SPELLINGS[folded]
    return turkish_upper(word[0]) + turkish_lower(word[1:])


def tidy_name(text: str) -> str:
    """Mağaza adından şirket eklerini atar, okunaklı yazıma çevirir.

    Örnek: "ÖZLEM ECZANESİ LTD. ŞTİ." → "Özlem Eczanesi".
    """
    words = text.replace("*", " ").split()
    kept: list[str] = []
    for word in words:
        folded = normalize_for_match(word).strip(".,")
        if kept and (_COMPANY_SUFFIX.fullmatch(folded) or _COMPANY_SUFFIX.fullmatch(folded + ".")):
            break
        kept.append(word)
    # "Sütaş San. ve Tic." gibi adlarda ek atılınca sonda bağlaç kalmasın.
    while len(kept) > 1 and normalize_for_match(kept[-1]) in {"ve", "ic", "dis"}:
        kept.pop()
    return " ".join(_title(word) for word in kept).strip(" .,:;-*")


def shop_category(name: str) -> str | None:
    """Mağaza adındaki türe bakar: "Özlem Eczanesi" → sağlık."""
    text = normalize_for_match(name)
    for category_id, words in SHOP_WORDS.items():
        if any(_starts_a_word(text, word) or fuzzy_contains(text, word) for word in words):
            return category_id
    return None


def item_category(names: list[tuple[str, int]]) -> str | None:
    """Ürün adlarından kategori tahmin eder; tutarı büyük ürünün oyu daha ağırdır."""
    votes: dict[str, int] = {}
    for name, amount in names:
        text = f"{normalize_for_match(name)} "
        for category_id, words in ITEM_WORDS.items():
            if any(_starts_a_word(text, word) for word in words):
                votes[category_id] = votes.get(category_id, 0) + max(amount, 1)
                break
    return max(votes, key=lambda key: votes[key]) if votes else None
