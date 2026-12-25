"""Telefondan gelen isteklerin biçimi.

Burada yalnızca tür ve uzunluk denetlenir. Tutarın sınırı, kategorinin varlığı
gibi asıl kurallar ``parapusula`` paketindedir ve iki sürümde de aynıdır.
"""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from parapusula.enums import Frequency, PaymentMethod, TransactionKind, TransactionSource
from parapusula.services.notices import NoticeKind

Kurus = Annotated[int, Field(strict=True, gt=0)]
ShortText = Annotated[str, Field(max_length=200)]
Identifier = Annotated[str, Field(min_length=1, max_length=64)]


class Body(BaseModel):
    """Bilinmeyen alan kabul etmeyen istek gövdesi."""

    model_config = ConfigDict(extra="forbid")


class Credentials(Body):
    username: Annotated[str, Field(max_length=60)]
    password: Annotated[str, Field(max_length=300)]


class NewAccount(Credentials):
    with_sample: bool = False


class Recovery(Body):
    username: Annotated[str, Field(max_length=60)]
    code: Annotated[str, Field(max_length=60)]
    password: Annotated[str, Field(max_length=300)]


class PasswordChange(Body):
    current: Annotated[str, Field(max_length=300)]
    password: Annotated[str, Field(max_length=300)]


class PasswordOnly(Body):
    password: Annotated[str, Field(max_length=300)] = ""


class TransactionBody(Body):
    kind: TransactionKind
    amount: Kurus
    date: date
    category_id: Identifier
    description: ShortText = ""
    payment_method: PaymentMethod = PaymentMethod.DEBIT_CARD


class NewTransaction(TransactionBody):
    """Kimliği telefon verir: internet kesilip istek iki kez gelirse kayıt tek kalır."""

    id: Annotated[str, Field(pattern=r"^[0-9a-f-]{36}$")]
    source: TransactionSource = TransactionSource.MANUAL
    remember_shop: Annotated[str, Field(max_length=60)] = ""


class ReceiptLine(Body):
    text: Annotated[str, Field(max_length=200)]
    cx: float
    cy: float
    width: Annotated[float, Field(ge=0)]
    height: Annotated[float, Field(ge=0)]
    angle: Annotated[float, Field(ge=-1.6, le=1.6)] = 0.0
    score: Annotated[float, Field(ge=0, le=1)] = 1.0


class ReceiptText(Body):
    lines: Annotated[list[ReceiptLine], Field(max_length=400)]
    codes: Annotated[list[Annotated[str, Field(max_length=4000)]], Field(max_length=5)] = []


class LimitsBody(Body):
    limits: Annotated[dict[Identifier, int | None], Field(max_length=200)]


class RuleBody(Body):
    name: Annotated[str, Field(max_length=100)]
    kind: TransactionKind
    amount: Kurus
    category_id: Identifier
    frequency: Frequency
    day: Annotated[int, Field(ge=1, le=31)]
    start_date: date
    end_date: date | None = None
    payment_method: PaymentMethod = PaymentMethod.DEBIT_CARD
    active: bool = True


class GoalBody(Body):
    name: Annotated[str, Field(max_length=100)]
    target_amount: Kurus
    target_date: date


class ContributionBody(Body):
    amount: Kurus
    date: date


class CategoryBody(Body):
    name: Annotated[str, Field(max_length=100)]
    kind: TransactionKind = TransactionKind.EXPENSE
    color: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
    icon: Annotated[str, Field(max_length=16)] = "📁"


class CategoryChange(CategoryBody):
    archived: bool = False


class SubscriptionKeys(Body):
    p256dh: Annotated[str, Field(min_length=20, max_length=200)]
    auth: Annotated[str, Field(min_length=8, max_length=100)]


class DeviceBody(Body):
    endpoint: Annotated[str, Field(max_length=2000, pattern=r"^https://")]
    keys: SubscriptionKeys
    label: Annotated[str, Field(max_length=60)] = "Telefon"


class DeviceRemoval(Body):
    endpoint: Annotated[str, Field(max_length=2000)]


class KindsBody(Body):
    kinds: Annotated[list[NoticeKind], Field(max_length=20)]


class StatementRow(Body):
    """Önizlemede onaylanan bir ekstre satırı."""

    row_number: int
    date: date
    description: ShortText
    amount: Kurus
    kind: TransactionKind
    category_id: Identifier
    import_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    selected: bool
    matched_id: Annotated[str, Field(max_length=64)] | None = None


class StatementBody(Body):
    rows: Annotated[list[StatementRow], Field(max_length=3000)]
