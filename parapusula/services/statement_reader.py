"""Banka ekstresi dosyasını (CSV/XLSX) okuma ve sütun eşleme.

Okuma iki adımdır: önce dosya ham metin tablosuna çevrilir
(``read_statement``), sonra kullanıcının seçtiği sütun eşlemesiyle her satır
tarih, açıklama ve işaretli tutara dönüştürülür (``parse_row``).
"""

import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import PurePath
from typing import Any

from openpyxl import load_workbook

from parapusula.exceptions import DataImportError, ValidationError
from parapusula.services.csv_reading import find_header_row, read_csv_rows
from parapusula.utils.money import format_amount, parse_amount, round_to_kurus
from parapusula.utils.text import normalize_for_match

# "01.06.2026 14:30", "2026-06-01T14:30:05": saat kısmı kullanılmaz.
# Bir hesap ekstresinin aşmayacağı sınırlar.
MAX_UNPACKED_BYTES = 60_000_000
MAX_ROWS = 20_000
MAX_COLUMNS = 200

_TIME_SUFFIX = re.compile(r"(?<=\d)[\sT-]+\d{1,2}[:.]\d{2}([:.]\d{2})?(\.\d+)?$")


class DateFormat(StrEnum):
    """Ekstrelerde görülen tarih biçimleri."""

    DMY_DOT = "%d.%m.%Y"
    DMY_SLASH = "%d/%m/%Y"
    ISO = "%Y-%m-%d"

    @property
    def label(self) -> str:
        """Arayüzde gösterilecek ad."""
        return {"%d.%m.%Y": "gg.aa.yyyy", "%d/%m/%Y": "gg/aa/yyyy", "%Y-%m-%d": "yyyy-aa-gg"}[
            self.value
        ]


@dataclass(frozen=True)
class RawStatement:
    """Dosyadan okunan ham tablo (bütün hücreler metin)."""

    columns: list[str]
    rows: list[list[str]]
    encoding: str | None
    delimiter: str | None
    file_type: str
    first_row_number: int = 2


@dataclass(frozen=True)
class ColumnMapping:
    """Kullanıcının seçtiği sütun eşlemesi.

    Tutar ya tek bir sütundan (eksi = gider, artı = gelir) ya da ayrı
    borç/alacak sütunlarından okunur. ``invert_sign`` işaret kuralını tersine
    çevirir (bazı bankalar gideri artı yazar).
    """

    date_column: str
    description_column: str
    amount_column: str | None = None
    debit_column: str | None = None
    credit_column: str | None = None
    date_format: DateFormat = DateFormat.DMY_DOT
    invert_sign: bool = False

    def validate(self, columns: list[str]) -> None:
        """Eşlemenin dosyadaki sütunlarla uyumlu olduğunu denetler.

        Raises:
            DataImportError: Zorunlu sütunlar seçilmemişse ya da dosyada yoksa.
        """
        if not self.amount_column and not (self.debit_column or self.credit_column):
            raise DataImportError("Tutar sütununu ya da borç/alacak sütunlarını seçin.")
        selected = [
            self.date_column,
            self.description_column,
            self.amount_column,
            self.debit_column,
            self.credit_column,
        ]
        for column in selected:
            if column and column not in columns:
                raise DataImportError(f"'{column}' sütunu dosyada yok.")


def _cell_to_text(value: Any) -> str:
    """Excel hücresini metne çevirir; sayılar belirsiz kalmasın diye Türkçe biçime getirilir."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int | float):
        # Excel sayıları ikili kayan noktadır; str() en kısa doğru gösterimi
        # verir ve Decimal ile kuruşa yuvarlanır. "1.234" gibi belirsiz bir
        # metin oluşmasın diye virgüllü Türkçe biçim kullanılır.
        kurus = round_to_kurus(Decimal(str(value)) * 100)
        return format_amount(kurus, symbol=False).replace(".", "")
    return str(value).strip()


def _read_xlsx(raw: bytes) -> list[list[str]]:
    try:
        # Excel dosyası sıkıştırılmış bir pakettir; küçük görünüp açılınca belleği
        # dolduracak kadar büyüyebilir. Açılmış boyutu önceden denetlenir.
        with zipfile.ZipFile(io.BytesIO(raw)) as package:
            unpacked = sum(entry.file_size for entry in package.infolist())
        if unpacked > MAX_UNPACKED_BYTES:
            raise DataImportError("Excel dosyası çok büyük.")
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except DataImportError:
        raise
    except Exception as exc:  # openpyxl çok çeşitli hata türleri fırlatabilir
        raise DataImportError("Excel dosyası açılamadı.") from exc
    sheet = workbook.worksheets[0]
    rows = [
        [_cell_to_text(cell) for cell in row]
        for row in sheet.iter_rows(values_only=True)
        if any(cell not in (None, "") for cell in row)
    ]
    workbook.close()
    return rows


def _unique_names(cells: list[str]) -> list[str]:
    """Boş başlıkları adlandırır, aynı adlı sütunları numaralar ("Tutar", "Tutar (2)")."""
    names: list[str] = []
    for index, cell in enumerate(cells):
        base = cell or f"Sütun {index + 1}"
        name, counter = base, 2
        while name in names:
            name, counter = f"{base} ({counter})", counter + 1
        names.append(name)
    return names


def read_statement(raw: bytes, filename: str) -> RawStatement:
    """CSV ya da XLSX ekstresini ham tabloya çevirir. Tarih ve tutar sütunlarını adlandıran
    satır başlıktır; ondan önceki hesap bilgisi satırları atlanır. Böyle bir satır
    yoksa ilk dolu satır başlık kabul edilir.

    Raises:
        DataImportError: Dosya türü desteklenmiyorsa, boşsa ya da okunamazsa.
    """
    suffix = PurePath(filename).suffix.lower()
    encoding = delimiter = None
    if suffix == ".csv":
        rows, encoding, delimiter = read_csv_rows(raw)
    elif suffix == ".xlsx":
        rows = _read_xlsx(raw)
    else:
        raise DataImportError("Yalnızca .csv ve .xlsx dosyaları destekleniyor.")
    skipped = find_header_row(rows) or 0
    rows = rows[skipped:]
    if len(rows) < 2:
        raise DataImportError("Dosyada başlık satırından sonra veri yok.")
    if len(rows) > MAX_ROWS or len(rows[0]) > MAX_COLUMNS:
        raise DataImportError("Dosya bir hesap ekstresine göre çok büyük.")
    header = _unique_names(rows[0])
    width = len(header)
    body = [(row + [""] * width)[:width] for row in rows[1:]]
    return RawStatement(header, body, encoding, delimiter, suffix.lstrip("."), skipped + 2)


def suggest_mapping(columns: list[str]) -> ColumnMapping | None:
    """Sütun adlarına bakarak eşleme önerir; tarih ve açıklama bulunamazsa ``None``.

    Anahtar kelimeler öncelik sırasıyla aranır ve bir sütun yalnızca bir alana
    atanır ("İşlem Tarihi" sütunu hem tarih hem açıklama sanılmasın diye).
    """
    normalized = {column: normalize_for_match(column) for column in columns}
    used: set[str] = set()

    def find(*keywords: str) -> str | None:
        for keyword in keywords:
            for column, name in normalized.items():
                if column not in used and keyword in name:
                    used.add(column)
                    return column
        return None

    date_column = find("tarih", "date")
    description_column = find("aciklama", "description", "detay", "islem")
    if not date_column or not description_column:
        return None
    return ColumnMapping(
        date_column=date_column,
        description_column=description_column,
        amount_column=find("tutar", "miktar", "amount"),
        debit_column=find("borc"),
        credit_column=find("alacak"),
    )


def suggest_date_format(statement: RawStatement, column: str) -> DateFormat:
    """Sütundaki ilk dolu hücrelerin çoğuna uyan tarih biçimini önerir."""
    index = statement.columns.index(column)
    cells = [row[index].strip() for row in statement.rows if row[index].strip()][:30]

    def score(date_format: DateFormat) -> int:
        return sum(1 for cell in cells if _matches(cell, date_format))

    return max(DateFormat, key=score)


def _matches(text: str, date_format: DateFormat) -> bool:
    try:
        datetime.strptime(_TIME_SUFFIX.sub("", text), date_format.value)
    except ValueError:
        return False
    return True


def parse_statement_date(text: str, date_format: DateFormat) -> date:
    """Ekstre tarihini seçilen biçimle (olmazsa ISO biçimiyle) ayrıştırır.

    Raises:
        ValidationError: Tarih anlaşılamazsa.
    """
    value = _TIME_SUFFIX.sub("", text.strip())
    for pattern in (date_format.value, DateFormat.ISO.value):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    raise ValidationError(f"'{text}' tarihi {date_format.label} biçiminde değil.")


def parse_signed_amount(row: dict[str, str], mapping: ColumnMapping) -> int:
    """Satırdan işaretli tutarı (kuruş) okur: eksi gider, artı gelir.

    Raises:
        ValidationError: Tutar okunamazsa ya da sıfırsa.
    """
    if mapping.amount_column:
        signed = parse_amount(row[mapping.amount_column], allow_negative=True)
    else:
        debit_text = row.get(mapping.debit_column or "", "").strip()
        credit_text = row.get(mapping.credit_column or "", "").strip()
        debit = abs(parse_amount(debit_text, allow_negative=True)) if debit_text else 0
        credit = abs(parse_amount(credit_text, allow_negative=True)) if credit_text else 0
        signed = credit - debit
    if signed == 0:
        raise ValidationError("Tutar sıfır ya da boş.")
    return -signed if mapping.invert_sign else signed
