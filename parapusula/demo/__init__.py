"""Demo verisi: Ayşe personasıyla gerçekçi ve deterministik örnek veri.

Hem ``scripts/generate_demo_data.py`` betiği hem de Ayarlar sayfasındaki
"Demo verisini yükle" düğmesi buradaki fonksiyonları kullanır.
"""

from parapusula.demo.generator import generate_demo_data, install_demo_data
from parapusula.demo.sample_cpi import build_sample_cpi

__all__ = ["build_sample_cpi", "generate_demo_data", "install_demo_data"]
