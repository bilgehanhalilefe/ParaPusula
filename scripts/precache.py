"""Telefonda saklanacak uygulama dosyalarının listesini yazar (``public/precache.js``).

Servis çalışanı bu listeye bakar. Bir dosya değişince sürüm de değişir ve
telefonlar yeni sürümü indirir. Bilgisayarda sunucu açılırken, internette
yayınlanırken kendiliğinden çalışır:

    python -m scripts.precache
"""

import hashlib
import json
from pathlib import Path

PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
OUTPUT = PUBLIC_DIR / "precache.js"

# Büyük dosyalar (yazı tanıma) ilk kullanımda, iPhone açılış ekranları kurulumda iner.
_SKIPPED_FOLDERS = ("models/", "img/splash/")
_SKIPPED_NAMES = {
    "sw.js",
    "precache.js",
    "css/connect.css",
    "img/ekran-ozet.png",
    "img/ekran-fis.png",
}
_KEPT_SUFFIXES = {".html", ".css", ".js", ".mjs", ".svg", ".png", ".woff2", ".webmanifest"}


def build_precache() -> str:
    """Listeyi ve içerikten üretilen sürüm numarasını JavaScript olarak verir."""
    digest = hashlib.sha256()
    urls = []
    for path in sorted(PUBLIC_DIR.rglob("*")):
        name = path.relative_to(PUBLIC_DIR).as_posix()
        if (
            not path.is_file()
            or path.suffix not in _KEPT_SUFFIXES
            or name.startswith(_SKIPPED_FOLDERS)
            or name in _SKIPPED_NAMES
        ):
            continue
        content = path.read_bytes()
        if path.suffix not in {".png", ".woff2"}:
            # Git, Windows'ta satır sonlarını değiştirebilir; sürüm bundan etkilenmez.
            content = content.replace(b"\r\n", b"\n")
        digest.update(name.encode() + b"\0" + content)
        urls.append("/" if name == "index.html" else f"/{name}")
    digest.update((PUBLIC_DIR / "sw.js").read_bytes().replace(b"\r\n", b"\n"))
    listing = json.dumps({"version": digest.hexdigest()[:12], "files": urls}, indent=2)
    return (
        f"// Bu dosyayı scripts/precache.py yazar; elle değiştirme.\nself.PRECACHE = {listing};\n"
    )


def write_precache() -> bool:
    """Dosyayı gerekiyorsa yeniler; değiştiyse ``True`` verir."""
    content = build_precache()
    if OUTPUT.exists() and OUTPUT.read_text(encoding="utf-8") == content:
        return False
    OUTPUT.write_text(content, encoding="utf-8", newline="\n")
    return True


if __name__ == "__main__":
    print("Önbellek listesi", "yenilendi." if write_precache() else "zaten güncel.")
