"""İçgörü kuralları.

Bu paketteki her modül import edildiğinde içindeki ``@register_rule`` ile
işaretli sınıflar kayıt defterine eklenir. Yeni bir kural modülü eklenirse
buraya da import satırı eklenmelidir.

Mesaj yazım kuralı: değişken kelimelere (kategori adı, tutar, yüzde) ek
getirilmez; çünkü ünlü uyumu kurala bağlanamaz ("Ulaşım'e" gibi hatalar
çıkar). "Ulaşıma %35 fazla harcadın" yerine "Ulaşım kategorisinde harcama
geçen aya göre %35 arttı" gibi kalıplar kullanılır.
"""

from parapusula.insights.rules import budget, data_quality, goals, habits, inflation, spending

__all__ = ["budget", "data_quality", "goals", "habits", "inflation", "spending"]
