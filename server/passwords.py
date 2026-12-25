"""Parola ve kurtarma kodu.

Parola hiçbir yerde saklanmaz; yalnızca scrypt özeti saklanır. scrypt bilerek
yavaş ve bellek isteyen bir özettir: veritabanı çalınsa bile parolaları deneyerek
bulmak çok pahalı olur. Ayarlar OWASP'ın önerdiği değerlerden biridir.
"""

import base64
import hashlib
import hmac
import secrets

from parapusula.exceptions import ValidationError
from parapusula.utils.text import normalize_for_match

_COST = 2**14
_BLOCK_SIZE = 8
_PARALLEL = 5
_MAX_MEMORY = 64 * 1024 * 1024
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 200

_COMMON_WORDS = """
12345678 123456789 1234567890 11111111 00000000 87654321 password password1 qwertyui qwerty123
asdfghjk parola123 sifre123 sifre1234 iloveyou galatasaray fenerbahce besiktas trabzonspor
istanbul ankara06 parapusula abcd1234 1q2w3e4r 1qaz2wsx
"""
_COMMON = frozenset(_COMMON_WORDS.split())
# Birbirine benzeyen harf ve rakamlar (0-O, 1-I-L) yok.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def check_strength(password: str, username: str) -> None:
    """Kolay tahmin edilecek parolaları reddeder.

    Raises:
        ValidationError: Parola kısa, çok uzun ya da çok yaygınsa.
    """
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(f"Parola en az {MIN_PASSWORD_LENGTH} karakter olmalı.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValidationError(f"Parola en fazla {MAX_PASSWORD_LENGTH} karakter olabilir.")
    folded = normalize_for_match(password)
    if folded in _COMMON or folded == normalize_for_match(username) or len(set(password)) < 3:
        raise ValidationError("Bu parola çok kolay tahmin edilir. Başka bir parola seç.")


def _digest(password: str, salt: bytes, cost: int, block: int, parallel: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=cost, r=block, p=parallel, maxmem=_MAX_MEMORY
    )


def hash_password(password: str) -> str:
    """Parolanın saklanacak özetini üretir."""
    salt = secrets.token_bytes(16)
    digest = _digest(password, salt, _COST, _BLOCK_SIZE, _PARALLEL)
    encoded = (base64.b64encode(part).decode("ascii") for part in (salt, digest))
    return "$".join(["scrypt", str(_COST), str(_BLOCK_SIZE), str(_PARALLEL), *encoded])


# Olmayan kullanıcı adında da aynı süre harcansın diye karşılaştırılan özet.
_DUMMY = hash_password(secrets.token_urlsafe(12))


def verify_password(password: str, stored: str | None) -> bool:
    """Parolanın özetle uyuşup uyuşmadığını sabit sürede denetler."""
    _, cost, block, parallel, salt, expected = (stored or _DUMMY).split("$")
    digest = _digest(
        password[:MAX_PASSWORD_LENGTH],
        base64.b64decode(salt),
        int(cost),
        int(block),
        int(parallel),
    )
    return hmac.compare_digest(digest, base64.b64decode(expected)) and stored is not None


def new_recovery_code() -> str:
    """Okuması ve yazması kolay bir kurtarma kodu üretir: "K7MD-2QXA-...". (yaklaşık 79 bit)"""
    letters = [secrets.choice(_CODE_ALPHABET) for _ in range(16)]
    return "-".join("".join(letters[start : start + 4]) for start in range(0, 16, 4))


def hash_token(token: str) -> str:
    """Rastgele üretilmiş uzun değerlerin (oturum, kurtarma kodu) özeti."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_recovery_code(code: str) -> str:
    """Kurtarma kodunun özeti; küçük harf, boşluk ve tire farkı önemli değildir."""
    return hash_token("".join(char for char in code.upper() if char.isalnum()))
