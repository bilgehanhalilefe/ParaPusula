"""Uygulamaya özel hata sınıfları.

Bütün hatalar ``ParaPusulaError`` sınıfından türer. Arayüz bu sınıfı yakalayıp
``user_message`` alanındaki Türkçe ve anlaşılır mesajı gösterir; kullanıcıya
asla ham traceback gösterilmez.
"""


class ParaPusulaError(Exception):
    """Uygulamadaki bütün beklenen hataların temel sınıfı.

    Args:
        message: Kullanıcıya gösterilebilecek Türkçe hata mesajı.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = message


class ValidationError(ParaPusulaError):
    """Girilen ya da yüklenen veri kurallara uymadığında fırlatılır."""


class NotFoundError(ParaPusulaError):
    """İstenen kayıt (işlem, kategori, hedef vb.) bulunamadığında fırlatılır."""


class StorageError(ParaPusulaError):
    """Dosya okuma, yazma veya yedekleme sırasında bir sorun çıktığında fırlatılır."""


class DataImportError(ParaPusulaError):
    """Banka ekstresi ya da TÜFE dosyası içe aktarılamadığında fırlatılır."""


class NewerSchemaError(StorageError):
    """Dosya uygulamanın daha yeni bir sürümüyle yazılmış; içerik bozuk değildir."""
