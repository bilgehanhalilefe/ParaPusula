"""Demo verisi üretme betiği.

Kullanım (proje kök klasöründen):
    python scripts/generate_demo_data.py --months 6 --seed 42

Mevcut veri varsa üzerine yazılmadan önce ``data/backups/`` altına yedeklenir.
``--tufe-ornek`` seçeneği ``sample_data/tufe_ornek.json`` dosyasını yeniden üretir.
"""

import argparse
import sys
from pathlib import Path

# Betik doğrudan çalıştırıldığında proje kökü import yolunda olmaz; ekleniyor.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from parapusula.config import DATA_FILE, SAMPLE_CPI_FILE  # noqa: E402
from parapusula.demo import build_sample_cpi, install_demo_data  # noqa: E402
from parapusula.exceptions import ParaPusulaError  # noqa: E402
from parapusula.logging_setup import setup_logging  # noqa: E402
from parapusula.storage.json_repository import JsonRepository  # noqa: E402
from parapusula.storage.serialization import dump_json  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Komut satırı seçeneklerini okur."""
    parser = argparse.ArgumentParser(description="ParaPusula demo verisini üretir.")
    parser.add_argument("--months", type=int, default=6, help="Kaç aylık geçmiş (3-24)")
    parser.add_argument("--seed", type=int, default=42, help="Rastgelelik tohumu")
    parser.add_argument("--data-file", type=Path, default=DATA_FILE, help="Veri dosyasının yolu")
    parser.add_argument(
        "--tufe-ornek",
        action="store_true",
        help="sample_data/tufe_ornek.json dosyasını yeniden üret",
    )
    return parser.parse_args(argv)


def _safe_console() -> None:
    """Konsol karakter basamazsa betiğin çökmesini önler.

    Windows'ta çıktı bir dosyaya ya da başka bir programa yönlendirildiğinde
    cp1254 gibi tek baytlı bir kodlama kullanılır; "₺" bu kodlamada yoktur.
    Basılamayan karakterler "?" ile değiştirilir, veri dosyası etkilenmez.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")


def main(argv: list[str] | None = None) -> int:
    """Betiğin giriş noktası; başarıda 0, hatada 1 döner."""
    _safe_console()
    args = parse_args(argv)
    setup_logging()
    if args.tufe_ornek:
        SAMPLE_CPI_FILE.write_text(
            dump_json(build_sample_cpi().to_dict()), encoding="utf-8", newline="\n"
        )
        print(f"Örnek TÜFE dosyası yazıldı: {SAMPLE_CPI_FILE}")
    repo = JsonRepository(data_file=args.data_file)
    had_data = repo.data_file.exists()
    try:
        data = install_demo_data(repo, months=args.months, seed=args.seed)
    except ParaPusulaError as exc:
        print(f"Hata: {exc.user_message}", file=sys.stderr)
        return 1
    if had_data:
        print(f"Mevcut veri yedeklendi: {repo.backup_dir}")
    print(
        f"Demo verisi hazır: {len(data.transactions)} işlem, "
        f"{len(data.recurring_rules)} düzenli işlem, {len(data.goals)} hedef."
    )
    print(f"Dosya: {repo.data_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
