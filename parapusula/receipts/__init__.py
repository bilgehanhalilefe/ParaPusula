"""Fiş okuma: telefonda tanınan yazılardan harcama bilgisi çıkarma.

Fotoğraf bu pakete hiç gelmez. Yazı tanıma telefonda yapılır; buraya yalnızca
tanınan metin parçaları ve fotoğraftaki yerleri ulaşır.
"""

from parapusula.receipts.layout import TextBox
from parapusula.receipts.reader import ReceiptReading, ReceiptService

__all__ = ["ReceiptReading", "ReceiptService", "TextBox"]
