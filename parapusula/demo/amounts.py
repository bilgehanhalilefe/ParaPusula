"""Demo verisinin bütün tutarları ve olasılıkları (TL cinsinden).

Persona: Ayşe, 20 yaşında, bilgisayar mühendisliği 2. sınıf öğrencisi.
Yurtta kalıyor; KYK bursu, aile harçlığı ve hafta sonu yarı zamanlı iş
geliri var.

Fiyatlar değiştikçe yalnızca bu dosyayı güncellemek yeterlidir. Değerler
2026 sonu Türkiye koşulları için yaklaşık, makul tahminlerdir; resmî bir
kaynağa dayanmaz.
"""

# ---------------------------------------------------------------------------
# Düzenli işlemler: (ad, tür, kategori, tutar TL, ayın günü, ödeme yöntemi)
# ---------------------------------------------------------------------------
RECURRING_INCOME = (
    ("Harçlık (aile)", "harclik", 9_000, 1, "transfer"),
    ("KYK bursu", "burs_kyk", 4_000, 5, "transfer"),
)
RECURRING_EXPENSES = (
    ("Yurt ücreti", "kira_yurt", 5_000, 1, "transfer"),
    ("Telefon faturası", "faturalar", 450, 10, "debit_card"),
    ("Müzik aboneliği", "abonelikler", 109, 15, "credit_card"),
    ("Video aboneliği", "abonelikler", 230, 20, "credit_card"),
)

# Haftalık düzenli gelir: (ad, kategori, tutar TL, haftanın günü 1=Pzt..7=Paz, ödeme yöntemi)
# Hafta sonu yarı zamanlı kafe işi: ücret her pazar sabit olarak ödenir. Düzenli
# kural olduğu için ay sonu tahmini, ayın kalanındaki ödemeleri de hesaba katar.
WEEKLY_INCOME = (("Hafta sonu kafe işi", "maas", 1_400, 7, "transfer"),)

# ---------------------------------------------------------------------------
# Değişken harcamalar: (en az, en çok) TL
#
# Tutarlar iki düzgün dağılımlı sayının ortalaması olarak üretilir (üçgen
# dağılım): değerler aralığın ortasında yoğunlaşır, uçlar seyrek görülür.
# Gerçek harcamalara daha çok benzer ve olağandışı harcama tespitinde
# yerleştirilmemiş "yanlış alarm" üretmez.
# ---------------------------------------------------------------------------
MARKET = (250, 600)
MARKET_DAYS = (1, 5)  # haftada 1-2 alışveriş: salı (ara sıra) ve cumartesi (her hafta)
MARKET_SECOND_TRIP_PROBABILITY = 0.45

WEEKDAY_FOOD = (70, 260)  # kahve, simit, yemekhane, öğle yemeği
WEEKDAY_FOOD_PROBABILITY = 0.6
WEEKEND_FOOD = (150, 360)  # arkadaşlarla yemek, sipariş
WEEKEND_FOOD_PROBABILITY = 0.45

TRANSIT_TOPUP = (200, 400)  # her pazartesi İstanbulkart dolumu
TAXI = (200, 380)
TAXI_GROWTH_PER_MONTH = 1  # her ay bir taksi yolculuğu daha: ulaşım aydan aya artar

WEEKEND_FUN = (150, 350)
WEEKEND_FUN_PROBABILITY = 0.6

CLOTHING = (400, 1_200)
CLOTHING_PROBABILITY = 0.6
PERSONAL_CARE = (150, 400)
HEALTH = (90, 300)
HEALTH_PROBABILITY = 0.35
OTHER = (50, 200)
OTHER_PER_MONTH = 1
TECH_SMALL = (100, 350)
TECH_PER_MONTH = 2

# Dönem başı (şubat ve eylül) kitap ve kırtasiye
TERM_START_MONTHS = (2, 9)
TERM_BOOKS = (1_500, 2_500)
REGULAR_STATIONERY = (60, 180)

# ---------------------------------------------------------------------------
# Bilinçli senaryolar
# ---------------------------------------------------------------------------
ELECTRONICS_ANOMALY = ("Telefon ekranı değişimi", "teknoloji", 12_500)  # 2 ay önce
DINNER_ANOMALY = ("Doğum günü yemeği (arkadaşlarla)", "yemek_kafe", 1_850)  # geçen ay
CONCERT_OVERSPEND = ("Konser bileti", "eglence", 1_600)  # 3 ay önce: eğlence bütçesi aşılır

# Aylık bütçe limitleri (TL)
BUDGETS = {
    "market": 3_000,
    "yemek_kafe": 3_600,
    "ulasim": 1_900,
    "eglence": 1_300,
    "giyim": 1_000,
    "teknoloji": 800,
    "kisisel_bakim": 500,
    "egitim": 600,
}

# Hedefler: (ad, hedef TL, kaç ay sonra, aylık katkı TL, katkı yapılan ay sayısı)
GOALS = (
    ("Yeni laptop", 45_000, 8, 1_000, 6),  # geride kalan hedef
    ("Kablosuz kulaklık", 4_000, 2, 600, 6),  # tamamlanmaya yakın hedef
)
