"""CSV dosyalarını kodlama ve ayırıcıyı otomatik algılayarak okuma.

Türk bankalarının ekstreleri farklı kodlamalarla gelebilir: UTF-8,
BOM'lu UTF-8 (Excel'den kaydedilen), Windows-1254 (cp1254) ve ISO-8859-9.
Ayırıcı genellikle ";" olur, çünkü Türkçede ondalık ayırıcı virgüldür.
"""

import csv
import io

from parapusula.exceptions import DataImportError
from parapusula.utils.text import normalize_for_match

SUPPORTED_DELIMITERS: tuple[str, ...] = (";", ",", "\t", "|")
HEADER_SEARCH_ROWS = 40
_DATE_WORDS = ("tarih", "date")
_AMOUNT_WORDS = ("tutar", "miktar", "amount", "borc", "alacak")


def find_header_row(rows: list[list[str]]) -> int | None:
    """Sütun başlıklarının olduğu satırın sırasını bulur.

    Banka ekstreleri tablodan önce hesap sahibi, IBAN, dönem gibi satırlar
    içerebilir. Başlık satırı, hem tarih hem tutar sütununu ayrı hücrelerde
    adlandıran ilk satırdır. Bulunamazsa ``None``.
    """
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        cells = [normalize_for_match(cell) for cell in row]
        dates = {i for i, cell in enumerate(cells) if any(w in cell for w in _DATE_WORDS)}
        amounts = {i for i, cell in enumerate(cells) if any(w in cell for w in _AMOUNT_WORDS)}
        filled = sum(1 for cell in cells if cell)
        if filled >= 3 and dates and amounts - dates:
            return index
    return None


def detect_encoding(raw: bytes) -> str:
    """Bayt dizisinin kodlamasını tahmin eder.

    Sıra: UTF-16 BOM'u varsa utf-16 → UTF-8 BOM'u varsa utf-8-sig
    → geçerli UTF-8 ise utf-8 → 0x80-0x9F
    aralığında bayt varsa cp1254 (bu aralık ISO-8859-9'da kontrol
    karakteridir, cp1254'te ise "€", "‰" gibi işaretlerdir) → değilse
    iso-8859-9. Türkçe harfler iki tek baytlı kodlamada aynı yerdedir.
    """
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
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


def _is_consistent(lines: list[str], delimiter: str) -> bool:
    """Başlık birden çok sütuna bölünüyor ve satırların çoğu aynı sayıda sütun içeriyor mu."""
    counts = [len(next(csv.reader([line], delimiter=delimiter))) for line in lines]
    header = counts[0]
    return header > 1 and sum(1 for count in counts if count == header) * 2 >= len(counts)


def detect_delimiter(text: str) -> str:
    """İlk satırlara bakarak ayırıcıyı (";", ",", sekme ya da "|") seçer.

    Önce ekstre başlığını (tarih ve tutar sütunları) ayrı hücrelere bölebilen
    ayırıcı aranır; tablodan önceki hesap bilgisi satırları böylece yanıltmaz.
    Bulunamazsa tutarlılığa bakılır.

    Bir ayırıcı, başlığı birden çok sütuna bölüyorsa ve satırların çoğu
    başlıkla aynı sayıda sütun içeriyorsa "tutarlı" sayılır. Tırnak içindeki
    karakterler csv modülü tarafından doğru yorumlanır. İkisi de tutarlıysa
    ";" seçilir (Türkçe tutarlardaki virgüller yanıltmasın diye).
    """
    lines = [line for line in text.splitlines() if line.strip()][:HEADER_SEARCH_ROWS]
    if not lines:
        raise DataImportError("Dosya boş.")
    for delimiter in SUPPORTED_DELIMITERS:
        rows = [next(csv.reader([line], delimiter=delimiter), []) for line in lines]
        if find_header_row(rows) is not None:
            return delimiter
    lines = lines[:10]
    for delimiter in SUPPORTED_DELIMITERS:
        if _is_consistent(lines, delimiter):
            return delimiter
    return ";"


def decode_bytes(raw: bytes) -> tuple[str, str]:
    """Baytları algılanan kodlamayla metne çevirir.

    Returns:
        (metin, kodlama adı)
    """
    encoding = detect_encoding(raw)
    try:
        return raw.decode(encoding).replace("\x00", ""), encoding
    except UnicodeDecodeError as exc:
        raise DataImportError("Dosyanın karakter kodlaması anlaşılamadı.") from exc


def read_csv_rows(raw: bytes) -> tuple[list[list[str]], str, str]:
    """CSV baytlarını satır listesine çevirir.

    Returns:
        (satırlar, kodlama, ayırıcı). Boş satırlar atlanır.

    Raises:
        DataImportError: Dosya boşsa ya da CSV olarak okunamıyorsa.
    """
    text, encoding = decode_bytes(raw)
    try:
        rows, delimiter = _split_rows(text)
    except csv.Error as exc:
        raise DataImportError(
            "Dosya CSV olarak okunamadı; tırnak işaretleri ya da hücreler hatalı olabilir."
        ) from exc
    if not rows:
        raise DataImportError("Dosya boş.")
    return rows, encoding, delimiter


def _split_rows(text: str) -> tuple[list[list[str]], str]:
    """Metni algılanan ayırıcıyla hücrelere böler; boş satırları atlar."""
    delimiter = detect_delimiter(text)
    rows = [
        [cell.strip() for cell in row]
        for row in csv.reader(io.StringIO(text), delimiter=delimiter)
        if any(cell.strip() for cell in row)
    ]
    return rows, delimiter
