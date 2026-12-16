"""CSV dosyalarını kodlama ve ayırıcıyı otomatik algılayarak okuma.

Türk bankalarının ekstreleri farklı kodlamalarla gelebilir: UTF-8,
BOM'lu UTF-8 (Excel'den kaydedilen), Windows-1254 (cp1254) ve ISO-8859-9.
Ayırıcı genellikle ";" olur, çünkü Türkçede ondalık ayırıcı virgüldür.
"""

import csv
import io

from parapusula.exceptions import DataImportError

SUPPORTED_DELIMITERS: tuple[str, ...] = (";", ",")


def detect_encoding(raw: bytes) -> str:
    """Bayt dizisinin kodlamasını tahmin eder.

    Sıra: BOM varsa utf-8-sig → geçerli UTF-8 ise utf-8 → 0x80-0x9F
    aralığında bayt varsa cp1254 (bu aralık ISO-8859-9'da kontrol
    karakteridir, cp1254'te ise "€", "‰" gibi işaretlerdir) → değilse
    iso-8859-9. Türkçe harfler iki tek baytlı kodlamada aynı yerdedir.
    """
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    else:
        return "utf-8"
    if any(0x80 <= byte <= 0x9F for byte in raw):
        return "cp1254"
    return "iso-8859-9"


def detect_delimiter(text: str) -> str:
    """İlk satırlara bakarak ";" ya da "," ayırıcısını seçer.

    Tırnak içindeki karakterler sayılmaz. ";" satırların çoğunda varsa ";"
    seçilir (Türkçe tutarlardaki virgüller yanıltmasın diye ";" önceliklidir).
    """
    lines = [line for line in text.splitlines() if line.strip()][:10]
    if not lines:
        raise DataImportError("Dosya boş.")
    semicolon_lines = 0
    for line in lines:
        fields = next(csv.reader([line], delimiter=";"))
        if len(fields) > 1:
            semicolon_lines += 1
    return ";" if semicolon_lines * 2 >= len(lines) else ","


def decode_bytes(raw: bytes) -> tuple[str, str]:
    """Baytları algılanan kodlamayla metne çevirir.

    Returns:
        (metin, kodlama adı)
    """
    encoding = detect_encoding(raw)
    try:
        return raw.decode(encoding), encoding
    except UnicodeDecodeError as exc:  # pragma: no cover - tek baytlı kodlamalar hata vermez
        raise DataImportError("Dosyanın karakter kodlaması anlaşılamadı.") from exc


def read_csv_rows(raw: bytes) -> tuple[list[list[str]], str, str]:
    """CSV baytlarını satır listesine çevirir.

    Returns:
        (satırlar, kodlama, ayırıcı). Boş satırlar atlanır.

    Raises:
        DataImportError: Dosya boşsa.
    """
    text, encoding = decode_bytes(raw)
    delimiter = detect_delimiter(text)
    rows = [
        [cell.strip() for cell in row]
        for row in csv.reader(io.StringIO(text), delimiter=delimiter)
        if any(cell.strip() for cell in row)
    ]
    if not rows:
        raise DataImportError("Dosya boş.")
    return rows, encoding, delimiter
