# Yazı tanıma modelleri

| Dosya | Ne yapar | Kaynak |
| --- | --- | --- |
| `det.onnx` | Fotoğrafta yazı satırlarını bulur | PP-OCRv5 mobile det (PaddleOCR) |
| `rec-latin.onnx` | Satırdaki harfleri okur | latin PP-OCRv5 mobile rec (PaddleOCR) |
| `rec-latin.txt` | Modelin tanıdığı harflerin listesi | aynı |

PaddleOCR modelleri Apache 2.0 lisanslıdır (`LICENSE`). ONNX biçimine çevrilmiş
hâlleri github.com/PT-Perkasa-Pilar-Utama/ppu-paddle-ocr-models adresinden alındı.
Modeller değiştirilmedi; fotoğrafı satırlara ayırma, düzleştirme ve çözme
adımları `js/ocr/` klasöründedir.
